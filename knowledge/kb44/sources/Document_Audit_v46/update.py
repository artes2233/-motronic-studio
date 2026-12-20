from pathlib import Path
import json,csv,collections,hashlib
p=Path(__file__).resolve().parent
parent=p.parent/'v45/ledger.json';d=json.loads(parent.read_text())
claims={
'7016d5c6':(['66 lines read. The documented LE16 constant at file 6A18 is the stock limiter comparator operand at E085, not an unidentified scalar. Counterfactual 0x6D90 confirmed with unchanged stock instructions accessing a fixture SRAM base.'],['Modified m50b30_6800.bin not present, not replayed. Actual threshold and map changes on that BIN not proved; filename is not evidence.']),
'56bc3091':(['331 lines read. Doc correction: CPT 0x5A00 is copied data, not pointer table. Reported hook is absent in all three stock 7951 banks.'],['CPT binaries, adapter baud and physical wiring not verified.']),
'617c3488':(['132 lines read. Documents distinct 413 architecture and unresolved scope. Its byte excerpts show native logical cross-boundary branches, not independent electrical proof of A15 or all address decode.'],['No matching 413 original present here.']),
'89613f00':(['87 lines read. Historical CPT MD5 chain and XOR key assumptions are superseded by the later CPT note, not new findings.'],['No native Windows software or newer version examined.']),
'997a6dfe':(['146 lines read. Evidence refers to host GUI/adapter 1.3.0.1 beta; no native 405 baud, tracing absence in all versions, or spark-angle scale follows.'],['Original host binary unavailable here; reported handler dissections not replicated.'])
}
for x in d['records']:
 for k,(a,b) in claims.items():
  if x['sha256'].startswith(k):
   v=(p/(k+'.md')).read_bytes()
   assert x['sha256']==hashlib.sha256(v).hexdigest()
   assert x['status']=='INDEXED' and x['lines']==len(v.splitlines())
   x['status']='PARTIAL';x['verified_claims']=a;x['unresolved']=b
d['new_full_read_in_v46']=5
d['status_counts']=dict(collections.Counter(r['status'] for r in d['records']))
assert d['status_counts']=={'INDEXED':38,'PARTIAL':123,'READ':3}
(p/'ledger.json').write_text(json.dumps(d,ensure_ascii=False,indent=2))
with (p/'ledger.csv').open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['sha256','size','lines','status','sources','verified_claims','unresolved','read_summary'])
 for x in d['records']:w.writerow([x['sha256'],x['size'],x['lines'],x['status'],' | '.join(s['archive']+': '+s['path'] for s in x['sources']),' | '.join(x['verified_claims']),' | '.join(x['unresolved']),x.get('read_summary','')])
assert sum(r["lines"] for r in d["records"] if r["status"]!="INDEXED")==22907
print(d['status_counts'],sum(r['lines'] for r in d['records'] if r['status']!='INDEXED'))
