#include "core58.inc"
#include <filesystem>
#include <functional>
#include <iostream>
#include <sstream>
using namespace std;
namespace fs=std::filesystem;
static constexpr u64 STOP=7200003, MAX_STEPS=700000;
static constexpr unsigned TAPE_ROWS=4613,TAPE_LEN=73195,WINDOW_LIMIT=7000;
static void need(bool x,const char* why){if(!x)throw runtime_error(why);}
static vector<u8> exact(const fs::path& p,int size){
  ifstream f(p,ios::binary|ios::ate);need(f&&f.tellg()==size,"original image size mismatch");
  f.seekg(0);vector<u8> b(size);f.read((char*)b.data(),size);need(bool(f),"original image read failed");return b;
}
struct File{
 ofstream f; unsigned rows=0,max;
 File(fs::path p,const string& head,unsigned m):max(m){
  need(!fs::exists(p),"output already exists");
  f.open(p,ios::binary);f.exceptions(ios::badbit|ios::failbit);f<<head<<'\n';
 }
 ofstream& line(){need(++rows<=max,"output row bound");return f;}
 void close(){f.flush();f.close();}
};
struct Event{u64 tick;string kind;unsigned id,raw;};
static vector<Event> tape(const fs::path& p){
 ifstream f(p,ios::binary|ios::ate);need(f&&f.tellg()==TAPE_LEN,"exact tape size mismatch");f.seekg(0);
 vector<Event> v; string l;
 while(getline(f,l)){
  replace(l.begin(),l.end(),';',' ');istringstream in(l);
  Event e{};string extra;
  need(bool(in>>e.tick>>e.kind>>e.id>>e.raw)&&!(in>>extra),"fixed tape row syntax");
  need(e.tick<STOP&&(v.empty()||e.tick>=v.back().tick)&&v.size()<TAPE_ROWS,"tape cursor bound");
  bool ok=(e.kind=="BOARD"&&v.empty()&&!e.tick&&!e.id&&e.raw==32)
      ||(e.kind=="HSI"&&e.id==1&&e.raw<=1)||(e.kind=="P23"&&!e.id&&e.raw<=1)
      ||(e.kind=="ADC"&&e.id<8&&e.raw<1024);
  need(ok,"outside exact sensor-only input");
  v.push_back(e);
 }
 need(v.size()==TAPE_ROWS,"input row count");return v;
}
static unsigned w(const mcs96_device& c,unsigned a){return c.mem[a]|(unsigned(c.mem[a+1])<<8);}
static constexpr array<unsigned,24> address{0x11a,0x11c,0x11e,0x120,0x148,0x14c,0x14e,0x150,0x152,0x154,0x156,0x158,0x15a,
                                             0xad,0xaf,0xb6,0xb7,0xb9,0xcd,0xd2,0xd4,0x118,0xae,0x445e};
static constexpr array<const char*,24> names{"r1a","r1c","r1e","r20","r48","r4c","r4e","r50","r52","r54","r56","r58","r5a",
                                            "ad","af","b6","b7","b9","cd","d2","d4","sp","ae","ram445e"};
