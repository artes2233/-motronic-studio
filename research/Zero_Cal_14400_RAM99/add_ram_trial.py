from pathlib import Path
def edit(file,old,new):
    p=Path(file)
    b=p.read_bytes()
    e=b'\r\n' if b'\r\n' in b else b'\n'
    s=b.decode().replace('\r\n','\n')
    assert s.count(old)==1,(file,old,s.count(old))
    p.write_bytes(s.replace(old,new).replace('\n',e.decode()).encode())
edit('engine.cpp','static void record(u64 t,u16 pc,u16 addr,u8 value){','''static unsigned ram_target=0;
struct TargetRead{
 u64 first=0,last=0;
 unsigned pc=0,count=0,lo=0,hi=0;
};
static TargetRead target_reads;
static void record(u64 t,u16 pc,u16 addr,u8 value){
 if(addr==ram_target){
  auto &r=target_reads;
  if(!r.count){r.first=t;r.lo=r.hi=value;}
  r.lo=std::min(r.lo,unsigned(value));r.hi=std::max(r.hi,unsigned(value));
  r.last=t;r.pc=pc;++r.count;
 }
''')
edit('engine.cpp',' if(argc!=2)return 1;\n build_index();',''' if(argc!=2&&argc!=7)return 1;
 unsigned study_map=0,study_begin=0,study_end=0,apply_delta=0;
 bool edits_done=false,rollback_done=false;
 u8 saved=0,altered=0;
 if(argc==7){
  const auto number=[](const char* s,unsigned cap,unsigned& out){
   if(!s||!*s)return false;
   out=0;
   for(;*s;++s){if(*s<'0'||*s>'9'||out>cap/10)return false;
    out=10*out+unsigned(*s-'0');if(out>cap)return false;}
   return true;
  };
  if(!number(argv[2],99,study_map)||!study_map||
     !number(argv[3],0x5ECD,ram_target)||!number(argv[4],5000,study_begin)||
     !number(argv[5],5000,study_end)||!number(argv[6],1,apply_delta)||
     study_begin<140||study_end<=study_begin)return 9;
  auto r=ranges[study_map-1];
  if(ram_target<r.begin-0x9A00||ram_target>=r.end-0x9A00)return 9;
 }
 build_index();''')
edit('engine.cpp','  if(!action){\n#ifndef PIPE_TEST','''  if(!action){
   if(study_map&&(!edits_done||!rollback_done||c.mem[ram_target]!=saved))return 11;
#ifndef PIPE_TEST''')
edit('engine.cpp','  const u64 start=c.cycles,until=(slot+1)*SLOT_TICKS;', '''  const u64 start=c.cycles,until=(slot+1)*SLOT_TICKS;
  if(study_map&&(slot==study_begin||slot==study_end)){
#ifndef PIPE_TEST
   const auto copy_ok=[&](){
    auto r=ranges[study_map-1];
    for(auto a=r.begin;a<r.end;++a)
     if(a-0x9A00!=ram_target&&c.mem[a-0x9A00]!=rom[a-0x8000])return false;
    return true;
   };
   if((unsigned(c.mem[0x6E])+(unsigned(c.mem[0x6F])<<8))!=0x5ECE||
       (0x4000+((ram_target-0x4000)&c.mirror))!=ram_target||!copy_ok())return 10;
   const u8 before=c.mem[ram_target];
   if(slot==study_begin){
    saved=before;
    if(saved!=rom[ram_target+0x1A00])return 10;
    altered=apply_delta?(saved==255?254:saved+1):saved;
    if(apply_delta)c.any_w8(ram_target,altered);
    if(c.mem[ram_target]!=altered)return 10;
    edits_done=true;
    cout<<"X B "<<slot<<" "<<start<<" "<<study_map<<" "<<ram_target<<" "<<unsigned(before)<<" "<<unsigned(c.mem[ram_target])<<'\\n';
   }else{
    if(!edits_done||before!=altered)return 10;
    if(apply_delta)c.any_w8(ram_target,saved);
    if(c.mem[ram_target]!=saved)return 10;
    rollback_done=true;
    cout<<"X A2 "<<slot<<" "<<start<<" "<<study_map<<" "<<ram_target<<" "<<unsigned(before)<<" "<<unsigned(c.mem[ram_target])<<'\\n';
   }
#else
   return 10;
#endif
  }
  target_reads={};''')
edit('engine.cpp','  unsigned count=0;\n  for(unsigned i=1;i<=99;', '''  if(study_map&&target_reads.count){
   const auto &r=target_reads;
   cout<<"P "<<slot<<" "<<r.first<<" "<<r.last<<" "<<study_map<<" "<<ram_target<<" "<<r.count<<" "<<r.pc<<" "<<r.lo<<" "<<r.hi<<'\\n';
  }
  unsigned count=0;
  for(unsigned i=1;i<=99;''')
