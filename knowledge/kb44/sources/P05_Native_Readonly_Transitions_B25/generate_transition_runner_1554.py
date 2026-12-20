"""Produce an isolated status-transition native VM runner. No ECU writes/network.
Run at project root: python3 -B generate_transition_runner.py new_outputdir
Then: python3 -B new_outputdir/launch.py b25
The B25 launch runs four genuinely new VM paths; rerun with b20/cfaf only if relevant.
"""
import hashlib,json,subprocess,sys,zipfile
from pathlib import Path
SA=Path('Motronic_405_P05_CMD01_Flags_Speed.zip')
assert hashlib.sha256(SA.read_bytes()).hexdigest()=='0920fb1a119bc98b93a2ba84073bc12518be62f099616ece7fa5fa9ca3480443'
Z=zipfile.ZipFile(SA);assert Z.testzip() is None
def one(s,old,new):
    assert s.count(old)==1,(old,s.count(old))
    return s.replace(old,new)
cl=Z.read('group_client.inc').decode()
needle='  for(unsigned i=0;i<2;++i){'
cl=one(cl,needle,'''  for(unsigned i=0;i<7;++i){
    plan.push_back({1,6,0xfe,10,0x00cd});
    plan.push_back({8,0,0xfb,6});''')
m=Z.read('main.cpp').decode()
m=one(m,'#include "group_client.inc"',cl)
m=one(m,'(b=="P06"||b=="P23")','(b=="P06"||b=="P23"||b=="P22_MODEL")')
m=one(m,' if(e.kind=="P23")c.external_p23=e.v;',r''' if(e.kind=="P23")c.external_p23=e.v;
 if(e.kind=="P22_MODEL"){
  // Explicit 8096BH source model, not BMW physical-pin/electrical validation.
  // Host overlay state only. No guest data/register assignments.
  static bool p22=false;
  bool rising=e.v&&!p22;p22=e.v;
  bool selected=(c.ioc1&2)==0;
  bool fresh=rising&&selected&&!(c.pending_irq&0x80);
  if(rising&&selected){c.pending_irq|=0x80;c.check_irq();}
  std::cerr<<dec<<"P22_MODEL,"<<e.t<<','<<c.cycles<<','<<e.v<<','<<rising<<','<<selected<<','<<fresh<<','<<hex<<c.PSW<<','<<unsigned(c.ioc1)<<"\n";
 }''')
s=m.index('   if(pc==0x2d5a||pc==0x2c5a||pc==0x2cb4)')
e=m.index('\n\n',s)
orig=m[s:e]
m=m[:s]+r'''   // Snapshot before possible instruction execution; emit only if PPC proves it really ran.
   bool ro=(pc==0x2d5a||pc==0x2c5a||pc==0x2cb4);
   unsigned old_ptr=c.mem[0x1e]+256*c.mem[0x1f],old_read=c.mem[old_ptr];
   unsigned old_cd=c.mem[0xcd],old_d2=c.mem[0xd2],old_c7=c.mem[0xc7],old_cmd=c.mem[0x4676];
   unsigned od=c.mem[0xde],v42=c.mem[0x4642],vb6=c.mem[0xb6],v9e=c.mem[0x9e],vcf=c.mem[0x46cf];
   u64 before=c.cycles;''' +m[e:]
m=one(m,'   step(c);\n   if(dprobe)',r'''   step(c);
   if(c.PPC==pc&&ro)
    cerr<<dec<<"STATUS_PROOF,"<<before<<','<<hex<<pc<<','<<old_cd<<','<<old_d2<<','<<old_c7<<','<<old_cmd<<','<<old_ptr<<','<<old_read<<"\n";
   if(c.PPC==pc&&(pc==0xd6b7||pc==0xd6ab||pc==0xd6b0||c.mem[0xb6]!=vb6||c.mem[0x9e]!=v9e||c.mem[0x46cf]!=vcf))
    cerr<<dec<<"TRANSITION,"<<before<<','<<hex<<pc<<','<<od<<','<<unsigned(c.mem[0xde])<<','<<v42<<','<<unsigned(c.mem[0x4642])<<','<<vb6<<','<<unsigned(c.mem[0xb6])<<','<<v9e<<','<<unsigned(c.mem[0x9e])<<','<<vcf<<','<<unsigned(c.mem[0x46cf])<<"\n";
   if(dprobe)''')
if sys.argv[1]=='--syntax-only':
    subprocess.run(['g++','-std=c++17','-fsyntax-only','-x','c++','-Icoord47/candidate','-Icoord47/deps','-Icoord47','-'],input=m.encode(),check=True)
    raise SystemExit
D=Path(sys.argv[1]);D.mkdir();(D/'main.cpp').write_text(m)
BASE=Path('coord51/scenario_final.csv')
assert hashlib.sha256(BASE.read_bytes()).hexdigest()=='b90a5dc1cd9d51ebc4bd0c405184242366ac2c598625d1b10601ac982d072d89'
events=[]
for line in BASE.read_text(encoding='utf-8-sig').splitlines():
    t,k,i,v=line.split(';'); assert k in ('BOARD','P23','ADC','HSI')
    events.append((int(t),k,int(i),int(v)))
speed=[(0,'P22_MODEL',0,0)]
for first,last,period in ((22_000_000,31_000_000,600_000),(45_000_000,61_000_000,280_000)):
    for t in range(first,last,period):speed.extend([(t,'P22_MODEL',0,1),(t+30000,'P22_MODEL',0,0)])
# Separate controls attribute raw model transitions, not physical switch semantics.
board=[(31_000_000,'PIN',0,0x40),(42_000_000,'PIN',0,0)]
adc2=[(31_000_000,'ADC',2,40),(42_000_000,'ADC',2,900),(53_000_000,'ADC',2,333)]
for n,a in [('control',[]),('speed',speed),('board',board),('adc2',adc2)]:
    # Unchanged baseline entries stay ordered, except phase-specific added model events.
    E=sorted(events+a,key=lambda x:x[0])
    (D/(n+'.csv')).write_text(''.join(';'.join(map(str,z))+'\n' for z in E))
(D/'inputs.json').write_text(json.dumps({
 'source_probe_zip_sha256':hashlib.sha256(SA.read_bytes()).hexdigest(),
 'base_scenario_sha256':hashlib.sha256(BASE.read_bytes()).hexdigest(),
 'runner_core_sha256':hashlib.sha256(Path('coord47/candidate/core58.inc').read_bytes()).hexdigest(),
 'scenario_sha256':{n:hashlib.sha256((D/(n+'.csv')).read_bytes()).hexdigest() for n in ('control','speed','board','adc2')},
 'limit':'physical P22 routing/polarity and electrical signal scales uncertain; injected documented IRQ source model only',
},indent=2)+'\n')
launch=r'''import csv,hashlib,sys,subprocess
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
'''
(D/'launch.py').write_text(launch)
print(D)