using State=array<unsigned,names.size()>;
enum {R1A,R1C,R1E,R20,R48,R4C,R4E,R50,R52,R54,R56,R58,R5A,AD,AF,B6,B7,B9,CD,D2,D4,SP,AE,RAM445E};
static State peek(const mcs96_device& c){
 State s{};
 for(size_t i=0;i<RAM445E;++i){
  unsigned a=address[i];s[i]=a&0x100?w(c,a&255):c.mem[a];
 }
 s[RAM445E]=w(c,0x445e);
 return s;
}
static unsigned seen=0,active=0,step_no=0,begin_step=0,last_step=0,adc_tot=0,p23_tot=0,hsi_tot=0,board_tot=0;
static bool in_opcode=false,ad_published=false,overwritten=false;
static u16 fetched_pc=0;
static u64 fetch_tick=0,begin_tick=0;
static File *ops=nullptr,*bus=nullptr,*wins=nullptr,*feedlog=nullptr;
static void fetch(u64 tick,u16 pc){
 if(active){need(!in_opcode,"two opcodes in one observed step");in_opcode=true;fetch_tick=tick;fetched_pc=pc;}
}
static void observe(u64 tick,u16 ppc,u16 want,u16 got,u8 prior,u8 value,bool write){
 if(!active)return;
 if(in_opcode)need(ppc==fetched_pc,"data access / fetched opcode mismatch");
 const auto pc=in_opcode?fetched_pc:ppc;
 bus->line()<<dec<<bus->rows<<';'<<active<<';'<<step_no<<';'<<tick<<';'
  <<(in_opcode?"OP":"ENTRY")<<';'<<(write?'W':'R')<<';'<<hex<<pc<<';'<<want<<';'<<got<<dec<<';'
  <<unsigned(prior)<<';'<<unsigned(value)<<'\n';
 if(in_opcode&&write&&ad_published&&(got==0x20||got==0x21))overwritten=true;
}
static void input_event(mcs96_device& c,const Event& e,size_t seq){
 if(e.kind=="BOARD"){c.board.configure(e.raw);++board_tot;}
 else if(e.kind=="ADC"){c.analog[e.id]=e.raw;++adc_tot;}
 else if(e.kind=="P23"){c.external_p23=e.raw;++p23_tot;}
 else if(e.kind=="HSI"){c.hsi_pin(1,e.raw);++hsi_tot;}
 feedlog->line()<<dec<<seq<<';'<<e.tick<<';'<<c.cycles<<';'<<e.kind<<';'<<e.id<<';'<<e.raw<<'\n';
}
static unsigned candidate(const State& s,u64 tick,unsigned pc){
 if(pc!=0xa2c5||s[B6]!=0||s[CD]!=66)return 0;
 if(seen==0&&tick>=5200000&&tick<5650000&&s[D2]==30&&s[AD]==66&&s[AF]==66)return 1;
 if(seen==1&&tick>=7000000&&s[D2]==38&&s[AD]==61&&s[AF]==61)return 2;
 return 0;
}
static void fields(ofstream& f,const State& s){for(unsigned x:s)f<<';'<<x;}
int main(int argc,char**argv)try{
 need(argc==5,"ROM MASK EXACT_SENSOR_TAPE NEW_OUTPUT");
 const auto rom=exact(argv[1],32768),mask=exact(argv[2],8192);
 const auto inputs=tape(argv[3]);const fs::path out(argv[4]);need(fs::create_directory(out),"new output only");
 string hdr="seq;case_id;step;tick_before;tick_fetch;tick_after;requested_pc;exec_pc;next_pc";
 for(const char* n:names)hdr+=";"+string(n)+"_before";
 for(const char* n:names)hdr+=";"+string(n)+"_after";
 File pc(out/"native_steps.csv",hdr,WINDOW_LIMIT*2);
 File mem(out/"native_access.csv","seq;case_id;step;tick;phase;kind;pc;requested_addr;cpu_addr;old_raw;value_raw",32000);
 File windows(out/"windows.csv","case_id;first_step;first_tick;terminal_step;terminal_tick;end_pc;end_reason",2);
 File applied(out/"applied_inputs.csv","seq;requested_tick;applied_tick;kind;index;raw",TAPE_ROWS);
 ops=&pc;bus=&mem;wins=&windows;feedlog=&applied;
 mcs96_device c;
 copy(rom.begin(),rom.end(),c.mem.begin()+32768);
 copy(mask.begin(),mask.end(),c.mem.begin()+8192);
 c.device_reset();
 c.mux_enabled=false;c.uart_factor=16;c.echo=false;
 c.f425_byte_observer=observe;c.f425_opcode_observer=fetch;
 size_t ev=0;
 function<void(mcs96_device&)> feed=[&](mcs96_device& d){
  while(ev<inputs.size()&&inputs[ev].tick<=d.cycles){
   const size_t i=ev++;
   input_event(d,inputs[i],i+1);
  }
 };
 c.inject=[](mcs96_device& d,void* p){(*static_cast<function<void(mcs96_device&)>*>(p))(d);};
 c.context=&feed;feed(c);
 unsigned n=0;
 for(;c.cycles<STOP&&n<MAX_STEPS;++n){
  step_no=n;const auto requested=c.PC;const auto tick=c.cycles;
  State before{};
  if(active||requested==0xa2c5)before=peek(c);
  if(!active){
   active=candidate(before,tick,requested);
   if(active){begin_step=n;begin_tick=tick;ad_published=overwritten=false;}
  }
  in_opcode=false;fetch_tick=0;fetched_pc=0;
  step(c);
  if(active){
   need(in_opcode&&c.PPC==fetched_pc&&tick<=fetch_tick&&fetch_tick<c.cycles,"retired opcode cursor mismatch");
   need(n-begin_step<WINDOW_LIMIT,"bounded window did not close at first R20 overwrite");
   const State after=peek(c);
   auto& f=ops->line();
   f<<dec<<ops->rows<<';'<<active<<';'<<n<<';'<<tick<<';'<<fetch_tick<<';'<<c.cycles
     <<';'<<hex<<requested<<';'<<fetched_pc<<';'<<c.PC<<dec;fields(f,before);fields(f,after);f<<'\n';
   if(fetched_pc==0xa386&&c.PC==0xa389&&!ad_published)ad_published=true;
   if(overwritten){
    wins->line()<<dec<<active<<';'<<begin_step<<';'<<begin_tick<<';'<<n<<';'<<c.cycles<<';'<<hex<<fetched_pc
              <<";FIRST_R20_WRITE_AFTER_AD_PUBLICATION\n";
    last_step=n;++seen;active=0;
   }
  }
  if(c.board.enabled)c.board.advance(c.cycles);
  need(!c.resets&&!c.wd_resets&&!c.capture_drops&&!c.overwritten&&!c.overruns&&!c.collisions,
       "VM reset or capture loss");
 }
 need(c.cycles>=STOP&&n<MAX_STEPS&&ev==inputs.size(),"terminal / tape incomplete");
 need(equal(rom.begin(),rom.end(),c.mem.begin()+32768)&&equal(mask.begin(),mask.end(),c.mem.begin()+8192),
      "original ROM or mask differs");
 need(c.output.empty(),"unexpected guest UART bytes");
 pc.close();mem.close();windows.close();applied.close();
 ostringstream summary;
 summary<<"status="<<(seen==2&&!active?"complete":"no_complete_two_context_witness")
   <<" steps="<<n<<" requested_tick="<<STOP<<" terminal_tick="<<c.cycles
   <<" final_next_pc="<<hex<<c.PC<<" final_executed_pc="<<c.PPC<<dec
   <<" applied="<<ev<<'/'<<inputs.size()<<" BOARD="<<board_tot<<" ADC="<<adc_tot<<" HSI="<<hsi_tot<<" P23="<<p23_tot
   <<" windows="<<seen<<" last_window_step="<<last_step<<" step_rows="<<pc.rows<<" access_rows="<<mem.rows
   <<" no_uart_client=1 uart_output="<<c.output.size()<<" guest_resets="<<c.resets<<" watchdog="<<c.wd_resets
   <<" HSI_lost="<<c.capture_drops<<" HSI_late="<<c.delayed_tags<<" HSO_overwrite="<<c.overwritten
   <<" overruns="<<c.overruns<<" collisions="<<c.collisions<<" rom_bytes_unchanged=1 mask_bytes_unchanged=1\n";
 ofstream f(out/"summary.txt",ios::binary);f.exceptions(ios::badbit|ios::failbit);f<<summary.str();f.close();
 cout<<summary.str();return seen==2&&!active?0:3;
}catch(const exception& e){cerr<<e.what()<<'\n';return 2;}
