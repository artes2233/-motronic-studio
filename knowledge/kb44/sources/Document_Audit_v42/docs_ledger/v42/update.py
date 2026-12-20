from pathlib import Path
import json,csv,collections,hashlib
p=Path(__file__).resolve().parent
parent=p.parent/'v41/ledger.json';d=json.loads(parent.read_text())
claims={
'869f6b83':(['All 209 original lines read. Cross-family 951 format comparison is useful for structure, but 7951 uses 256-minus-suffix native knots, and similar displayed ranges are not proof of the same variable or physical scale. v42 confirms exact chained native interpolation against current 7951 ROM.'],['Historical aftermarket telemetry protocol and physical conversion factors are not independently verified by this pass.']),
'adfccb7a':(['All 314 original lines read. Labels Engine temperature enrichment (A/T in P or N) at 7015 and (D or R) at 707F are not proven selector names on current 7951. Both D4 curves are real, but CPU 9946–99B0 selects a product with additional curves by B6.1 and full WORD449A; AB−BYTE465A polarity selects a second stage in B6.1 path. C160 verifies that B6.1 can be generated from a comparison of R1C and R8C.'],['This pass neither traces those register inputs to the physical range switch nor verifies remaining 402/403/405 XDF names or physical enrichment units.'])
}
for x in d['records']:
 for k,(a,b) in claims.items():
  if x['sha256'].startswith(k):
   v=(p/(k+'.md')).read_bytes()
   assert x['sha256']==hashlib.sha256(v).hexdigest()
   assert x['status']=='INDEXED' and x['lines']==len(v.splitlines())
   x['status']='PARTIAL';x['verified_claims']=a;x['unresolved']=b
d['new_full_read_in_v42']=2
d['status_counts']=dict(collections.Counter(r['status'] for r in d['records']))
assert d['status_counts']=={'INDEXED':50,'PARTIAL':111,'READ':3}
(p/'ledger.json').write_text(json.dumps(d,ensure_ascii=False,indent=2))
with (p/'ledger.csv').open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['sha256','size','lines','status','sources','verified_claims','unresolved','read_summary'])
 for x in d['records']:w.writerow([x['sha256'],x['size'],x['lines'],x['status'],' | '.join(s['archive']+': '+s['path'] for s in x['sources']),' | '.join(x['verified_claims']),' | '.join(x['unresolved']),x.get('read_summary','')])
assert sum(r["lines"] for r in d["records"] if r["status"]!="INDEXED")==21234
print(d['status_counts'],sum(r['lines'] for r in d['records'] if r['status']!='INDEXED'))
