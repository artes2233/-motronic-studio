from pathlib import Path
from csv import DictReader
import sys
root=Path(sys.argv[1] if len(sys.argv)>1 else '.')
h=lambda s:int(s,16)
r=lambda p:list(DictReader(p.open(),delimiter=';'))
pcs=(0x31ea,0x320b,0x321e,0x322b,0x323d,0x324f,0x3261,0x326e)
expected=list(zip(pcs,'RWWWWWWR',[0x6080]+[0x6040]*6+[0x6080],bytes.fromhex('00 88 77 fe ff 14 02 00')))
for tag in ('b20','b25','cfaf','no5','wrong'):
 p=root/tag;snap,=r(p/'snapshot_read.csv');wire=r(p/'wire.csv');s=(p/'summary.txt').read_text()
 cov={h(x['pc_hex']):int(x['executions']) for x in r(p/'coverage.csv')}
 obs={h(q[2]):(*map(h,q[3:]),int(q[1])) for l in (root/(tag+'.log')).read_text().splitlines() if l.startswith('F31,') for q in [l.split(',')]}
 send=bytes(h(q['data']) for q in r(p/'client.csv') if q['event']=='TX');dec=bytes(int(w['decoded']) for w in wire)
 req=bytes([4,2,4,0x22 if tag=='wrong' else 3,3]);assert send[-8:-3]==req
 assert dec[-8:-4]==bytes(x^255 for x in req[:-1]) and dec[-4:]==bytes([3,3,9,3])
 assert all(w['wire_result']=='OK' for w in wire)
 assert (h(snap['command']),h(snap['reply']),h(snap['seq']),snap['data_hex'].strip())==(4,9,3,'')
 ack=int(snap['response_cycle']);assert obs[0x265d][1]==0 and obs[0x2666][0]&0x40==0 and obs[0x266e][0]&0x40
 assert all(w in s for w in ('status=client_done','ROM_check=PASS','software_resets=0','wd=0','HSI_lost=0','overruns=0','collisions=0'))
 b=[(int(i['cycles']),h(i['pc_hex']),i['rw'],h(i['address_hex']),h(i['byte_hex'])) for i in r(p/'bus.csv') if h(i['pc_hex']) in pcs]
 if tag=='wrong':assert not b and all(not cov.get(k) for k in (0x31d2,0x31e1,0x326e))
 else:
  assert all(cov.get(k)==1 for k in (0x31d2,0x31e1,0x326e,0x3273)) and [z[1:] for z in b]==expected
  assert obs[0x31e1][0]&0x40 and obs[0x31e1][1:4]==(0,3,0xfe)
  assert obs[0x31e1][-1]<b[0][0]<b[-1][0]==obs[0x326e][-1]<obs[0x3273][-1]<ack
 assert bool(cov.get(0x305d))==(tag!='no5') and cov.get(0x8d4f,0)==cov.get(0x3b42,0)==0
 assert (p/'memory.bin').read_bytes()[0x4800:0x6000]==bytes(0x1800)
 print(tag,'PASS',ack,len(b))
