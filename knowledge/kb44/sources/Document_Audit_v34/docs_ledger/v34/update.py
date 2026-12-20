from pathlib import Path
import json,csv,collections,hashlib
p=Path(__file__).resolve().parent
parent=p.parent/'v33/ledger.json';d=json.loads(parent.read_text())
claims={
'37000f40':(['All 46 lines read. Document tested only five nominal D5 knots in its K7951 branch and explicitly left interpolation untested. For three unmodified current 405 EPROM images, exact 964C–964F with descriptor 81F8 resolves EF6A and validates full 256-code domain, Q8.8 plus BYTE4649 store; 768/768 cases, 356 between-node interior codes.'],['K7951 serial/EXE and project variant are distinct from stock and not revalidated here; no physical time/voltage scale.']),
'8849f542':(['All 119 lines read. RM project README describes 4649 in regular rotation. Native original read 8F0A→8F17 confirmed as third byte of startup 55 AA message, values C0/B3/B3 on three ROMs. Alternate E8FD→E90A proven in isolation, absent in the three nominal DOT51 sessions. All 1323 regular observed frames carry no direct 4649 writer; this corrects a blanket periodic-rotation claim, does not preclude other recovery modes.'],['Do not extrapolate to every modified image or hardware mode; physical deadtime/time and second-controller interpretation remain open.']),
'05b1d78c':(['All 106 lines read. Historical UNKNOWN INDEX documents absence of mask ROM in prior evidence and cannot override acquired mask or v28–v33 results; 405 evidence only. EF6A map execution validated with acquired mask.'],['413 and MS40, including 413 checksum, require exact originals; no validation of that hardware or a real ECU.'])
}
for x in d['records']:
 for k,(a,b) in claims.items():
  if x['sha256'].startswith(k):
   v=(p/(k+'.md')).read_bytes()
   assert x['sha256']==hashlib.sha256(v).hexdigest()
   assert x['status']=='INDEXED' and x['lines']==len(v.splitlines())
   x['status']='PARTIAL';x['verified_claims']=a;x['unresolved']=b
d['new_full_read_in_v34']=3
d['status_counts']=dict(collections.Counter(r['status'] for r in d['records']))
assert d['status_counts']=={'INDEXED':69,'PARTIAL':92,'READ':3}
(p/'ledger.json').write_text(json.dumps(d,ensure_ascii=False,indent=2))
with (p/'ledger.csv').open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['sha256','size','lines','status','sources','verified_claims','unresolved','read_summary'])
 for x in d['records']:w.writerow([x['sha256'],x['size'],x['lines'],x['status'],' | '.join(s['archive']+': '+s['path'] for s in x['sources']),' | '.join(x['verified_claims']),' | '.join(x['unresolved']),x.get('read_summary','')])
print(d['status_counts'],sum(r['lines'] for r in d['records'] if r['status']!='INDEXED'))
