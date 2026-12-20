import pathlib,subprocess,sys,os
d=pathlib.Path(sys.argv[1]).resolve();d.mkdir(parents=True,exist_ok=True)
base=pathlib.Path('agent_online43/final2')
c=(base/'group_client.inc').read_text()
a=c.index(' void setup(');z=c.index(' bool issue(',a)
c=c[:a]+''' void setup(unsigned gen){
  generation=gen;
  for(unsigned i=0;i<2;++i){
    plan.push_back({1,6,0xfe,10,0x00cd});
    plan.push_back({3,6,0xfd,10,0x00cd});
    plan.push_back({1,2,0xfe,0,0x00d2});
    plan.push_back({3,2,0xfd,0,0x00d2});
    plan.push_back({8,0,0xfb,6});
  }
  if(!next_snapshot())throw std::runtime_error("empty plan");
 }
'''+c[z:]
c=c.replace('request=q.cmd==3?', 'request=(q.cmd==3||q.cmd==1)?')
c=c.replace('unsigned(request[2]==3?request[4]*256+request[5]:0)','unsigned(request[2]==3||request[2]==1?request[4]*256+request[5]:0)')
(d/'group_client.inc').write_text(c)
m=(base/'main.cpp').read_text()
s='auto pc=c.PC;'
m=m.replace(s,s+'''
   if(pc==0x2d5a||pc==0x2c5a||pc==0x2b51)
    cerr<<dec<<"STATUS_PROOF,"<<c.cycles<<','<<hex<<pc<<','<<unsigned(c.mem[0xcd])<<','<<unsigned(c.mem[0xd2])<<','<<unsigned(c.mem[0xc7])<<','<<unsigned(c.mem[0x4676])<<','<<(c.mem[0x1e]+256*c.mem[0x1f])<<','<<unsigned(c.mem[c.mem[0x1e]+256*c.mem[0x1f]])<<"\\n";
''')
(d/'main.cpp').write_text(m)
subprocess.run(['g++','-O1','-fwrapv','-std=c++17','-Icoord47/candidate','-Icoord47/deps','-Icoord47',str(d/'main.cpp'),'-o',str(d/'vm')],check=True)
for n,rom in [('b25','stock25/b25/7951.bin'),('b20','stock25/b20/7951.bin'),('cfaf','temp_audit/7951.bin')]:
 with (d/(n+'.log')).open('w') as err:
  subprocess.run([str(d/'vm'),rom,'temp_audit/mask.bin','coord51/scenario_final.csv',str(d/n),'3300000','0','0','16'],stdout=subprocess.DEVNULL,stderr=err,check=True)
