import csv,hashlib,sys,subprocess
from bisect import bisect_right
from pathlib import Path
d=Path(__file__).resolve().parent
roms={
 'b20':('stock25/b20/7951.bin','e211d46693c03002f74ff6abf4e817d5052e3d758e60141bd312881912644c44'),
 'b25':('stock25/b25/7951.bin','57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'),
 'cfaf':('temp_audit/7951.bin','7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35'),
}
rom,sha=roms[sys.argv[1]];mask='temp_audit/mask.bin'
assert hashlib.sha256(Path(rom).read_bytes()).hexdigest()==sha
assert hashlib.sha256(Path(mask).read_bytes()).hexdigest()=='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
if not (d/'vm').exists():
 subprocess.run(['g++','-O2','-fwrapv','-std=c++17','-Icoord47/candidate','-Icoord47/deps','-Icoord47',str(d/'main.cpp'),'-o',str(d/'vm')],check=True)
def rows(p):
 with p.open() as f:return list(csv.DictReader(f,delimiter=';'))
def hx(z):return int(z,16)
PLAN=[(1,6,0xfe,0xcd,0x2c5a,0xcd),(8,2,0xfb,0,None,None),(1,2,0xfe,0x842,0x2cb4,0x4642),(1,1,0xfe,0x8cf,0x2cb4,0x46cf),(1,1,0xfe,0xb6,0x2c5a,0xb6),(1,1,0xfe,0x9e,0x2c5a,0x9e)]*7
result={}
for n in ('control','speed','board','adc2'):
 p=d/(sys.argv[1]+'_'+n);lg=p.with_suffix('.log')
 with lg.open('w') as err:
  subprocess.run([str(d/'vm'),rom,mask,str(d/(n+'.csv')),str(p),'13000000','0','0','16'],stdout=subprocess.DEVNULL,stderr=err,check=True)
 lines=lg.read_text().splitlines();obs=[];trans=[];edges=[]
 for line in lines:
  if line.startswith('STATUS_PROOF,'):
   _,t,pc,cd,d2,c7,cmd,addr,v=line.split(',');obs.append((int(t),hx(pc),hx(cmd),hx(addr),hx(v)))
  elif line.startswith('TRANSITION,'):
   _,t,*r=line.split(',');trans.append((int(t),*map(hx,r)))
  elif line.startswith('P22_MODEL,'):edges.append(line.split(','))
 s=(p/'summary.txt').read_text()
 assert all(x in s for x in ('status=client_done','ROM_check=PASS','software_resets=0','overruns=0','collisions=0','HSI_lost=0','wd=0')),s[:500]
 snaps=rows(p/'snapshot_read.csv');wire=rows(p/'wire.csv');ts=[int(w['sample_stop']) for w in wire]
 tx=[(int(q['cycle']),hx(q['data'])) for q in rows(p/'client.csv') if q['event']=='TX']
 assert len(snaps)==len(PLAN) and all(w['wire_result']=='OK' and w['decoded']==w['sent'] for w in wire)
 prev=0; samples={}
 for i,(r,(cmd,num,typ,a,pc,addr)) in enumerate(zip(snaps,PLAN)):
  t=int(r['response_cycle']);seq=3+2*i;v=bytes(hx(x) for x in r['data_hex'].split())
  assert (hx(r['command']),hx(r['reply']),hx(r['address']),hx(r['parameter']),hx(r['seq']),r['epoch'],len(v))==(cmd,typ,a,num if cmd==1 else 0,seq,'1',num)
  k=bisect_right(ts,t);block=wire[k-num-4:k]
  assert bytes(int(x['decoded']) for x in block)==bytes((num+3,seq,typ))+v+b'\x03'
  assert 0<=t-int(block[-1]['start'])-10*int(block[-1]['bit'])<=240
  begin=int(block[0]['start'])
  req=bytes([6,seq-1,1,num,a>>8,a&255,3] if cmd==1 else [4,seq-1,8,0,3])
  sent=bytes(b for z,b in tx if prev<z<begin)
  assert sent==req if i else sent.endswith(req)
  ackcount=len(req)-1
  assert bytes(int(x['decoded']) for x in wire[k-num-4-ackcount:k-num-4])==bytes(b^255 for b in req[:-1])
  witnessed=[(p0,c,z,w) for t0,p0,c,z,w in obs if prev<t0<begin]
  assert witnessed==([(pc,cmd,addr+j,b) for j,b in enumerate(v)] if pc is not None else [])
  if a in (0x842,0x8cf,0xb6,0x9e):
   samples.setdefault(f'{a:04x}',[]).append((t,v.hex()))
   if a==0x842:
    rt=[t0 for t0,p0,c,z,w in obs if prev<t0<begin and p0==0x2cb4 and c==1 and z==0x4642]
    assert len(rt)==1
    matches=[r for r in trans if r[1]==0xD6AB and r[0]<=rt[0]]
    assert matches and matches[-1][5]==v[0]
  prev=t
 irqs=[r for r in trans if r[1]==0xd6b7];pub=[r for r in trans if r[1]==0xd6ab]
 assert all(r[5]==r[2] for r in pub) # RDE before STB equals 4642 after native instruction
 if n=='speed':
  assert irqs and all(r[3]==((r[2]+1)&255) for r in irqs)
  assert any(r[5]>0 for r in pub) and any(bytes.fromhex(raw)[0]>0 for _,raw in samples['0842'])
  assert any(r[5]==0 and 36_000_000<r[0]<44_000_000 for r in pub)
 else:
  assert not edges and not irqs
  assert all(bytes.fromhex(raw)[0]==0 for _,raw in samples['0842'])
 result[n]={'flag_writer_events':[(r[0],f'{r[1]:04x}',f'{r[6]:02x}',f'{r[7]:02x}',f'{r[8]:02x}',f'{r[9]:02x}',f'{r[10]:02x}',f'{r[11]:02x}') for r in trans if r[6]!=r[7] or r[8]!=r[9] or r[10]!=r[11]],'replies':len(snaps),'model_rises':sum(x[4]=='1' for x in edges),'native_isr_execs':len(irqs),
            'publications':[(r[0],r[5]) for r in pub],
            'semantic_limit':'board/ADC2 changes are raw physical-model stimuli only','status':samples}
for signal,treatment in (('009e','board'),('00b6','adc2'),('08cf','adc2')):
 a=[v for _,v in result[treatment]['status'][signal]]
 b=[v for _,v in result['control']['status'][signal]]
 print('CANDIDATE flag effect',signal,treatment,a!=b,a,b)
import json
(d/(sys.argv[1]+'_report.json')).write_text(json.dumps(result,indent=2)+'\n')
print('PASS fresh VM framing, witness provenance, speed path/control; see reported bounded flag differences')
