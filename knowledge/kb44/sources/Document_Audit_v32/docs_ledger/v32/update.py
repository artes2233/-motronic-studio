from pathlib import Path
import json,csv,collections,hashlib
p=Path(__file__).resolve().parent
parent=p.parent/'v31/ledger.json';d=json.loads(parent.read_text())
claims={
'22fa09ad':(['All 629 lines fully read. SYNTH §5.1 and §7.2 cold boot open question closed independently on B20/B25/CFAF core58: RESET at 2080 → 8020 → 863B; step 55 at external 8562 bytes EF 8E A9 LCALL 2EF3, before the diagnostic session, native 2F99 return to 8565 step108. The routine scans 16-byte backward windows [p−15..p], not [p..p+15]. CPU 80A4 LE points to FDF5; p=FDE5 fails; p=FDD5 matches FDC6..FDD5 all FF. 2F5E adds 0x10; 2F62 stores FDE5 into word 4400. Four big-endian source pairs FDD6..FDDD produce little-endian CPU register values EA00, EAFE, EBFA, F8CE. Vectors 3 untouched plus 54 single-byte in-memory controls across both boundaries, all PASS.'],['Historical B25 MT, B20 and Toyota claims not generalized to modern reference images; v28/v30/v31 already supersede conflicting current axes, checksums, catalog and diagnostics. Physical interpretations not validated.']),
'2a40ec95':(['All 375 lines fully read. Navigation bibliography only. 109 headings; exact originals for all 107 D:/deepseekHarness/dme-toolbox paths independently resolved in rp_adapter.rar. All 953 indexed line references for those 107 headings are in bounds. 131 have exact term, 822 lack literal term (index is by topic, not a validity check). Source SHA and per-reference CSV included.'],['The two C:/Users paths are not inspected; do not equate these separate local files with same-named archived copies.'])
}
for x in d['records']:
 for k,(a,b) in claims.items():
  if x['sha256'].startswith(k):
   v=(p/(k+'.md')).read_bytes()
   assert x['sha256']==hashlib.sha256(v).hexdigest()
   assert x['status']=='INDEXED' and x['lines']==len(v.splitlines())
   x['status']='PARTIAL';x['verified_claims']=a;x['unresolved']=b
d['new_full_read_in_v32']=2
d['status_counts']=dict(collections.Counter(r['status'] for r in d['records']))
assert d['status_counts']=={'INDEXED':75,'PARTIAL':86,'READ':3}
(p/'ledger.json').write_text(json.dumps(d,ensure_ascii=False,indent=2))
with (p/'ledger.csv').open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['sha256','size','lines','status','sources','verified_claims','unresolved','read_summary'])
 for x in d['records']:w.writerow([x['sha256'],x['size'],x['lines'],x['status'],' | '.join(s['archive']+': '+s['path'] for s in x['sources']),' | '.join(x['verified_claims']),' | '.join(x['unresolved']),x.get('read_summary','')])
print(d['status_counts'],sum(r['lines'] for r in d['records'] if r['status']!='INDEXED'))
