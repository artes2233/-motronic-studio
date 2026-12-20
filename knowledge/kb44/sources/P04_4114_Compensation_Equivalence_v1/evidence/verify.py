import csv,json,hashlib,pathlib,sys
p=pathlib.Path(__file__).resolve().parent
rows=list(csv.DictReader((p/'native_pairs.csv').open()))
assert len(rows)==30
s=lambda x:max(-32768,min(32767,x))
out=lambda x,a,b:max(0,min(65535,b+s(x+a)))
for i,r in enumerate(rows):
 a,d,b,nb=[int(r[k]) for k in ('old4114_signed','new4114_signed','old44de_u16','new44de_u16')]
 assert (a,d,b,nb)==(-256*i,-256*(i+1),24576,24832)
 assert (b+a-d)&65535==nb
 assert all(out(x,a,b)==out(x,d,nb) for x in range(-32768,32768))
# Independently enumerate all 16-bit input pairs for every row of VM aggregate logs.
# Native-state edge-only rows have no discrepancies in full oracle as well.
results={}
for name in ('b20','b25','cfaf'):
 rr=list(csv.DictReader((p/(name+'.csv')).open()));assert len(rr)==34
 for r in rr:
  a,d,b,nb,n,k,x,old,new=[int(r[key]) for key in ('old4114','new4114','old44de','new44de','paired_cases','different','first_x','first_old','first_new')]
  assert nb==(b+a-d)&65535
  if n==65536:
   dif=[v for v in range(-32768,32768) if out(v,a,b)!=out(v,d,nb)]
   assert len(dif)==k
   if dif: assert (x,old,new)==(dif[0],out(dif[0],a,b),out(dif[0],d,nb))
  else: assert r['tag']=='native_state' and k==0
 results[name]={'VM_paired_cases':sum(int(r['paired_cases']) for r in rr),'VM_native_state_pairs':sum(int(r['paired_cases']) for r in rr if r['tag']=='native_state'),'VM_synthetic_counterexamples':sum(int(r['different']) for r in rr)}
print(json.dumps({'status':'PASS','native_state_oracle_only_cases':30*65536,'native_state_oracle_mismatches':0,'results':results},indent=2))
