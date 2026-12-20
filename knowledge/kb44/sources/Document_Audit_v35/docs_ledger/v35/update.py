from pathlib import Path
import json,csv,collections,hashlib
p=Path(__file__).resolve().parent
parent=p.parent/'v34/ledger.json';d=json.loads(parent.read_text())
claims={
'66ee390e':(['All 50 lines read. New exact DA4E..DAE4 runtime probe independently confirms synthetic ADC0 to raw MAF LUT, ADC6 to separate BYTE4640, entire 1024-code domain in both model timing modes with deliberately differing analog signals.'],['Toyota insert and converted analog input unmeasured. AEM and log tool hardware not exercised. No raw-to-kg/h or volts-to-ADC transfer.']),
'95be2eea':(['All 28 lines read. CPU LUT EBFC..EDFB is 256 LE16, every four 10-bit ADC0 codes share one lookup index. B20 and B25/CFAF differ even in counts of distinct raw values (252 vs 256) and numeric threshold bins.'],['Original m3_1.pdf not available from supplied archive; existing .pdf under agent_hw is HTML, no verification of PCB/ASIC or input-divider geometry.']),
'd6dff5f4':(['All 34 lines read. Mazda77 math is historical and inputs unlocated; not checked against this legacy binary. Current original B20 thresholds differ from B25/CFAF (upper 2400 vs 3000), and raw-only threshold crossings do not prove engine DTC.'],['Exact Mazda source, compare/dumper images and legacy scaling not accessible for an exact reproduction. Physical Mazda curve or Toyota transfer not established.'])
}
for x in d['records']:
 for k,(a,b) in claims.items():
  if x['sha256'].startswith(k):
   v=(p/(k+'.md')).read_bytes()
   assert x['sha256']==hashlib.sha256(v).hexdigest()
   assert x['status']=='INDEXED' and x['lines']==len(v.splitlines())
   x['status']='PARTIAL';x['verified_claims']=a;x['unresolved']=b
d['new_full_read_in_v35']=3
d['status_counts']=dict(collections.Counter(r['status'] for r in d['records']))
assert d['status_counts']=={'INDEXED':66,'PARTIAL':95,'READ':3}
(p/'ledger.json').write_text(json.dumps(d,ensure_ascii=False,indent=2))
with (p/'ledger.csv').open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['sha256','size','lines','status','sources','verified_claims','unresolved','read_summary'])
 for x in d['records']:w.writerow([x['sha256'],x['size'],x['lines'],x['status'],' | '.join(s['archive']+': '+s['path'] for s in x['sources']),' | '.join(x['verified_claims']),' | '.join(x['unresolved']),x.get('read_summary','')])
print(d['status_counts'],sum(r['lines'] for r in d['records'] if r['status']!='INDEXED'))
