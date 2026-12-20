#include "core58.inc"
#include <functional>
#include <filesystem>
#include <sstream>
#include <iostream>
#include <iomanip>
#include <set>
#include <deque>
#include <bitset>
#include <array>
namespace fs=std::filesystem;
using namespace std;
static bool idle_after_abort=true;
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
struct ModelCrank {
 u64 next=183000,rise=0,events=0; unsigned rev=0,slot=1,half=3000;bool phase_present=true,reference_phase_clock=false,relative_phase_active=false;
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
   if(slot<=116){ d.hsi_pin(1,slot%2);++events; }
   if(phase_present&&slot==((reference_phase_clock||relative_phase_active)?43u:3u)&&(rev%2)){ d.external_p23=0;rise=next+(reference_phase_clock?5000u:relative_phase_active?(half*10u+1u)/3u:7500u); }
   if(++slot>120){slot=1;++rev;}
   next+=half;
  }
 }
};
struct WA{u64 tick;unsigned level;};
struct PS{u64 tick;unsigned rpm;array<unsigned,6> raw;};
struct WX{int response,client;u64 delay,absolute;};
static constexpr array<unsigned,8> initial_adc={{400,222,333,444,555,666,777,888}};
static constexpr array<WA,11> wake_ledger={{{0,1},{80068182,0},{81668182,0},{83268182,0},{84868182,0},{86468182,0},{88068182,1},{89668182,0},{91268182,0},{92868182,0},{94468182,1}}};
static constexpr array<PS,2> plant_ledger={{{99680000,834681,{105,0,812,174,728,240}},{101680000,823462,{111,0,821,115,728,240}}}};
static constexpr array<WX,42> wire_ledger={{{85,-1,0,0},{0,-1,0,0},{129,126,3200,0},{13,242,3200,0},{1,254,3200,0},{246,9,3200,0},{53,202,3200,0},{48,207,3200,0},{52,203,3200,0},{48,207,3200,0},{48,207,3200,0},{50,205,3200,0},{49,206,3200,0},{54,201,3200,0},{50,205,3200,0},{48,207,3200,0},{3,6,0,100000000},{249,2,3200,0},{253,1,3200,0},{254,2,3200,0},{253,0,3200,0},{255,205,3200,0},{50,3,3200,0},{5,250,3200,0},{3,252,3200,0},{254,1,3200,0},{20,235,3200,0},{10,245,3200,0},{3,4,0,102000000},{251,4,3200,0},{251,8,3200,0},{247,8,3200,0},{247,3,3200,0},{5,250,3200,0},{5,250,3200,0},{251,4,3200,0},{0,255,3200,0},{240,15,3200,0},{3,3,0,104000000},{252,6,3200,0},{249,6,3200,0},{249,3,3200,0}}};

