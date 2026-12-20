from pathlib import Path
import csv,hashlib,sys
d=Path(sys.argv[1]) if len(sys.argv)>1 else Path('bh_uart_timing1645/b25')
def rs(n):return list(csv.DictReader((d/n).open(),delimiter=';'))
h=lambda v:int(v,16)
summary=(d/'summary.txt').read_text()
assert all(k in summary for k in ('status=client_done','steps=2161548','overruns=0','collisions=0','HSI_lost=0','software_resets=0','ROM_check=PASS'))
wire=rs('wire.csv');W=[]
for z in wire:
 t,bit,cut,sent,idle=map(int,(z['start'],z['bit'],z['cut'],z['sent'],z['idle_after_cut']))
 def v(i):
  if cut and t+i*bit+bit//2>=cut:return idle
  return 0 if i==0 else 1 if i==9 else (sent>>(i-1))&1
 b=sum(v(i)<<(i-1) for i in range(1,9))
 assert bit==853 and v(0)==0 and v(9)==1 and b==int(z['decoded'])==sent and z['wire_result']=='OK'
 W.append(b)
serial=[r for r in rs('serial.csv') if r['addr']=='7']
assert [(int(r['cycle']),h(r['value'])) for r in serial]==[(int(w['start']),int(w['sent'])) for w in wire]
assert all(r['pc']=='23e8' and r['con_before']=='11' and r['baud_before']=='8013' for r in serial)
cl=rs('client.csv');T=[h(r['data']) for r in cl if r['event']=='TX'];R=[h(r['data']) for r in cl if r['event']=='RX']
assert T==R
assert W[:3]==[0x55,0,0x81]
i=3;j=1;inv=lambda a:[v^255 for v in a]
assert T[0]==0x7e
n=W[i]+1;idb=W[i:i+n];assert idb[1:3]==[1,0xf6] and idb[-1]==3 and T[j:j+n-1]==inv(idb[:-1]);i+=n;j+=n-1
probes=[]
for l in (d.parent/'b25.log').read_text().splitlines():
 if l.startswith('STATUS_PROOF,'):
  _,t,pc,cd,d2,c7,cmd,a,b=l.split(',');probes.append((int(t),h(pc),h(cmd),h(a),h(b)))
snap=rs('snapshot_read.csv')
expect=[(0x842,2,0x4642,0x2cb4),(0x8cf,1,0x46cf,0x2cb4),(0xb6,1,0xb6,0x2c5a),(0x9e,1,0x9e,0x2c5a)]*2
last=0;pcw=0
for k,(r,(a,n,mem,pc)) in enumerate(zip(snap,expect)):
 seq=2+2*k;b=[h(v) for v in r['data_hex'].split()]
 assert (h(r['seq']),h(r['command']),h(r['reply']),h(r['address']),h(r['parameter']),len(b))==(seq+1,1,0xfe,a,n,n)
 req=[6,seq,1,n,a>>8,a&255,3];ack=inv(req[:-1]);ans=[n+3,seq+1,0xfe,*b,3]
 assert W[i:i+len(ack)]==ack;i+=len(ack)
 start=int(wire[i]['start']);assert W[i:i+len(ans)]==ans;i+=len(ans)
 q=req+inv(ans[:-1]);assert T[j:j+len(q)]==q;j+=len(q)
 got=[x[1:] for x in probes if last<x[0]<start]
 assert got==[(pc,1,mem+t,v) for t,v in enumerate(b)];pcw+=len(got)
 last=int(r['response_cycle'])
assert len(snap)==8 and i==len(W)==107 and j==len(T)==104 and pcw==10
print('PASS 8 read-only replies, 107 modeled ECU bytes, 104 tester bytes, 10 pre-step logical address witnesses, 853 model ticks/bit, no physical measurement')
