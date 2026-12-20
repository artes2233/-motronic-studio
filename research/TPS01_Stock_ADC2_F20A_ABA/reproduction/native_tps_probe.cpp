// Local passive model probe for exact Bosch Motronic 405 B25 stock only.
// Never opens a port, network socket, device, diag client, or ROM for writing.
#include "core58.inc"
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <string>
namespace fs = std::filesystem;
struct Event {u64 requested; std::string kind; unsigned channel, value;};
static constexpr u64 TMIN=3900000, TMAX=6500000, END=9600000;
static std::ofstream access_log, samples_log;
static u64 step_index=0, tick0=0, seq=0, naccess=0, sample_id=0;
static bool enabled=true;
static void memory(u64 t,u16 pc,u16 addr,unsigned value,bool wr,unsigned width){
 if(!enabled||t<TMIN||t>=TMAX)return;
 if(++naccess>100000)throw std::runtime_error("observation limit");
 access_log<<++seq<<';'<<step_index<<';'<<tick0<<';'<<t<<';'<<std::hex<<pc<<';'<<addr<<std::dec<<';'
   <<(wr?'W':'R')<<';'<<width<<';'<<value<<';'<<sample_id<<'\n';
}
static void sample(u64 t,u16 p,u8 command,int selector,u16 raw){
 if(!enabled)return;
 ++sample_id;
 if(t<TMIN||t>=TMAX)return;
 samples_log<<++seq<<';'<<sample_id<<';'<<step_index<<';'<<tick0<<';'<<t<<';'<<std::hex<<p<<std::dec
    <<';'<<unsigned(command)<<';'<<selector<<';'<<raw<<'\n';
}
static std::vector<Event> read_tape(const fs::path &p){
 std::ifstream f(p);if(!f)throw std::runtime_error("open tape");
 std::vector<Event> events;std::string line;
 while(std::getline(f,line)){
  if(line.empty()||line[0]=='#')continue;
  std::replace(line.begin(),line.end(),';',' ');std::istringstream a(line);Event e{};std::string extra;
  if(!(a>>e.requested>>e.kind>>e.channel>>e.value)||(a>>extra)||e.requested>100000000
   ||(!events.empty()&&e.requested<events.back().requested)||events.size()>=60000)
      throw std::runtime_error("invalid tape row");
  const bool accepted=(e.kind=="BOARD"&&e.requested==0&&e.channel==0&&e.value==32)
   ||(e.kind=="ADC"&&e.channel<8&&e.value<1024)
   ||(e.kind=="HSI"&&e.channel<4&&e.value<2)
   ||(e.kind=="P23"&&e.channel==0&&e.value<2);
  if(!accepted)throw std::runtime_error("unsupported model event");
  events.push_back(e);
 }
 return events;
}
template<size_t N> static std::array<u8,N> read_image(const fs::path &p){
 std::ifstream f(p,std::ios::binary);if(!f)throw std::runtime_error("open image");
 std::array<u8,N> a{};f.read(reinterpret_cast<char*>(a.data()),N);
 if(!f||f.peek()!=std::ifstream::traits_type::eof())throw std::runtime_error("incorrect image length");
 return a;
}
static bool window(u16 p){
 return p==0xdae4||p==0xc319||p==0xc584||p==0xc5cc||p==0xe4bc||p==0xe4d5||p==0xe4da
    ||p==0xc42e||p==0x36a9||p==0x36b1||p==0xc56c||p==0xc199||p==0xc19e||(p>=0xc0a3&&p<=0xc111)||(p>=0xc25c&&p<=0xc2bb)||(p>=0xc2f0&&p<=0xc320);
}
int main(int argc,char** argv){try{
 if(argc!=6||(std::string(argv[5])!="observed"&&std::string(argv[5])!="plain"))
  throw std::runtime_error("use pinned Python driver");
 enabled=std::string(argv[5])=="observed";
 const auto rom=read_image<32768>(argv[1]); const auto mask=read_image<8192>(argv[2]); const auto changes=read_tape(argv[3]);
 fs::path dir(argv[4]); if(!fs::create_directory(dir))throw std::runtime_error("use new directory");
 access_log.open(dir/"cpu_access.csv");samples_log.open(dir/"adc_samples.csv");
 std::ofstream inputs(dir/"applied_adc.csv"), paths(dir/"cpu_selected_steps.csv"),state(dir/"native_signature.csv");
 if(!access_log||!samples_log||!inputs||!paths||!state)throw std::runtime_error("open outputs");
 access_log<<"seq;step;tick_before;tick_access;pc;address;kind;width_model;raw;adc_sample_seq_last\n";
 samples_log<<"seq;sample_id;step;tick_before;tick_sample;pc;command;selector;raw10\n";
 inputs<<"tape_index;requested;applied;step;channel;before;after\n";
 paths<<"step;tick_before;tick_after;requested_pc;executed_pc;next_pc;fork_flag_4006_before;cb_before;cb_after;4663_before;4663_after;455a_before;455a_after;r48_before;r48_after;r42_before;r42_after;r1a_before;r50_before;44d8_after;r20_before;r20_after;r22_before;r22_after;r49_before;r49_after;463f_before;463f_after;r6e;descriptor_word;r26_before;r26_after\n";
 state<<"step;tick;pc;ppc;timer2;adc_result;463f;cb;4663;455a;44d8;board_frames;events_applied\n";
 mcs96_device c;
 std::copy(rom.begin(),rom.end(),c.mem.begin()+0x8000);
 std::copy(mask.begin(),mask.end(),c.mem.begin()+0x2000);
 c.device_reset();c.echo=false;
 if(enabled){c.tps_passive=memory;c.adc_observer=sample;}
 size_t cursor=0;
 auto feed=[&](mcs96_device& d){
  while(cursor<changes.size()&&changes[cursor].requested<=d.cycles){
   const auto& e=changes[cursor++];
   if(e.kind=="BOARD"){if(d.board.enabled)throw std::runtime_error("board repeated");d.board.configure(e.value);}
   if(e.kind=="HSI")d.hsi_pin(e.channel,e.value);
   if(e.kind=="P23")d.external_p23=e.value;
   if(e.kind=="ADC"){
    if(enabled) inputs<<cursor<<';'<<e.requested<<';'<<d.cycles<<';'<<step_index<<';'<<e.channel<<';'
      <<d.analog[e.channel]<<';'<<e.value<<'\n';
    d.analog[e.channel]=e.value;
   }
  }
 };
 c.inject=[](mcs96_device& d,void* ptr){(*static_cast<decltype(feed)*>(ptr))(d);};c.context=&feed;feed(c);
 auto r=[&](unsigned a){return unsigned(c.mem[a]);};auto w=[&](unsigned a){return r(a)+256*r(a+1);};
 auto sigrow=[&](u64 n){
  state<<n<<';'<<c.cycles<<';'<<std::hex<<c.PC<<';'<<c.PPC<<std::dec<<';'<<c.t2count<<';'<<c.adc_result<<';'
    <<r(0x463f)<<';'<<r(0xcb)<<';'<<r(0x4663)<<';'<<w(0x455a)<<';'<<w(0x44d8)<<';'<<c.board.frames<<';'<<cursor<<'\n';
 };
 u64 n=0; unsigned path_rows=0;
 for(;c.cycles<END;){
  if(n>=800000)throw std::runtime_error("instruction limit");
  if(n%1000==0)sigrow(n);
  tick0=c.cycles;step_index=n+1;
  const u16 p=c.PC;
  const bool pick=enabled&&tick0>=TMIN&&tick0<TMAX&&window(p);
  const unsigned cb0=r(0xcb),a0=r(0x4663),p0=w(0x455a),q0=w(0x48),r0=w(0x42),d0=w(0x1a),m0=w(0x50),gate=r(0x4006),x0=w(0x20),x1=w(0x22),x2=r(0x49),x3=r(0x463f),x4=r(0x26);
  step(c);++n;
  if(c.board.enabled)c.board.advance(c.cycles);
  if(pick){
   if(++path_rows>20000)throw std::runtime_error("step observation limit");
   paths<<n<<';'<<tick0<<';'<<c.cycles<<';'<<std::hex<<p<<';'<<c.PPC<<';'<<c.PC<<std::dec
    <<';'<<gate<<';'<<cb0<<';'<<r(0xcb)<<';'<<a0<<';'<<r(0x4663)<<';'<<p0<<';'<<w(0x455a)
    <<';'<<q0<<';'<<w(0x48)<<';'<<r0<<';'<<w(0x42)<<';'<<d0<<';'<<m0<<';'<<w(0x44d8)<<';'<<x0<<';'<<w(0x20)<<';'<<x1<<';'<<w(0x22)<<';'<<x2<<';'<<r(0x49)
    <<';'<<x3<<';'<<r(0x463f)<<';'<<w(0x6e)<<';'<<(p==0xc316&&d0==0x823a?w(d0):0)<<';'<<x4<<';'<<r(0x26)<<'\n';
  }
 }
 sigrow(n);
 bool intact=std::equal(rom.begin(),rom.end(),c.mem.begin()+0x8000)&&std::equal(mask.begin(),mask.end(),c.mem.begin()+0x2000);
 if(!intact||c.resets||c.wd_resets||c.capture_drops||c.overruns||c.collisions||!c.output.empty())
  throw std::runtime_error("native invariant failed");
 std::cout<<"STOCK_ROM_MASK_BYTES_MATCH steps="<<n<<" tick="<<c.cycles<<" external_events="<<cursor<<';'<<changes.size()
  <<" hsi_lost="<<c.capture_drops<<" resets="<<c.resets<<" watchdog="<<c.wd_resets<<" outputs="<<c.output.size()
  <<" overruns="<<c.overruns<<" collisions="<<c.collisions<<" board_ack="<<c.board.acks
  <<" native_seq="<<seq<<" selected_accesses="<<naccess<<" selected_paths="<<path_rows<<'\n';
 if(!inputs.flush()||!paths.flush()||!state.flush()||!samples_log.flush()||!access_log.flush())throw std::runtime_error("output write");
 return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}}

