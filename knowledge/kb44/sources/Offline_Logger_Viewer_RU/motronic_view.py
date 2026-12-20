"""Офлайн-отчёт Motronic 405 из цельного JSONL; не подключается к ЭБУ."""
import argparse
from collections import Counter
from decimal import Decimal, InvalidOperation
import hashlib
import html
import json
from pathlib import Path
import re
import sys

CHANNELS = (
 ('rpm_display','Обороты двигателя по DIOLUM','об/мин'),
 ('load_display','Диагностическая нагрузка по DIOLUM','мс'),
 ('hlm_display','ДМРВ: показание напряжения по DIOLUM','В'),
 ('rCD','Сырые обороты: регистр CD','отсчёты'),
 ('D2','Сырая нагрузка: регистр D2','отсчёты'),
 ('adc0','ДМРВ: сырой ADC0','отсчёты'),
)
PIN_FORMAT='motronic-capture-manifest-v1'
PINS={
 '9464998a3744ee9b600de7063555c2ca011c65e7e877c26bc6080dfceacaffd9':'p05_cap127_b25_high',
 '4738b64966d7737d1a751909b29b347e607132ce168170e7d564d580a3e7aba9':'p05_cap127_b25_low',
}
HEX=re.compile(r'[0-9a-f]{64}\Z')
PAYLOAD=re.compile(r'(?:[0-9a-f]{2}){1,32}\Z')
MAX_LOG=32*1024*1024
def ensure(ok,text):
 if not ok:raise ValueError(text)
def esc(x):return html.escape(str(x),quote=True)
def unique(pairs):
 out={}
 for k,v in pairs:
  ensure(k not in out,'Повтор поля JSON: '+k)
  out[k]=v
 return out
def number(item):
 x=item.get('value')
 if item.get('encoding')=='integer':
  ensure(type(x) is int and -1_000_000<=x<=1_000_000,'Некорректное целое числовое поле')
  return Decimal(x)
 if item.get('encoding')=='exact_decimal_string':
  ensure(type(x) is str and len(x)<=32 and re.fullmatch(r'-?\d{1,12}(?:\.\d{1,12})?',x),'Некорректное десятичное числовое поле')
  d=Decimal(x)
  ensure(abs(d)<=1_000_000,'Числовое поле вне диапазона визуализации')
  return d
 raise ValueError('Несовместимый тип числового канала')
def load(path):
 with path.open('rb') as f:raw=f.read(MAX_LOG+1)
 ensure(0<len(raw)<=MAX_LOG and raw.endswith(b'\n'),'Пустой, слишком большой или оборванный JSONL')
 sha=hashlib.sha256(raw).hexdigest()
 samples=[];events=[];active=None;epoch=0;count=0;last=-1;provenance=None
 for i,line in enumerate(raw.splitlines(),1):
  r=json.loads(line,object_pairs_hook=unique)
  ensure(type(r) is dict,'Некорректная запись JSON')
  ticks,e,kind=r.get('ticks'),r.get('epoch'),r.get('type')
  ensure(type(ticks) is int and last<=ticks<=10**18 and type(e) is int and e>0,
         f'Некорректная шкала времени или эпоха, строка {i}')
  ensure(r.get('clock')=='archive_vm_tick','Поддерживаются только архивные такты VM')
  digest,origin,ident=r.get('capture_sha256'),r.get('capture_pin_origin'),r.get('capture_id')
  ensure(type(digest) is str and HEX.fullmatch(digest) and r.get('capture_manifest_format')==PIN_FORMAT,
         'У трассы нет версии манифеста и SHA-256; используйте логгер с патчем целостности')
  ensure((origin=='bundled_release' and digest in PINS and ident==PINS[digest]) or
         (origin=='caller_supplied' and digest not in PINS and ident is None),'Некорректная метка происхождения')
  mark=(digest,origin,ident)
  if provenance is None:provenance=mark
  ensure(mark==provenance,'Смешаны разные источники записи')
  last=ticks
  if kind=='session_start':
   ensure(active is None and e==epoch+1,'Некорректное начало сеанса')
   active=e;epoch=e;count=0;events.append(r)
  elif kind=='session_end':
   ensure(active==e and type(r.get('samples')) is int and r['samples']==count and isinstance(r.get('reason'),str),
          'Число отсчётов или завершение сеанса неверны')
   events.append(r);active=None
  elif kind=='sample':
   ensure(active==e and count<127,'Отсчёт вне сеанса или превышен лимит 127')
   ensure(type(r.get('payload_hex')) is str and PAYLOAD.fullmatch(r['payload_hex']) and type(r.get('key')) is str,
          'Нет сырой полезной нагрузки или ключа')
   ensure(type(r.get('observation_age_ticks')) is int and r['observation_age_ticks']>=0,'Некорректный возраст отсчёта')
   ensure(type(r.get('values')) is dict and all(type(d) is dict for d in r['values'].values()),'Некорректные значения')
   for key,_,_ in CHANNELS:
    if key in r['values']:number(r['values'][key])
   samples.append(r);count+=1
  else:raise ValueError('Неизвестная запись в журнале')
 ensure(provenance is not None and active is None and samples,'Журнал неполон или в нём нет отсчётов')
 return events,samples,provenance,sha

