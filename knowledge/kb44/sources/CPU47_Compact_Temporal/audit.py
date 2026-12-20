import csv,pathlib
P=pathlib.Path(__file__).parent
def read(p,sep=';'):
 return list(csv.DictReader(p.open(),delimiter=sep))
with (P/'ages.csv').open('w') as f:
 w=csv.writer(f);w.writerow('case frame address raw read_tick tx_tick done_tick frame_done transport_age last_change_tick change_age change_pc pending_at_change'.split())
 for case in ['control','treatment']:
  d=P/case;n=read(d/'native.csv');s=read(d/'serial.csv');ch=read(d/'changes.csv',',');r=[x for x in n if x['pc'] in ['2297','2ecb']];tx=[x for x in s if x['addr']=='7'][6:];done=[x for x in s if x['addr']=='ff'][6:];assert len(r)==len(tx)==len(done)==32
  print(case,(d/'uart.bin').read_bytes()[6:].hex());ages=[]
  for i,(a,b,c) in enumerate(zip(r,tx,done)):
   t=int(a['cycle']);addr=int(a['source'],16);v=int(a['value'],16);assert v==int(b['value'],16)==int(c['value'],16);assert addr==[0x4472,0x4473,0x8e,0xd4,0xd0,0xca,0xd2,0xb6][i%8];end=int(done[i//8*8+7]['cycle']);hist=[x for x in ch if int(x['address'],16)==addr and int(x['tick'])<=t];last=hist[-1] if hist else None
   if last:assert int(last['new'])==v
   age=end-t;ages.append(age);w.writerow([case,i//8+1,f'{addr:04X}',v,t,b['cycle'],c['cycle'],end,age,last['tick'] if last else '',end-int(last['tick']) if last else '',last['pc'] if last else '',last['pending_after'] if last else ''])
  print('transport age range',min(ages),max(ages))
for name in ['native.csv','serial.csv','wire_in.csv','uart.bin','summary.txt']:
 assert (P/'control'/name).read_bytes()==(P/'compact_fast_1745'/'compact'/name).read_bytes(),name
print('PASS 64 fields, 5 exact control files')
