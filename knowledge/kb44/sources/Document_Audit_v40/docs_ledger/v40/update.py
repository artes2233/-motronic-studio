from pathlib import Path
import json,csv,collections,hashlib
p=Path(__file__).resolve().parent
parent=p.parent/'v39/ledger.json';d=json.loads(parent.read_text())
claims={
'9a004cac':(['All 24 original lines read. No reading in deg C was independently provided. Current native D4 source is conditionally either upper byte of EEFC fixed point LUT result or an explicit replacement value. D4 axis cannot be treated as always measured coolant/analog voltage.'],['Older XDF author physical formula X×0.75−48, all listed v1 maps, and user’s physical coolant temperature are not verified in this pass.']),
'287dc623':(['All 100 original lines read. Catalog entry 0 file header 6EFC/body 6F0D, input register 27, 15 nodes confirmed in all three 7951 binaries; exact 8C74 and 90DF native execution proves it is shared by both IAT and ECT byte producers. Entries labeling D0 as Load2 are not accurate in this verified path; D0 is published from the IAT-side transfer/substitution.'],['Older 97-entry catalog and exact meaning of all consumers not audited here. Degrees C and voltage conversion remain unverified.'])
}
for x in d['records']:
 for k,(a,b) in claims.items():
  if x['sha256'].startswith(k):
   v=(p/(k+'.md')).read_bytes()
   assert x['sha256']==hashlib.sha256(v).hexdigest()
   assert x['status']=='INDEXED' and x['lines']==len(v.splitlines())
   x['status']='PARTIAL';x['verified_claims']=a;x['unresolved']=b
d['new_full_read_in_v40']=2
d['status_counts']=dict(collections.Counter(r['status'] for r in d['records']))
assert d['status_counts']=={'INDEXED':54,'PARTIAL':107,'READ':3}
(p/'ledger.json').write_text(json.dumps(d,ensure_ascii=False,indent=2))
with (p/'ledger.csv').open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['sha256','size','lines','status','sources','verified_claims','unresolved','read_summary'])
 for x in d['records']:w.writerow([x['sha256'],x['size'],x['lines'],x['status'],' | '.join(s['archive']+': '+s['path'] for s in x['sources']),' | '.join(x['verified_claims']),' | '.join(x['unresolved']),x.get('read_summary','')])
assert sum(r["lines"] for r in d["records"] if r["status"]!="INDEXED")==20283
print(d['status_counts'],sum(r['lines'] for r in d['records'] if r['status']!='INDEXED'))
