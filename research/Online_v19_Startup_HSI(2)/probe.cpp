#include "core58.inc"
#include "tests.inc"
#include "online.inc"
#include <functional>
#include <filesystem>
#include <sstream>
#include <iostream>
#include <iomanip>
#include <set>
namespace fs=std::filesystem;
using namespace std;
static ofstream bus;
static unsigned written=0;
static void record(u64 t,u16 pc,u16 a,u8 v,bool wr){
 if(written>=50000)return;
 bus<<dec<<t<<';'<<hex<<pc<<';'<<(wr?'W':'R')<<';'<<a<<';'<<int(v)<<'\n';++written;
}
static vector<u8> readfile(fs::path p){
 ifstream in(p,ios::binary|ios::ate);if(!in||in.tellg()>65536)throw runtime_error("file missing or too large");
 vector<u8> v((size_t)in.tellg());in.seekg(0);in.read((char*)v.data(),v.size());
 if(!in)throw runtime_error("read failed");return v;
}
static unsigned number(string s,unsigned maxval){
 size_t used=0;auto n=stoull(s,&used,s.rfind("0x",0)==0?16:10);
 if(used!=s.size()||n>maxval)throw runtime_error("bad number: "+s);return unsigned(n);
}
struct Change{u64 t;string kind;unsigned id,v;};
static vector<Change> scenario(fs::path p){
 vector<Change> r;if(p=="-")return r;
 ifstream f(p);if(!f)throw runtime_error("scenario missing");string s;
 while(getline(f,s)){
  if(s.substr(0,3)=="\xef\xbb\xbf")s.erase(0,3);
  s=s.substr(0,s.find('#'));replace(s.begin(),s.end(),';',' ');istringstream ss(s);string a,b,c,d,e;
  if(!(ss>>a))continue;
  if(!(ss>>b>>c>>d)||ss>>e)throw runtime_error("expected cycle;kind;index;value");
  unsigned t=number(a,4000000000U),id=number(c,65535),v=number(d,65535);
  if(!r.empty()&&t<r.back().t)throw runtime_error("unordered scenario");
  if(!((b=="P06"&&!id&&v<=1)||(b=="RAM"&&!id&&(v==4||v==8))||(b=="BOARD"&&!id&&v<=60000)||(b=="PIN"&&id<2&&v<256)||(b=="ADC"&&id<8&&v<1024)||(b=="HSI"&&id<4&&v<=1)||(b=="BUS"&&id>=0x6000&&id<0x6100&&v<=256)||(b=="RX"&&!id&&v<256)||(b=="T2"&&!id&&v<=1)||((b=="RST2"||b=="DOWN")&&!id&&v<=1)||(b=="CAP"&&!id&&v<=1)||(b=="ECHO"&&!id&&v<=1)))throw runtime_error("invalid event: "+s);
  r.push_back({t,b,id,v});
 }return r;
}
static void apply_event(mcs96_device& c,const Change& e){
 if(e.kind=="BOARD"){if(e.t||c.board.enabled)throw runtime_error("BOARD once at zero");c.board.configure(e.v);}
 if(e.kind=="P06"){
  if(!c.board.enabled||c.board.latency)throw runtime_error("P06 needs BOARD 0 before it");
  c.board.high=e.v;
 }
 if(e.kind=="RAM"){if(e.t)throw runtime_error("RAM only at cycle 0");c.mirror=e.v*1024-1;}
 if(e.kind=="PIN"&&!c.board.enabled)throw runtime_error("PIN needs BOARD");
 if(e.kind=="PIN")(e.id?c.board.in1:c.board.in0)=e.v;
 if(e.kind=="ADC")c.analog[e.id]=e.v;
 if(e.kind=="HSI")c.hsi_pin(e.id,e.v);
 if(e.kind=="T2")c.t2clk(e.v);
 if(e.kind=="RST2")c.t2rst(e.v);if(e.kind=="DOWN")c.t2down=e.v;
 if(e.kind=="CAP")c.capture_t2(e.v);
 if(e.kind=="BUS")c.input_bus[e.id-0x6000]=e.v==256?0:e.v+1;
 if(e.kind=="RX")c.receive(e.v);
 if(e.kind=="ECHO")c.echo=e.v;
}
static void selftest(){timing_tests();
 for(int extra=0;extra<=1;extra++){
  mcs96_device c;c.device_reset();c.ioc0=1;c.hsi_mode=255;
  for(int n=0;n<8+extra;n++){c.cycles+=32;c.tick();c.hsi_pin(0,n%2==0);}
  c.cycles+=32;c.tick();
  for(int i=1;i<=9;i++){
   unsigned st=c.any_r8(0x16);assert(bool(st&64)==(i<=2+extra));assert(bool(st&128)==(i<=8+extra));
   auto tm=c.any_r16(4);if(i<=8)assert(tm==i*2);else if(extra)assert(tm>18);c.cycles+=32;c.tick();
  }
  assert(c.delayed_tags==unsigned(extra));
 }
 for(auto f:{16,64}){
  mcs96_device c;c.device_reset();c.uart_factor=f;c.any_w8(14,77);c.any_w8(14,128);c.any_w8(17,9);c.any_w8(7,85);
  c.cycles=10*f*78-1;c.tick();assert(c.output.empty());c.cycles++;c.tick();assert(c.output.size()==1&&c.output[0]==85);
 }
 puts("HSI 9600023: 18 status pairs OK; UART 16/64 OK");
}
int main(int argc,char** argv){
 try{
 if(argc==2&&string(argv[1])=="--online"){online_tests();return 0;}
 if(argc==2&&string(argv[1])=="--selftest"){selftest();return 0;}
 if(argc==2&&string(argv[1])=="--regression"){char a[]="../ENG7951/inputs/old7951.dat",b[]="../ENG7951/inputs/mask.dat";char* v[]={nullptr,a,b};return regression(3,v);}
 if(argc<5||argc>10){puts("VM405.exe BIN MASK SCENARIO OUT [steps] [bank 0/1] [HSI1 half-period] [UART 16/64] [stop PC]");return 1;}
 auto arg=[&](int i,unsigned def,unsigned top){return argc>i?number(fs::path(argv[i]).string(),top):def;};
 unsigned steps=arg(5,4000000,100000000),bank=arg(6,0,1),period=arg(7,12000,100000000),factor=arg(8,16,64),stop=arg(9,65536,65536);
 auto rom=readfile(argv[1]),mask=readfile(argv[2]);auto changes=scenario(argv[3]);
 for(auto& e:changes) if(e.kind=="RX" || (e.kind=="ECHO" && e.v)) throw runtime_error("read-only input: RX/ECHO forbidden");
 if(!steps||(factor!=16&&factor!=64)||(period&&period<16)||mask.size()!=8192||(rom.size()!=32768&&rom.size()!=65536)||rom.size()<32768*(bank+1))throw runtime_error("check BIN, bank, mask, period and UART");
 fs::path dir(argv[4]);if(!fs::create_directory(dir))throw runtime_error("output folder must be new");
 ofstream log(dir/"trace.csv"),summary(dir/"summary.txt"),coverage(dir/"coverage.csv"),uart(dir/"uart.bin",ios::binary),snapshot(dir/"memory.bin",ios::binary);
 ofstream packets(dir/"exchange.csv");
 packets<<"ack_cycle;length;data_hex;command_hex;low3;word_le_raw;ram44d8;ram4649;ram457c;ram4006\n";
 unsigned emitted=0;
 bus.open(dir/"bus.csv");if(!bus||!log||!summary||!uart||!coverage||!snapshot)throw runtime_error("output open failed");
 bus<<"cycles;pc_hex;rw;address_hex;byte_hex\n";coverage<<"pc_hex;executions\n";
 mcs96_device c;copy_n(rom.begin()+bank*32768,32768,c.mem.begin()+32768);copy(mask.begin(),mask.end(),c.mem.begin()+8192);
 c.device_reset();c.uart_factor=factor;c.observer=record;c.echo=false;
 if(std::getenv("ALIGN_VM")){
  if(c.mem[0xfc14]!=0x71 || c.mem[0xfc9f]!=0xff)throw runtime_error("not expected p951");
  for(int a=0xfc9e;a>=0xfc71;a--)c.mem[a+1]=c.mem[a];c.mem[0xfc14]=0x72;
 }
 ofstream fields(dir/"field_reads.csv"); fields<<"cycle;slot;address;raw\n";
 unsigned field_count=0;
 vector<unsigned> hits(65536);
 log<<"step;cycles;pc_hex;timer2;D2;D4;D5;CB;CD;R8C;4006;44CC;457C;44D0;44DE;4114;4643;R68;B6;B7;C1;C2;baud;watchdog\n";
 auto row=[&](unsigned n){
  log<<dec<<n<<';'<<c.cycles<<';'<<hex<<c.PC<<dec<<';'<<c.t2count;
  for(int a:{0xd2,0xd4,0xd5,0xcb,0xcd,0x8c,0x4006,0x44cc,0x457c,0x44d0,0x44de,0x4114,0x4643,0x68,0xb6,0xb7,0xc1,0xc2}){
   bool word=a==0x8c||a==0x68||a==0x44cc||a==0x457c||a==0x44d0||a==0x44de||a==0x4114;
   log<<';'<<(int(c.mem[a])+(word?256*c.mem[a+1]:0));
  }
  log<<';'<<c.baud<<';'<<c.wd_resets<<'\n';
 };

 ofstream diag(dir/"diagnostics.csv");
 diag<<"event;cycle;pc_hex;fifo;hold;extra;pending;psw;t1;t2;r1c;r1e;r20;r9c;ram458a;ram458c;ram458e;prev_pc_hex\n";
 ofstream init(dir/"startup.csv"); init<<"cycle;pc;psw;mask1;ioc0;ioc1;hsi_mode;fifo;hold;extra;lost;rw68;rw6a;rw6c;ram4801;r1c;r1e;r20\n";
 unsigned records=0;u16 hist[24]{};unsigned cursor=0;
 auto record_state=[&](const char* kind,u16 pc){
  if(records++>=8192)return; auto word=[&](unsigned a){return c.mem[a]+256*c.mem[a+1];};
  diag<<kind<<';'<<dec<<c.cycles<<';'<<hex<<pc<<dec<<';'<<c.captures.size()<<';'<<int(c.hsi_valid)<<';'<<int(c.extra_hsi)<<';'<<int(c.pending_irq)<<';'<<int(c.PSW)<<';'<<c.t1<<';'<<c.t2count;
  for(int a:{28,30,32,156,0x458a,0x458c,0x458e})diag<<';'<<word(a);
  diag<<';'<<hex;
  for(unsigned i=0;i<24;i++)diag<<hist[(cursor+i)%24]<<' ';
  diag<<'\n';
 };
 size_t ev=0;u64 edge=period;bool level=false;unsigned n=0;string state="limit";int rc=0;
 std::function<void(mcs96_device&)> feed=[&](mcs96_device& dev){
   while(ev<changes.size()&&changes[ev].t<=dev.cycles){
    auto lost=dev.capture_drops;
    bool extra=dev.extra_hsi;
    apply_event(dev,changes[ev++]);
    if(dev.capture_drops!=lost)record_state("lost",dev.PPC);
    if(!extra&&dev.extra_hsi)record_state("ninth",dev.PPC);
   }
   if(period)while(edge<=dev.cycles){level=!level;dev.hsi_pin(1,level);edge+=period;}
  };
  c.inject=[](mcs96_device& dev,void* ptr){(*static_cast<std::function<void(mcs96_device&)>*>(ptr))(dev);};
  c.context=&feed;feed(c);
 try{
  for(;n<steps;n++){
   if(n%max(1000u,steps/20000)==0)row(n);
   if(c.PC==stop){state="breakpoint";break;}
   if(c.mem[c.PC]==255)record_state("ff",c.PC);
   hist[cursor++%24]=c.PC;
   if(c.PC>=0xf9a0&&c.PC<=0xfa45 && c.cycles<500000){
 auto w=[&](unsigned a){return c.mem[a]+256*c.mem[a+1];};
 init<<dec<<c.cycles<<';'<<hex<<c.PC<<';'<<c.PSW<<';'<<int(c.mask1)<<';'<<int(c.ioc0)<<';'<<int(c.ioc1)<<';'<<int(c.hsi_mode)<<dec<<';'<<c.captures.size()<<';'<<c.hsi_valid<<';'<<c.extra_hsi<<';'<<c.capture_drops<<hex<<';'<<w(0x68)<<';'<<w(0x6a)<<';'<<w(0x6c)<<';'<<int(c.mem[0x4801])<<';'<<w(0x1c)<<';'<<w(0x1e)<<';'<<w(0x20)<<'\n';
 }
 auto reset=c.resets;step(c);
   if(c.PPC==0xfc17){fields<<dec<<c.cycles<<';'<<field_count++%21<<';'<<hex<<c.reg_r16(0x22)<<';'<<unsigned(c.mem[0x1e])<<'\n';}
   if(reset!=c.resets)record_state("reset",c.reset_pc);
   auto &b=c.board;
   if(b.enabled){
    b.advance(c.cycles);
    if(emitted!=b.frames+b.stream){
     ++emitted;
     auto word=[&](unsigned a){return c.mem[a]+256*c.mem[a+1];};
     packets<<dec<<b.stamp<<';'<<b.size<<';';
     for(unsigned j=0;j<b.size;++j)packets<<hex<<setw(2)<<setfill('0')<<int(b.complete[j]);
     if(b.size==5)packets<<';'<<hex<<int(b.complete[2])<<';'<<dec<<(b.complete[2]&7)<<';'<<int(b.complete[3]+256*b.complete[4]);
     else packets<<";;;";
     packets<<dec<<';'<<word(0x44d8)<<';'<<word(0x4649)<<';'<<word(0x457c)<<';'<<int(c.mem[0x4006])<<'\n';
    }
   }
   hits[reset==c.resets?c.PPC:c.reset_pc]++;
   if(c.resets!=reset && c.resets<=15)summary<<"RST "<<hex<<c.reset_pc<<dec<<" step "<<n<<" cycle "<<c.cycles<<"\n";
  }
 }catch(const exception& e){state=string("error: ")+e.what();rc=2;}
 row(n);
 for(unsigned p=0;p<65536;p++)if(hits[p])coverage<<hex<<p<<';'<<dec<<hits[p]<<'\n';
 if(!c.output.empty())uart.write((char*)c.output.data(),c.output.size());
 snapshot.write((char*)c.mem.data(),65536);
 ostringstream report;
 report<<"status="<<state<<" steps="<<n<<" cycles="<<c.cycles<<" PC="<<hex<<c.PC<<" PPC="<<c.PPC<<dec<<" bank="<<bank<<" wd="<<c.wd_resets<<" events="<<ev<<"/"<<changes.size()<<" UART_factor="<<factor<<" UART_bytes="<<c.output.size()<<" overruns="<<c.overruns<<" collisions="<<c.collisions<<" short_T2="<<c.short_edges<<" short_HSI="<<c.short_hsi<<" HSO_overwrite="<<c.overwritten<<" HSI_late="<<c.delayed_tags<<" HSI_lost="<<c.capture_drops<<" bus="<<written<<"/"<<c.bus_accesses<<"\n";
 const u8 sig[]={1,0x22,1,0x24,1,0x26,0xa1,0x80,0x20,0x1c,0xa1,0,0x40,0x1e};
 int entry=0;
 for(int p:{0xb63e,0xb587})if(equal(begin(sig),end(sig),c.mem.begin()+p))entry=p;
 vector<unsigned> points=entry==0xb587?vector<unsigned>{0x2080,0x8aae,0xc2a4,0xc564,0xc96d,0xcafc,0xdfd0,0xe18e}:vector<unsigned>{0x2080,0x8ab2,0xc35b,0xc61b,0xca24,0xcbb3,0xe0b3,0xe271,0xfa74};
 for(unsigned p:points)report<<hex<<p<<": "<<dec<<hits[p]<<"\n";
 // Independent check: run the original routine in a fresh CPU, with the boot pointer.
 if(entry&&c.mem[0x4401]>=0x80){
  mcs96_device test;test.mem=c.mem;test.device_reset();test.PC=entry;test.reg_w16(24,0xfc);
  int shift=0xb63e - entry;
  try{
   for(int j=0;j<250000;j++){
    int pc=test.PC+shift;
    if(pc==0xb732||pc==0xb74f||pc==0xb755||pc==0xb75b)break;
    step(test);
   }
   int pc=test.PC+shift;
   const char* label=pc==0xb732?"PASS":pc==0xb74f?"MASK_FAI":pc==0xb755?"CODE_FAI":pc==0xb75b?"CAL_FAI":"UNKNOWN";
   unsigned addr=test.reg_r16(0x1e);
   report<<"ROM_check="<<label<<hex<<" entry="<<entry<<" exit="<<test.PC<<" mask="<<test.reg_r16(34)<<" code="<<test.reg_r16(36)<<" cal="<<test.reg_r16(38)<<" at="<<addr;
   if(addr>=0x8000&&addr<65535)report<<" stored="<<(256*test.mem[addr]+test.mem[addr+1]);
   report<<dec<<"\n";
  }catch(const exception&){report<<"ROM_check=UNKNOWN\n";}
 }
 report<<"software_resets="<<c.resets<<"\n";
 if(c.board.enabled){
 auto &b=c.board;
 report<<dec<<"board=experimental latency="<<b.latency<<" frames="<<b.frames<<" acknowledgements="<<b.acks<<" aborted="<<b.aborted<<" streams="<<b.stream<<" pairs="<<b.pairs<<" incomplete="<<b.pos<<" early="<<b.early<<" bad_sync="<<b.bad<<" last_frame=";
 for(unsigned j=0;j<b.size;++j)report<<hex<<setw(2)<<setfill('0')<<int(b.complete[j]);
 report<<dec<<"\n";
 }
 summary<<report.str();cout<<report.str();
 if(!fields.flush()||!diag.flush()||!packets.flush()||!summary.flush()||!bus.flush()||!coverage.flush()||!log.flush()||!uart.flush()||!snapshot.flush())return 4;
 return rc;
 }catch(const exception& e){cerr<<e.what()<<'\n';return 1;}
}