def spans(points,gap):
 out=[]
 for p in points:
  if not out or p[1]!=out[-1][-1][1] or p[0]-out[-1][-1][0]>gap:out.append([])
  out[-1].append(p)
 return out

def chart(key,title,unit,events,samples,gap):
 points=[(r['ticks'],r['epoch'],number(r['values'][key])) for r in samples if key in r['values']]
 if not points:return f'<section><h3>{esc(title)}</h3><p>Нет данных</p></section>'
 start,end=events[0]['ticks'],events[-1]['ticks'];lo=min(v for _,_,v in points);hi=max(v for _,_,v in points)
 def x(t):return 70+750*(t-start)/max(1,end-start)
 def y(v):return 140-110*float((v-lo)/(hi-lo)) if hi!=lo else 86
 def label(d):return format(d,'f')
 lines=[]
 for e in events:
  xx=x(e['ticks']);msg='Начало' if e['type']=='session_start' else 'Конец'
  lines.append(f'<line x1="{xx:.2f}" y1="22" x2="{xx:.2f}" y2="140" class="marker"><title>{msg} сеанса {e["epoch"]}</title></line>')
 for group in spans(points,gap):
  coords=' '.join(f'{x(t):.2f},{y(v):.2f}' for t,_,v in group)
  lines.append(f'<polyline points="{coords}" class="series"/>')
 for t,e,v in points:
  lines.append(f'<circle cx="{x(t):.2f}" cy="{y(v):.2f}" r="2.7"><title>{esc(label(v))} {esc(unit)}; такт {t}; сеанс {e}</title></circle>')
 return f"""<section><h3>{esc(title)} <small>· {esc(unit)}</small></h3>
 <svg role="img" aria-label="{esc(title)}" viewBox="0 0 850 169">
 <path d="M70 22V140H820" class="axis"/>
 <text x="1" y="28">{esc(label(hi))}</text><text x="1" y="141">{esc(label(lo))}</text>
 <text x="70" y="163">{start:,}</text><text x="820" y="163" text-anchor="end">{end:,} тактов VM</text>
 {''.join(lines)}</svg><small>{len(points)} отсчётов · диапазон {esc(label(lo))}…{esc(label(hi))} {esc(unit)}</small></section>"""

