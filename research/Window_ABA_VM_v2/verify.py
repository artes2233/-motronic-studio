from pathlib import Path
import csv,statistics
from functools import reduce
from operator import xor
def analyse(p):
 profile,echo,cadence,plan,seconds=p.stem.split('_')
 rows=[(int(t),k,int(a),int(b))for t,k,a,b in list(csv.reader(p.open()))[1:]]
 assert rows[-1][1]=='end' and rows[-1][0]>=int(seconds)*8000000
 def series(key):return [(t,a,b)for t,k,a,b in rows if k==key]
 def values(key):return [a for t,a,b in series(key)]
 tx=series('TX')
 wire=bytes(values('TX'));i=0;frames=[];readback=[]
 while i<len(wire):
  if wire[i]==170:
   if i+26>len(wire):break
   assert wire[i+1]==85 and sum(wire[i+2:i+25])%256==wire[i+25],p
   frames.append(tx[i+25][0]);i+=26
  else:
   assert wire[i:i+4]==bytes.fromhex('5b2c5801') and sum(wire[i+1:i+5])%256==wire[i+5],p
   readback.append((tx[i+5][0],wire[i+4]));i+=6
 hz=(len(frames)-1)*8e6/(frames[-1]-frames[0])
 assert not series('client_abort') and not series('abandon_partial') and not series('cancel')
 assert values('client_byte')[:len(values('parse'))]==values('parse'),p
 q=series('client_byte')
 tail=0;j=0;ops=[];times=[]
 while j<len(q):
  t,op,_=q[j];n=6 if op==66 else 5
  if j+n>len(q):
   tail=len(q)-j
   assert plan=='read' and seconds=='6' and bytes(x[1] for x in q[j:])==bytes.fromhex('522c580127')[:tail]
   assert rows[-1][0]-t<225000
   break
  pkt=bytes(x[1]for x in q[j:j+n]);assert len(pkt)==n and reduce(xor,pkt)==0
  assert pkt[1:3]==bytes.fromhex('2c58') and op in (82,87,66)
  i=sum(v<t for v in frames)
  assert i%4==0 and 48000<=t-frames[i-1]<48200
  ops.append(chr(op));times.append(q[j+n-1][0]);j+=n
 assert len(values('client_byte'))-len(values('parse'))<=tail
 assert [b for _,b in readback]==values('guest_read')==values('reply')
 assert all(a==0x582c for t,v,a in series('guest_read'))
 for t,(s,v,a),(finish,b) in zip([t for t,o in zip(times,ops) if o=='R'],series('guest_read'),readback):
  assert t<s<finish
 phase=[];absence=0
 if plan in ('idle','read'):
  assert ops==['R']*len(readback) and all(v==85 for t,v in readback)
  assert bool(readback)==(plan=='read')
  assert values('cell_change')==[85]
 else:
  gone=plan=='unplug'
  assert ''.join(ops)==('RWR' if gone else 'RWRBR')
  assert values('cell_change')==values('reply')==([85,86] if gone else [85,86,85])
  assert [pc for t,v,pc in series('cell_change')][1:]==([0xfba1] if gone else [0xfba1,0xfc74])
  assert times[1]<series('cell_change')[1][0]<times[2]
  if not gone:assert times[3]<series('cell_change')[2][0]<times[4]
  if plan!='aba':
   start=series('disconnect')[0][0]
   end=rows[-1][0] if gone else series('reconnect')[0][0]
   absence=(end-start)/8e6
   assert absence>=(5 if gone else 1) and not any(start<t<end for t,_,_ in q)
   assert any(end-400000<t<end for t in frames)
  for j,(start,v) in enumerate(readback):
   end=times[2*j+1] if 2*j+1<len(times) else rows[-1][0]
   observed=[(k,a,b)for t,k,a,b in rows if start<t<end and k in ('read3703','read3722','result')]
   src=0xf22c if profile=='P951' else 0x582c
   x=85 if profile=='P951' else v
   y=26720 if x==86 else 26632
   pattern=[('read3703',x,src),('read3722',x,src),('result',y,0x2d35)]
   matched=sum(observed[h:h+3]==pattern for h in range(len(observed)-2))
   assert matched>=3 and all(a in pattern for a in observed),(p,j,matched,observed[:4])
   phase.append(f'{src:04X}/{x}/{y}/{matched}')
 assert rows[-1][2]==(86 if plan=='unplug' else 85)
 return [profile,echo,int(cadence),plan,int(seconds),len(frames),round(hz,3),len(readback),absence,rows[-1][2],tail,*phase]
data=[analyse(p) for p in sorted(Path('traces').glob('*.csv'))]
assert len(data)==66
summary=list(csv.DictReader(open('results.csv')))
assert len(summary)==60
for r in summary:
 assert not any(int(r[k]) for k in 'failed cancelled overruns overlap timeouts pending'.split())
with open('evidence.csv','w') as f:
 w=csv.writer(f);w.writerow('rom echo cadence plan seconds frames hz replies silent_s final_RAM incomplete_bytes A B A_return'.split());w.writerows(data)
for k in sorted(set((r[2],r[3],r[4])for r in data)):
 a=[r for r in data if tuple(r[2:5])==k]
 assert len(a)==6
 print(k,'frames',sum(r[5] for r in a),'Hz',min(r[6]for r in a),max(r[6]for r in a),'replies',sum(r[7]for r in a),'silence min',min(r[8] for r in a))
