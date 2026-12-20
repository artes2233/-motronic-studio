import os,pathlib,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
D=pathlib.Path(sys.argv[1]).resolve();D.mkdir(exist_ok=True,parents=True)
src=pathlib.Path('agent_online43/final2')
client=(src/'group_client.inc').read_text()
a=client.index(' void setup(');b=client.index(' bool issue(',a)
client=client[:a]+''' void setup(unsigned gen){
  generation=gen;
  unsigned rounds=gen==1?65:1;
  for(unsigned round=0;round<rounds;++round){
    plan.push_back({3,2,0xfd,6,0x457c});
    plan.push_back({8,0,0xfb,6});
    plan.push_back({7,0,0xfc,0});
    plan.push_back({9,0,0,0});
  }
  if(gen==1)plan.push_back({6,0,0,0});
  if(!next_snapshot())throw std::runtime_error("empty plan");
 }
'''+client[b:]
client=client.replace('  if(used[request[1]]){fail("sequence reuse");return false;}', '  if(generation!=1 && used[request[1]]){fail("sequence reuse");return false;}')
(D/'group_client.inc').write_text(client)
main=(src/'main.cpp').read_text().replace('if(generation==1&&client.phase==ExternalClient::ANSWER&&client.snap_blocks==0)delayed.push_back({generation,decoded});','if(generation==1&&client.phase==ExternalClient::ANSWER&&client.snap_blocks==0)delayed.push_back({generation,decoded});')
(D/'main.cpp').write_text(main)
rows=[(int(t),k,i,v) for t,k,i,v in (x.split(';') for x in pathlib.Path('coord51/scenario_final.csv').read_text().splitlines())]
ref,period=10_800_000,720_000
template=[(t-ref,k,i,v) for t,k,i,v in rows if ref<=t<ref+period and k in {'HSI','P23'}]
assert template==[(t-ref-period,k,i,v) for t,k,i,v in rows if ref+period<=t<ref+2*period and k in {'HSI','P23'}]
rows=[r for r in rows if r[0]<ref and not (r[1]=='ADC' and r[2]=='0')]+[(0,'ADC','0','111')]
for t in range(ref,390_000_000,period):rows.extend((t+x,k,i,v) for x,k,i,v in template)
for i,t in enumerate(range(24_000_000,390_000_000,18_000_000)):rows.append((t,'ADC','0',str((400,800,111)[i%3])))
rows.sort(key=lambda r:r[0]);(D/'scenario.csv').write_text(''.join(';'.join(map(str,r))+'\n' for r in rows))
subprocess.run(['g++','-O2','-fwrapv','-std=c++17','-Icoord47/candidate','-Icoord47/deps','-Icoord47',str(D/'main.cpp'),'-o',str(D/'vm')],check=True)
def run(it):
    v,rom=it
    with (D/(v+'.stdout')).open('w') as out,(D/(v+'.session')).open('w') as err:
        subprocess.run([str(D/'vm'),rom,'temp_audit/mask.bin',str(D/'scenario.csv'),str(D/v),'28400000','0','0','16'],stdout=out,stderr=err,check=True)
with ThreadPoolExecutor(max_workers=3) as e:list(e.map(run,[('b20','stock25/b20/7951.bin'),('b25','stock25/b25/7951.bin'),('cfaf','temp_audit/7951.bin')]))
