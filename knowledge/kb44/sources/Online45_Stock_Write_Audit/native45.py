import pathlib,subprocess,sys,os
R=pathlib.Path.cwd()
D=pathlib.Path(sys.argv[1]).resolve();D.mkdir(exist_ok=True,parents=True)
src=R/'agent_online43/final2'

c=(src/'group_client.inc').read_text()
a=c.index(' void setup('); b=c.index(' bool issue(',a)
c=c[:a]+''' void setup(unsigned gen){
  generation=gen;
  plan.push_back({3,2,0xfd,6,0x5ffd});
  plan.push_back({2,1,0,0,0x5ffe});
  plan.push_back({3,2,0xfd,6,0x5ffd});
  if(!next_snapshot())throw std::runtime_error("empty plan");
 }
'''+c[b:]
c=c.replace('  response_type=q.type;','  if(q.cmd==2)request={8,request[1],2,0x53,1,0x21,0xfe,0x96,3};\n  response_type=q.type;')
(D/'group_client.inc').write_text(c)
a=(src/'main.cpp').read_text()
f='auto pc=c.PC;'
assert f in a
a=a.replace(f,f+'''
   if(client.plan_index==2&&((pc>=0x25d8&&pc<=0x2836)||pc==0x8026))
     cerr<<hex<<"AUDIT,"<<pc<<','<<unsigned(c.mem[0xc7])<<','<<unsigned(c.mem[0xc6])<<','<<(c.mem[0x4472]+256*c.mem[0x4473])<<','<<unsigned(c.mem[0x5ffe])<<"\\n";
''')
(D/'main.cpp').write_text(a)
core=(R/'coord47/candidate/core58.inc').read_text()
needle='void any_w8(u16 a,u8 v){'
assert core.count(needle)==1
(D/'core58.inc').write_text(core.replace(needle,needle+"if(ram_observer&&a==0x5ffe)ram_observer(cycles,PPC,a,v,true);"))
obs=(R/'coord47/group_observe.inc').read_text()
needle='static void ram_observe(u64 t,u16 pc,u16 a,u8 v,bool wr){'
assert obs.count(needle)==1
(D/'group_observe.inc').write_text(obs.replace(needle,needle+"if(wr&&a==0x5ffe)std::cerr<<std::hex<<\"CANARY,\"<<pc<<','<<a<<','<<unsigned(v)<<'\\n';"))
scenario=(R/'coord51/scenario_final.csv').read_text().splitlines()
live=[x for x in scenario if int(x.split(';')[0])<=58_000_000]
stop=[x for x in live if int(x.split(';')[0])<16_400_000 or x.split(';')[1] not in ('HSI','P23')]
for n,lines in [('moving_model',live),('stopped_model',stop)]: (D/(n+'.csv')).write_text('\n'.join(lines)+'\n')
subprocess.run(['g++','-O1','-fwrapv','-std=c++17','-Icoord47/deps','-Icoord47',str(D/'main.cpp'),'-o',str(D/'vm')],check=True)
for v,rom in [('b25','stock25/b25/7951.bin'),('b20','stock25/b20/7951.bin'),('cfaf','temp_audit/7951.bin')]:
 for mode in ('moving_model','stopped_model'):
  n=v+'_'+mode
  with (D/(n+'.log')).open('w') as err,(D/(n+'.stdout')).open('w') as out:
   subprocess.run([str(D/'vm'),rom,'temp_audit/mask.bin',str(D/(mode+'.csv')),str(D/n),'4400000','0','0','16'],stdout=out,stderr=err,check=True)