static unsigned store_count=0;
static bool uart_model_error=false;
static void readonly_serial(u64 t,u16 pc,u8 address,u8 value,u8 con,u16 baud,bool busy,u64 deadline){
 if(address==7){
  if(busy||(con&3)!=1||store_count>=42){uart_model_error=true;return;}
  frame={t,16ull*((baud&32767)+1),0,value,true};
  std::cout<<"SBUF_STORE,"<<store_count++<<','<<t<<','<<unsigned(pc)<<','<<unsigned(value)<<','<<frame.bit<<'\n';
 }
 if(address==0x11&&busy&&frame.valid&&(con&3)!=(value&3)){
  if((con&3)!=1||(value&3)!=3){uart_model_error=true;return;}
  frame.cut=t;
 }
}
struct ClientOnlyModel{
 struct Packet{u64 start;u8 byte;};
 array<Packet,40> record{};
 unsigned issued=0,completed=0,pos=0,received=0,drops=0,mode=0;
 bool drop=false,rb=false;
 u8 accum=0;
 static constexpr u64 bit=320;
 bool schedule(u64 t,u8 v){
  if(issued>=record.size()||(issued>0&&t<record[issued-1].start+11*bit))return false;
  record[issued]={t,v};cout<<"VIRTUAL_RX_SCHEDULE,"<<issued<<','<<t<<','<<unsigned(v)<<'\n';++issued;
  return true;
 }
 static bool level(const Packet& p,u64 t){
  if(t<p.start)return true;
  const auto i=(t-p.start)/bit;
  if(i==0||i==9)return false;
  if(i<=8)return (p.byte>>(i-1))&1;
  return true;
 }
 void advance(mcs96_device& d){
  while(completed<issued){
   const auto& p=record[completed];
   const u64 at=p.start+pos*bit+(pos==0?0:bit/2);
   if(d.cycles<at)return;
   if(pos==0){mode=d.con&3;drop=!(d.con&8)||mode!=3;accum=0;rb=false;}
   else if((d.con&3)!=mode||!(d.con&8))drop=true;
   if(pos>=1&&pos<=8)accum|=level(p,at)<<(pos-1);
   if(pos==9){
    rb=level(p,at);
    if(!drop){d.receive9(accum,rb);++received;
     cout<<"VIRTUAL_RX_DELIVERED,"<<completed<<','<<d.cycles<<','<<unsigned(accum)<<','<<unsigned(rb)<<'\n';}
   }
   if(pos==10){
    if(drop)++drops;
    cout<<"VIRTUAL_RX_STOP,"<<completed<<','<<d.cycles<<','<<unsigned(drop)<<','<<unsigned(level(p,at))<<'\n';
    ++completed;pos=0;
   }else ++pos;
  }
 }
};
static vector<u8> onlyfile(const char* basename,size_t expected){
 std::ifstream f(basename,std::ios::binary|std::ios::ate);
 if(!f||f.tellg()!=std::streamoff(expected))throw runtime_error("EXACT_PROFILE_SIZE");
 vector<u8> v(expected);f.seekg(0);
 if(!f.read(reinterpret_cast<char*>(v.data()),v.size()))throw runtime_error("EXACT_PROFILE_BYTES");
 return v;
}
int main(int argc,char**){
 if(argc!=1)return 2;
 auto rom=onlyfile("/case/rom.bin",32768),mask=onlyfile("/case/mask.bin",8192);
 mcs96_device c;
 copy(rom.begin(),rom.end(),c.mem.begin()+32768);
 copy(mask.begin(),mask.end(),c.mem.begin()+8192);
 c.device_reset();c.echo=false;c.serial_observer=readonly_serial;c.mux_enabled=true;c.external_p23=1;
 c.board.configure(32);
 for(unsigned n=0;n<initial_adc.size();++n)c.analog[n]=initial_adc[n];
 ModelCrank crank; ClientOnlyModel irx;
 unsigned wake=0,plant=0,wire_step=0;
 bool close_sent=false,close_entered=false;
 u64 retired=0,last_store=0;
 auto end=[&](const char* reason,int rc){
  const bool immutable=equal(rom.begin(),rom.end(),c.mem.begin()+32768)&&equal(mask.begin(),mask.end(),c.mem.begin()+8192);
  cout<<"END,"<<reason<<','<<c.cycles<<','<<retired<<','<<wake<<','<<plant<<','<<wire_step<<','
      <<store_count<<','<<irx.issued<<','<<irx.received<<','<<irx.completed<<','<<irx.drops<<','
      <<c.resets<<','<<c.wd_resets<<','<<c.capture_drops<<','<<c.overruns<<','<<c.collisions<<','<<unsigned(immutable)<<endl;
  return immutable?rc:8;
 };
 std::function<void(mcs96_device&)> feed=[&](mcs96_device& d){
  while(wake<wake_ledger.size()&&wake_ledger[wake].tick<=d.cycles){
   const auto e=wake_ledger[wake];d.input_bus[0x40]=e.level+1;
   cout<<"WAKE_APPLIED,"<<wake<<','<<e.tick<<','<<d.cycles<<','<<e.level<<'\n';++wake;
  }
  while(plant<plant_ledger.size()&&plant_ledger[plant].tick<=d.cycles){
   const auto e=plant_ledger[plant];
   d.analog[0]=e.raw[0];d.analog[2]=e.raw[1];d.analog[3]=e.raw[2];d.analog[6]=e.raw[3];
   d.mux_analog[0]=e.raw[4];d.mux_analog[1]=e.raw[5];crank.set(d,e.rpm);
   crank.relative_phase_active=true;crank.phase_present=true;
   cout<<"PLANT_APPLIED,"<<plant<<','<<e.tick<<','<<d.cycles<<','<<e.rpm<<','<<crank.half<<",1,0";
   for(auto x:e.raw)cout<<','<<x;cout<<'\n';++plant;
  }
  crank.advance(d);
  irx.advance(d);
 };
 c.inject=[](mcs96_device& d,void* p){(*static_cast<std::function<void(mcs96_device&)>*>(p))(d);};
 c.context=&feed;
 cout<<"BEGIN,0,"<<unsigned(c.PC)<<'\n';feed(c);
 for(;retired<25000000&&c.cycles<108000000;){
  step(c);++retired;c.board.advance(c.cycles);
  if(c.resets||c.wd_resets||c.capture_drops||c.overruns||c.collisions||irx.drops)return end("NATIVE_VM_FAULT",3);
  if(uart_model_error)return end("UNEXPECTED_VIRTUAL_UART_MODE_OR_OUTPUT",6);
  if(close_sent&&c.PPC==0x26ad&&!close_entered){
   close_entered=true;
   cout<<"NATIVE_CLOSE_PC,"<<c.cycles<<','<<unsigned(c.PPC)<<'\n';
  }
  if(close_entered&&c.PPC==0x26b0&&irx.completed==40&&irx.received==40&&plant==2&&wire_step==42){
   cout<<"NATIVE_CLOSE_PC,"<<c.cycles<<','<<unsigned(c.PPC)<<'\n';
   return end("NATIVE_CLOSED",0);
  }
  if(frame.valid&&frame.start!=last_store&&c.cycles>=frame.start+10*frame.bit){
   last_store=frame.start;
   const auto response=decode8(frame);
   if(wire_step>=wire_ledger.size()||wake!=wake_ledger.size()||response!=wire_ledger[wire_step].response){
    cout<<"FENCED_AT_GUEST_BYTE,"<<wire_step<<','<<c.cycles<<','<<response<<'\n';
    return end("NOT_EXPECTED_STANDARD_EXCHANGE",6);
   }
   const auto e=wire_ledger[wire_step];
   u64 delay=e.delay;
   if(e.absolute){
    if(e.absolute<c.cycles+3200||e.absolute>c.cycles+2000000)return end("SCHEDULED_READ_WINDOW_MISSED",6);
    delay=e.absolute-c.cycles;
   }
   cout<<"WIRE,"<<wire_step<<','<<c.cycles<<','<<response<<','<<e.client<<','<<delay<<'\n';
   if(e.client>=0){
    if(delay<3200||delay>2000000||!irx.schedule(c.cycles+delay,u8(e.client)))return end("SEALED_CLIENT_SCHEDULE_REFUSED",6);
    if(wire_step+1==wire_ledger.size())close_sent=true;
   }
   ++wire_step;
  }
 }
 return end("STANDARD_EXCHANGE_NOT_COMPLETED_WITHIN_LIMIT",6);
}

