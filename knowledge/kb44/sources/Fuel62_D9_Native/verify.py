#!/usr/bin/env python3
import csv, collections, json, re, hashlib
from pathlib import Path
root=Path(__file__).resolve().parent
def rows(p):
    with p.open() as f: return list(csv.DictReader(f,delimiter=';'))
total=0
for variant in ('B20','B25','CFAF'):
    d=root/variant
    s=(d/'summary.txt').read_text()
    assert 'status=complete' in s and 'ROM_check=PASS' in s
    assert all(t+'=0' in s for t in ('resets','watchdog','HSI_lost','HSO_overwrite','overruns','collisions'))
    total+=int(re.search(r'steps=(\d+)',s)[1])
    ev=rows(d/'d9_native.csv')
    wr=[r for r in ev if r['pc']=='b86b']
    rd=[r for r in ev if r['pc']=='de49']
    assert len(rd)==1 and all(r['before_r24']==r['after_d9'] and r['next']=='b86e' for r in wr)
    r=rd[0]; t=int(r['cycle']); val=int(r['before_d9'])
    prev=[v for v in wr if int(v['cycle'])<t][-1]
    assert prev['after_d9']==r['before_d9']==r['after_r38']
    mmio=[r for r in rows(d/'bus_outputs.csv') if r['address']=='6040' and r['pc'] in ('de4c','de51')]
    assert [r['pc'] for r in mmio]==['de4c','de51'] and all(int(r['byte'])==val for r in mmio)
    assert [int(r['cycle'])-t for r in mmio]==[8,24]
    fr=rows(d/'exchange.csv')
    assert len(fr)==208 and fr[1]['length']=='5' and int(fr[1]['data_hex'][:2],16)==val
    assert fr[1]['word_le_raw']=='500'
    phase=[r for r in rows(d/'cam_phase_native.csv') if r['actual_pc']=='e1cd' and not int(r['before_a8'])&64 and int(r['after_a8'])&64]
    lock=int(phase[0]['cycle'])
    assert t<lock
    post=[r for r in wr if int(r['cycle'])>=lock]
    assert post
    hist=collections.Counter(int(r['after_d9']) for r in wr)
    changes=[(int(r['cycle']),int(r['after_d9'])) for r in wr if r['before_d9']!=r['after_d9']]
    stable={int(r['after_d9']) for r in wr if int(r['cycle'])>=36000000}
    assert stable==({99} if variant=='B20' else {117})
    print(f'{variant}: {len(wr)} B86B stores, {len(post)} after lock, D9 values {dict(hist)}, changes {changes}, last preceding store {prev["cycle"]}, DE49 {t}, duplicate MMIO {val}, first frame {fr[1]["data_hex"]}, phase lock {lock}, tail {stable}')
m=json.loads((root/'inputs.json').read_text())
for n,h in m['archive_B25_csv_matches'].items():
    assert hashlib.sha256((root/'B25'/n).read_bytes()).hexdigest()==h
print('B25 archived CSV exact matches:',len(m['archive_B25_csv_matches']))
print('Total final variant steps:',total)
print('PASS')
