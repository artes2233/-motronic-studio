import pathlib,subprocess,sys,os,math
from concurrent.futures import ThreadPoolExecutor
D=pathlib.Path(sys.argv[1]).resolve();D.mkdir(parents=True,exist_ok=True)
base=pathlib.Path('agent_online44/native')
c=(base/'group_client.inc').read_text()
a=c.index(' void setup('); b=c.index(' bool issue(',a)
c=c[:a]+''' void setup(unsigned gen){
  generation=gen;
  for(unsigned round=0;round<(gen==1?2:1);++round){
    plan.push_back({3,2,0xfd,6,0x457c});
    plan.push_back({8,0,0xfb,6});
    plan.push_back({7,0,0xfc,0});
    plan.push_back({9,0,0,0});
  }
  if(gen==1)plan.push_back({6,0,0,0});
  if(!next_snapshot())throw std::runtime_error("empty plan");
 }
'''+c[b:]
(D/'group_client.inc').write_text(c)
a=(base/'main.cpp').read_text()
p='auto pc=c.PC;'
a=a.replace(p,p+r'''
   if(pc==0xbeeb||pc==0xe052||pc==0xe05b){
    scale<<std::dec<<c.cycles<<';'<<std::hex<<pc<<';'
      <<(c.mem[0x4472]+256*c.mem[0x4473])<<';'<<unsigned(c.mem[0x1e])<<';'
      <<(c.mem[0x3c]+256*c.mem[0x3d])<<';'<<(c.mem[0x40]+256*c.mem[0x41])<<';'<<(c.mem[0x42]+256*c.mem[0x43])<<'\n';
   }
   if(pc==0x257c||pc==0x2f9a||pc==0x2b51||pc==0x2d4e||pc==0x2ad7||pc==0x23cd){
    speed<<std::dec<<c.cycles<<';'<<generation<<';'<<std::hex<<pc<<';'
      <<unsigned(c.mem[0xcd])<<';'<<unsigned(c.mem[0x8090])<<';'
      <<(c.mem[0x4472]+256*c.mem[0x4473])<<';'<<unsigned(c.mem[0xc7])<<';'<<unsigned(c.mem[0x4676])<<'\n';
   }
''')
p=' ofstream lifecycle'
a=a.replace(p,r''' ofstream scale(dir/"scale.csv");scale<<"cycle;pc;raw4472;computed_cd;divisor;dividend_low;dividend_high\n";
 ofstream speed(dir/"speed.csv");speed<<"cycle;generation;pc;cd;threshold;raw4472;c7;cmd\n";
'''+p)
(D/'main.cpp').write_text(a)
base_rows=[(int(t),k,i,v) for t,k,i,v in (x.split(';') for x in pathlib.Path('coord51/scenario_final.csv').read_text().splitlines())]
ref=19_440_000
span=4_320_000
hold=36_720_000
end=43_200_000
def warp(t,f):
 # Vary the time scale, with linear ramps on both sides; every edge uses the same map.
 q=1/f
 if t<=ref:return t
 if t<=ref+span:
  u=t-ref;return round(ref+u+(q-1)*u*u/(2*span))
 h=ref+span*(1+q)/2
 if t<=hold:return round(h+(t-ref-span)*q)
 h+=(hold-ref-span)*q
 if t<=end:
  u=t-hold;return round(h+u*q+(1-q)*u*u/(2*(end-hold)))
 return round(h+(end-hold)*(1+q)/2+t-end)
factors={'low':1.,'near':1.47,'at':1.50,'high':1.55}
for mode,f in factors.items():
 rows=[]
 for t,k,i,v in base_rows:
  if t>90_000_000:break
  rows.append((warp(t,f) if k in ('HSI','P23') else t,k,i,v))
 rows.sort(key=lambda row:row[0])
 (D/(mode+'.csv')).write_text(''.join(';'.join(map(str,row))+'\n' for row in rows))
subprocess.run(['g++','-O1','-fwrapv','-std=c++17','-Icoord47/candidate','-Icoord47/deps','-Icoord47',str(D/'main.cpp'),'-o',str(D/'vm')],check=True)
def run(task):
 v,mode=task;rom={'b20':'stock25/b20/7951.bin','b25':'stock25/b25/7951.bin','cfaf':'temp_audit/7951.bin'}[v]
 tag=v+'_'+mode
 with (D/(tag+'.stdout')).open('w') as out,(D/(tag+'.log')).open('w') as err:
  subprocess.run([str(D/'vm'),rom,'temp_audit/mask.bin',str(D/(mode+'.csv')),str(D/tag),'5700000','0','0','16'],stdout=out,stderr=err,check=True)
tasks=[(v,x) for v in ('b20','b25','cfaf') for x in ('low','high')]+[('b25','near'),('b25','at')]
with ThreadPoolExecutor(max_workers=3) as e:list(e.map(run,tasks))
