from pathlib import Path
import json,csv,collections,hashlib
p=Path(__file__).resolve().parent
parent=p.parent/'v44/ledger.json';d=json.loads(parent.read_text())
claims={
'344a6f42':(['All 8 lines read. Studio D4 threshold is RAW; v45 independently separates D4 from ADC8 RAW10.'],['Studio lambda controls not retested.']),
'5c2a2664':(['All 24 lines read. MAF fallback scope is ZL01/7951, RAW, not physical temperature calibration.'],['Modified ROM not retested.']),
'7788391a':(['All 193 lines read. 402 comparison does not supply 405 scale or physical units.'],['402 binaries and physical interpretations not independently verified.'])
}
for x in d['records']:
 for k,(a,b) in claims.items():
  if x['sha256'].startswith(k):
   v=(p/(k+'.md')).read_bytes()
   assert x['sha256']==hashlib.sha256(v).hexdigest()
   assert x['status']=='INDEXED' and x['lines']==len(v.splitlines())
   x['status']='PARTIAL';x['verified_claims']=a;x['unresolved']=b
d['new_full_read_in_v45']=3
d['status_counts']=dict(collections.Counter(r['status'] for r in d['records']))
assert d['status_counts']=={'INDEXED':43,'PARTIAL':118,'READ':3}
(p/'ledger.json').write_text(json.dumps(d,ensure_ascii=False,indent=2))
with (p/'ledger.csv').open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['sha256','size','lines','status','sources','verified_claims','unresolved','read_summary'])
 for x in d['records']:w.writerow([x['sha256'],x['size'],x['lines'],x['status'],' | '.join(s['archive']+': '+s['path'] for s in x['sources']),' | '.join(x['verified_claims']),' | '.join(x['unresolved']),x.get('read_summary','')])
assert sum(r["lines"] for r in d["records"] if r["status"]!="INDEXED")==22145
print(d['status_counts'],sum(r['lines'] for r in d['records'] if r['status']!='INDEXED'))
