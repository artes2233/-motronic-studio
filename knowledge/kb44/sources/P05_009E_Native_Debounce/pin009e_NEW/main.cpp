#include "core58.inc"
#include "tests.inc"
#include "online.inc"
#include <functional>
#include <filesystem>
#include <sstream>
#include <iostream>
#include <iomanip>
#include <set>
#include <deque>
#include <bitset>
namespace fs=std::filesystem;
using namespace std;
// External byte client FSM: accepts bytes/time only, no ECU pointers/registers.
struct ExternalClient{
 enum Phase{KEYWORDS,ID,REQACK,ANSWER,DONE,FAILED,CLOSING};
 Phase phase=KEYWORDS;unsigned keypos=0,reqpos=0;std::vector<u8> block,id,answer;
 struct Req{u8 cmd,param,type,len;u16 address=0;};
 std::vector<Req> plan; unsigned plan_index=0,generation=0;std::bitset<256> used; std::vector<u8> request{4,2,8,0,3};
 unsigned response_type=0xfb,response_length=6,snap_blocks=0,snap_bytes=0;
 std::ofstream* snap_log=nullptr;
 void setup(unsigned gen){
  generation=gen;
  for(unsigned i=0;i<7;++i){
    plan.push_back({1,6,0xfe,10,0x00cd});
    plan.push_back({8,0,0xfb,6});
    plan.push_back({1,2,0xfe,6,0x0842});
    plan.push_back({1,1,0xfe,5,0x08cf});
    plan.push_back({1,1,0xfe,5,0x00b6});
    plan.push_back({1,1,0xfe,5,0x009e});
  }
  if(!next_snapshot())throw std::runtime_error("empty plan");
 }
 bool issue(u64 t){
  if(used[request[1]]){fail("sequence reuse");return false;}
  used[request[1]]=true;reqpos=1;phase=REQACK;send(t+after_id,request[0],ninth);return true;
 }
 bool next_snapshot(){
  if(plan_index>=plan.size())return false;
  auto q=plan[plan_index++];
  request=(q.cmd==3||q.cmd==1)?std::vector<u8>{6,request[1],q.cmd,q.param,u8(q.address>>8),u8(q.address),3}:
            q.cmd==8?std::vector<u8>{4,request[1],q.cmd,q.param,3}:std::vector<u8>{3,request[1],q.cmd,3};
  response_type=q.type;response_length=q.len;return true;
 }
 u64 gap=3200,after_id=80000;bool ninth=false;
 std::function<void(u64,u8,bool)> send;
 void fail(const char* s){std::cerr<<"CLIENT_FAIL,"<<s<<"\n";phase=FAILED;}
 void input(u64 t,int v){
  if(phase==DONE||phase==FAILED||phase==CLOSING)return;
  if(v<0){fail("framing");return;}
  u8 b=v;
  std::cerr<<std::dec<<"CLIENT_RX,"<<t<<","<<std::hex<<unsigned(b)<<","<<unsigned(phase)<<"\n";
  if(phase==KEYWORDS){
   const u8 keys[]={0x55,0x00,0x81};
   if(b!=keys[keypos]){fail("keyword");return;}
   if(++keypos==3){send(t+gap,u8(~b),ninth);phase=ID;}return;
  }
  if(phase==REQACK){
   if(reqpos==0||reqpos>=request.size()||b!=u8(~request[reqpos-1])){fail("request complement");return;}
   send(t+gap,request[reqpos++],ninth);
   if(reqpos==request.size())phase=request[2]==6?CLOSING:ANSWER;
   return;
  }
  // Length byte includes itself through last payload, plus terminator.
  if(block.empty()&&(b<3||b>31)){fail("invalid block length");return;}
  block.push_back(b);
  if(block.size()<=block[0]){send(t+gap,u8(~b),ninth);return;}
  if(block.size()!=size_t(block[0])+1||b!=3){fail("bad terminator");return;}
  if(phase==ID){
   if(block[2]!=0xf6){fail("id type");return;}
   id=block;block.clear();issue(t);
  }else if(phase==ANSWER){
   if((response_type&&block[2]!=response_type)||(request[2]==9&&block[2]!=0x09&&block[2]!=0xfc)||block[1]!=u8(request[1]+1)||(response_length&&block.size()!=response_length)){fail("response format");return;}
   answer=block;
   if(snap_log){*snap_log<<std::dec<<t<<';'<<std::dec<<generation<<';'<<std::hex<<unsigned(request[2])<<';'<<unsigned(block[2])<<';'<<unsigned(request[2]==3||request[2]==1?request[4]*256+request[5]:0)<<';'<<unsigned(request[2]==3||request[2]==1||request[2]==8?request[3]:0)<<';'<<unsigned(block[1])<<';';for(unsigned i=3;i+1<block.size();i++)*snap_log<<unsigned(block[i])<<' ';*snap_log<<'\n';}
   snap_blocks++;snap_bytes+=block.size()-4;request[1]+=2;block.clear();
   if(next_snapshot()){issue(t);return;}
   phase=DONE;std::cerr<<std::dec<<"CLIENT_DONE,"<<t<<"\n";
  }
 }
};
// Ideal receiver: exact external falling edge, independent center samples.
// No sub-bit analog/prescaler model; register events use candidate API.
struct IdealRx{
 struct Packet{u64 start;u8 data;bool ninth;bool stop;};
 std::vector<Packet> q;size_t next=0;unsigned pos=0,mode=0;bool drop=false;u8 rx=0;bool rb=false;
 u64 bit=320;
 std::ofstream* log=nullptr;
 void schedule(u64 t,u8 v,bool n,bool stop=true){
  if(!q.empty()&&t<q.back().start+11*bit)throw std::runtime_error("overlapping client frames");
  q.push_back({t,v,n,stop});if(log)*log<<"TX;"<<std::dec<<t<<';'<<std::hex<<unsigned(v)<<';'<<n<<';'<<stop<<"\n";
 }
 static bool value(const Packet& p,u64 t,u64 bit){
  if(t<p.start)return true;auto i=(t-p.start)/bit;
  if(i==0)return false;if(i<=8)return (p.data>>(i-1))&1;if(i==9)return p.ninth;if(i==10)return p.stop;return true;
 }
 void advance(mcs96_device& d){
  while(next<q.size()){
   auto& p=q[next];u64 at=p.start+pos*bit+(pos==0?0:bit/2);
   if(d.cycles<at)return;
   if(pos==0){mode=d.con&3;drop=!(d.con&8)||mode!=3;rx=0;rb=false;}
   else if((d.con&3)!=mode||!(d.con&8))drop=true;
   if(pos>=1&&pos<=8)rx|=value(p,at,bit)<<(pos-1);
   if(pos==9){rb=value(p,at,bit);if(!drop){d.receive9(rx,rb);if(log)*log<<"RX;"<<std::dec<<d.cycles<<';'<<std::hex<<unsigned(rx)<<';'<<rb<<";0\n";}}
   if(pos==10){if(!drop&&!value(p,at,bit))d.status|=16;if(log)*log<<"STOP;"<<std::dec<<d.cycles<<';'<<drop<<';'<<value(p,at,bit)<<";0\n";next++;pos=0;}else ++pos;
  }
 }
};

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
  if(!(((b=="P06"||b=="P23"||b=="P22_MODEL")&&!id&&v<=1)||(b=="RAM"&&!id&&(v==4||v==8))||(b=="BOARD"&&!id&&v<=60000)||(b=="PIN"&&id<2&&v<256)||(b=="ADC"&&id<8&&v<1024)||(b=="HSI"&&id<4&&v<=1)||(b=="BUS"&&id>=0x6000&&id<0x6100&&v<=256)||(b=="RX"&&!id&&v<256)||(b=="T2"&&!id&&v<=1)||((b=="RST2"||b=="DOWN")&&!id&&v<=1)||(b=="CAP"&&!id&&v<=1)||(b=="ECHO"&&!id&&v<=1)))throw runtime_error("invalid event: "+s);
  r.push_back({t,b,id,v});
 }return r;
}
static void apply_event(mcs96_device& c,const Change& e){
 if(e.kind=="P23")c.external_p23=e.v;
 if(e.kind=="P22_MODEL"){
  // Explicit 8096BH source model, not BMW physical-pin/electrical validation.
  // Host overlay state only. No guest data/register assignments.
  static bool p22=false;
  bool rising=e.v&&!p22;p22=e.v;
  bool selected=(c.ioc1&2)==0;
  bool fresh=rising&&selected&&!(c.pending_irq&0x80);
  if(rising&&selected){c.pending_irq|=0x80;c.check_irq();}
  std::cerr<<dec<<"P22_MODEL,"<<e.t<<','<<c.cycles<<','<<e.v<<','<<rising<<','<<selected<<','<<fresh<<','<<hex<<c.PSW<<','<<unsigned(c.ioc1)<<"\n";
 }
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
 if(!steps||(factor!=16&&factor!=64)||(period&&period<16)||mask.size()!=8192||(rom.size()!=32768&&rom.size()!=65536)||rom.size()<32768*(bank+1))throw runtime_error("check BIN, bank, mask, period and UART");
 fs::path dir(argv[4]);if(!fs::create_directory(dir))throw runtime_error("output folder must be new");
 ofstream log(dir/"trace.csv"),summary(dir/"summary.txt"),coverage(dir/"coverage.csv"),uart(dir/"uart.bin",ios::binary),snapshot(dir/"memory.bin",ios::binary);
 ofstream packets(dir/"exchange.csv");
 packets<<"ack_cycle;length;data_hex;command_hex;low3;word_le_raw;ram44d8;ram4649;ram457c;ram4006\n";
 unsigned emitted=0;
 bus.open(dir/"bus.csv");if(!bus||!log||!summary||!uart||!coverage||!snapshot)throw runtime_error("output open failed");
 bus<<"cycles;pc_hex;rw;address_hex;byte_hex\n";coverage<<"pc_hex;executions\n";
 mcs96_device c;copy_n(rom.begin()+bank*32768,32768,c.mem.begin()+32768);copy(mask.begin(),mask.end(),c.mem.begin()+8192);
 c.device_reset();c.mux_enabled=std::getenv("MUXMODEL")!=nullptr;c.mux_observer=mux_observe;c.adc_observer=conv_observe;mux_log.open(dir/"mux_select.csv");mux_log<<"cycle;pc;address;value\n";conversion_log.open(dir/"adc_conversions.csv");conversion_log<<"cycle;pc;command;selector;raw10\n";publish_log.open(dir/"scanner_publish.csv");publish_log<<"cycle;address;raw8\n";c.uart_factor=factor;idle_after_abort=std::getenv("ABORT_LOW")==nullptr;wire.open(dir/"wire.csv");wire<<"start;bit;cut;sample_stop;idle_after_cut;decoded;sent;wire_result\n";c.observer=record;c.ram_observer=ram_observe;c.echo=false;serial.open(dir/"serial.csv");serial<<"cycle;pc;addr;value;con_before;baud_before;busy_before;deadline\n";c.serial_observer=serial_record;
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
 unsigned records=0;u16 hist[24]{};unsigned cursor=0;
 auto record_state=[&](const char* kind,u16 pc){
  if(records++>=8192)return; auto word=[&](unsigned a){return c.mem[a]+256*c.mem[a+1];};
  diag<<kind<<';'<<dec<<c.cycles<<';'<<hex<<pc<<dec<<';'<<c.captures.size()<<';'<<int(c.hsi_valid)<<';'<<int(c.extra_hsi)<<';'<<int(c.pending_irq)<<';'<<int(c.PSW)<<';'<<c.t1<<';'<<c.t2count;
  for(int a:{28,30,32,156,0x458a,0x458c,0x458e})diag<<';'<<word(a);
  diag<<';'<<hex;
  for(unsigned i=0;i<24;i++)diag<<hist[(cursor+i)%24]<<' ';
  diag<<'\n';
 };
 ofstream clientlog(dir/"client.csv");clientlog<<"event;cycle;data;bit9;stop\n";
 IdealRx irx;irx.log=&clientlog;ExternalClient client;
 if(auto g=std::getenv("CLIENT_GAP"))client.gap=stoull(g);
 if(auto g=std::getenv("AFTER_ID"))client.after_id=stoull(g);
 client.ninth=std::getenv("NINTH_HIGH")!=nullptr;
 ofstream snapshot_log(dir/"snapshot_read.csv");snapshot_log<<"response_cycle;epoch;command;reply;address;parameter;seq;data_hex\n";client.snap_log=&snapshot_log;client.setup(1);native_log.open(dir/"native_read.csv");native_log<<"cycle;address;value\n";port_log.open(dir/"port1000.csv");port_log<<"cycle;pc;value\n";a7_log.open(dir/"regA7.csv");a7_log<<"cycle;pc;value\n";adc_log.open(dir/"adc_native.csv");adc_log<<"cycle;pc;address;value\n";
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
 ofstream dtc(dir/"dtc_read.csv");dtc<<"cycle;pc;next;ptr;end;index;value;list_hex\n";
 ofstream gate(dir/"gate_trace.csv");gate<<"cycle;pc;r27;r43;r38;r40;r42;r8c;r49;b6;ram4006;ram457c;ram44cc;ram44d0;ram44d2;ram4472;ram46c6;r68;cd;cb;r48;r1c;ram465b;r54;r56;r57;next;r27a;r43a;r38a;r40a;r42a;r8ca;r49a;b6a;ram4006a;ram457ca;ram44cca;ram44d0a;ram44d2a;ram4472a;ram46c6a;r68a;cda;cba;r48a;r1ca;ram465ba;r54a;r56a;r57a\n";
  unsigned samples=0;bool started=false;u64 last_frame=0,closed=0,closing_seen=0,dropped_old=0;unsigned generation=1;bool closed_by_rom=false;std::deque<std::pair<unsigned,int>> delayed; 
  ofstream lifecycle(dir/"lifecycle.csv");lifecycle<<"cycle;generation;event;pc;cd;threshold;state\n";
  auto event=[&](const char *ev){ lifecycle<<dec<<c.cycles<<';'<<generation<<';'<<ev<<';'<<hex<<c.PC<<';'<<unsigned(c.mem[0xcd])<<';'<<unsigned(c.mem[0x8090])<<';'<<unsigned(c.mem[0xc7])<<'\n'; };
 try{

  for(;n<steps;n++){
   if(n%max(1000u,steps/20000)==0)row(n);
   if(c.PC==stop){state="breakpoint";break;}
   if(c.mem[c.PC]==255)record_state("ff",c.PC);
   hist[cursor++%24]=c.PC;
   auto pc=c.PC;
   // Snapshot before possible instruction execution; emit only if PPC proves it really ran.
   bool ro=(pc==0x2d5a||pc==0x2c5a||pc==0x2cb4);
   unsigned old_ptr=c.mem[0x1e]+256*c.mem[0x1f],old_read=c.mem[old_ptr];
   unsigned old_cd=c.mem[0xcd],old_d2=c.mem[0xd2],old_c7=c.mem[0xc7],old_cmd=c.mem[0x4676];
   unsigned od=c.mem[0xde],v42=c.mem[0x4642],vb6=c.mem[0xb6],v9e=c.mem[0x9e],vcf=c.mem[0x46cf];
   u64 before=c.cycles;

   if(client.phase==ExternalClient::CLOSING&&!closing_seen){closing_seen=c.cycles;event("cmd06_last_byte_queued");}
   if(closing_seen&&(pc==0x26a6||pc==0x26ad||pc==0x22a9||pc==0x22bd))event("close_path");
   if(closing_seen&&pc==0x26ad)closed_by_rom=true;
   if(closed_by_rom&&pc==0x26b0&&!closed){event("closed");closed=c.cycles;}
   if(closing_seen&&c.cycles>=closing_seen+600000&&irx.next==irx.q.size()){
    auto old=client; // Preserve only configuration; never propagate old partial parser state.
    client=ExternalClient{};client.send=old.send;client.gap=old.gap;client.after_id=old.after_id;client.ninth=old.ninth;client.snap_log=old.snap_log;client.setup(generation+1);
    ++generation;samples=0;started=false;event("next_generation");closed=0;closing_seen=0;closed_by_rom=false;
   }
   if(pc==0x3048||pc==0x2fa1)event(pc==0x3048?"wake_accepted":"wake_RCD_gate");

   if(false)cerr<<dec<<"READONLY,"<<c.cycles<<","<<hex<<pc<<","<<unsigned(c.mem[0x4677])<<"\n";
   int oldbus=c.input_bus[0x40];bool inject=false;
   if(pc==0x2fae){
    unsigned st=c.mem[0x4518]+256*c.mem[0x4519];
    if(!started&&st==0xffff&&c.mem[0x46b5]==0)started=true;
    if(started){unsigned bit=samples/20; unsigned v=bit==0?0:bit>=9?1:(0x10>>(bit-1))&1;c.input_bus[0x40]=1+v;inject=true;
      if(samples<201)cerr<<dec<<"SAMPLE,"<<samples<<","<<c.cycles<<","<<v<<","<<hex<<st<<","<<unsigned(c.mem[0xcd])<<"\n";++samples;}
   }
   if(samples>=200&&(pc==0x3048||pc==0x22c9||pc==0x23cd||pc==0x28a4||pc==0x23e8||pc==0x2910||pc==0x2933||pc==0x2898||pc==0x28cf||pc==0x2947||pc==0x2e98)){
    cerr<<dec<<"SERIAL,"<<n<<","<<c.cycles<<","<<hex<<pc<<","<<unsigned(c.mem[0xc7])<<","<<unsigned(c.mem[0xe2])<<","<<unsigned(c.mem[0x46b4])<<","<<unsigned(c.mem[0x7a]+256*c.mem[0x7b])<<","<<unsigned(c.con)<<","<<unsigned(c.baud)<<"\n";
   }
   bool probe=false&&((pc>=0xe08e&&pc<=0xe0c4)||(pc>=0xe24a&&pc<=0xe293)||(pc>=0xc30f&&pc<=0xc433)||pc==0xa72f||pc==0xa79e||pc==0x88ef||pc==0x89a8||pc==0x9348||pc==0xa875);
   auto rdgate=[&](){for(auto a:{0x27,0x43,0x38,0x40,0x42,0x8c,0x49,0xb6,0x4006,0x457c,0x44cc,0x44d0,0x44d2,0x4472,0x46c6,0x68,0xcd,0xcb,0x48,0x1c,0x465b,0x54,0x56,0x57}){bool word=(a==0x38||a==0x40||a==0x42||a==0x8c||a==0x457c||a==0x44cc||a==0x44d0||a==0x44d2||a==0x4472||a==0x68||a==0x48||a==0x1c||a==0x54);gate<<';'<<int(c.mem[a])+(word?256*c.mem[a+1]:0);}};
   if(probe){gate<<dec<<c.cycles<<';'<<hex<<pc<<dec;rdgate();}
   auto reset=c.resets;
   bool dprobe=(pc>=0x2ad7&&pc<=0x2b4f)&&!std::getenv("DISABLE_DTC_OBSERVER");
   auto dp=unsigned(c.mem[0x1c])+256*c.mem[0x1d];auto de=unsigned(c.mem[0x4102])+256*c.mem[0x4103];auto di=int(c.mem[0x46b7]);
   if(dprobe){dtc<<dec<<c.cycles<<';'<<hex<<pc<<';';}
   const bool watch_pin=(pc==0xbff5||pc==0xbffa||pc==0xbfff||pc==0xc025||pc==0xc044||pc==0xc05c);
   auto pw=[&](u16 a){return unsigned(c.mem[a])+(unsigned(c.mem[u16(a+1)])<<8);};
   unsigned pin1c=0,pin20=0,hist2=0,hist1=0,raw9e=0,polarity=0;
   if(watch_pin){
    pin1c=pw(0x1c);pin20=pw(0x20);hist2=pw(0x4462);hist1=pw(0x4464);
    raw9e=pw(0x9e);polarity=pw(u16(pw(0x68)+0xfa));
   }
   step(c);
   if(watch_pin&&c.PPC==pc)
    cerr<<dec<<"PIN_PROOF,"<<before<<','<<hex<<pc<<','<<pin1c<<','<<pin20<<','<<hist2<<','<<hist1<<','<<raw9e<<','<<polarity
        <<','<<pw(0x1c)<<','<<pw(0x20)<<','<<pw(0x4462)<<','<<pw(0x4464)<<','<<pw(0x9e)<<"\n";
   if(c.PPC==pc&&ro)
    cerr<<dec<<"STATUS_PROOF,"<<before<<','<<hex<<pc<<','<<old_cd<<','<<old_d2<<','<<old_c7<<','<<old_cmd<<','<<old_ptr<<','<<old_read<<"\n";
   if(c.PPC==pc&&(pc==0xd6b7||pc==0xd6ab||pc==0xd6b0||c.mem[0xb6]!=vb6||c.mem[0x9e]!=v9e||c.mem[0x46cf]!=vcf))
    cerr<<dec<<"TRANSITION,"<<before<<','<<hex<<pc<<','<<od<<','<<unsigned(c.mem[0xde])<<','<<v42<<','<<unsigned(c.mem[0x4642])<<','<<vb6<<','<<unsigned(c.mem[0xb6])<<','<<v9e<<','<<unsigned(c.mem[0x9e])<<','<<vcf<<','<<unsigned(c.mem[0x46cf])<<"\n";
   if(dprobe){dtc<<hex<<c.PC<<';'<<dp<<';'<<de<<';'<<di<<';'<<unsigned(c.mem[0x20])<<';';if(de>=0x4012&&de<=0x4102)for(unsigned i=0x4012;i<de;i++)dtc<<setw(2)<<setfill('0')<<unsigned(c.mem[i]);dtc<<'\n';}
   if(probe){gate<<';'<<hex<<c.PC<<dec;rdgate();gate<<'\n';}
   if(inject)c.input_bus[0x40]=oldbus;
   if(frame.valid&&frame.start!=last_frame&&c.cycles>=frame.start+10*frame.bit){
    last_frame=frame.start;
    int decoded=decode8(frame);
    wire<<dec<<frame.start<<';'<<frame.bit<<';'<<frame.cut<<';'<<frame.start+9*frame.bit+frame.bit/2<<';'<<idle_after_abort<<';'<<decoded<<';'<<frame.data<<';'<<(decoded<0?"FE":"OK")<<'\n';
    if(generation<3&&client.phase==ExternalClient::ANSWER&&client.snap_blocks==0)delayed.push_back({generation,decoded});
    if(generation>1&&client.phase==ExternalClient::ANSWER){while(!delayed.empty()&&delayed.front().first!=generation){assert(delayed.front().first!=generation);++dropped_old;delayed.pop_front();event("old_generation_byte_dropped");}}
    client.input(c.cycles,decoded);
   }
   if(client.phase==ExternalClient::DONE||client.phase==ExternalClient::FAILED){++n;state=client.phase==ExternalClient::DONE?"client_done":"client_failed";break;}
   if(reset!=c.resets){record_state("reset",c.reset_pc);state="reset_fail";break;}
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
 cerr<<dec<<"GENERATION,"<<generation<<","<<closed<<","<<dropped_old<<"\n";cerr<<dec<<"CLIENT_RESULT,"<<unsigned(client.phase)<<","<<client.id.size()<<","<<client.answer.size()<<","<<irx.next<<","<<irx.q.size()<<"\n";cerr<<dec<<"SNAPSHOT,"<<client.snap_blocks<<","<<client.snap_bytes<<"\n";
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

