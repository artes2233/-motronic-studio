from pathlib import Path
import json,csv,collections,hashlib
p=Path(__file__).resolve().parent
parent=p.parent/'v38/ledger.json';d=json.loads(parent.read_text())
claims={
'5d616d1a':(['All 100 lines read including later corrections. Document is exclusively M3.3.1/413 and explicitly retracts all-sensor SBUF and 30074 role certainty. Newly executed 405 code confirms physical calibration cannot be obtained by transferring 413 architecture.'],['Referenced 413 ROM not present in this probe; its MAF job, physical formula and peripheral electrical path were not verified.']),
'f39363f1':(['All 62 lines read. MS40-family document demotes its suspected MAF table to HSO timing and contains no transfer function to reuse. By contrast exact 405 diagnostic ADC path exposes full unsigned 10-bit raw without a physical multiplier.'],['No independent test of MS40 code in this pass; no cross-ECU correspondence or physical MAF scale.'])
}
for x in d['records']:
 for k,(a,b) in claims.items():
  if x['sha256'].startswith(k):
   v=(p/(k+'.md')).read_bytes()
   assert x['sha256']==hashlib.sha256(v).hexdigest()
   assert x['status']=='INDEXED' and x['lines']==len(v.splitlines())
   x['status']='PARTIAL';x['verified_claims']=a;x['unresolved']=b
d['new_full_read_in_v39']=2
d['status_counts']=dict(collections.Counter(r['status'] for r in d['records']))
assert d['status_counts']=={'INDEXED':56,'PARTIAL':105,'READ':3}
(p/'ledger.json').write_text(json.dumps(d,ensure_ascii=False,indent=2))
with (p/'ledger.csv').open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['sha256','size','lines','status','sources','verified_claims','unresolved','read_summary'])
 for x in d['records']:w.writerow([x['sha256'],x['size'],x['lines'],x['status'],' | '.join(s['archive']+': '+s['path'] for s in x['sources']),' | '.join(x['verified_claims']),' | '.join(x['unresolved']),x.get('read_summary','')])
assert sum(r["lines"] for r in d["records"] if r["status"]!="INDEXED")==20159
print(d['status_counts'],sum(r['lines'] for r in d['records'] if r['status']!='INDEXED'))
