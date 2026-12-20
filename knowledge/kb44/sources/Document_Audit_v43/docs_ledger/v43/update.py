from pathlib import Path
import json,csv,collections,hashlib
p=Path(__file__).resolve().parent
parent=p.parent/'v42/ledger.json';d=json.loads(parent.read_text())
claims={
'1235505e':(['All 157 original lines read. 115200 8N1 and byte2×40 refer to the vendor application/FTDI adapter protocol described by this source, not a stock 405 K-line timing or physical RPM proof. New stock mask test reads runtime UART initialization/close paths and verifies the register values and volatile overlay reset.'],['Developer EXE version and actual adapter capture not rerun; document contains conflicting statements on the source of lookup arrays. Physical oscillator and K/L baud not inferred.']),
'de378630':(['All 113 original lines read. Vendor adapter and OEM diagnostic layer kept separate. Stock 405 CMD06 handler reaches 22A9 at 26AD and resets volatile 4303–430E; 22C9 active initializer leaves these bytes intact. Not a write-service test or proof of ROM calibration access.'],['Hardware route and vendor adapter features not reproduced here; no evidence that commercial 14-byte b2 is sourced from 405 RCD or WORD4472.'])
}
for x in d['records']:
 for k,(a,b) in claims.items():
  if x['sha256'].startswith(k):
   v=(p/(k+'.md')).read_bytes()
   assert x['sha256']==hashlib.sha256(v).hexdigest()
   assert x['status']=='INDEXED' and x['lines']==len(v.splitlines())
   x['status']='PARTIAL';x['verified_claims']=a;x['unresolved']=b
d['new_full_read_in_v43']=2
d['status_counts']=dict(collections.Counter(r['status'] for r in d['records']))
assert d['status_counts']=={'INDEXED':48,'PARTIAL':113,'READ':3}
(p/'ledger.json').write_text(json.dumps(d,ensure_ascii=False,indent=2))
with (p/'ledger.csv').open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['sha256','size','lines','status','sources','verified_claims','unresolved','read_summary'])
 for x in d['records']:w.writerow([x['sha256'],x['size'],x['lines'],x['status'],' | '.join(s['archive']+': '+s['path'] for s in x['sources']),' | '.join(x['verified_claims']),' | '.join(x['unresolved']),x.get('read_summary','')])
assert sum(r["lines"] for r in d["records"] if r["status"]!="INDEXED")==21504
print(d['status_counts'],sum(r['lines'] for r in d['records'] if r['status']!='INDEXED'))
