#include "core58.inc"
#include <array>
#include <iomanip>
#include <iostream>
#include <functional>
#include <algorithm>
#include <stdexcept>
#include <fstream>
#include <vector>
using namespace std;
constexpr unsigned N=72, DT=2000000;
constexpr u64 MAX_RETIRE=17000000;
static constexpr array<u64,N> shared_ticks={2000016ull,4000000ull,6000014ull,8000012ull,10000012ull,12000002ull,14000000ull,16000016ull,18000014ull,20000008ull,22000012ull,24000000ull,26000016ull,28000008ull,30000004ull,32000014ull,34000014ull,36000016ull,38000016ull,40000002ull,42000014ull,44000004ull,46000016ull,48000004ull,50000006ull,52000006ull,54000014ull,56000012ull,58000016ull,60000000ull,62000012ull,64000010ull,66000012ull,68000004ull,70000008ull,72000014ull,74000012ull,76000012ull,78000014ull,80000002ull,82000004ull,84000008ull,86000014ull,88000008ull,90000016ull,92000014ull,94000002ull,96000014ull,98000014ull,100000012ull,102000000ull,104000016ull,106000014ull,108000002ull,110000014ull,112000014ull,114000000ull,116000000ull,118000000ull,120000012ull,122000016ull,124000012ull,126000002ull,128000000ull,130000012ull,132000016ull,134000006ull,136000010ull,138000000ull,140000012ull,142000000ull,144000012ull};
static unsigned target_word_byte_stores=0;
static void observe_word_stores(u64,u16,u16 ea,u8,bool write){
 if(write&&(ea==0x44d8||ea==0x44d9))++target_word_byte_stores;
}
struct Input{u64 at=0;unsigned rpm_milli=0;array<unsigned,6>a{};};
static vector<u8> exact_file(const char* n,size_t sz){
 ifstream f(n,ios::binary|ios::ate);
 if(!f || f.tellg()!=streamoff(sz)) throw runtime_error("SIZE");
 vector<u8>b(sz);f.seekg(0);
 if(!f.read(reinterpret_cast<char*>(b.data()),sz))throw runtime_error("READ");
 return b;
}
static bool debug_log=true;
static unsigned uart_observed=0;
static void serial_tap(u64 t,u16 pc,u8 address,u8 val,u8 con,u16 baud,bool busy,u64 deadline){
 if(address!=0xff)return;
 if(++uart_observed>32768)throw runtime_error("GUEST_TX_LOG_LIMIT");
 cout<<"TX,"<<t<<','<<unsigned(pc)<<','<<unsigned(val)<<','<<unsigned(con)<<','<<baud<<','<<deadline<<'\n';
}
struct Crank {
 u64 next=183000,rise=0,edges=0,cam_edges=0;
 unsigned rev=0,slot=1,half=0;
 void speed(mcs96_device& d,unsigned rpm){
  if(rpm<40000){half=0;slot=1;rev=0;if(d.external_p23!=1){++cam_edges;}rise=0;d.external_p23=1;return;}
  const auto h=unsigned((4000000000ull+rpm/2)/rpm);
  if(half==0)next=d.cycles+h;
  half=h;
 }
 void advance(mcs96_device& d){
  if(!half)return;
  while(next<=d.cycles||(rise&&rise<=d.cycles)){
   if(rise&&rise<=next){d.external_p23=1;rise=0;++cam_edges;continue;}
   if(slot<=116){d.hsi_pin(1,slot%2);++edges;}
   if(slot==3&&(rev%2)){d.external_p23=0;rise=next+7500;++cam_edges;}
   if(++slot>120){slot=1;++rev;}
   next+=half;
  }
 }
};
int main(int argc,char**){
 // This worker has no command input, RX schedule, host writes to guest RAM, or process switches.
 if(argc!=1)return 2;
 try{
  auto rom=exact_file("/case/rom.bin",32768),mask=exact_file("/case/mask.bin",8192);
  ifstream in("/case/model_input.csv");
  array<Input,N> tape{};
  for(unsigned k=0;k<N;k++){
   Input& e=tape[k];
   if(!(in>>e.at>>e.rpm_milli) || e.at!=u64(k)*DT || e.rpm_milli>6800000u) throw runtime_error("INPUT_SCHEDULE");
   for(auto &v:e.a) if(!(in>>v)||v>1023)throw runtime_error("INPUT_CHANNEL");
  }
  string extra;if(in>>extra)throw runtime_error("INPUT_TAIL");
  mcs96_device c;
  copy(rom.begin(),rom.end(),c.mem.begin()+32768);
  copy(mask.begin(),mask.end(),c.mem.begin()+8192);
  c.device_reset();c.echo=false;c.mux_enabled=true;c.external_p23=1;
  c.board.configure(32);c.serial_observer=serial_tap;c.ram_observer=observe_word_stores;
  for(unsigned i=0;i<8;i++)c.analog[i]=(i+1)*111;
  Crank crank;unsigned applied=0,next_slot=0,last_board=0;u64 total=0;
  auto word=[&](unsigned a){return unsigned(c.mem[a])+256u*unsigned(c.mem[a+1]);};
  function<void(mcs96_device&)> f=[&](mcs96_device& dev){
   if(applied<N&&tape[applied].at<=dev.cycles){
    const auto& q=tape[applied];
    dev.analog[0]=q.a[0];dev.analog[2]=q.a[1];dev.analog[3]=q.a[2];
    dev.analog[6]=q.a[3];dev.mux_analog[0]=q.a[4];dev.mux_analog[1]=q.a[5];
    crank.speed(dev,q.rpm_milli);
    cout<<"APPLIED,"<<applied<<','<<q.at<<','<<dev.cycles<<','<<q.rpm_milli<<','<<crank.half;
    for(unsigned s:q.a)cout<<','<<s;
    cout<<'\n';
    ++applied;
   }
   crank.advance(dev);
  };
  c.inject=[](mcs96_device& d,void* p){(*static_cast<function<void(mcs96_device&)>*>(p))(d);};c.context=&f;
  auto snapshot=[&](unsigned k){
   cout<<"SAMPLE,"<<k<<','<<c.cycles<<','<<total<<','<<crank.edges<<','<<crank.cam_edges
       <<','<<word(0x4472)<<','<<unsigned(c.mem[0xcd])<<','<<unsigned(c.mem[0xcb])<<','<<unsigned(c.mem[0xd2])
       <<','<<unsigned(c.mem[0xae])<<','<<word(0x457c)<<','<<word(0x8c)<<','<<word(0x44d8)
       <<','<<unsigned(c.mem[0xb6])<<','<<unsigned(c.mem[0x4006])
       <<','<<c.resets<<','<<c.wd_resets<<','<<c.capture_drops<<','<<c.collisions<<','<<c.overruns<<'\n';
  };
  auto end=[&](const char* reason,int rc){
   bool same=equal(rom.begin(),rom.end(),c.mem.begin()+32768)&&equal(mask.begin(),mask.end(),c.mem.begin()+8192);
   cout<<"END,"<<reason<<','<<c.cycles<<','<<applied<<','<<total<<','<<c.resets<<','<<c.wd_resets
       <<','<<c.capture_drops<<','<<c.collisions<<','<<c.overruns<<','<<unsigned(c.reset_pc)
       <<','<<uart_observed<<','<<last_board<<','<<unsigned(same)<<endl;
   return same?rc:8;
  };
  cout<<"BEGIN,"<<c.cycles<<','<<unsigned(c.PC)<<'\n';f(c);
  unsigned obs_anchor=0;
  while(total<MAX_RETIRE&&c.cycles<u64(N)*DT){
   const auto obs_pre_tick=c.cycles;
   const auto obs_pre_w=word(0x44d8);
   target_word_byte_stores=0;
   step(c);++total;c.board.advance(c.cycles);
   if(obs_anchor<N&&c.cycles>=shared_ticks[obs_anchor]){
    const auto target=shared_ticks[obs_anchor];
    if(obs_pre_tick>target)cerr<<"CLOCK_OBSERVER_INVALID_BRACKET,"<<obs_anchor<<std::endl;
    cerr<<"CLOCK_W44D8,"<<obs_anchor<<','<<target<<','<<obs_pre_tick<<','<<c.cycles
        <<','<<obs_pre_w<<','<<word(0x44d8)<<','<<target_word_byte_stores<<','<<unsigned(c.PPC)<<'\n';
    ++obs_anchor;
   }
   const unsigned nf=c.board.frames+c.board.stream;
   if(nf!=last_board){
    if(nf!=last_board+1||nf>32768||(c.board.size!=5&&c.board.size!=9))return end("BOARD_TRACE_LOSS",7);
    last_board=nf;
    cout<<"BOARD,"<<c.board.stamp<<','<<c.board.size<<',';
    for(unsigned i=0;i<c.board.size;i++)cout<<hex<<setw(2)<<setfill('0')<<unsigned(c.board.complete[i]);
    cout<<dec<<'\n';
   }
   if(c.resets||c.wd_resets||c.capture_drops||c.overruns||c.collisions)
    return end(c.wd_resets?"WATCHDOG":c.resets?"SOFTWARE_RESET":"MODEL_IO_FAULT",3);
   if(next_slot<N&&c.cycles>=u64(next_slot+1)*DT){snapshot(next_slot);++next_slot;}
  }
  if(total>=MAX_RETIRE)return end("INSTRUCTION_LIMIT",6);
  if(applied!=N||next_slot!=N||c.cycles>u64(N)*DT+512)return end("INPUT_PREFIX",6);
  cerr<<"CLOCK_OBSERVER_COVERAGE,"<<obs_anchor<<','<<c.cycles<<'\n';
  return end("COMPLETE_SCHEDULE",0);
 }catch(const std::exception& e){cerr<<"WORKER_ERROR,"<<e.what()<<endl;return 2;}
}
