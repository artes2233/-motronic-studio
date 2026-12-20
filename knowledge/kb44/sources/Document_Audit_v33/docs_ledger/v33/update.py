from pathlib import Path
import json,csv,collections,hashlib
p=Path(__file__).resolve().parent
parent=p.parent/'v32/ledger.json';d=json.loads(parent.read_text())
claims={
'17ad7425':(['All 103 lines read. Map 62 reported as file 758F/75A6 with CD×D5 12×7. Original three EPROM images and native A389 via descriptor 8284 confirm actual header F58F and native candidate R49 at all 84 original nodes. Body not direct final scalar: A390–A3C4 clamps output based on high byte 4472.'],['Other historical 96 catalog rows and physical names not revalidated (v31 counts are separately preserved).']),
'885299cc':(['All 100 lines read. File 75A6 known as Dwell, now digital path A389 interpolation -> bounded 445A -> E74F subtraction -> E759 timing quantization confirmed by original VM instructions; no physical units assigned. This is current 405 evidence separate from historical Midas 402 naming.'],['Transfer from 402, physical labels, timer units, voltage coefficient, and actual coil wiring/timing unproven.']),
'5a832cce':(['All 61 lines read. Historical generalized table bases, checksums and arithmetic cannot be treated as authoritative for current stock images: v28/30/31/32 supersede these for exact variants. D5 role as input follows native 405 descriptor 8284 and raw ROM, not a calibration scaling proof.'],['Varying ID and VIN by version; no work on actual ECU.'])
}
for x in d['records']:
 for k,(a,b) in claims.items():
  if x['sha256'].startswith(k):
   v=(p/(k+'.md')).read_bytes()
   assert x['sha256']==hashlib.sha256(v).hexdigest()
   assert x['status']=='INDEXED' and x['lines']==len(v.splitlines())
   x['status']='PARTIAL';x['verified_claims']=a;x['unresolved']=b
d['new_full_read_in_v33']=3
d['status_counts']=dict(collections.Counter(r['status'] for r in d['records']))
assert d['status_counts']=={'INDEXED':72,'PARTIAL':89,'READ':3}
(p/'ledger.json').write_text(json.dumps(d,ensure_ascii=False,indent=2))
with (p/'ledger.csv').open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['sha256','size','lines','status','sources','verified_claims','unresolved','read_summary'])
 for x in d['records']:w.writerow([x['sha256'],x['size'],x['lines'],x['status'],' | '.join(s['archive']+': '+s['path'] for s in x['sources']),' | '.join(x['verified_claims']),' | '.join(x['unresolved']),x.get('read_summary','')])
print(d['status_counts'],sum(r['lines'] for r in d['records'] if r['status']!='INDEXED'))
