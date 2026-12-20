from pathlib import Path
import json,csv,collections
p=Path(__file__).resolve().parent
d=json.loads((p.parent/'v15/ledger.json').read_text())
for x in d['records']:
 if x['sha256']=='e88b30d74fe7eb70e1a9b6d6c5a0306c78f657419927ae9a333ba5ea935b4eae':
  assert x['status']=='INDEXED';x['status']='PARTIAL'
  x['verified_claims']=['All 41 lines read. Exact DABB..DAD1 and E093..E0C4 digital LUT/averaging verified DOT20/23/25; C9 scaling DOT v10. DOT28 actual E271..E294 across AT B20/B25, K=46296/43478, 1572864 PASS, formula 44D0=min(44D2,floor(2*R8C*K/4472)) with zero/overflow capped. Formula alone cannot determine absolute mass units.',
 'DOT26 verified 411A correction to R42, DOT19 E949/6040 division by 6 and handshake, v09 44D8 output; no hardware timing or injector pulse count established. Independent net fuel mass formula Q=3.6*fuel_g*AFR/seconds dimensionally verified; not actual measurement.']
  x['unresolved']=['Absolute kg/h scale, actual injector effective duty, analog transfer gain, stock sensor characteristic/measurement.']
 if x['sha256']=='72d8fa26af07b3f141abb859092792ea8c684667b227a72661eeccd486782884':
  assert x['status']=='INDEXED';x['status']='PARTIAL'
  x['verified_claims']=['All 43 lines read. DOT28 actual native K/base load formula and caps both AT; prior DOT10 covers C6C9 arithmetic and core test, DOT26 signed adaptation correction; DOT19/25 synthetic external paths. G (effective duty relative to calculated tl) remains unproved; 415 injector data in source conditional for n-heptane, actual installed part not verified. Formula RAW/Q≈4.01044/G is conditional on stated assumptions, not proof of RAW/4.']
  x['unresolved']=['Effective injection pulse count and width, actual fuel type/mass flux, sensor scale. Need independent measurement or complete driver mapping.']
d['status_counts']=dict(collections.Counter(x['status'] for x in d['records']));d['new_full_read_in_v16']=2
assert d['status_counts']=={'INDEXED':137,'PARTIAL':25,'READ':2}
(p/'ledger.json').write_text(json.dumps(d,indent=2,ensure_ascii=False))
with (p/'ledger.csv').open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['sha256','size','lines','status','sources','verified_claims','unresolved','read_summary'])
 for x in d['records']:w.writerow([x['sha256'],x['size'],x['lines'],x['status'],' | '.join(s['archive']+': '+s['path'] for s in x['sources']),' | '.join(x['verified_claims']),' | '.join(x['unresolved']),x.get('read_summary','')])
print(d['status_counts'])
