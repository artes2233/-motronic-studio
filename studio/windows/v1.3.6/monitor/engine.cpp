#if defined(MOTRONIC_PASSIVE_IO_TRACE) && (defined(PIPE_TEST) || defined(INDEX_TEST))
#error Passive trace requires a standalone native VM
#endif
#ifdef MOTRONIC_PASSIVE_IO_WINDOW
#if defined(PIPE_TEST) || defined(INDEX_TEST)
#error Actuator receipts require a standalone native VM
#endif
#include "logical_io_window.inc"
static LogicalIoWindow logical_io;
#endif
#include "core58.inc"
#ifdef MOTRONIC_IAC_TRACE
#if defined(PIPE_TEST) || defined(INDEX_TEST)
#error IAC trace requires a standalone native VM
#endif
#include "iac_window.h"
#endif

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
#ifndef MOTRONIC_MODEL_HZ
#define MOTRONIC_MODEL_HZ 8000000ull
#endif
constexpr u64 MODEL_HZ=MOTRONIC_MODEL_HZ;
static_assert(MODEL_HZ==8000000ull || MODEL_HZ==12000000ull,"Use a supported VM clock");
constexpr u64 SLOT_TICKS=MODEL_HZ/25;
constexpr u64 scale8(u64 ticks){return ticks*MODEL_HZ/8000000ull;}
constexpr unsigned half_period(unsigned rpm_milli) {
 return unsigned((MODEL_HZ*500ull+rpm_milli/2)/rpm_milli);
}
static_assert(half_period(6000000)==(MODEL_HZ==8000000ull?667u:1000u));
static_assert(SLOT_TICKS*25==MODEL_HZ);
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
// Calibrated VM compatibility mode: the guest's Timer1 scale stays at the
// stock reference. The crank keeps fractional tooth phase across 40 ms updates.
#if defined(MOTRONIC_B25_COMPAT)
static_assert(MODEL_HZ==12000000ull,"B25 compatibility mode requires a 12 MHz host");
struct ModelCrank {
 static constexpr u64 unit=1ull<<20;
 std::deque<std::pair<u64,unsigned>> edges;
 u64 next=0,rise=0,events=0,half=0;
 unsigned rev=0,slot=1;
 bool phase_present=true;
 void set(mcs96_device& d,unsigned rpm){
  if(rpm<40000){half=0;slot=1;rev=0;next=rise=0;d.external_p23=1;return;}
  const u64 updated=(MODEL_HZ*500ull*unit+rpm/2)/rpm,now=d.cycles*unit;
  if(!half)next=now+updated;
  else if(next>now&&updated!=half){
   // Rescale only the untravelled fraction of this tooth when a new shaft velocity applies.
   next=now+u64((static_cast<unsigned __int128>(next-now)*updated+half/2)/half);
  }
  half=updated;
 }
 void advance(mcs96_device& d){
  if(!half)return;
  while(next<=d.cycles*unit||(rise&&rise<=d.cycles*unit)){
   if(rise&&rise<=next){ d.external_p23=1;rise=0;continue; }
   if(slot<=116){ d.hsi_pin(1,slot%2);++events;edges.emplace_back(d.cycles,slot%2);if(edges.size()>126)edges.pop_front(); }
   if(phase_present&&slot==3&&(rev%2)){ d.external_p23=0;rise=next+scale8(7500)*unit; }
   if(++slot>120){slot=1;++rev;}
   next+=half;
  }
 }
};
#else
struct ModelCrank {
 std::deque<std::pair<u64,unsigned>> edges; u64 next=scale8(183000),rise=0,events=0; unsigned rev=0,slot=1,half=scale8(3000);bool phase_present=true,reference_phase_clock=false,relative_phase_active=false;
 void set(mcs96_device& d,unsigned rpm){
  if(reference_phase_clock)return;
  if(rpm<40000){half=0;slot=1;rev=0;rise=0;d.external_p23=1;return;}
  const auto new_half=half_period(rpm);
  if(half==0)next=d.cycles+new_half;
  half=new_half;
 }
 void advance(mcs96_device& d){
  if(!half)return;
  while(next<=d.cycles||(rise&&rise<=d.cycles)){
   if(rise&&rise<=next){ d.external_p23=1;rise=0;continue; }
   if(slot<=116){ d.hsi_pin(1,slot%2);++events;edges.emplace_back(d.cycles,slot%2);if(edges.size()>126)edges.pop_front(); }
   if(phase_present&&slot==((reference_phase_clock||relative_phase_active)?43u:3u)&&(rev%2)){ d.external_p23=0;rise=next+(reference_phase_clock?scale8(5000):relative_phase_active?(half*10u+1u)/3u:scale8(7500)); }
   if(++slot>120){slot=1;++rev;}
   next+=half;
  }
 }
};
#endif
// Operand reads only. CPU instruction fetch uses read_pc directly.
// Group by map, preserving the last actual byte event in each 40 ms span.
struct Range { unsigned begin,end; };
static constexpr Range ranges[]={
#include "ranges.inc"
};
static_assert(sizeof(ranges)/sizeof(Range)==99);
struct Event {u64 tick; unsigned count,pc,address,value;};
static Event seen[100]{};
static unsigned char owner[65536]{};
static void record(u64 t,u16 pc,u16 addr,u8 value){
 const auto k=owner[addr];
 if(k)seen[k]={t,seen[k].count+1,pc,addr,value};
}
static void build_index(){
 unsigned n=0;
 for(unsigned k=1;k<=99;++k){
  auto r=ranges[k-1];
  if(r.begin>=r.end||r.begin<0xeefc||r.end>0xf8ce)throw runtime_error("range");
  for(auto a=r.begin;a<r.end;++a){
   if(owner[a])throw runtime_error("overlap");
   owner[a]=k;++n;
  }
 }
 if(n!=1565)throw runtime_error("index");
}
#ifdef INDEX_TEST
int main(){
 build_index();
 mcs96_device c;c.data_read=record;
 unsigned reads=0;
 for(unsigned i=1;i<=99;i++){
  auto r=ranges[i-1];c.PC=r.begin;
  while(c.PC<r.end)c.read_pc();
  assert(!seen[i].count);
  for(auto a=r.begin;a<r.end;a++){c.mem[a]=u8(a);c.PPC=0x3456;c.cycles++;c.any_r8(a);reads++;
   assert(seen[i].address==a&&seen[i].tick==c.cycles&&seen[i].pc==0x3456&&seen[i].value==u8(a));}
  assert(seen[i].count==r.end-r.begin);
 }
 for(unsigned a=0xeefc;a<0xf8ce;a++)if(!owner[a])c.any_r8(a);
 unsigned n=0;for(auto e:seen)n+=e.count;
 assert(reads==1565&&n==reads);
 auto a=ranges[0].begin+1;c.any_r16(a);assert(seen[1].count==ranges[0].end-ranges[0].begin+2);
 cout<<"INDEX_OK maps=99 cells=1565 header_hits=0 fetch_hits=0 word_bytes=2"<<endl;
}
#else
int main(int argc,char** argv){
 if(argc!=2)return 1;
 build_index();
 mcs96_device c;
 ModelCrank crank;crank.half=0;
#ifdef STUDIO2_RELATIVE_PHASE
 // Match the already tested relative P23 waveform of the B25 model host.
 crank.relative_phase_active=true;
#endif
#ifndef PIPE_TEST
 const auto rom=readfile("7951.bin"),mask=readfile("mask.bin");
 if(rom.size()!=32768||mask.size()!=8192)return 2;
 copy(rom.begin(),rom.end(),c.mem.begin()+32768);
 copy(mask.begin(),mask.end(),c.mem.begin()+8192);
 c.device_reset();c.echo=false;c.mux_enabled=true;c.external_p23=1;
 for(auto &e:scenario(argv[1])){if(e.t|| (e.kind=="BUS"&&e.v!=1))return 7;apply_event(c,e);}
 c.inject=[](mcs96_device& d,void* p){static_cast<ModelCrank*>(p)->advance(d);};
 c.context=&crank;
#else
 // Test build consumes a read-only reference table. No CPU execution or boot.
 auto reference=readfile("7951.bin");if(reference.size()!=32768)return 2;
 copy(reference.begin(),reference.end(),c.mem.begin()+32768);
#endif
#ifdef MOTRONIC_IAC_TRACE
 iac_trace::Window iac;
 c.hso23_context=&iac;
 c.hso23_observer=[](u64 at,u8 old,u8 now,unsigned source,void *context){
  static_cast<iac_trace::Window*>(context)->observe(at,old,now,source);
 };
#endif
 u64 steps=0;
 for(u64 slot=0;;++slot){
  unsigned action,rpm,v[6]{};
  if(!(cin>>action>>rpm)||action>1||rpm>6800000)return 4;
  for(unsigned& x:v)if(!(cin>>x)||x>1023)return 4;
  if(!action){
#ifndef PIPE_TEST
   if(!equal(rom.begin(),rom.end(),c.mem.begin()+32768)||!equal(mask.begin(),mask.end(),c.mem.begin()+8192))return 5;
#endif
   cout<<"OFF "<<slot<<" "<<c.cycles<<endl;return 0;
  }
  c.analog[0]=v[0];c.analog[2]=v[1];c.analog[3]=v[2];c.analog[6]=v[3];
#ifdef MOTRONIC_PASSIVE_IO_WINDOW
  logical_io.begin(c.cycles);
#endif
  c.mux_analog[0]=v[4];c.mux_analog[1]=v[5];crank.set(c,rpm);
  const u64 start=c.cycles,until=(slot+1)*SLOT_TICKS;
  c.data_read=(slot>=25&&rpm>=40000)?record:nullptr;
#ifdef MOTRONIC_IAC_TRACE
  iac.begin(start,c.ios0);
#endif
#ifndef PIPE_TEST
  const auto max_steps=steps+scale8(180000);
  while(c.cycles<until){
   if(++steps>max_steps)return 6;
   step(c);c.board.advance(c.cycles);
   if(c.resets||c.wd_resets||c.capture_drops||c.overruns||c.collisions){std::cerr<<"VM_FAULT cycle="<<c.cycles<<" pc=0x"<<std::hex<<c.reset_pc<<std::dec<<" reset="<<c.resets<<" watchdog="<<c.wd_resets<<" drops="<<c.capture_drops<<" overruns="<<c.overruns<<" collisions="<<c.collisions<<'\n';return 3;}
  }
  c.output.clear();c.output9.clear();
#else
  for(unsigned i=0;i<4;i++){
   auto r=ranges[(slot/30+i)%99];c.PPC=0x3456;c.cycles+=10;
   c.any_r8(r.begin+slot%(r.end-r.begin));
  }
  c.mem[0xcd]=u8(rpm/40000);c.mem[0xd2]=v[0]&255;
  steps+=scale8(22000);c.cycles=until;
#endif
#ifdef MOTRONIC_IAC_TRACE
  if(!iac.finish(c.cycles,c.ios0)){cerr<<"INVALID_IAC_WINDOW slot="<<slot<<'\n';return 8;}
  cout<<"J1 "<<slot<<" "<<start<<" "<<c.cycles;
  for(const auto &ch:iac.channels)
   cout<<" "<<ch.initial<<" "<<ch.final<<" "<<ch.high<<" "<<ch.rises[0]<<" "<<ch.falls[0]<<" "<<ch.rises[1]<<" "<<ch.falls[1];
  cout<<'\n';
#endif
  unsigned count=0;
  for(unsigned i=1;i<=99;i++)if(seen[i].count){
   auto e=seen[i];++count;
   cout<<"H "<<i<<" "<<e.count<<" "<<e.tick<<" "<<e.pc<<" "<<e.address<<" "<<e.value<<"\n";
   seen[i]={};
  }
#ifdef MOTRONIC_PASSIVE_IO_WINDOW
  if(!logical_io.emit(stdout,slot,c.cycles)){
   cerr<<"INVALID_LOGICAL_IO_WINDOW slot="<<slot<<'\n';return 8;
  }
#endif
  cout<<"S "<<slot<<" "<<start<<" "<<c.cycles<<" "<<steps<<" "<<rpm<<" "<<count;
  for(auto a:{0xcd,0xd2,0xd4,0xae,0x44d8,0x44d9,0x44e2,0x44e3})cout<<" "<<unsigned(c.mem[a]);
  cout<<endl;
 }
}
#endif
