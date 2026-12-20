from pathlib import Path
import json,csv,collections,hashlib
p=Path(__file__).resolve().parent
parent=p.parent/'v36/ledger.json';d=json.loads(parent.read_text())
claims={
'51b07861':(['All 151 lines read. The 413 0440 wake description is not transferable to 405; audited original 405 mask samples 6040. Exact 405 receiver tests isolate normal read-only wake address, stop bit, RCD gate and 3-sample decision.'],['Referenced 413 original BIN not present locally; no independent claims about 413 pin routing, checksum, blank window, or code patchability.']),
'd993ad41':(['All 54 lines read. Studio C7.2 is not a diagnostic link enable switch; independently established native 405 decoder uses the 6040 sample path and RCD gate, not Studio options.'],['Studio executable/editing/cfg branches not rerun; physical routing still unknown.']),
'95b87b6e':(['All 42 lines read. Studio offline log UI and external COM utilities are distinct; native 405 diagnostic wake validated in model, not controller writes or Studio adapters.'],['No OEM confirmation of ASIC part roles/paths; project conversion and EXE not part of this pass.'])
}
for x in d['records']:
 for k,(a,b) in claims.items():
  if x['sha256'].startswith(k):
   v=(p/(k+'.md')).read_bytes()
   assert x['sha256']==hashlib.sha256(v).hexdigest()
   assert x['status']=='INDEXED' and x['lines']==len(v.splitlines())
   x['status']='PARTIAL';x['verified_claims']=a;x['unresolved']=b
d['new_full_read_in_v37']=3
d['status_counts']=dict(collections.Counter(r['status'] for r in d['records']))
assert d['status_counts']=={'INDEXED':61,'PARTIAL':100,'READ':3}
(p/'ledger.json').write_text(json.dumps(d,ensure_ascii=False,indent=2))
with (p/'ledger.csv').open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['sha256','size','lines','status','sources','verified_claims','unresolved','read_summary'])
 for x in d['records']:w.writerow([x['sha256'],x['size'],x['lines'],x['status'],' | '.join(s['archive']+': '+s['path'] for s in x['sources']),' | '.join(x['verified_claims']),' | '.join(x['unresolved']),x.get('read_summary','')])
assert sum(r["lines"] for r in d["records"] if r["status"]!="INDEXED")==19517
print(d['status_counts'],sum(r['lines'] for r in d['records'] if r['status']!='INDEXED'))
