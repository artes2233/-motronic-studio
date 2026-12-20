from pathlib import Path
import json,csv,collections,hashlib
p=Path(__file__).resolve().parent
parent=p.parent/'v37/ledger.json';d=json.loads(parent.read_text())
claims={
'c0e6604f':(['All 11 lines read. Third-party MAF-Scaling explicitly says spreadsheet targets MS41 and MS43 with different input-resistance assumptions.'],['No Motronic 3.1/7951 numerator, voltage-to-ADC transfer or mass-flow calibration in this source.']),
'd44a2483':(['All 48 lines read. Active map axes and D2 are digital; inherited current-ROM native path D2=floor(word 44CE/50) mod 256 and distinct from injector duration. This pass proves D2 at byte offset 6 in one native telemetry route.'],['Original RM_mine, 6548 and old7951 4685-map execution report not reproduced in v38; addresses do not confer physical scale.']),
'a0b1a0eb':(['All 421 lines read. Exact mask code test resolves Appendix B: CPU 2352 forms eight LE16 pointers in 4508..4517, no 1E45 channel; 2EC5 active cursor consumer sends eight bytes from 4472,4473,008E,D4,D0,CA,D2,B6. Not the legacy software 20-byte generic AA55 packet.'],['Editor source and referenced modified image not run. 6548 external branch not assumed on 7951. Report’s physical formulas (e.g. raw/8 kg/h, Ti tick length) are not verified by this test; no mapping BMW display item 41/93 to a transport job.'])
}
for x in d['records']:
 for k,(a,b) in claims.items():
  if x['sha256'].startswith(k):
   v=(p/(k+'.md')).read_bytes()
   assert x['sha256']==hashlib.sha256(v).hexdigest()
   assert x['status']=='INDEXED' and x['lines']==len(v.splitlines())
   x['status']='PARTIAL';x['verified_claims']=a;x['unresolved']=b
d['new_full_read_in_v38']=3
d['status_counts']=dict(collections.Counter(r['status'] for r in d['records']))
assert d['status_counts']=={'INDEXED':58,'PARTIAL':103,'READ':3}
(p/'ledger.json').write_text(json.dumps(d,ensure_ascii=False,indent=2))
with (p/'ledger.csv').open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['sha256','size','lines','status','sources','verified_claims','unresolved','read_summary'])
 for x in d['records']:w.writerow([x['sha256'],x['size'],x['lines'],x['status'],' | '.join(s['archive']+': '+s['path'] for s in x['sources']),' | '.join(x['verified_claims']),' | '.join(x['unresolved']),x.get('read_summary','')])
assert sum(r["lines"] for r in d["records"] if r["status"]!="INDEXED")==19997
print(d['status_counts'],sum(r['lines'] for r in d['records'] if r['status']!='INDEXED'))
