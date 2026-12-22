"""Generate the read-only Studio reference and its exact embedded export.
Requires the public KB44 951 cross-check objects pinned below. No BIN or ECU access.
Usage: python build_reference.py [repo-root]
"""
from pathlib import Path
import ast, csv, hashlib, html, io, sys
H = html.escape
HERE = Path(__file__).resolve().parent
PROFILE = "7951 / stock M50B25"
PINS = {
    'knowledge/kb44/catalog.py':'862346220280fc0a93722228816263d5b70e9e31',
    'docs/verification/KB44-XDF-951.csv':'7007bfaba720b8d8713cc1c480de7bebbcf0139d',
    'docs/verification/KB44-XDF-951.md':'93b14d463cd70112c42315853a4678bc1f8697ad',
}
HEAD = ['KB44','CPU_заголовок','CPU_данные','BIN_смещение','Размер','XDF_MORE_TABLES','XDF_Все_из_ЭБУ','XDF_RU_decoded','Статус_сверки','Примечание']
SOURCES = ['MORE TABLES','Все из ЭБУ','RU decoded']
DIGITAL = {
    'F043':'Вклад в расчёт впрыска в сравнении B25 и Q. Конкретный переходный режим не установлен.',
    'F0FC':'Множитель расчёта топлива. Результат не является измеренным AFR или длительностью импульса.',
    'F20A':'Коэффициент расчётной нагрузки. Выбор режимов из подписей XDF не доказан.',
    'F337':'Слагаемое промежуточного расчёта зажигания, не измеренный угол.',
    'F425':'Вклад в промежуточный расчёт зажигания, не конечный угол искры.',
    'F838':'В сравнении B25 с Q значение 46D0: 255 → 111 RAW. В этом окне 46D1 и 6002 не изменились. Исполнитель не установлен.',
    'F88C':'В проверенном вызове Q прочитана неизменённая ячейка. Влияние изменённых ячеек не установлено.',
    'F8C4':'Архивная трасса: результат интерполяции участвует в накоплении. Физическое назначение не установлено.',
}
def pin(root,k):
    b=(root/k).read_bytes()
    # Scope pins are Git object identities, not a change to either source.
    if hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()!=PINS[k]:
        raise ValueError("wrong source object: "+k)
    return b.decode('utf-8-sig')
def combine(catalog, matrix):
    records = {}
    for n in ast.walk(ast.parse(catalog)):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='Calibration':
            ident,_,_,head,body,nx,ny,kind,struct,semantic=map(ast.literal_eval,n.args)
            if kind!='structural_descriptor': continue
            if ident in records or semantic!='PHYSICAL_LABEL_AND_UNITS_UNVERIFIED':raise ValueError('invalid/duplicate structural entry')
            records[ident]=(head,body,nx,ny)
    reader=csv.DictReader(io.StringIO(matrix),delimiter=';')
    if reader.fieldnames!=HEAD:raise ValueError("CSV columns differ")
    rows={}
    for raw in reader:
        i=int(raw[HEAD[0]]); head,body=(int(raw[k],16) for k in HEAD[1:3]); dims=tuple(map(int,raw[HEAD[4]].split('x')))
        if None in raw or any(v is None for v in raw.values()) or i in rows or i not in records or records[i]!=(head,body,*dims) or int(raw[HEAD[3]],16)!=body-0x8000:
            raise ValueError('identity mismatch at '+str(i))
        if len(raw[HEAD[1]])!=4:raise ValueError('noncanonical address')
        addr=format(head,'04X')
        rows[i]=(addr,format(body,'04X'),raw[HEAD[3]],dims,[(s,raw[k]) for k,s in zip(HEAD[5:8],SOURCES) if raw[k]],DIGITAL.get(addr))
    if set(rows)!=set(records) or set(rows)!=set(range(1,100)):raise ValueError('missing structural maps')
    return [rows[i] for i in range(1,100)]
def render(rows,template):
    bits=[]
    for i,(addr,body,off,(nx,ny),labels,role) in enumerate(rows,1):
        hyp=''.join('<li><b>'+H(src)+'</b>: '+H(s)+'</li>' for src,s in labels)
        if not hyp:hyp='<li>Нет точного совпадения среди трёх XDF.</li>'
        bits.append('<article id="m'+addr+'" data-role="'+('yes' if role else 'no')+'" data-xdf="'+('yes' if labels else 'no')+'">'+
          '<h2>№'+str(i)+' · '+addr+'</h2><p>Тело '+body+' · смещение BIN '+off+' · '+str(nx)+'×'+str(ny)+'</p>'+
          '<h3>Кандидаты из XDF</h3><ul class="candidates">'+hyp+'</ul>'+
          '<h3>Что подтверждает цифровая трасса</h3><p class="digital">'+H(role or 'Нет установленного цифрового назначения в этой сверке.')+'</p>'+
          '<h3>Подтверждённые физические единицы</h3><p class="units">Не установлены.</p></article>')
    if template.count('<!--ROWS-->')!=1:raise ValueError('template anchor')
    return template.replace('<!--ROWS-->','\n'.join(bits))
def main(args):
    root=Path(args[0]).resolve() if args else HERE.parents[3]
    cat,mat,doc=[pin(root,file) for file in PINS]
    rows=combine(cat,mat); page=render(rows,(HERE/'layout.html.in').read_text(encoding='utf8'))
    (HERE/'kb44-951.html').write_bytes(page.encode('utf8'))
if __name__=='__main__':main(sys.argv[1:])
