#include "core58.inc"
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
 if(a==7){assert(!busy&&(con&3)==1);frame={t,16ull*((baud&32767)+1),0,val,true};}
 if(a==0x11 && busy && frame.valid && (con&3)!=(val&3)){assert((con&3)==1&&(val&3)==3);frame.cut=t;}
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
  const bool allowed=(b=="BOARD"&&!id&&t==0&&v==32)
    ||(b=="ADC"&&t==0&&id<8&&v<1024)
    ||(b=="MUX"&&t==0&&id<2&&v<1024)
    ||((b=="STOPPED_BOOT"||b=="PHASE_CLOCK_REFERENCE"||b=="PHASE_STUDY_AFTER_BOOT")&&t==0&&!id&&v==1)
    ||(b=="BUS"&&id==24640&&t<=16000000&&v<=1);
  if(!allowed)throw runtime_error("unexpected fixed wake/boot input");
  r.push_back({t,b,id,v});
 }return r;
}
static void apply_event(mcs96_device& c,const Change& e){
 if(e.kind=="BOARD"){ if(c.board.enabled)throw runtime_error("BOARD twice"); c.board.configure(e.v); }
 else if(e.kind=="ADC")c.analog[e.id]=e.v;
 else if(e.kind=="MUX")c.mux_analog[e.id]=e.v;
 else if(e.kind=="BUS")c.input_bus[0x40]=e.v+1;  // fixed digital model wake only
}
struct PlantStep {
 u64 t=0; unsigned slot=0, rpm1000=0; unsigned raw[6]{};
 bool pending=false, phase_present=true;
};
struct ModelCrank {
 u64 next=183000,rise=0,events=0; unsigned rev=0,slot=1,half=3000;bool phase_present=true,reference_phase_clock=false,relative_phase_active=false,phase_group_alt=false;
 unsigned max_capture_fifo=0,max_hold=0,max_delayed_extra=0;
 void observe(mcs96_device const& d){
  max_capture_fifo=std::max(max_capture_fifo,unsigned(d.captures.size()));
  max_hold=std::max(max_hold,unsigned(d.hsi_valid));
  max_delayed_extra=std::max(max_delayed_extra,unsigned(d.extra_hsi));
 }
 void set(mcs96_device& d,unsigned rpm){
  if(reference_phase_clock)return;
  if(rpm<40000){half=0;slot=1;rev=0;rise=0;d.external_p23=1;return;}
  const auto new_half=unsigned((4000000000ull+rpm/2)/rpm);
  if(half==0)next=d.cycles+new_half;
  half=new_half;
 }
 void advance(mcs96_device& d){
  if(!half)return;
  while(next<=d.cycles||(rise&&rise<=d.cycles)){
   if(rise&&rise<=next){ d.external_p23=1;rise=0;continue; }
   if(slot<=116){ observe(d);d.hsi_pin(1,slot%2);observe(d);++events; }
   if(phase_present&&slot==(phase_group_alt?43u:3u)&&(rev%2)){ d.external_p23=0;rise=next+(phase_group_alt?5000u:7500u); }
   if(++slot>120){slot=1;++rev;}
   next+=half;
  }
 }
};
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
int main(int argc,char** argv){
 if(argc!=3)return 1;
 const std::string factors(argv[2]);
 if(factors.size()!=3||factors.find_first_not_of("01")!=std::string::npos)return 1;
 const u64 start_choice=factors[0]=='1'?121500:183000;
 const unsigned half_choice=factors[1]=='1'?1500:3000;
 const bool p23_choice=factors[2]=='1';
 mcs96_device c;
 auto rom=readfile("7951.bin"),mask=readfile("mask.bin");
 if(rom.size()!=32768||mask.size()!=8192)return 2;
 copy(rom.begin(),rom.end(),c.mem.begin()+32768);
 copy(mask.begin(),mask.end(),c.mem.begin()+8192);
 c.device_reset();c.echo=false;c.serial_observer=serial_record;c.mux_enabled=true;c.external_p23=1;
 ModelCrank crank; PlantStep plant; unsigned plant_count=0;
 const bool synthetic_dynamic_crank=true;
 IdealRx irx;size_t ev=0;
 auto changes=scenario(argv[1]);bool phase_study_after_boot=false;
 for(const auto& x:changes){
  if(x.kind=="STOPPED_BOOT")crank.half=0;
  if(x.kind=="PHASE_CLOCK_REFERENCE"){crank.reference_phase_clock=true;crank.half=half_choice;crank.next=start_choice;crank.phase_group_alt=p23_choice;}
  if(x.kind=="PHASE_STUDY_AFTER_BOOT")phase_study_after_boot=true;
 }
 if(!crank.reference_phase_clock||phase_study_after_boot)return 9;
 std::cerr<<"FACTOR,"<<factors<<','<<start_choice<<','<<half_choice<<','<<(p23_choice?43:3)<<','<<(p23_choice?5000:7500)<<'\n';
 std::function<void(mcs96_device&)> feed=[&](mcs96_device& dev){
   while(ev<changes.size()&&changes[ev].t<=dev.cycles)apply_event(dev,changes[ev++]);
   if(plant.pending&&plant.t<=dev.cycles){
    dev.analog[0]=plant.raw[0]; dev.analog[2]=plant.raw[1]; dev.analog[3]=plant.raw[2];
    dev.analog[6]=plant.raw[3]; dev.mux_analog[0]=plant.raw[4]; dev.mux_analog[1]=plant.raw[5];
    if(synthetic_dynamic_crank)crank.set(dev,plant.rpm1000);
    if(phase_study_after_boot)crank.relative_phase_active=true;
    if(crank.phase_present&&!plant.phase_present){dev.external_p23=1;crank.rise=0;}
    crank.phase_present=plant.phase_present;
    std::cerr<<"PLANT_APPLIED,"<<plant.slot<<','<<plant.t<<','<<dev.cycles<<','<<plant.rpm1000<<','<<crank.half<<','<<unsigned(crank.phase_present)<<','<<unsigned(crank.reference_phase_clock);
    for(unsigned u:plant.raw)std::cerr<<','<<u;
    std::cerr<<'\n'; plant.pending=false;
   }
   crank.advance(dev);
   irx.advance(dev);
 };
 c.inject=[](mcs96_device& d,void* p){(*static_cast<std::function<void(mcs96_device&)>*>(p))(d);};
 c.context=&feed;feed(c);
 u64 steps=0,ca24=0,c637_inhibit=0,e40b=0,p23l=0,p23h=0,phase_set=0,phase_clear=0,phase_reads=0;
 int active_slot=-1;
 auto report_cpu=[&](){
   std::cerr<<"CPU_WINDOW,"<<active_slot<<','<<c.cycles<<','<<steps<<','<<ca24<<','<<c637_inhibit<<','<<e40b
      <<','<<p23l<<','<<p23h<<','<<phase_set<<','<<phase_clear<<','<<phase_reads<<','<<unsigned((c.mem[0xa8]>>6)&1)
      <<','<<c.resets<<','<<c.wd_resets<<','<<c.capture_drops<<','<<c.overruns<<','<<c.collisions<<'\n';
   steps=ca24=c637_inhibit=e40b=p23l=p23h=phase_set=phase_clear=phase_reads=0;
 };
 struct Witness {u64 t0,t1;u16 pc0,actual,next;unsigned q0,q1,h,p,drops,reset_latch;int named_compare_operand;};
 constexpr unsigned NW=24; std::array<Witness,NW> trace{};u64 traced=0;
 auto report_hsi=[&](){
   std::cerr<<"HSI_OVERVIEW,"<<crank.max_capture_fifo<<','<<crank.max_hold<<','<<crank.max_delayed_extra
     <<','<<c.capture_drops<<','<<c.short_hsi<<','<<crank.events<<'\n';
 };
 auto report_reset_witness=[&](){
   for(u64 k=traced>NW?traced-NW:0;k<traced;k++){
    const auto& w=trace[k%NW];
    std::cerr<<"RST_PATH,"<<k<<','<<w.t0<<','<<w.t1<<','<<w.pc0<<','<<w.actual<<','<<w.next
     <<','<<w.q0<<','<<w.q1<<','<<w.h<<','<<w.p<<','<<w.drops<<','<<w.reset_latch<<','<<w.named_compare_operand<<'\n';
   }
 };
 bool close_seen=false;u64 last=0,close_at=0;
 for(unsigned i=0;i<25000000&&c.cycles<265000000;i++){
  auto pc=c.PC;
  const bool was_pending=plant.pending;
  const u64 t0=c.cycles;const unsigned q0=c.captures.size(),r0=c.resets;
  // Fixed read-only operand for the exact stock CMPB in this investigation.
  const int bdf3_operand=pc==0xbdf3?int(c.mem[0x1c]):-1;
  crank.observe(c);
  step(c);
  crank.observe(c);
  // device_reset overwrites PPC with the reset vector; the core's reset_pc latch preserves the executed RST address.
  const bool recorded_rst=c.resets>r0;const u16 actual=recorded_rst?c.reset_pc:c.PPC;
  trace[traced++%NW]=Witness{t0,c.cycles,pc,actual,c.PC,q0,unsigned(c.captures.size()),unsigned(c.hsi_valid),
     unsigned(c.external_p23),c.capture_drops,unsigned(recorded_rst),actual==0xbdf3?bdf3_operand:-1};
  if(was_pending&&!plant.pending){report_cpu();active_slot=int(plant.slot);}
  ++steps;
  if(c.PPC==0xca24)++ca24;
  if(c.PPC==0xc637&&c.PC==0xc651)++c637_inhibit;
  if(c.PPC==0xe40b)++e40b;
  if(c.PPC==0xe1c2&&c.PC==0xe1c5)++p23l;
  if(c.PPC==0xe1c2&&c.PC==0xe1de)++p23h;
  if(c.PPC==0xe1cd)++phase_set;
  if(c.PPC==0x9266)++phase_clear;
  if(c.PPC==0x9235)++phase_reads;
  c.board.advance(c.cycles);
  if(c.resets||c.wd_resets||c.capture_drops||c.overruns||c.collisions){report_cpu();report_hsi();report_reset_witness();cerr<<"VM_FAULT,"<<c.cycles<<","<<c.reset_pc<<","<<c.resets<<","<<c.wd_resets<<","<<c.capture_drops<<","<<c.overruns<<","<<c.collisions<<endl;return 3;}
  if(close_at&&pc==0x26ad)close_seen=true;
  if(close_seen&&pc==0x26b0&&irx.next==irx.q.size()&&!plant.pending){
   if(!equal(rom.begin(),rom.end(),c.mem.begin()+32768)||!equal(mask.begin(),mask.end(),c.mem.begin()+8192))return 8;
   report_cpu();report_hsi();
   std::cerr<<"MODEL_END,"<<plant_count<<','<<crank.events<<",ROM_UNCHANGED,MASK_UNCHANGED\n";
   cout<<"CLOSED "<<c.cycles<<endl;return 0;
  }
  if(frame.valid&&frame.start!=last&&c.cycles>=frame.start+10*frame.bit){
   last=frame.start;
   cout<<c.cycles<<" "<<decode8(frame)<<endl;
   int val,delay,finish; unsigned have=0;
   if(!(cin>>val>>delay>>finish>>have)||have>1||(finish!=0&&finish!=1)||val< -1)return 4;
   if(have){
    if(plant.pending||plant_count>=120||(val!=4&&val!=6)||finish||delay<=320000)return 7;
    plant.slot=plant_count++; plant.t=c.cycles+delay-320000;
    if(!(cin>>plant.rpm1000)||plant.rpm1000>6800000)return 7;
    for(unsigned &u:plant.raw)if(!(cin>>u)||u>1023)return 7;
    unsigned ph=1;if(!(cin>>ph)||ph>1)return 7;plant.phase_present=ph!=0;
    plant.pending=true;
   }
   if(val>=0){
    if(val>255||(delay<3200||delay>2000000))return 5;
    irx.schedule(c.cycles+delay,val,false);
    if(finish)close_at=c.cycles;
   }
  }
 }
 report_hsi();report_reset_witness();cerr<<"Time limit: "<<c.cycles<<" applied="<<plant_count<<endl;return 6;
}
