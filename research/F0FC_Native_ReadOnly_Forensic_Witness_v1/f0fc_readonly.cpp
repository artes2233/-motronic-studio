#include "core58.inc"
#include <filesystem>
#include <functional>
#include <iomanip>
#include <iostream>
#include <sstream>
using namespace std;
namespace fs=std::filesystem;
static constexpr u64 STOP=18470019, MAX_STEPS=1800000;
static constexpr unsigned TABLE=0xf0fc, BODY=0xf11c, END=0xf1dc;
static constexpr array<unsigned,16> CDR{20,25,33,43,55,63,74,84,94,103,113,125,135,144,150,160};
static constexpr array<unsigned,12> D2R{20,30,40,52,64,78,92,106,120,134,148,162};
static constexpr unsigned WATCH_STEPS_AFTER_MUL=288;
static void expect(bool Ok,const char* why){if(!Ok)throw runtime_error(why);}
static unsigned w(const mcs96_device& c,unsigned a){return c.mem[a]|(unsigned(c.mem[a+1])<<8);}
static u32 acc(const mcs96_device& c){return w(c,0x1c)|(u32(w(c,0x1e))<<16);}
static unsigned rfbyte(const mcs96_device& c,unsigned a){return c.mem[a];}
static vector<u8> exact(const fs::path& name,int size){
 ifstream f(name,ios::binary|ios::ate);
 expect(f&&f.tellg()==size,"wrong pinned source length");
 f.seekg(0);
 vector<u8> b(size);
 f.read((char*)b.data(),size);
 expect(bool(f),"unreadable original");
 return b;
}
struct Inputs {u64 when; string role; unsigned index; unsigned raw;};
static vector<Inputs> input(const fs::path& p){
 ifstream t(p,ios::binary|ios::ate);
 expect(t&&t.tellg()==98573,"pinned tape length");
 t.seekg(0);
 vector<Inputs> v;
 string l;
 while(getline(t,l)){
  replace(l.begin(),l.end(),';',' ');
  istringstream f(l);
  Inputs i{};string more;
  expect(bool(f>>i.when>>i.role>>i.index>>i.raw)&&!(f>>more),"tape syntax");
  expect(i.when<STOP&&(v.empty()||v.back().when<=i.when),"tape ticks");
  bool allowed=(i.role=="BOARD"&&v.empty()&&!i.when&&!i.index&&i.raw==32)||
    (i.role=="ADC"&&i.index<8&&i.raw<1024)||
    (i.role=="P23"&&!i.index&&i.raw<=1)||
    (i.role=="HSI"&&i.index==1&&i.raw<=1);
  expect(allowed,"outside B25 sensor-only tape");
  expect(v.size()<6014,"too many tape rows");
  v.push_back(i);
 }
 expect(v.size()==6014,"pinned tape row count");
 return v;
}
static void apply_peripheral(mcs96_device& c,const Inputs& i){
 if(i.role=="BOARD")c.board.configure(i.raw);
 else if(i.role=="ADC")c.analog[i.index]=i.raw;
 else if(i.role=="P23")c.external_p23=i.raw;
 else if(i.role=="HSI")c.hsi_pin(1,i.raw);
}
struct File {
 ofstream f;unsigned rows=0,max;
 File(fs::path p,const char* head,unsigned max):max(max){
   expect(!fs::exists(p),"output already exists");
   f.open(p,ios::binary);f.exceptions(ios::badbit|ios::failbit);f<<head<<'\n';
 }
 ofstream& line(){
   expect(++rows<=max,"bounded log row limit");
   return f;
 }
 void close(){f.flush();f.close();}
};
static File *accessfile=nullptr,*phasefile=nullptr,*callfile=nullptr,*axisfile=nullptr;
static unsigned stepnum=0,sourcecall=0,tracked=0,accessseq=0,tracecount=0,applied_adc=0;
static unsigned open_step=0,mul_step=0,candidate_scope_start=0,candidate_scope_end=0;
static bool active=false,completed_window=false,lookup_pending=false;
static u64 entered_tick=0,tracker_found_tick=0;
static unsigned dx=0,dy=0,d3=0,b6=0,descriptor=0;
static u32 q_candidate=0,d3_candidate=0;
static void native_byte(u64 tick,u16 pc,u16 requested,u16 addr,u8 old,u8 raw,bool wr){
 if(wr&&(addr==0xcd||addr==0xd2||addr==0xd3)){
  axisfile->line()<<dec<<axisfile->rows<<';'<<tick<<';'<<stepnum<<';'<<hex<<pc<<';'<<requested<<';'<<addr
                       <<dec<<';'<<unsigned(old)<<';'<<unsigned(raw)<<'\n';
 }
 if(active){
  // Rows for memory access only, not MMIO early-return handlers or opcode fetches.
  accessfile->line()<<dec<<++accessseq<<';'<<tick<<';'<<stepnum<<';'<<tracked<<';'<<(wr?'W':'R')
      <<';'<<hex<<pc<<';'<<requested<<';'<<addr<<dec<<';'<<unsigned(old)<<';'<<unsigned(raw)<<'\n';
 }
}
template<size_t N> static int interp(const array<unsigned,N>& x,const array<int,N>& y,unsigned at){
 if(at<=x.front())return y.front();
 if(at>=x.back())return y.back();
 unsigned i=1;while(x[i]<=at)++i;
 return y[i-1]+(y[i]-y[i-1])*int(at-x[i-1])/int(x[i]-x[i-1]);
}
static int q(const vector<u8>& rom,unsigned cd,unsigned d2){
 array<int,16> x{};
 for(unsigned row=0;row<16;++row){
   array<int,12> y{};
   for(unsigned j=0;j<12;++j)y[j]=256*rom[BODY-32768+row*12+j];
   x[row]=interp(D2R,y,d2);
 }
 return interp(CDR,x,cd);
}
struct States {u32 p;unsigned d2,d3,cd,b6,r1a,r48,r20,r27,r6e,sp,flags;};
static States snapshot(const mcs96_device& c){
 return {acc(c),rfbyte(c,0xd2),rfbyte(c,0xd3),rfbyte(c,0xcd),rfbyte(c,0xb6),w(c,0x1a),w(c,0x48),
         rfbyte(c,0x20),rfbyte(c,0x27),w(c,0x6e),w(c,0x18),c.PSW};
}
static void fields(ofstream& f,const States& a){
 f<<dec<<';'<<a.p<<';'<<a.d2<<';'<<a.d3<<';'<<a.cd<<';'<<a.b6<<';'<<a.r1a<<';'<<a.r48
   <<';'<<a.r20<<';'<<a.r27<<';'<<a.r6e<<';'<<a.sp<<';'<<a.flags;
}
static void mark(const mcs96_device& c,u64 t,unsigned n,u16 requested,const States& before){
 auto& f=phasefile->line();
 f<<dec<<++tracecount<<';'<<tracked<<';'<<t<<';'<<c.cycles<<';'<<n<<';'<<hex<<requested<<';'<<c.PPC<<';'<<c.PC;
 fields(f,before);fields(f,snapshot(c));f<<'\n';
}
static void inspect(const mcs96_device& c,const vector<u8>& rom,u64 t,unsigned n,u16 pc,const States& before){
 if(c.PPC==0x9a40&&pc==0x9a40&&c.PC==0x9a44&&tracked==0&&!lookup_pending){
   // Read-only selection predicate; actual B6 flags + axes + ROM reads are independently validated.
   unsigned p=q(rom,before.cd,before.d2),r=q(rom,before.cd,before.d3);
   if(!(before.b6&3)&&before.r6e==0xf8ce&&before.d2!=before.d3&&p!=r){
     active=true;tracked=sourcecall+1;open_step=n;tracker_found_tick=t;q_candidate=p;d3_candidate=r;
     candidate_scope_start=n;
   }
 }
 if(active)mark(c,t,n,pc,before);
 if(c.PPC!=pc)return;
 if(pc==0x9a52&&c.PC==0x363d){
   expect(!lookup_pending,"overlapping native 9A52");
   ++sourcecall;lookup_pending=true;
   entered_tick=t;dx=before.cd;dy=before.d2;d3=before.d3;b6=before.b6;descriptor=before.r1a;
 }
 if(pc==0x9a55&&c.PC==0x9a59){
   expect(lookup_pending,"unmatched native product");
   const unsigned multiplier=before.p>>16;
   callfile->line()<<dec<<sourcecall<<';'<<entered_tick<<';'<<t<<';'<<n<<';'<<dx<<';'<<dy<<';'<<d3
       <<';'<<b6<<';'<<hex<<descriptor<<dec<<';'<<before.r48<<';'<<multiplier<<';'<<acc(c)<<'\n';
   if(active&&tracked==sourcecall){
     expect(!mul_step&&descriptor==0x8228&&before.r48==q_candidate&&
            dy!=d3&&q_candidate!=d3_candidate&&(b6&3)==0,"actual candidate not the F0FC discriminator");
     mul_step=n;
   }
   lookup_pending=false;
 }
 if(active&&mul_step&&n>=mul_step+WATCH_STEPS_AFTER_MUL){
   active=false;completed_window=true;candidate_scope_end=n;
 }
 if(active&&!mul_step)expect(n-open_step<12000,"bounded candidate call did not end");
}
int main(int argc,char** argv)try{
 expect(argc==5,"ROM MASK EXACT_SENSOR_PREFIX OUT_NEW_DIRECTORY");
 const auto rom=exact(argv[1],32768),mask=exact(argv[2],8192);
 const auto tape=input(argv[3]);
 const fs::path dir(argv[4]);
 expect(fs::create_directory(dir),"new output dir required");
 File access(dir/"native_access.csv",
   "seq;tick;step;call_id;kind;pc;requested_addr;cpu_addr;old_raw;value_raw",7000);
 File ph(dir/"native_steps.csv",
   "sequence;call_id;tick_before;tick_after;step;requested_pc;pc;next_pc;product_before;d2_before;d3_before;cd_before;b6_before;r1a_before;r48_before;r20_before;r27_before;rw6e_before;sp_before;psw_before;product_after;d2_after;d3_after;cd_after;b6_after;r1a_after;r48_after;r20_after;r27_after;rw6e_after;sp_after;psw_after",13000);
 File calls(dir/"natural_calls.csv",
   "call_id;lookup_tick;product_tick;product_step;cd;d2;d3;b6;descriptor;r48;input_r1e;product_after",400);
 File axis(dir/"axis_publications.csv","seq;tick;step;pc;requested_addr;cpu_addr;old_raw;value_raw",1500);
 File inadc(dir/"adc_applied.csv","seq;requested_tick;applied_tick;ch;raw",25);
 accessfile=&access;phasefile=&ph;callfile=&calls;axisfile=&axis;
 mcs96_device c;
 copy(rom.begin(),rom.end(),c.mem.begin()+32768);
 copy(mask.begin(),mask.end(),c.mem.begin()+8192);
 c.device_reset();
 c.mux_enabled=false;c.echo=false;c.uart_factor=16;c.f0fc_observer=native_byte;
 size_t ev=0;
 function<void(mcs96_device&)> feed=[&](mcs96_device& d){
  while(ev<tape.size()&&tape[ev].when<=d.cycles){
   const auto& x=tape[ev++];
   apply_peripheral(d,x);
   if(x.role=="ADC")inadc.line()<<dec<<++applied_adc<<';'<<x.when<<';'<<d.cycles<<';'<<x.index<<';'<<x.raw<<'\n';
  }
 };
 c.inject=[](mcs96_device& d,void* p){(*static_cast<function<void(mcs96_device&)>*>(p))(d);};
 c.context=&feed;feed(c);
 unsigned n=0;
 for(;c.cycles<STOP&&n<MAX_STEPS;++n){
   stepnum=n;
   const bool inspect_needed=active||c.PC==0x9a40||c.PC==0x9a52||c.PC==0x9a55;
   const u16 pc=c.PC;const u64 t=c.cycles;
   const States before=inspect_needed?snapshot(c):States{};
   step(c);
   if(inspect_needed)inspect(c,rom,t,n,pc,before);
   if(c.board.enabled)c.board.advance(c.cycles);
   expect(!c.resets&&!c.wd_resets&&!c.capture_drops&&!c.overwritten&&!c.overruns&&!c.collisions,
          "VM reset or input/output loss");
 }
 expect(c.cycles>=STOP&&n<MAX_STEPS&&ev==tape.size(),"bounded terminal or tape incomplete");
 expect(equal(rom.begin(),rom.end(),c.mem.begin()+32768)&&equal(mask.begin(),mask.end(),c.mem.begin()+8192),
        "original model ROM or mask changed");
 access.close();ph.close();calls.close();axis.close();inadc.close();
 ofstream out(dir/"summary.txt",ios::binary);out.exceptions(ios::failbit|ios::badbit);
 ostringstream report;
 report<<"status="<<(completed_window?"complete":"no_complete_discriminating_witness")
  <<" steps="<<n<<" terminal_tick="<<c.cycles<<" requested_tick="<<STOP
  <<" tape_events="<<ev<<'/'<<tape.size()<<" adc_input_events="<<applied_adc
  <<" complete_products="<<calls.rows<<" tracked_call="<<tracked<<" tracked_sel_tick="<<tracker_found_tick
  <<" tracked_first_step="<<candidate_scope_start<<" tracked_last_step="<<candidate_scope_end
  <<" tracked_product_step="<<mul_step<<" native_access_rows="<<access.rows<<" native_pc_rows="<<ph.rows
  <<" axis_store_rows="<<axis.rows<<" no_uart_client=1 rom_bytes_unchanged=1 mask_bytes_unchanged=1"
  <<" guest_resets="<<c.resets<<" watchdog="<<c.wd_resets<<" HSI_lost="<<c.capture_drops
  <<" HSO_overwrite="<<c.overwritten<<" overruns="<<c.overruns<<" collisions="<<c.collisions
  <<" internal_uart_bytes="<<c.output.size()<<'\n';
 out<<report.str();out.close();cout<<report.str();
 return completed_window?0:3;
}catch(const exception& e){cerr<<e.what()<<'\n';return 2;}
