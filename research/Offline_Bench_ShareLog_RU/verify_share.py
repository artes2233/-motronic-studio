#!/usr/bin/env python3
"""Offline inspection of a .m405.json export. Never executes stored commands."""
import argparse,hashlib,json
from pathlib import Path
import re,sys
MAX=12*1024*1024
LABEL={'stock_vm_batch':'пакетный программный VM',
       'stock_vm_paused_adc':'программный VM, ручные ADC',
       'stock_vm_paused_mux':'программный VM, ручные MUX'}
NAMES={'trace.csv','adc_requests.csv','mux_publications.csv'}
SHA=re.compile(r'[0-9a-f]{64}\Z')
def check(x,m):
    if not x:raise ValueError(m)
def unique(pairs):
    d={}
    for k,v in pairs:
        check(k not in d,'повтор поля '+k);d[k]=v
    return d
def verify(p):
    with p.open('rb') as f:raw=f.read(MAX+1)
    check(len(raw)<=MAX,'файл слишком большой')
    data=json.loads(raw.decode('utf-8'),object_pairs_hook=unique)
    check(type(data) is dict and set(data)=={'manifest','files'},'неизвестный формат')
    m,f=data['manifest'],data['files']
    fields={'schema','source_mode','physical_measurement','units','scenario_sha256','inputs_sha256',
            'config','summary','manual_commands','files'}
    check(type(m) is dict and set(m)==fields and m['schema']=='motronic405-share/v1' and
          type(m['source_mode']) is str and m['source_mode'] in LABEL and m['physical_measurement'] is False,
          'неверный манифест')
    check(type(f) is dict and type(m['files']) is dict and set(f)==set(m['files']) and
          'trace.csv' in f and f.keys()<=NAMES,'неверный набор файлов')
    check(type(m['scenario_sha256']) is str and SHA.fullmatch(m['scenario_sha256']) and
          type(m['inputs_sha256']) is dict and set(m['inputs_sha256'])=={'rom','mask','runner'} and
          all(type(v) is str and SHA.fullmatch(v) for v in m['inputs_sha256'].values()),'неверные SHA исходников')
    assert_mode=m['source_mode']
    expected={'trace.csv'}|({'adc_requests.csv'} if assert_mode!='stock_vm_batch' else set())|({'mux_publications.csv'} if assert_mode=='stock_vm_paused_mux' else set())
    check(set(f)==expected,'вложенные файлы не соответствуют профилю')
    for n,text in f.items():
        d=m['files'][n]
        check(type(text) is str and type(d) is dict and set(d)=={'sha256','bytes'} and type(d['bytes']) is int,
              'неверный дескриптор '+n)
        b=text.encode('ascii')
        check(len(b)==d['bytes'] and hashlib.sha256(b).hexdigest()==d['sha256'],'байты изменены: '+n)
    c=m['config']
    check(type(c) is dict and c.get('schema')=='motronic405-bench-v1' and type(c.get('adc_raw10')) is list and
          len(c['adc_raw10'])==8 and all(type(x) is int and 0<=x<=1023 for x in c['adc_raw10']) and
          type(c.get('rpm_nominal')) is int and type(c.get('duration_model_cycles')) is int and type(c.get('phase_enabled')) is bool,
          'неверные поля параметров опыта')
    log=m['manual_commands']
    check(type(log) is list and len(log)<=256 and (not log if assert_mode=='stock_vm_batch' else bool(log)),
          'неверный журнал операций')
    for i,r in enumerate(log,1):
        check(type(r) is dict and set(r)=={'id','op','args','result','actual_model_tick'} and
              type(r['id']) is int and r['id']==i and type(r['op']) is str and r['op'] in ('RUN','STATUS','STEP','MUXSTEP','FINISH') and
              type(r['args']) is dict and type(r['actual_model_tick']) is int,'неверная запись ручной операции')
    return data,hashlib.sha256(raw).hexdigest()
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('log',type=Path);p.add_argument('--out',type=Path,help='новая папка для обычных CSV')
    a=p.parse_args()
    try:
        obj,h=verify(a.log);m=obj['manifest']
        if a.out is not None:
            a.out.mkdir()
            for f,text in obj['files'].items():
                with (a.out/f).open('x',encoding='ascii',newline='') as dst:dst.write(text)
            with (a.out/'manifest.json').open('x',encoding='utf-8') as dst:json.dump(m,dst,ensure_ascii=False,indent=2);dst.write('\n')
    except (ValueError,UnicodeError,TypeError,KeyError,OSError,RecursionError) as e:
        print('Журнал отклонён: '+str(e),file=sys.stderr);return 1
    print('Хеши вложений совпали. Это не проверка происхождения: '+h)
    print('Режим: '+LABEL[m['source_mode']]+'. RPM модели: '+str(m['config']['rpm_nominal'])+
          '; ADC0 RAW10 на старте: '+str(m['config']['adc_raw10'][0])+'. Ручных команд: '+str(len(m['manual_commands']))+'.')
    print('Значения — модельные RAW, не показания автомобиля.')
    return 0
if __name__=='__main__':raise SystemExit(main())
