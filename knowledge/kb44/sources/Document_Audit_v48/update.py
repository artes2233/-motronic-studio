from pathlib import Path
import json,csv,collections,hashlib
p=Path(__file__).resolve().parent
parent=p.parent/'v47/ledger.json';d=json.loads(parent.read_text())
claims={
'04f6dd86':(['25 lines read. This Mazda ZL01 note separates assumed fitted chip, RAW thresholds, and physical voltage. Stock C33E calculation independently traced elsewhere in this package.'],['Named modified Mazda/Toyota chip on car not independently identified.']),
'889a766f':(['22 lines read. Studio scope: project RAW edits and per-bank additive sums are not measured calibration suitability.'],['Executable and current personal ROM not run.']),
'd7564f73':(['20 lines read. Document compares printed cells and donors by hash, not physical angle. Secondary label K_ti now narrowed by verified stock dividend/divisor path.'],['Named donor binaries and downloaded tools not executed.']),
'f517c57d':(['11 lines read. Owner report, nonmonotonic old map, model fallback and lack of physical test kept separate. Confirmed formula in three current stock images only.'],['Owner old ROM not substituted for stock.']),
'39b47439':(['92 lines read. Document identifies the supposedly 402 example as 403 by signature; no direct port to 405. Its unknown 6A16 has a verified native role in 7951 only.'],['That specific 403 executable/calibration not verified in this package; no inference about disablement, pop behavior or safe changes.']),
'905bb7ed':(['74 lines read. Historic listing addresses can contain a load-base shift; not native 7951 addressing.'],['MS40 binaries and vendor EXE not used.']),
'05a3b80b':(['65 lines read. Read-width, calculation and physical unknowns are distinguished even within the MS40 note; its title Load is not physical evidence.'],['MS40 RAM meaning not mapped to 405.']),
'85c06ed4':(['58 lines read. MS41 scaling shown as definition metadata for that ECU only, not 405 voltage or mass flow.'],['Primary XML and MS41 hardware not independently examined here.'])
}
for x in d['records']:
 for k,(a,b) in claims.items():
  if x['sha256'].startswith(k):
   v=(p/(k+'.md')).read_bytes()
   assert x['sha256']==hashlib.sha256(v).hexdigest()
   assert x['status']=='INDEXED' and x['lines']==len(v.splitlines())
   x['status']='PARTIAL';x['verified_claims']=a;x['unresolved']=b
d['new_full_read_in_v48']=8
d['status_counts']=dict(collections.Counter(r['status'] for r in d['records']))
assert d['status_counts']=={'INDEXED':24,'PARTIAL':137,'READ':3}
(p/'ledger.json').write_text(json.dumps(d,ensure_ascii=False,indent=2))
with (p/'ledger.csv').open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['sha256','size','lines','status','sources','verified_claims','unresolved','read_summary'])
 for x in d['records']:w.writerow([x['sha256'],x['size'],x['lines'],x['status'],' | '.join(s['archive']+': '+s['path'] for s in x['sources']),' | '.join(x['verified_claims']),' | '.join(x['unresolved']),x.get('read_summary','')])
assert sum(r["lines"] for r in d["records"] if r["status"]!="INDEXED")==23925
print(d['status_counts'],sum(r['lines'] for r in d['records'] if r['status']!='INDEXED'))
