from pathlib import Path
import json,csv,collections,hashlib
p=Path(__file__).resolve().parent
parent=p.parent/'v43/ledger.json';d=json.loads(parent.read_text())
claims={
'f2beda12':(['All 196 original lines read. Voltage-injector correction and temperature-menu labels in the commercial adapter are not factory unit calibration. New 7951 D5 producer and quality/substitution verified in stock ROM.'],['No binding from vendor UI menu labels to stock 405 diagnosis conversions was inferred.']),
'dfb0b6f5':(['All 220 original lines read. Commercial adapter distinguishes LOAD b3/20 and PW adjacent BE word using different formulas; CLT/MAT/Vboard are 256-entry host tables. These are not physical transfer functions for native RAM D0/D4/D5. v44 proves stock D5 can look valid while being substituted and identifies exact 4006 flags.'],['Commercial executable, lookup arrays and electrical measurements not verified; DIOLUM source is different software and actual bytecode scaling is out of this P03 pass.'])
}
for x in d['records']:
 for k,(a,b) in claims.items():
  if x['sha256'].startswith(k):
   v=(p/(k+'.md')).read_bytes()
   assert x['sha256']==hashlib.sha256(v).hexdigest()
   assert x['status']=='INDEXED' and x['lines']==len(v.splitlines())
   x['status']='PARTIAL';x['verified_claims']=a;x['unresolved']=b
d['new_full_read_in_v44']=2
d['status_counts']=dict(collections.Counter(r['status'] for r in d['records']))
assert d['status_counts']=={'INDEXED':46,'PARTIAL':115,'READ':3}
(p/'ledger.json').write_text(json.dumps(d,ensure_ascii=False,indent=2))
with (p/'ledger.csv').open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['sha256','size','lines','status','sources','verified_claims','unresolved','read_summary'])
 for x in d['records']:w.writerow([x['sha256'],x['size'],x['lines'],x['status'],' | '.join(s['archive']+': '+s['path'] for s in x['sources']),' | '.join(x['verified_claims']),' | '.join(x['unresolved']),x.get('read_summary','')])
assert sum(r["lines"] for r in d["records"] if r["status"]!="INDEXED")==21920
print(d['status_counts'],sum(r['lines'] for r in d['records'] if r['status']!='INDEXED'))
