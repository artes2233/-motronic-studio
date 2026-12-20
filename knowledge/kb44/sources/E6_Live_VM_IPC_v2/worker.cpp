#include <time.h>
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

static constexpr u16 CELL=0xEBE4, BASE=0xEAFE;
static constexpr u8 STOCK=50;
static constexpr u64 STOP=40000000;
static u64 ns(){timespec t{};if(clock_gettime(CLOCK_MONOTONIC,&t))throw runtime_error("clock");return u64(t.tv_sec)*1000000000ULL+t.tv_nsec;}
int main(int argc,char**argv) try {
 if(argc!=4)throw runtime_error("arguments");
 auto rom=readfile(argv[1]);auto mask=readfile(argv[2]);auto changes=scenario(argv[3]);
 if(rom.size()!=32768||mask.size()!=8192||rom[CELL-32768]!=STOCK||rom[CELL+1-32768]!=9)
  throw runtime_error("image/profile");
 for(auto&e:changes) if(e.kind!="ADC"&&e.kind!="HSI"&&e.kind!="P23"&&e.kind!="BOARD") throw runtime_error("external events only");
 mcs96_device c;
 copy(rom.begin(),rom.end(),c.mem.begin()+32768);copy(mask.begin(),mask.end(),c.mem.begin()+8192);
 c.device_reset();c.mux_enabled=false;c.uart_factor=16;c.echo=false;
 size_t ev=0;function<void(mcs96_device&)> feed=[&](mcs96_device&d){while(ev<changes.size()&&changes[ev].t<=d.cycles)apply_event(d,changes[ev++]);};
 c.inject=[](mcs96_device&d,void*p){(*static_cast<function<void(mcs96_device&)>*>(p))(d);};c.context=&feed;feed(c);
 auto w=[&](u16 a){return unsigned(c.mem[a])+256u*c.mem[a+1];};
 auto safety=[&](){
  if(c.inst_state<mcs96_device::STATE_FETCH||c.resets||c.wd_resets||c.capture_drops||c.overwritten||c.overruns||c.collisions)
   throw runtime_error("VM health/instruction boundary");
 };
 struct Witness {u64 load=0,call=0,published=0;unsigned val=0,gain=0,repeat=0;u32 before=0,after=0;} last;
 unsigned gen=0;
 bool had_load=false,had_call=false;
 auto next_witness=[&](u64 deadline){
  if(had_load||had_call)throw runtime_error("mid-filter entry");
  auto old=last.published;
  for(unsigned i=0;i<500000&&c.cycles<STOP;i++){
   if((i&255)==0&&ns()>=deadline)throw runtime_error("witness deadline");
   auto pc=c.PC;auto at=c.cycles;
   step(c);if(c.board.enabled)c.board.advance(c.cycles);
   safety();
   if(c.PPC!=pc)continue;
   if(pc==0x9394){
    if(had_load||had_call||w(0x6a)!=BASE||c.mem[0x55]!=c.mem[CELL])throw runtime_error("native load proof");
    had_load=true;last.load=at;last.val=c.mem[0x55];
   }
   if(pc==0x93ad){
    if(!had_load||had_call||c.PC!=0xbcf7)throw runtime_error("native call proof");
    had_call=true;last.call=at;last.gain=c.mem[0x56];last.repeat=c.mem[0x57];
    last.before=(u32(w(0x52))<<16)|w(0x50);
   }
   if(pc==0x93b5){
    if(!had_load||!had_call||w(0x6a)!=BASE)throw runtime_error("native publication proof");
    had_load=had_call=false;last.published=at;last.after=(u32(w(0x452c))<<16)|w(0x452a);
    if(last.repeat&&last.published>old&&ns()<deadline)return;
   }
  }
  throw runtime_error("no fresh bounded native witness");
 };
 // The live stock interpreter waits after a completed filter call. It is not wall-clock paced.
 next_witness(ns()+3000000000ULL);
 cout<<"READY\n"<<flush;
 for(string line;getline(cin,line);){
  if(line.size()>128)throw runtime_error("local relay frame");
  istringstream in(line);string op,x;u64 deadline;unsigned old,newval;
  if(!(in>>op>>deadline))throw runtime_error("bad relay frame");
  if(op=="C"){if(!(in>>old>>newval)||old==newval||old<50||old>51||newval<50||newval>51)throw runtime_error("bad relay value");}
  if(in>>x)throw runtime_error("extra relay field");
  if(ns()>=deadline){cout<<"DEADLINE_REJECTED "<<gen<<"\n"<<flush;continue;}
  safety();
  if(had_load||had_call||w(0x6a)!=BASE)throw runtime_error("not at safe E6 boundary");
  if(op=="O"){
    next_witness(deadline);
    cout<<"OBSERVED "<<gen<<' '<<unsigned(c.mem[CELL])<<' '<<last.load<<' '<<last.call<<' '<<last.published<<' '
        <<last.val<<' '<<last.gain<<' '<<last.repeat<<' '<<last.before<<' '<<last.after<<"\n"<<flush;
  }else if(op=="C"){
    if(c.mem[CELL]!=old){cout<<"EXPECTED_MISMATCH "<<gen<<"\n"<<flush;continue;}
    if(ns()>=deadline){cout<<"DEADLINE_REJECTED "<<gen<<"\n"<<flush;continue;}
    // All interpretation and mutation are serial on this loop. No instruction
    // can run between store, actual memory readback, or synchronous reversion.
    c.mem[CELL]=u8(newval);auto actual=c.mem[BASE+0xe6];
    if(actual!=newval||ns()>=deadline){
      c.mem[CELL]=u8(old);
      if(c.mem[CELL]!=old)throw runtime_error("in-boundary rollback failed");
      cout<<"STAGE_DEADLINE_ABORTED "<<gen<<"\n"<<flush;continue;
    }
    ++gen;cout<<"COMMITTED_VM "<<gen<<' '<<old<<' '<<unsigned(actual)<<' '<<c.cycles<<"\n"<<flush;
  }else if(op=="F"){
    if(!equal(rom.begin(),rom.end(),c.mem.begin()+32768)){cout<<"NOT_STOCK "<<gen<<"\n"<<flush;return 3;}
    mcs96_device test;test.mem=c.mem;test.device_reset();test.PC=0xb63e;test.reg_w16(24,0xfc);
    for(unsigned j=0;j<250000&&test.PC!=0xb732&&test.PC!=0xb74f&&test.PC!=0xb755&&test.PC!=0xb75b;j++)step(test);
    if(test.PC!=0xb732||test.reg_r16(38)!=0xcf78)throw runtime_error("stock integrity check");
    cout<<"SEALED_STOCK "<<gen<<" cf78\n"<<flush;return 0;
  }else throw runtime_error("bad relay operation");
 }
 return 0;
} catch(const std::exception&e){cerr<<e.what()<<'\n';return 2;}

