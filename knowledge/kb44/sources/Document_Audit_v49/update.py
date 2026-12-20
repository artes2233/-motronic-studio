from pathlib import Path
import json,csv,collections,hashlib
p=Path(__file__).resolve().parent
parent=p.parent/'v48/ledger.json';d=json.loads(parent.read_text())
claims={
'f88adbdb':(['355 lines read. Quoted add 2 / mask 3E imply 32 possible word slots, not 16 as prose claims. It describes MS40 queues, not 405.'],['Raw MS40 images not replayed; actual live capacity or fixed ISR target unknown.']),
'e28d2a81':(['310 lines read. DD1C indices 13–35 replicate DD36 indices 0–22 exactly in this report, so table rows cannot count as distinct maps.'],['No actual duplicate live consumers established.']),
'41565c0a':(['164 lines read. Data-only 255 point tail excludes 02EE; companion consumer evidence includes it. XDF axis volts not measured.'],['Named binaries not replayed.']),
'98e7fe36':(['184 lines read. Quoted indexed load from 2BC2 and unscaled HSO scheduling support 256 addressable words in reported MS40.1, not kg/h.'],['MS40 binary and physical HSO purpose/time not independently verified.']),
'65d36004':(['42 lines read. XDF-derived names and scope differ by family. Named counts not directly comparable with dimensional structures or raw group rows.'],['Unmatched names not ported.']),
'200fa924':(['72 lines read. Embedded address examples and start/count interpretation bound to MS40 only.'],['No 405 catalogue inference.']),
'13b342da':(['91 lines read. Proposed autotune relies on USB shadow-ROM updates and time-aligned telemetry, not stock K-line write capability or present hardware.'],['Closed-loop powertrain behavior, scales, and safety limits not tested.']),
'6dc2b7a7':(['64 lines read. Listed self-tests are software checks, and the document says PIO is not implemented. GP25 requirement conflicts with assembly note.'],['No electrical validation.']),
'e30c0a67':(['71 lines read. Historical BOM presents optional buffer/direct-drive assumptions; not release-grade or electrical authority.'],['No purchases or prices verified.']),
'215cfe60':(['116 lines read. One listed wiring table assigns GP25 while later prose says compact-board GP23–25 unavailable. PIO is described as a plan in related report, not release evidence.'],['No pinout, voltage tolerance or production timing decision based on this note.'])
}
for x in d['records']:
 for k,(a,b) in claims.items():
  if x['sha256'].startswith(k):
   v=(p/(k+'.md')).read_bytes()
   assert x['sha256']==hashlib.sha256(v).hexdigest()
   assert x['status']=='INDEXED' and x['lines']==len(v.splitlines())
   x['status']='PARTIAL';x['verified_claims']=a;x['unresolved']=b
d['new_full_read_in_v49']=10
d['status_counts']=dict(collections.Counter(r['status'] for r in d['records']))
assert d['status_counts']=={'INDEXED':14,'PARTIAL':147,'READ':3}
(p/'ledger.json').write_text(json.dumps(d,ensure_ascii=False,indent=2))
with (p/'ledger.csv').open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['sha256','size','lines','status','sources','verified_claims','unresolved','read_summary'])
 for x in d['records']:w.writerow([x['sha256'],x['size'],x['lines'],x['status'],' | '.join(s['archive']+': '+s['path'] for s in x['sources']),' | '.join(x['verified_claims']),' | '.join(x['unresolved']),x.get('read_summary','')])
assert sum(r["lines"] for r in d["records"] if r["status"]!="INDEXED")==25394
print(d['status_counts'],sum(r['lines'] for r in d['records'] if r['status']!='INDEXED'))
