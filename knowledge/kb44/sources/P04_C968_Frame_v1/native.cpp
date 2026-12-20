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
#include "group_client.inc"
#include "group_observe.inc"
static ofstream bus,serial;

static bool idle_after_abort=true;
static ofstream wire;
struct Frame {u64 start=0,bit=0,cut=0; unsigned data=0; bool valid=false;};
static Frame frame;
static int signal_at(const Frame& f,u64 t){
 if(t<f.start)return 1;
 if(f.cut&&t>=f.cut)return idle_after_abort;
 auto pos=(t-f.start)/f.bit;
 if(pos==0)return 0;
 if(pos<=8)return (f.data>>(pos-1))&1;
 return 1;
}
static int decode8(const Frame& f){
 if(!f.valid||signal_at(f,f.start+f.bit/2)!=0)return -1;
 int r=0;for(unsigned i=0;i<8;i++)r|=signal_at(f,f.start+(i+1)*f.bit+f.bit/2)<<i;
 return signal_at(f,f.start+9*f.bit+f.bit/2)==1?r:-1;
}
static void serial_record(u64 t,u16 pc,u8 a,u8 val,u8 con,u16 baud,bool busy,u64 deadline){
 serial<<dec<<t<<';'<<hex<<pc<<';'<<unsigned(a)<<';'<<unsigned(val)<<';'<<unsigned(con)<<';'<<baud<<';'<<dec<<busy<<';'<<deadline<<'\n';
 if(a==7){assert(!busy&&(con&3)==1);frame={t,16ull*((baud&32767)+1),0,val,true};}
 if(a==0x11 && busy && frame.valid && (con&3)!=(val&3)){assert((con&3)==1&&(val&3)==3);frame.cut=t;}
}

