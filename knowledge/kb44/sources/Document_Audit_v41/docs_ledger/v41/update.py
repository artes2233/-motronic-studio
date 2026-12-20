from pathlib import Path
import json,csv,collections,hashlib
p=Path(__file__).resolve().parent
parent=p.parent/'v40/ledger.json';d=json.loads(parent.read_text())
claims={
'572e36be':(['All 109 original lines read. Historical descriptive name Correction vs TPS (10x1) has real CB axis evidence in current 7951, but only via descriptor 82B2→F7DC, body F7E8 (file 77E8), not direct transfer of historical address 77D3. Native 9D5E–9DB0 proves one-sided downward limiter before 44FA, not a direct physical command.'],['Other XDF map names and physical TPS percent are not validated by this pass.']),
'4038492d':(['All 319 lines read. Historical catalog left 405 item #82 unnamed; current-ROM consumer now identifies CB-indexed 10-point target with one-sided update and bypass. Historical 402/403 and 97-entry 405 layout should not be directly copied to the current 99-entry 7951 layout.'],['Other fingerprints and physical actuator identity were not verified in this pass.'])
}
for x in d['records']:
 for k,(a,b) in claims.items():
  if x['sha256'].startswith(k):
   v=(p/(k+'.md')).read_bytes()
   assert x['sha256']==hashlib.sha256(v).hexdigest()
   assert x['status']=='INDEXED' and x['lines']==len(v.splitlines())
   x['status']='PARTIAL';x['verified_claims']=a;x['unresolved']=b
d['new_full_read_in_v41']=2
d['status_counts']=dict(collections.Counter(r['status'] for r in d['records']))
assert d['status_counts']=={'INDEXED':52,'PARTIAL':109,'READ':3}
(p/'ledger.json').write_text(json.dumps(d,ensure_ascii=False,indent=2))
with (p/'ledger.csv').open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['sha256','size','lines','status','sources','verified_claims','unresolved','read_summary'])
 for x in d['records']:w.writerow([x['sha256'],x['size'],x['lines'],x['status'],' | '.join(s['archive']+': '+s['path'] for s in x['sources']),' | '.join(x['verified_claims']),' | '.join(x['unresolved']),x.get('read_summary','')])
assert sum(r["lines"] for r in d["records"] if r["status"]!="INDEXED")==20711
print(d['status_counts'],sum(r['lines'] for r in d['records'] if r['status']!='INDEXED'))
