// Host-only, selected resolved RAM bytes. No guest writes or input changes.
struct WatchConfig {
 bool enabled=false,started=false,ended=false;
 u64 start=0,end=0,count=0;
 std::array<bool,65536> selected{};
 std::string canonical;
} watch;
static bounded::File ramlog,windowmeta;
static bool ram_address(unsigned a){return (a>=0x18&&a<0x100)||(a>=0x4000&&a<0x6000);}
static void configure_watch(u64 lo,u64 hi,const std::string& spec,u64 stop){
 if(lo>=hi||hi>stop||spec.empty()||spec.size()>319)throw runtime_error("invalid watch window/list");
 unsigned count=0;size_t pos=0;
 while(pos<spec.size()){
  auto sep=spec.find(',',pos);auto end=sep==string::npos?spec.size():sep;
  if(end-pos!=4)throw runtime_error("watch requires four hex digits per byte");
  unsigned a=0;for(size_t i=pos;i<end;++i){char c=spec[i];int v=c>='0'&&c<='9'?c-'0':c>='A'&&c<='F'?c-'A'+10:c>='a'&&c<='f'?c-'a'+10:-1;if(v<0)throw runtime_error("invalid hex");a=a*16+v;}
  if(!ram_address(a)||watch.selected[a]||++count>64)throw runtime_error("invalid or duplicate watch address");
  watch.selected[a]=true;
  if(sep==string::npos)break;
  pos=sep+1;if(pos==spec.size())throw runtime_error("trailing comma");
 }
 ostringstream os;for(unsigned a=0;a<65536;++a)if(watch.selected[a]){if(os.tellp()>0)os<<',';os<<uppercase<<hex<<setw(4)<<setfill('0')<<a;}
 watch.canonical=os.str();watch.start=lo;watch.end=hi;watch.enabled=true;
}
static void record_ram(u64 tick,u32 step,u16 pc,u16 requested,u16 resolved,u8 width,u8 phase,int irq,u8 wr,u8 old,u8 val){
 if(!watch.selected[resolved])return;
 unsigned char a[24];unsigned k=0;
 auto put=[&](u64 v,unsigned n){for(unsigned j=0;j<n;++j)a[k++]=v>>(8*j);};
 put(tick,8);put(step,4);put(pc,2);put(requested,2);put(resolved,2);put(width,1);put(phase,1);put(u8(irq),1);put(wr,1);put(old,1);put(val,1);
 ramlog.write((char*)a,24);++watch.count;
}
static void watch_snapshot(const fs::path& p,const mcs96_device& c){
 bounded::File f(p);f.write((const char*)c.mem.data()+0x18,0xe8);f.write((const char*)c.mem.data()+0x4000,0x2000);f.finish();
}
static void watch_open(const fs::path& dir){
 ramlog.open(dir/"ram_access.bin");windowmeta.open(dir/"ram_window.csv");
 windowmeta<<"boundary;step;tick;pc;records;mirror_mask;watch_hex\n";
}
static void watch_boundary(const fs::path& dir,mcs96_device& c,unsigned n){
 auto row=[&](const char* boundary){windowmeta<<boundary<<';'<<dec<<n<<';'<<c.cycles<<';'<<hex<<c.PC<<dec<<';'<<watch.count<<';'<<c.mirror<<';'<<watch.canonical<<'\n';};
 if(!watch.started&&c.cycles>=watch.start){watch.started=true;watch_snapshot(dir/"ram_start.bin",c);row("start");c.trace_access=record_ram;}
 if(watch.started&&!watch.ended&&c.cycles>=watch.end){watch.ended=true;c.trace_access=nullptr;watch_snapshot(dir/"ram_end.bin",c);row("end");}
}
static void watch_finish(){
 if(!watch.started||!watch.ended)throw runtime_error("trace window incomplete");
 ramlog.finish();windowmeta.finish();
}