static unsigned written=0; static ofstream framebus;
static void record(u64 t,u16 pc,u16 a,u8 v,bool wr){
 if(wr&&a==0x6040&&(pc==0xe3fc||pc==0xe401||pc==0xe504||pc==0xe509||pc==0xe622||pc==0xe627))framebus<<dec<<t<<';'<<hex<<pc<<';'<<int(v)<<'\n';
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
  if(!(((b=="P06"||b=="P23")&&!id&&v<=1)||(b=="RAM"&&!id&&(v==4||v==8))||(b=="BOARD"&&!id&&v<=60000)||(b=="PIN"&&id<2&&v<256)||((b=="ADC"||b=="MUX")&&id<8&&v<1024)||(b=="HSI"&&id<4&&v<=1)||(b=="BUS"&&id>=0x6000&&id<0x6100&&v<=256)||(b=="RX"&&!id&&v<256)||(b=="T2"&&!id&&v<=1)||((b=="RST2"||b=="DOWN")&&!id&&v<=1)||(b=="CAP"&&!id&&v<=1)||(b=="ECHO"&&!id&&v<=1)))throw runtime_error("invalid event: "+s);
  r.push_back({t,b,id,v});
 }return r;
}
static void apply_event(mcs96_device& c,const Change& e){
 if(e.kind=="P23")c.external_p23=e.v;
 if(e.kind=="BOARD"){if(e.t||c.board.enabled)throw runtime_error("BOARD once at zero");c.board.configure(e.v);}
 if(e.kind=="P06"){
  if(!c.board.enabled||c.board.latency)throw runtime_error("P06 needs BOARD 0 before it");
  c.board.high=e.v;
 }
 if(e.kind=="RAM"){if(e.t)throw runtime_error("RAM only at cycle 0");c.mirror=e.v*1024-1;}
 if(e.kind=="PIN"&&!c.board.enabled)throw runtime_error("PIN needs BOARD");
 if(e.kind=="PIN")(e.id?c.board.in1:c.board.in0)=e.v;
 if(e.kind=="ADC")c.analog[e.id]=e.v;
 if(e.kind=="MUX")c.mux_analog[e.id]=e.v;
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
 unsigned steps=arg(5,4000000,200000000),bank=arg(6,0,1),period=arg(7,12000,100000000),factor=arg(8,16,64),stop=arg(9,65536,65536);
 auto rom=readfile(argv[1]),mask=readfile(argv[2]);auto changes=scenario(argv[3]);
 if(!steps||(factor!=16&&factor!=64)||(period&&period<16)||mask.size()!=8192||(rom.size()!=32768&&rom.size()!=65536)||rom.size()<32768*(bank+1))throw runtime_error("check BIN, bank, mask, period and UART");
 fs::path dir(argv[4]);if(!fs::create_directory(dir))throw runtime_error("output folder must be new");
 ofstream log("/dev/null"),summary(dir/"summary.txt"),coverage(dir/"coverage.csv"),uart("/dev/null",ios::binary),snapshot("/dev/null",ios::binary);
 ofstream packets(dir/"exchange.csv");
 packets<<"ack_cycle;length;data_hex;command_hex;low3;word_le_raw;ram44d8;ram4649;ram457c;ram4006\n";
 unsigned emitted=0;
 framebus.open(dir/"framebus.csv"); framebus<<"cycle;pc;byte\n";
 bus.open("/dev/null");if(!bus||!log||!summary||!uart||!coverage||!snapshot)throw runtime_error("output open failed");
 bus<<"cycles;pc_hex;rw;address_hex;byte_hex\n";coverage<<"pc_hex;executions\n";
 mcs96_device c;copy_n(rom.begin()+bank*32768,32768,c.mem.begin()+32768);copy(mask.begin(),mask.end(),c.mem.begin()+8192);
 c.device_reset();c.mux_enabled=std::getenv("MUXMODEL")!=nullptr;c.mux_observer=mux_observe;c.adc_observer=conv_observe;mux_log.open("/dev/null");mux_log<<"cycle;pc;address;value\n";conversion_log.open("/dev/null");conversion_log<<"cycle;pc;command;selector;raw10\n";publish_log.open("/dev/null");publish_log<<"cycle;address;raw8\n";c.uart_factor=factor;idle_after_abort=std::getenv("ABORT_LOW")==nullptr;wire.open("/dev/null");wire<<"start;bit;cut;sample_stop;idle_after_cut;decoded;sent;wire_result\n";c.observer=record;c.ram_observer=ram_observe;c.echo=false;serial.open("/dev/null");serial<<"cycle;pc;addr;value;con_before;baud_before;busy_before;deadline\n";c.serial_observer=serial_record;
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

 ofstream diag("/dev/null");
 diag<<"event;cycle;pc_hex;fifo;hold;extra;pending;psw;t1;t2;r1c;r1e;r20;r9c;ram458a;ram458c;ram458e;prev_pc_hex\n";
 unsigned records=0;u16 hist[24]{};unsigned cursor=0;
 auto record_state=[&](const char* kind,u16 pc){
  if(records++>=8192)return; auto word=[&](unsigned a){return c.mem[a]+256*c.mem[a+1];};
  diag<<kind<<';'<<dec<<c.cycles<<';'<<hex<<pc<<dec<<';'<<c.captures.size()<<';'<<int(c.hsi_valid)<<';'<<int(c.extra_hsi)<<';'<<int(c.pending_irq)<<';'<<int(c.PSW)<<';'<<c.t1<<';'<<c.t2count;
  for(int a:{28,30,32,156,0x458a,0x458c,0x458e})diag<<';'<<word(a);
  diag<<';'<<hex;
  for(unsigned i=0;i<24;i++)diag<<hist[(cursor+i)%24]<<' ';
  diag<<'\n';
 };
 ofstream clientlog("/dev/null");clientlog<<"event;cycle;data;bit9;stop\n";
 IdealRx irx;irx.log=&clientlog;ExternalClient client;
 if(auto g=std::getenv("CLIENT_GAP"))client.gap=stoull(g);
 if(auto g=std::getenv("AFTER_ID"))client.after_id=stoull(g);
 client.ninth=std::getenv("NINTH_HIGH")!=nullptr;
 ofstream snapshot_log("/dev/null");snapshot_log<<"response_cycle;command;param;seq;data_hex\n";client.snap_log=&snapshot_log;client.setup(std::getenv("GROUP_MODE")?stoul(std::getenv("GROUP_MODE"),nullptr,0):0);native_log.open("/dev/null");native_log<<"cycle;address;value\n";port_log.open("/dev/null");port_log<<"cycle;pc;value\n";a7_log.open("/dev/null");a7_log<<"cycle;pc;value\n";adc_log.open("/dev/null");adc_log<<"cycle;pc;address;value\n";
 client.send=[&](u64 t,u8 v,bool bit9){irx.schedule(t,v,bit9);};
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
   irx.advance(dev);
  };
  c.inject=[](mcs96_device& dev,void* ptr){(*static_cast<std::function<void(mcs96_device&)>*>(ptr))(dev);};
  c.context=&feed;feed(c);
 ofstream dtc("/dev/null");dtc<<"cycle;pc;next;ptr;end;index;value;list_hex\n";
 ofstream t2("/dev/null");t2<<"cycle;pc;exec;next;b6;b7;c0;c1;c2;c5;bd;d0;d2;d4;cd;adc6;norm;word4114;word44ea;word44de;u46d4;u4642;u4650;u464f;w44e4;w44e6;r26;r1c;r1e;r20;r24;u4007;u400b;u400f;r8c;u4651;u44f1;r27;u46cf;u463c;u463d;w44ec\n";
 ofstream gate("/dev/null");gate<<"cycle;pc;r27;r43;r38;r40;r42;r8c;r49;b6;ram4006;ram457c;ram44cc;ram44d0;ram44d2;ram4472;ram46c6;r68;cd;cb;r48;r1c;ram465b;r54;r56;r57;next;r27a;r43a;r38a;r40a;r42a;r8ca;r49a;b6a;ram4006a;ram457ca;ram44cca;ram44d0a;ram44d2a;ram4472a;ram46c6a;r68a;cda;cba;r48a;r1ca;ram465ba;r54a;r56a;r57a\n";
 try{
  unsigned samples=0;bool started=false;u64 last_frame=0;
  for(;n<steps;n++){
   if(n%max(1000u,steps/20000)==0)row(n);
   if(c.PC==stop){state="breakpoint";break;}
   if(c.mem[c.PC]==255)record_state("ff",c.PC);
   hist[cursor++%24]=c.PC;
   auto pc=c.PC;
   if(pc==0x2b51||pc==0x2ba2||pc==0x2690)cerr<<dec<<"READONLY,"<<c.cycles<<","<<hex<<pc<<","<<unsigned(c.mem[0x4677])<<"\n";
   int oldbus=c.input_bus[0x40];bool inject=false;
   if(false&&pc==0x2fae){
    unsigned st=c.mem[0x4518]+256*c.mem[0x4519];
    if(!started&&st==0xffff&&c.mem[0x46b5]==0)started=true;
    if(started){unsigned bit=samples/20; unsigned v=bit==0?0:bit>=9?1:(0x10>>(bit-1))&1;c.input_bus[0x40]=1+v;inject=true;
      if(samples<201)cerr<<dec<<"SAMPLE,"<<samples<<","<<c.cycles<<","<<v<<","<<hex<<st<<","<<unsigned(c.mem[0xcd])<<"\n";++samples;}
   }
   if(samples>=200&&(pc==0x3048||pc==0x22c9||pc==0x23cd||pc==0x28a4||pc==0x23e8||pc==0x2910||pc==0x2933||pc==0x2898||pc==0x28cf||pc==0x2947||pc==0x2e98)){
    cerr<<dec<<"SERIAL,"<<n<<","<<c.cycles<<","<<hex<<pc<<","<<unsigned(c.mem[0xc7])<<","<<unsigned(c.mem[0xe2])<<","<<unsigned(c.mem[0x46b4])<<","<<unsigned(c.mem[0x7a]+256*c.mem[0x7b])<<","<<unsigned(c.con)<<","<<unsigned(c.baud)<<"\n";
   }
   bool probe=!std::getenv("LONGRUN")&&((pc>=0xe08e&&pc<=0xe0c4)||(pc>=0xe24a&&pc<=0xe293)||(pc>=0xc30f&&pc<=0xc433)||pc==0xa72f||pc==0xa79e||pc==0x88ef||pc==0x89a8||pc==0x9348||pc==0xa875);
   auto rdgate=[&](){for(auto a:{0x27,0x43,0x38,0x40,0x42,0x8c,0x49,0xb6,0x4006,0x457c,0x44cc,0x44d0,0x44d2,0x4472,0x46c6,0x68,0xcd,0xcb,0x48,0x1c,0x465b,0x54,0x56,0x57}){bool word=(a==0x38||a==0x40||a==0x42||a==0x8c||a==0x457c||a==0x44cc||a==0x44d0||a==0x44d2||a==0x4472||a==0x68||a==0x48||a==0x1c||a==0x54);gate<<';'<<int(c.mem[a])+(word?256*c.mem[a+1]:0);}};
   if(probe){gate<<dec<<c.cycles<<';'<<hex<<pc<<dec;rdgate();}
   if(std::getenv("STOP_AFTER_4114")&&c.mem[0x4114]+c.mem[0x4115]!=0){state="nonzero_4114";break;}
 auto reset=c.resets;
 static const std::set<unsigned>& probes=[]()->const std::set<unsigned>& {static const std::set<unsigned>a={0xc61b,0xc620,0xc62b,0xc634,0xc637,0xc63a,0xc63d,0xc640,0xc643,0xc649,0xc64c,0xc651,0xc689,0xc69d,0xc6b4,0xc6c9,0xc6e0,0xc6f0,0xc71c,0xc725,0xc728,0xc72b,0xc72e,0xc731,0xc74e,0xc750,0xc757,0xc75c,0xc8b0,0xc8c2,0xc8ee,0xc968,0xc9a9,0xc9d5,0xc9dd,0xc9f0,0xca24,0xcba4,0xcbaa,0xccf4,0xcd02,0xcd09,0xcd1c,0xcd46,0xcdfa,0xce0a,0xcbca,0xcc33,0xcd5e,0xcda2,0xce4c,0xce94,0xcec0,0xced9,0xcf7b};return a;}();
 bool tp=false;
 auto tcy=c.cycles; std::ostringstream tr;
 if(tp)for(int x:{0xb6,0xb7,0xc0,0xc1,0xc2,0xc5,0xbd,0xd0,0xd2,0xd4,0xcd,0x4640,0x4643,0x4114,0x44ea,0x44de,0x46d4,0x4642,0x4650,0x464f,0x44e4,0x44e6,0x26,0x1c,0x1e,0x20,0x24,0x4007,0x400b,0x400f,0x8c,0x4651,0x44f1,0x27,0x46cf,0x463c,0x463d,0x44ec}){bool w=x==0x4114||x==0x44ea||x==0x44de||x==0x44e4||x==0x44e6||x==0x26||x==0x1c||x==0x1e||x==0x20||x==0x24||x==0x8c||x==0x44ec;tr<<';'<<(int(c.mem[x])+256*w*c.mem[x+1]);}
   bool dprobe=(pc>=0x2ad7&&pc<=0x2b4f)&&!std::getenv("DISABLE_DTC_OBSERVER");
   auto dp=unsigned(c.mem[0x1c])+256*c.mem[0x1d];auto de=unsigned(c.mem[0x4102])+256*c.mem[0x4103];auto di=int(c.mem[0x46b7]);
   if(dprobe){dtc<<dec<<c.cycles<<';'<<hex<<pc<<';';}
   static ofstream z("/dev/null");
   static bool zi=(z<<"cycle;pc;next;bd;c2;b7;d0;d2;d4;cd;w410e;w4114;w4116;w4118;w411a;w4302;w44ec;u4006;u400a;u400b;u400f;w8c;d5;u4651\n",true);
   auto w=[&](int a){return c.mem[a]+256*c.mem[a+1];};
   int bd=c.mem[0xbd]&1, b7=c.mem[0xb7]&64, a16=w(0x4116),a18=w(0x4118),a1a=w(0x411a),a0e=w(0x410e),a14=w(0x4114);
   auto cy=c.cycles;
   static ofstream sc(dir/"c968.csv");
   static bool sh=(sc<<"cycle;pc;next;r23;d0;d4;ad3;d5;b7;cd;a7;r55;r27;r53;46ce;4534;prev4534;4114;prev4114;4116;4118;4112;410e;4110;411a;c5;b6;bd;c2;44ec;46d4;adc0;adc6;44e2\n",true);
   bool track=pc==0x9357||pc==0x935e||pc==0x9382||pc==0x93ba||pc==0x93d0||pc==0xc922||pc==0xc935||pc==0xc93e||pc==0xc968||pc==0xcc33||pc==0xe40b;
   int old34=c.mem[0x4534],old14=w(0x4114); 
   static ofstream life(dir/"lifecycle.csv");
   static bool lif=(life<<"cycle;pc;next;psw_before;psw_after;r1c_before;r1c_after;r1e_before;r1e_after;r20_before;r20_after;r24_before;r24_after;r26_before;r26_after;r38_before;r38_after;r3a_before;r3a_after;r42_before;r42_after;r6e;r6a;r68;w4112_before;w4112_after;w4114_before;w4114_after;w44de_before;w44de_after;w44ea;w44e2_before;w44e2_after;w44d4;w44d8;w44ec;c1;c2;b6;b7;bd;cd;d0;d2;d4;word8c;u4651;u464e;b464a;min_q;lo_lim;hi_lim;gain;tune_f8;u4539;adc6\n",true);
   bool fop=pc==0xe4ff||pc==0xe61d||pc==0xe49c||pc==0xe410||pc==0xe4bc||pc==0xc689||pc==0xc69d||pc==0xc6a5||pc==0xc6b4||pc==0xc6c9||pc==0xc6e2||pc==0xc6f2||pc==0xce0a||pc==0xe40b||pc==0xe41a||pc==0xe41d||pc==0xe4d5||pc==0xc8b0||pc==0xc968||pc==0xcd5e||pc==0xcc2e||pc==0xcc33||pc==0xcc38||pc==0xcbca||pc==0xcbf4||pc==0xcbf8||pc==0xcbf9||pc==0xcc0f||pc==0xcc11||pc==0xcc21;
   auto w0=[&](unsigned a){return int(c.mem[a])+256*int(c.mem[a+1]);};
   int prev[14];
   if(fop){prev[0]=c.PSW;int j=1;for(int a:{0x1c,0x1e,0x20,0x24,0x26,0x38,0x3a,0x42,0x4112,0x4114,0x44de,0x44e2})prev[j++]=w0(a);}
   step(c);
   if(fop&&c.PPC==pc){auto r68=w0(0x68),r6a=w0(0x6a);life<<dec<<cy<<';'<<hex<<pc<<';'<<c.PC<<dec<<';'<<prev[0]<<';'<<c.PSW;
    int j=1;for(int a:{0x1c,0x1e,0x20,0x24,0x26,0x38,0x3a,0x42})life<<';'<<prev[j++]<<';'<<w0(a);
    for(int a:{0x6e,0x6a,0x68})life<<';'<<w0(a);
    for(int a:{0x4112,0x4114,0x44de})life<<';'<<prev[j++]<<';'<<w0(a);
    life<<';'<<w0(0x44ea)<<';'<<prev[j++]<<';'<<w0(0x44e2);
    for(int a:{0x44d4,0x44d8,0x44ec})life<<';'<<w0(a);
    for(int a:{0xc1,0xc2,0xb6,0xb7,0xbd,0xcd,0xd0,0xd2,0xd4})life<<';'<<int(c.mem[a]);
    life<<';'<<w0(0x8c)<<';'<<int(c.mem[0x4651])<<';'<<int(c.mem[0x464e])<<';'<<int(c.mem[0x464a])<<';'<<w0(r68+0x1c)<<';'<<w0(r68+0x24)<<';'<<w0(r68+0x22)<<';'<<int(c.mem[r68+0xcb])<<';'<<int(c.mem[r68+0xf8])<<';'<<int(c.mem[0x4539])<<';'<<int(c.mem[0x4640])<<'\n';
   }

   if(track&&pc==c.PPC){
    sc<<dec<<cy<<';'<<hex<<pc<<';'<<c.PC<<dec;
    for(int q:{0x23,0xd0,0xd4,0x463e,0xd5,0xb7,0xcd,0xa7,0x55,0x27,0x53,0x46ce,0x4534})sc<<';'<<int(c.mem[q]);
    sc<<';'<<old34<<';'<<w(0x4114)<<';'<<old14;
    for(int q:{0x4116,0x4118,0x4112,0x410e,0x4110,0x411a})sc<<';'<<w(q);
    for(int q:{0xc5,0xb6,0xbd,0xc2})sc<<';'<<int(c.mem[q]);
    sc<<';'<<w(0x44ec)<<';'<<int(c.mem[0x46d4])<<';'<<int(c.analog[0])<<';'<<int(c.mem[0x4640])<<';'<<w(0x44e2)<<'\n';
   }

   bool sel=pc==0xa67d||pc==0xa68c||pc==0xa697||pc==0xa6a0||pc==0xa6a7||pc==0xa6ac||pc==0xcb81||pc==0xcb8a||pc==0xcbaa||pc==0xcc3d||pc==0xcc60||pc==0xcc79||pc==0xcc9e||pc==0xce0a||pc==0xcc33;
   bool ch=bd!=(c.mem[0xbd]&1)||b7!=(c.mem[0xb7]&64)||a16!=w(0x4116)||a18!=w(0x4118)||a1a!=w(0x411a)||a0e!=w(0x410e)||a14!=w(0x4114);
   if((ch||sel)&&pc==c.PPC){z<<dec<<cy<<';'<<hex<<pc<<';'<<c.PC<<dec;for(int a:{0xbd,0xc2,0xb7,0xd0,0xd2,0xd4,0xcd})z<<';'<<int(c.mem[a]);for(int a:{0x410e,0x4114,0x4116,0x4118,0x411a,0x4302,0x44ec})z<<';'<<w(a);for(int a:{0x4006,0x400a,0x400b,0x400f})z<<';'<<int(c.mem[a]);z<<";"<<w(0x8c)<<";"<<int(c.mem[0xd5])<<";"<<int(c.mem[0x4651]);z<<'\n';}

 if(tp)t2<<dec<<tcy<<';'<<hex<<pc<<';'<<c.PPC<<';'<<c.PC<<dec<<tr.str()<<'\n';
   if(dprobe){dtc<<hex<<c.PC<<';'<<dp<<';'<<de<<';'<<di<<';'<<unsigned(c.mem[0x20])<<';';if(de>=0x4012&&de<=0x4102)for(unsigned i=0x4012;i<de;i++)dtc<<setw(2)<<setfill('0')<<unsigned(c.mem[i]);dtc<<'\n';}
   if(probe){gate<<';'<<hex<<c.PC<<dec;rdgate();gate<<'\n';}
   if(inject)c.input_bus[0x40]=oldbus;
   if(frame.valid&&frame.start!=last_frame&&c.cycles>=frame.start+10*frame.bit){
    last_frame=frame.start;
    int decoded=decode8(frame);
    wire<<dec<<frame.start<<';'<<frame.bit<<';'<<frame.cut<<';'<<frame.start+9*frame.bit+frame.bit/2<<';'<<idle_after_abort<<';'<<decoded<<';'<<frame.data<<';'<<(decoded<0?"FE":"OK")<<'\n';
    /* no diagnostic client input in standalone adaptation tests */
   }
   if(client.phase==ExternalClient::DONE||client.phase==ExternalClient::FAILED){++n;state=client.phase==ExternalClient::DONE?"client_done":"client_failed";break;}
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
 cerr<<dec<<"CLIENT_RESULT,"<<unsigned(client.phase)<<","<<client.id.size()<<","<<client.answer.size()<<","<<irx.next<<","<<irx.q.size()<<"\n";cerr<<dec<<"SNAPSHOT,"<<client.snap_blocks<<","<<client.snap_bytes<<"\n";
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
 if(!diag.flush()||!packets.flush()||!summary.flush()||!bus.flush()||!coverage.flush()||!log.flush()||!uart.flush()||!snapshot.flush())return 4;
 return rc;
 }catch(const exception& e){cerr<<e.what()<<'\n';return 1;}
}

