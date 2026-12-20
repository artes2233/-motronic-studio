from pathlib import Path
import json,csv,collections,hashlib
p=Path(__file__).resolve().parent
parent=p.parent/'v46/ledger.json';d=json.loads(parent.read_text())
claims={
'66368dd9':(['220 lines reviewed. Distinguish 413/MS40 hypotheses and cross-family source warnings from verified 7951 bytes. Stock 405 diagnostic extension has two proven occupied external slots, neither transplanted from 413.'],['413/MS40 originals and electrical pathways were not tested.']),
'6abd7e6f':(['65 lines read. Historical host-version comparison and diagnostic UI do not prove ECU command implementation.'],['Current availability and later binaries not assessed.']),
'986c2233':(['119 lines read. ROM-emulator GPIO examples do not prove suitability for Motronic shared bus or native diagnostic coexistence.'],['No physical bus qualification; do not infer safe always-drive or 5V tolerance.']),
'901fb762':(['48 lines read. UF2 path is RP2350 adapter firmware and not native ECU diagnostic.'],['No adapter firmware built, installed or run.']),
'c1f6da6e':(['80 lines read. XDF carryover relies on byte similarities and conflicts with another source label, not proof of actual control purpose.'],['402 named binaries not tested; no support for X*40 physical scale.']),
'dc711e82':(['119 lines read. 7840 is within the CD axis of F838; 784C is the actual 8x8 body used on the stock B86F-B880 path, not independently established canister.'],['Other labels/402 transfer and overlapping EE4C section not tested.'])
}
for x in d['records']:
 for k,(a,b) in claims.items():
  if x['sha256'].startswith(k):
   v=(p/(k+'.md')).read_bytes()
   assert x['sha256']==hashlib.sha256(v).hexdigest()
   assert x['status']=='INDEXED' and x['lines']==len(v.splitlines())
   x['status']='PARTIAL';x['verified_claims']=a;x['unresolved']=b
d['new_full_read_in_v47']=6
d['status_counts']=dict(collections.Counter(r['status'] for r in d['records']))
assert d['status_counts']=={'INDEXED':32,'PARTIAL':129,'READ':3}
(p/'ledger.json').write_text(json.dumps(d,ensure_ascii=False,indent=2))
with (p/'ledger.csv').open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['sha256','size','lines','status','sources','verified_claims','unresolved','read_summary'])
 for x in d['records']:w.writerow([x['sha256'],x['size'],x['lines'],x['status'],' | '.join(s['archive']+': '+s['path'] for s in x['sources']),' | '.join(x['verified_claims']),' | '.join(x['unresolved']),x.get('read_summary','')])
assert sum(r["lines"] for r in d["records"] if r["status"]!="INDEXED")==23558
print(d['status_counts'],sum(r['lines'] for r in d['records'] if r['status']!='INDEXED'))
