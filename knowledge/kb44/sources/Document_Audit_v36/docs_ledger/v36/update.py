from pathlib import Path
import json,csv,collections,hashlib
p=Path(__file__).resolve().parent
parent=p.parent/'v35/ledger.json';d=json.loads(parent.read_text())
claims={
'73fd4039':(['All 480 lines read. §4.2 secondary ADC table reproduced on three 7951 ROMs, with exact CPU 8196–81BD, DA7A selection, DABE conversion and DAE4 publication. ADC2→463F, ADC3→463E, ADC5→4624. ADC1/4 absent from this secondary schedule. §4/4.2 confound ADC6 snapshot with ADC0 MAF LUT source already disproved by v35; ×5/255 is not a proven electrical transfer. In these ROMs [4624]/[4644] appear literally only in table; indirect users not excluded.'],['Original 6548 scenario, physical sensor terminals/ADC reference/analog scaling, and 413 behavior not tested here. Historical §§2/10/12 without mask dump are superseded for 7951 VM; current audit uses a checksum-pinned 8KiB mask.']),
'c167f7d0':(['All 120 lines read. Independent bytes confirm BE 7DDE=F99E -> 799C destination, EA00–F99B calibration checksum, separate LE 7FFC code checksum matches all three test banks.'],['Historic personal tuning files and 6548 originals did not enter this probe; no claim about physical angles, RPM thresholds, λ or old XDF edit provenance.'])
}
for x in d['records']:
 for k,(a,b) in claims.items():
  if x['sha256'].startswith(k):
   v=(p/(k+'.md')).read_bytes()
   assert x['sha256']==hashlib.sha256(v).hexdigest()
   assert x['status']=='INDEXED' and x['lines']==len(v.splitlines())
   x['status']='PARTIAL';x['verified_claims']=a;x['unresolved']=b
d['new_full_read_in_v36']=2
d['status_counts']=dict(collections.Counter(r['status'] for r in d['records']))
assert d['status_counts']=={'INDEXED':64,'PARTIAL':97,'READ':3}
(p/'ledger.json').write_text(json.dumps(d,ensure_ascii=False,indent=2))
with (p/'ledger.csv').open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['sha256','size','lines','status','sources','verified_claims','unresolved','read_summary'])
 for x in d['records']:w.writerow([x['sha256'],x['size'],x['lines'],x['status'],' | '.join(s['archive']+': '+s['path'] for s in x['sources']),' | '.join(x['verified_claims']),' | '.join(x['unresolved']),x.get('read_summary','')])
assert sum(r["lines"] for r in d["records"] if r["status"]!="INDEXED")==19270
print(d['status_counts'],sum(r['lines'] for r in d['records'] if r['status']!='INDEXED'))
