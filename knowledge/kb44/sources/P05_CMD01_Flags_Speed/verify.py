import csv,sys
from pathlib import Path
from bisect import bisect_right
root=Path(sys.argv[1] if len(sys.argv)>1 else '.')
def rows(p):
 with p.open() as f:return list(csv.DictReader(f,delimiter=';'))
h=lambda s:int(s,16)
plan=[(0x842,2,0x2cb4,0x4642,'00c2'),(0x8cf,1,0x2cb4,0x46cf,'72'),(0xb6,1,0x2c5a,0xb6,'00'),(0x9e,1,0x2c5a,0x9e,'f8')]*2
plan[5]=(*plan[5][:-1],'52')
for rom in ('b20','b25','cfaf'):
 p=root/rom; wire=rows(p/'wire.csv'); ts=[int(w['sample_stop']) for w in wire]
 tx=[(int(q['cycle']),h(q['data'])) for q in rows(p/'client.csv') if q['event']=='TX']
 obs=[]
 for l in (root/(rom+'.log')).read_text().splitlines():
  if l.startswith('STATUS_PROOF,'):
   _,t,pc,cd,d2,c7,cmd,a,v=l.split(',');obs.append((int(t),h(pc),h(cmd),h(a),h(v)))
 snap=rows(p/'snapshot_read.csv');assert len(snap)==8 and len(obs)==10
 assert all(w['wire_result']=='OK' and int(w['decoded'])==int(w['sent']) for w in wire)
 prev=0
 for i,(r,(a,n,pc,addr,expected)) in enumerate(zip(snap,plan)):
  end=int(r['response_cycle']); seq=3+2*i; pld=bytes(h(x) for x in r['data_hex'].split())
  assert (h(r['command']),h(r['reply']),h(r['address']),h(r['parameter']),h(r['seq']),r['epoch'],pld.hex())==(1,0xfe,a,n,seq,'1',expected)
  k=bisect_right(ts,end); block=wire[k-n-4:k]
  assert bytes(int(x['decoded']) for x in block)==bytes([n+3,seq,0xfe])+pld+b'\x03'
  assert 0<=end-int(block[-1]['start'])-10*int(block[-1]['bit'])<=240
  begin=int(block[0]['start']);req=bytes([6,seq-1,1,n,a>>8,a&255,3]);sent=bytes(b for t,b in tx if prev<t<begin)
  assert (sent==req if i else sent.endswith(req))
  assert bytes(int(w['decoded']) for w in wire[k-n-10:k-n-4])==bytes(b^255 for b in req[:-1])
  assert [(x,c,z,v) for t,x,c,z,v in obs if prev<t<begin]==[(pc,1,addr+j,b) for j,b in enumerate(pld)]
  prev=end
 assert all(w in (p/'summary.txt').read_text() for w in ('status=client_done','ROM_check=PASS','software_resets=0','overruns=0','collisions=0','HSI_lost=0'))
print('PASS: 24 native CMD01 replies, 30 witnessed memory reads, all framing and complements')