def render(data,gap):
 events,samples,(digest,origin,ident),logsha=data
 title='Motronic 405: журнал диагностики'
 label={'native_peer_close':'Штатное закрытие подтверждено в VM',
        'capture_end_peer_close_unobserved':'Конец захвата, закрытие со стороны ЭБУ не наблюдалось'}
 session=''.join(f'<li>Сеанс {r["epoch"]}, такт {r["ticks"]:,}: '+('начало' if r['type']=='session_start' else esc(label.get(r['reason'],r['reason']))+f' ({r["samples"]} отсчётов)')+'</li>' for r in events)
 flags=Counter()
 table=[]
 for r in samples:
  line=[]
  for k,d in r['values'].items():
   if k=='quality' and isinstance(d.get('value'),str):flags.update(d['value'].split('|'))
   text='н/д' if d.get('value') is None else d.get('value')
   origin_text=d.get('provenance','')
   line.append(f'<span title="{esc(origin_text)}">{esc(k)}: {esc(text)} {esc(d.get("unit",""))}</span>')
  table.append(f'<tr><td>{r["epoch"]}</td><td>{r["ticks"]}</td><td>{esc(r["key"])}</td><td><code>{r["payload_hex"]}</code></td><td>{r["observation_age_ticks"]}</td><td>{"<br>".join(line)}</td></tr>')
 flaglist=''.join(f'<li><code>{esc(k)}</code> · {n}</li>' for k,n in sorted(flags.items()))
 source='встроенный контрольный захват' if origin=='bundled_release' else 'контрольная сумма задана оператором'
 charts=[chart(*ch,events,samples,gap) for ch in CHANNELS]
 return f"""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
 <style>body{{font:16px system-ui,sans-serif;max-width:1000px;margin:auto;padding:20px;background:#111926;color:#e8eef7}}
 h1,h2{{margin-bottom:8px}} section,details,aside{{border:1px solid #384760;border-radius:8px;padding:12px;margin:12px 0;background:#162337}}
 code{{overflow-wrap:anywhere;color:#b6e5ff}} svg{{width:100%;display:block}} text{{fill:#c1cce0;font:11px system-ui}}
 .axis,.marker,.series{{fill:none;stroke:#687898;stroke-width:1}} .marker{{stroke:#e1a96c;stroke-dasharray:3 4}}
 .series{{stroke:#49c6f5;stroke-width:2}} circle{{fill:#84e2ff}} small{{color:#c1cce0}}
 table{{width:100%;border-collapse:collapse}} td,th{{border-bottom:1px solid #384760;text-align:left;padding:5px;vertical-align:top}} .tablewrap{{overflow:auto}}
 </style>
 <h1>{title}</h1><p>{len(samples)} отсчётов, {len(events)//2} сеанса. Источник: {source} ({esc(ident or 'внешний')}).</p>
 <aside><strong>Архив виртуального ЭБУ, не измерение автомобиля.</strong>
 Физическая частота, напряжение и нагрузка не откалиброваны. Показания DIOLUM отделены от сырых кодов.
 «мс» нагрузки не означает длительность впрыска. Значения в кг/ч не рассчитываются.</aside>
 <h2>Показания DIOLUM</h2>{''.join(charts[:3])}<h2>Сырые значения</h2>{''.join(charts[3:])}
 <aside>Шкала X: такты VM, не секунды. Пунктир: начало или конец сеанса. Линии не соединяются между сеансами
 или при интервале больше {gap:,} тактов. Точка — факт получения кадра, не момент обновления датчика.</aside>
 <h2>Сеансы</h2><ol>{session}</ol>
 <details><summary>Качество и происхождение</summary><p>Метки из журнала (не подтверждение физической проверки):</p><ul>{flaglist}</ul>
 <p>SHA‑256 манифеста трассы, по журналу: <code>{digest}</code></p><p>SHA‑256 этого JSONL: <code>{logsha}</code></p></details>
 <details><summary>Точные байты и значения каждого отсчёта</summary><div class="tablewrap"><table>
 <thead><tr><th>Сеанс</th><th>Такт получения</th><th>Ключ</th><th>HEX</th><th>Возраст, такты</th><th>Поля, единицы, качество</th></tr></thead>
 <tbody>{''.join(table)}</tbody></table></div></details></html>"""

def main(argv=None):
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('journal',type=Path)
 ap.add_argument('-o','--output',type=Path,required=True)
 ap.add_argument('--gap-ticks',type=int,default=10_000_000,help='интервал разрыва линии в тактах VM')
 a=ap.parse_args(argv)
 try:
  ensure(a.gap_ticks>0,'Интервал разрыва должен быть положительным')
  report=render(load(a.journal),a.gap_ticks)
  with a.output.open('x',encoding='utf-8',newline='\n') as f:f.write(report)
 except (OSError,ValueError,UnicodeError,InvalidOperation,RecursionError) as exc:
  print('Отчёт не создан: '+str(exc),file=sys.stderr);return 1
 print(f'Готово: {a.output}')
 return 0
if __name__=='__main__':raise SystemExit(main())
