#include "core58.inc"
#include <filesystem>
#include <sstream>
#include <iostream>
#include <iomanip>
#include <functional>
using namespace std; namespace fs=std::filesystem;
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

static constexpr u16 CELL=0xEBE4, BASE=0xEAFE, OFF=0xE6;
static constexpr u8 STOCK=50, EDIT=51;
static constexpr u64 APPLY=4000000, ROLLBACK=12000000, STOP=40000000;
int main(int argc,char**argv){
 assert(argc==5);
 auto rom=readfile(argv[1]);auto mask=readfile(argv[2]);auto changes=scenario(argv[3]);
 assert(rom.size()==32768&&mask.size()==8192&&rom[CELL-32768]==STOCK&&rom[CELL+1-32768]==9);
 auto out=ofstream(argv[4]);assert(out);
 out<<"mode;kind;phase;cycle;pc;next;base;slot;r50;r52;r54;r56;r57;w452a;w452c;byte46ce;word4472;D2\n";
 auto run=[&](bool mutate) {
  mcs96_device c;copy(rom.begin(),rom.end(),c.mem.begin()+32768);
  copy(mask.begin(),mask.end(),c.mem.begin()+8192);c.device_reset();c.mux_enabled=false;c.uart_factor=16;c.echo=false;
  assert(c.mem[CELL]==STOCK);
  size_t ev=0;function<void(mcs96_device&)> feed=[&](mcs96_device&d){while(ev<changes.size()&&changes[ev].t<=d.cycles)apply_event(d,changes[ev++]);};
  c.inject=[](mcs96_device&d,void*p){(*static_cast<function<void(mcs96_device&)>*>(p))(d);};c.context=&feed;feed(c);
  unsigned phase=0,n=0,checks=0;
  auto w=[&](u16 a){return c.mem[a]+256u*c.mem[a+1];};
  auto intact=[&](u8 value){for(unsigned j=0;j<rom.size();j++)assert(c.mem[32768+j]==(32768+j==CELL?value:rom[j]));};
  auto row=[&](const char* kind,u64 cy,u16 pc,u16 next) {
   out<<(mutate?'B':'A')<<';'<<kind<<';'<<phase<<';'<<cy<<';'<<hex<<pc<<';'<<next<<';'<<w(0x6a)<<dec<<';'
      <<unsigned(c.mem[CELL])<<';'<<w(0x50)<<';'<<w(0x52)<<';'<<w(0x54)<<';'<<unsigned(c.mem[0x56])<<';'
      <<unsigned(c.mem[0x57])<<';'<<w(0x452a)<<';'<<w(0x452c)<<';'<<unsigned(c.mem[0x46ce])<<';'<<w(0x4472)<<';'<<unsigned(c.mem[0xd2])<<'\n';
  };
  while(c.cycles<STOP) {
   auto pc=c.PC;auto cy=c.cycles;
   if((phase==0&&cy>=APPLY)||(phase==1&&cy>=ROLLBACK)){
    intact((mutate&&phase==1)?EDIT:STOCK);++phase;
    // Host-only backing-store overlay. No guest RAM or K-line request.
    if(mutate)c.mem[CELL]=(phase==1?EDIT:STOCK);
    intact((mutate&&phase==1)?EDIT:STOCK);row("switch",cy,pc,pc);
   }
   // A foreign IRQ can advance from the sampled PC without executing it.
   // Capture the call inputs as of the actual call step using the observed PPC.
   if(pc==0x93ad) {
    auto pre50=w(0x50),pre52=w(0x52);
    step(c); ++n;
    if(c.PPC==pc){assert(w(0x50)==pre50&&w(0x52)==pre52);row("call",cy,pc,c.PC);}
   } else {
    step(c); ++n;
    if(c.PPC==pc){
     if(pc==0xb63e&&phase==1)++checks;
     if(pc==0x9394||pc==0x9399||pc==0x93b0||pc==0x93b5||pc==0x93d0)row("exec",cy,pc,c.PC);
    }
   }
   if(c.board.enabled)c.board.advance(c.cycles);
  }
  intact(STOCK);assert(phase==2);
  mcs96_device test;test.mem=c.mem;test.device_reset();test.PC=0xb63e;test.reg_w16(24,0xfc);
  for(unsigned j=0;j<250000&&test.PC!=0xb732&&test.PC!=0xb74f&&test.PC!=0xb755&&test.PC!=0xb75b;j++)step(test);
  cout<<(mutate?'B':'A')<<" steps="<<n<<" cycles="<<c.cycles<<" resets="<<c.resets<<" wd="<<c.wd_resets<<" HSI_lost="<<c.capture_drops<<" HSO_overwrite="<<c.overwritten
      <<" collisions="<<c.collisions<<" overruns="<<c.overruns<<" checks_during_phase1="<<checks<<" ROM_check="<<(test.PC==0xb732?"PASS":"FAIL")<<';'<<hex<<test.PC<<";cal="<<test.reg_r16(38)<<dec<<" original_final=1\n";
  assert(test.PC==0xb732&&!c.resets&&!c.wd_resets&&!c.capture_drops&&!c.overwritten&&!c.collisions&&!c.overruns&&!checks);
 };
 run(false);run(true);
}
