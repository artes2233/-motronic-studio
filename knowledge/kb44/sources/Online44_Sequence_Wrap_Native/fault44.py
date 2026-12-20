import pathlib,subprocess,sys,os
src=pathlib.Path(sys.argv[1]).resolve()
d=pathlib.Path(sys.argv[2]).resolve();d.mkdir(parents=True,exist_ok=True)
c=(src/'group_client.inc').read_text().replace('unsigned rounds=gen==1?65:1;', 'unsigned rounds=1;').replace('  if(gen==1)plan.push_back({6,0,0,0});','')
(d/'group_client.inc').write_text(c)
a=(src/'main.cpp').read_text()
source='bool closed_by_rom=false;'
assert source in a
a=a.replace(source,source+'u64 deadline=0, dropped_at=0; bool retry_wake=false;')
source='auto pc=c.PC;'
assert source in a
a=a.replace(source,source+'''
   if(generation==1 && client.phase==ExternalClient::ANSWER && client.snap_blocks==0 && !deadline)
     deadline=irx.q.back().start+11*irx.bit+450000;
   if(generation==1 && deadline && c.cycles>=deadline){
     if(!dropped_at)throw std::runtime_error("fault did not reach first reply");
     event("host_first_byte_timeout");
     auto old=client;
     client=ExternalClient{};client.send=old.send;client.gap=old.gap;client.after_id=old.after_id;client.ninth=old.ninth;client.snap_log=old.snap_log;client.setup(2);
     generation=2;samples=0;started=false;event("retry_wait_for_native_wake");
   }
   if(generation==2&&pc==0x3048){retry_wake=true;event("retry_native_wake");}
''')
s=a.index('    if(generation<3&&client.phase==ExternalClient::ANSWER&&client.snap_blocks==0)delayed.')
e=a.index('    client.input(c.cycles,decoded);',s)+len('    client.input(c.cycles,decoded);')
a=a[:s]+'''
    if(generation==1&&client.phase==ExternalClient::ANSWER&&client.snap_blocks==0){
      if(!dropped_at){dropped_at=c.cycles;event("first_response_byte_omitted_by_host");}
    }else if(generation==1||retry_wake) client.input(c.cycles,decoded);
'''+a[e:]
(d/'main.cpp').write_text(a)
subprocess.run(['g++','-O2','-fwrapv','-std=c++17','-Icoord47/candidate','-Icoord47/deps','-Icoord47',str(d/'main.cpp'),'-o',str(d/'vm')],check=True)
for v,rom in [('b25','stock25/b25/7951.bin'),('b20','stock25/b20/7951.bin'),('cfaf','temp_audit/7951.bin')]:
 with (d/(v+'.stdout')).open('w') as out,(d/(v+'.session')).open('w') as err:
  subprocess.run([str(d/'vm'),rom,'temp_audit/mask.bin',str(src/'scenario.csv'),str(d/v),'10200000','0','0','16'],stdout=out,stderr=err,check=True)
