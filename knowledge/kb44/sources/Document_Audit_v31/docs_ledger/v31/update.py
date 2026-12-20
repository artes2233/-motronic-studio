from pathlib import Path
import json,csv,collections
p=Path(__file__).resolve().parent
d=json.loads((p.parent/'v30/ledger.json').read_text())
claims={
'8c7ed2ee':(['All 939 lines fully read. Three actual 32 KiB images compared: 94 historical dimensions and pointers, 71/94 same index pointer and 76/94 same known descriptor dimensions, so 23 address and 18 dimension mismatches per BIN. Current F8CE directory: self + 99 distinct pointers before FE0F marker at F996. 97 have tested descriptor uses from v28, F8B8 and F8C4 extra entries with candidate headers D4 05 and C9 04, not runtime-validated; correct previous shorthand 97 total to 97 tested/99 structural. 21 old MAF raw sample values match B25/CFAF 21/21 but B20 0/21; not evidence of kg/h. DTC EB00 table 38 keys, EB50 raw blink words. B25 key CA/202 flag0 not 0x10; key64/100 raw bytes 83 12 not 18 12. All 38 keys all three. Little endian word for key29/41=1215, printed 1512 is byte sequence, not numeric word. Native A5E0 to A600 or reject A589 tests all 256 keys x both bit4 flags on each ROM, 1536 cases, 114 accepts, 276894 instructions, PASS. This proves key and bit4 consistency validation, not physical MIL behavior or blink order.'],['Physical kg/h, degrees, milliseconds, labels, physical MIL and blink output sequence not proven; historical source exact versions not available. F8B8/F8C4 native callers still open.']),
'314a7a28':(['All 694 lines fully read. Historical claims revised by later code: D2/D3 not constant; native dynamic load verified DOT49 and Load to F0FC. Old HSO static counts not binding for current ROM. A5E0..A600 native DTC validation uses R6A=EAFE and 38 keys with bit4 flags; full ROM data comparison and all 1536 tests. 413 149-pointer catalog, UART peer and register roles are historical claims in this document, not independently rerun in v31.'],['Exact historical 405/413 images, HSO physical mapping, physical pin identity, 413 peer and 413 native runtime unverified here.'])
}
for x in d['records']:
 for k,(a,b) in claims.items():
  if x['sha256'].startswith(k):
   assert x['status']=='INDEXED';assert x['lines']==len((p/(k+'.md')).read_bytes().splitlines());x['status']='PARTIAL';x['verified_claims']=a;x['unresolved']=b
d['new_full_read_in_v31']=2
d['status_counts']=dict(collections.Counter(r['status'] for r in d['records']))
assert d['status_counts']=={'INDEXED':77,'PARTIAL':84,'READ':3}
(p/'ledger.json').write_text(json.dumps(d,ensure_ascii=False,indent=2))
with (p/'ledger.csv').open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['sha256','size','lines','status','sources','verified_claims','unresolved','read_summary'])
 for x in d['records']:w.writerow([x['sha256'],x['size'],x['lines'],x['status'],' | '.join(s['archive']+': '+s['path'] for s in x['sources']),' | '.join(x['verified_claims']),' | '.join(x['unresolved']),''])
print(d['status_counts'],sum(r['lines'] for r in d['records'] if r['status']!='INDEXED'))
