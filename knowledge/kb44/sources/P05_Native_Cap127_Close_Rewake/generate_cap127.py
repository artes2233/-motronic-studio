"""Generate and execute only stock, offline B25 cap-127 lifecycle cases."""
import csv, hashlib, json, os, pathlib, subprocess, sys, zipfile
from fractions import Fraction
D=pathlib.Path(sys.argv[2]) if len(sys.argv)>2 else pathlib.Path('.')
SRC=pathlib.Path('Motronic_405_P05_CMD01_Flags_Speed.zip')
BASE=pathlib.Path('agent_online44/native/scenario.csv')
ROM='stock25/b25/7951.bin'; MASK='temp_audit/mask.bin'
def sha(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
PINS={
 str(SRC):'0920fb1a119bc98b93a2ba84073bc12518be62f099616ece7fa5fa9ca3480443',
 str(BASE):'fa9aaba2a6a2d9e127a1c2e08abe2a57a014933864f56fcb560409172acc5667',
 ROM:'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
 MASK:'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
 'coord47/candidate/core58.inc':'9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963',
 'coord47/deps/board.inc':'43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b',
 'coord47/deps/online.inc':'db4c73392f569cc5585e0e36a0c99fa29c5e8f5a294bd2a38c32f6768e5b2769',
 'coord47/deps/tests.inc':'d7e4b3236a181c8856b7f43e9e055406b00e8c2348ecfc6b5a3aedfd8d4cc410',
 'coord47/deps/timing.inc':'45ee008238d2d52eb4c2d660c60eb8e3c2ed3298615256ba9fcea54c4afd0c98',
 'coord47/group_observe.inc':'a1a90a530d059de97b11540db785b48f9835a582256baa736c43d603f829cc57',
}
def one(s,a,b):
    assert s.count(a)==1,(a,s.count(a))
    return s.replace(a,b)
def source():
    z=zipfile.ZipFile(SRC);assert z.testzip() is None
    c=z.read('group_client.inc').decode()
    a=c.index(' void setup(');b=c.index(' bool issue(',a)
    c=c[:a]+''' void setup(unsigned gen){
  generation=gen;
  const Req group[]={
   {1,6,0xfe,10,0x00cd}, {8,0,0xfb,6}, {1,2,0xfe,6,0x0842},
   {1,1,0xfe,5,0x08cf}, {1,1,0xfe,5,0x00b6}, {1,1,0xfe,5,0x009e}
  };
  const unsigned budget=gen==1?127:6;
  for(unsigned i=0;i<budget;++i)plan.push_back(group[i%6]);
  if(gen==1)plan.push_back({6,0,0,0});
  if(!next_snapshot())throw std::runtime_error("empty plan");
 }
'''+c[b:]
    c=one(c,'  response_type=q.type;response_length=q.len;return true;',r'''  if(q.cmd==6){
   if(generation!=1||request[1]!=0||snap_blocks!=127)throw std::runtime_error("invalid close reservation");
  }else{
   if(request[1]==0||snap_blocks>=127)throw std::runtime_error("session cap exceeded");
  }
  response_type=q.type;response_length=q.len;return true;''')
    c=one(c,'   if(block[2]!=0xf6){fail("id type");return;}',
           '   if(block[1]!=1||block[2]!=0xf6){fail("id sequence/type");return;}')
    m=z.read('main.cpp').decode()
    m=one(m,'#include "group_client.inc"',c)
    a=m.index('  unsigned samples=0;');b=m.index('\n try{',a)
    m=m[:a]+r'''  unsigned samples=0,generation=1;
  bool started=false,close_handler=false;
  u64 last_frame=0,closing_seen=0,closed=0,dropped_old=0;
  const u64 ARM_DELAY=8000000;
  ofstream lifecycle(dir/"lifecycle.csv");
  lifecycle<<"cycle;generation;event;pc;next;cd;threshold;c7_before;c7_after;command\n";
  auto event=[&](const char *kind,u64 t,u16 p,u8 before,u8 cmd){
   lifecycle<<dec<<t<<';'<<generation<<';'<<kind<<';'<<hex<<p<<';'<<c.PC<<';'
            <<unsigned(c.mem[0xcd])<<';'<<unsigned(c.mem[0x8090])<<';'<<unsigned(before)<<';'
            <<unsigned(c.mem[0xc7])<<';'<<unsigned(cmd)<<'\n';
  };
''' +m[b:]
    a=m.index('   if(pc==0x2d5a||pc==0x2c5a||pc==0x2cb4)');b=m.index('    unsigned st=',a)
    m=m[:a]+r'''   if(client.phase==ExternalClient::CLOSING&&!closing_seen){
    closing_seen=c.cycles;event("cmd06_ETX_queued",closing_seen,pc,c.mem[0xc7],0x06);
   }
   if(closing_seen&&!closed&&c.cycles-closing_seen>2000000)
    throw runtime_error("native CMD06 close not observed");
   if(generation==1&&closed&&c.cycles>=closed+ARM_DELAY&&
      !c.busy&&irx.next==irx.q.size()&&irx.pos==0&&c.cycles>=last_frame+ARM_DELAY){
    auto send=client.send;auto target=client.snap_log;auto gap=client.gap;auto aid=client.after_id;auto ninth=client.ninth;
    client=ExternalClient{};client.send=send;client.snap_log=target;client.gap=gap;client.after_id=aid;client.ninth=ninth;
    client.setup(2);generation=2;samples=0;started=false;
    event("new_epoch_armed",c.cycles,pc,c.mem[0xc7],c.mem[0x4676]);
   }
   bool read_pc=(pc==0x2c5a||pc==0x2cb4);
   unsigned ptr=c.mem[0x1e]+256*c.mem[0x1f],memread=read_pc?c.mem[ptr]:0;
   u64 before=c.cycles;u8 before_c7=c.mem[0xc7],before_cmd=c.mem[0x4676];
   int oldbus=c.input_bus[0x40];bool inject=false;int wake_v=-1,wake_sample=-1;
   if(pc==0x2fae){
''' +m[b:]
    m=one(m,'      if(samples<201)cerr<<dec<<"SAMPLE,"<<samples<<","<<c.cycles<<","<<v<<","<<hex<<st<<","<<unsigned(c.mem[0xcd])<<"\\n";++samples;}',
             '      wake_sample=samples;wake_v=v;}\n    else if(generation==2){c.input_bus[0x40]=2;inject=true;}')
    m=one(m,'   step(c);\n   if(dprobe)',r'''   step(c);
   if(c.PPC==pc){
    if(read_pc)cerr<<dec<<"READ_WITNESS,"<<before<<','<<generation<<','<<hex<<pc<<','<<unsigned(before_cmd)<<','<<ptr<<','<<memread<<'\n';
    if(wake_sample>=0){
     assert(samples==unsigned(wake_sample));
     if(samples<201)cerr<<dec<<"WAKE_SAMPLE,"<<before<<','<<generation<<','<<samples<<','<<wake_v<<'\n';
     ++samples;
    }
    if(pc==0x3048)event("native_wake",before,pc,before_c7,before_cmd);
    if(pc==0x2fa1)event("native_gate_reject",before,pc,before_c7,before_cmd);
    if(closing_seen&&generation==1&&(pc==0x26a6||pc==0x26ad||pc==0x22a9||pc==0x22bd||pc==0x26b0)){
     if(pc==0x26ad)close_handler=true;
     if(pc==0x26b0&&close_handler&&!closed){
      closed=before;event("native_closed",before,pc,before_c7,before_cmd);
     }else event("native_close_path",before,pc,before_c7,before_cmd);
    }
   }
   if(dprobe)''')
    a=m.index('    if(generation<3&&client.phase');b=m.index('    client.input(c.cycles,decoded);',a)
    m=m[:a]+m[b:] # no artificial delayed host-generation byte queue
    return m

def rows(p):
    return [(int(t),k,int(i),int(v)) for t,k,i,v in (l.split(';') for l in pathlib.Path(p).read_text().splitlines())]
def scenario_low():
    # Preserve proven patterned HSI/P23; ADC0 becomes independently distinguishable after predicted closure.
    o=[r for r in rows(BASE) if r[0]<255_000_000 and not(r[1]=='ADC' and r[2]==0 and r[0]>=186_000_000)]
    o.append((193_000_000,'ADC',0,777))
    o.sort(key=lambda r:r[0]);return o
def scenario_high(ref):
    # Same shape as Online46 but shifted to after the measured epoch-1 close.
    # Time changes only for HSI/P23, never ADC or guest state.
    q=Fraction(20,31); ramp=4_320_000; hold=17_280_000; end=23_760_000
    def warp(t):
        u=t-ref
        if u<=0:return t
        if u<=ramp:return ref+round(u+(q-1)*u*u/(2*ramp))
        s=Fraction(ramp)*(1+q)/2
        if u<=hold:return ref+round(s+(u-ramp)*q)
        s+=(hold-ramp)*q
        if u<=end:
            v=u-hold;return ref+round(s+v*q+(1-q)*v*v/(2*(end-hold)))
        return ref+round(s+Fraction(end-hold)*(1+q)/2+u-end)
    o=[(warp(t) if k in ('HSI','P23') else t,k,i,v) for t,k,i,v in scenario_low()]
    o.sort(key=lambda r:r[0]);return o
def emit(path,rows):
    path.write_text(''.join(';'.join(map(str,r))+'\n' for r in rows))
def lifecycle(case):
    with (D/case/'lifecycle.csv').open() as f:return list(csv.DictReader(f,delimiter=';'))
def close_cycle(case):
    v=[int(r['cycle']) for r in lifecycle(case) if r['event']=='native_closed'];assert len(v)==1
    return v[0]
CXX=['g++','-O2','-fwrapv','-std=c++17','-Icoord47/candidate','-Icoord47/deps','-Icoord47']
def main():
    assert all(sha(p)==h for p,h in PINS.items())
    m=source()
    if sys.argv[1]=='syntax':
        subprocess.run([*CXX,'-fsyntax-only','-x','c++','-'],input=m.encode(),check=True);print(hashlib.sha256(m.encode()).hexdigest());return
    assert sys.argv[1]=='run'
    D.mkdir();(D/'main.cpp').write_text(m)
    print('source',sha(D/'main.cpp'),flush=True)
    subprocess.run([*CXX,str(D/'main.cpp'),'-o',str(D/'vm')],check=True)
    env={k:v for k,v in os.environ.items() if k not in ('MUXMODEL','CLIENT_GAP','AFTER_ID','NINTH_HIGH','ABORT_LOW','DISABLE_DTC_OBSERVER')}
    def run(case):
        with (D/(case+'.stdout')).open('w') as out,(D/(case+'.log')).open('w') as err:
            subprocess.run([str((D/'vm').resolve()),ROM,MASK,str(D/(case+'.csv')),str(D/case),'19500000','0','0','16'],env=env,stdout=out,stderr=err,check=True)
        assert 'status=client_done' in (D/case/'summary.txt').read_text()
    emit(D/'low.csv',scenario_low());run('low')
    tc=close_cycle('low');assert tc<193_000_000,tc
    ref=720_000*((tc+719_999)//720_000)
    emit(D/'high.csv',scenario_high(ref));run('high')
    assert close_cycle('high')==tc
    report=dict(originals=PINS,main=sha(D/'main.cpp'),close_low_vm_cycles=tc,high_warp_start=ref,low=sha(D/'low.csv'),high=sha(D/'high.csv'))
    (D/'inputs.json').write_text(json.dumps(report,indent=2)+'\n')
    print(report,flush=True)
if __name__=='__main__':main()
