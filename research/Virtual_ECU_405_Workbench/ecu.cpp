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
 (void)pc;
 (void)deadline;
 if(a==7){assert(!busy&&(con&3)==1);frame={t,16ull*((baud&32767)+1),0,val,true};}
 if(a==0x11 && busy && frame.valid && (con&3)!=(val&3)){assert((con&3)==1&&(val&3)==3);frame.cut=t;}
}
static vector<u8> readfile(fs::path p){
 ifstream in(p,ios::binary|ios::ate);
 if(!in||in.tellg()<0||in.tellg()>65536)throw runtime_error("file missing or too large: "+p.string());
 vector<u8> v((size_t)in.tellg());
 in.seekg(0);
 in.read((char*)v.data(),v.size());
 if(!in)throw runtime_error("read failed: "+p.string());
 return v;
}
static unsigned number(string s,unsigned maxval){
 size_t used=0;
 auto n=stoull(s,&used,s.rfind("0x",0)==0?16:10);
 if(used!=s.size()||n>maxval)throw runtime_error("bad number: "+s);
 return unsigned(n);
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
 if(e.kind=="HSI")c.hsi_pin(e.id,e.v);
 if(e.kind=="T2")c.t2clk(e.v);
 if(e.kind=="RST2")c.t2rst(e.v);
 if(e.kind=="DOWN")c.t2down=e.v;
 if(e.kind=="CAP")c.capture_t2(e.v);
 if(e.kind=="BUS")c.input_bus[e.id-0x6000]=e.v==256?0:e.v+1;
 if(e.kind=="RX")c.receive(e.v);
 if(e.kind=="ECHO")c.echo=e.v;
}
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
  if(t<p.start)return true;
  auto i=(t-p.start)/bit;
  if(i==0)return false;
  if(i<=8)return (p.data>>(i-1))&1;
  if(i==9)return p.ninth;
  if(i==10)return p.stop;
  return true;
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
 // Usage: ecu <scenario.csv|-> [rom_32k.bin] [mask_8k.bin]
 if(argc<2||argc>4)return 1;
 fs::path rom_path=(argc>=3)?fs::path(argv[2]):fs::path("7951.bin");
 fs::path mask_path=(argc>=4)?fs::path(argv[3]):fs::path("mask.bin");
 mcs96_device c;
 auto rom=readfile(rom_path),mask=readfile(mask_path);
 if(rom.size()!=32768||mask.size()!=8192){
  cerr<<"Bad image size: rom="<<rom.size()<<" mask="<<mask.size()<<endl;
  return 2;
 }
 copy(rom.begin(),rom.end(),c.mem.begin()+32768);
 copy(mask.begin(),mask.end(),c.mem.begin()+8192);
 c.device_reset();c.echo=false;c.serial_observer=serial_record;c.mux_enabled=true;
 IdealRx irx;size_t ev=0;
 auto changes=scenario(argv[1]);
 std::function<void(mcs96_device&)> feed=[&](mcs96_device& dev){
   while(ev<changes.size()&&changes[ev].t<=dev.cycles){
     auto e=changes[ev++];
     if(e.kind=="MUX")dev.mux_analog.at(e.id)=e.v;
     else apply_event(dev,e);
   }
   irx.advance(dev);
 };
 c.inject=[](mcs96_device& d,void* p){(*static_cast<std::function<void(mcs96_device&)>*>(p))(d);};
 c.context=&feed;feed(c);
 bool close_seen=false;bool started=false;unsigned samples=0;u64 last=0,close_at=0;
 const char* hso_log_env=getenv("VECU_HSO_LOG");
 u8 prev_ios0=0;unsigned hso_toggles[6]{};unsigned hso_events=0,cam_peak=0;unsigned pwm_min=255,pwm_max=0,pwm_last=0;
 auto write_hso=[&](u64 end_tick){
  if(!hso_log_env||!*hso_log_env)return;
  ofstream out(hso_log_env);
  if(!out)return;
  out<<"{\"hso_events\":"<<hso_events<<",\"pin_toggles\":[";
  for(int k=0;k<6;k++)out<<(k?",":"")<<hso_toggles[k];
  out<<"],\"cam_peak\":"<<cam_peak<<",\"pwm_last\":"<<pwm_last<<",\"pwm_min\":"<<(pwm_min==255?0:pwm_min)<<",\"pwm_max\":"<<pwm_max
     <<",\"last_cd\":"<<unsigned(c.mem[0xcd])<<",\"last_ae\":"<<unsigned(c.mem[0xae])<<",\"last_d2\":"<<unsigned(c.mem[0xd2])
     <<",\"end_tick\":"<<end_tick<<"}\n";
 };
 for(unsigned i=0;i<25000000&&c.cycles<265000000;i++){
  auto pc=c.PC;
  auto old=c.input_bus[0x40];
  if(pc==0x2fae){
   if(c.mem[0x4518]==255&&c.mem[0x4519]==255&&!c.mem[0x46b5])started=true;
   if(started){unsigned bit=samples++/20;c.input_bus[0x40]=1+(bit==0?0:bit>=9?1:(0x10>>(bit-1))&1);}
  }
  step(c);
  if(pc==0x2fae)c.input_bus[0x40]=old;
  c.board.advance(c.cycles);
  if(c.cam.size()>cam_peak)cam_peak=unsigned(c.cam.size());
  pwm_last=c.pwm; if(c.pwm<pwm_min)pwm_min=c.pwm; if(c.pwm>pwm_max)pwm_max=c.pwm;
  u8 cur_ios0=c.ios0&0x3f;
  if(cur_ios0!=prev_ios0){
   u8 diff=cur_ios0^prev_ios0;
   for(int k=0;k<6;k++)if(diff&(1u<<k)){hso_toggles[k]++;hso_events++;}
   prev_ios0=cur_ios0;
  }
  if(c.resets||c.capture_drops||c.overruns||c.collisions){cerr<<"VM fault "<<c.cycles<<endl;return 3;}
  if(close_at&&pc==0x26ad)close_seen=true;
  if(close_seen&&pc==0x26b0&&irx.next==irx.q.size()){write_hso(c.cycles);cout<<"CLOSED "<<c.cycles<<endl;return 0;}
  if(frame.valid&&frame.start!=last&&c.cycles>=frame.start+10*frame.bit){
   last=frame.start;
   cout<<c.cycles<<" "<<decode8(frame)<<endl;
   int val,delay,finish;
   if(!(cin>>val>>delay>>finish))return 4;
   if(val>=0){
    if(val>255||(delay<3200||delay>2000000))return 5;
    irx.schedule(c.cycles+delay,val,false);
    if(finish)close_at=c.cycles;
   }
  }
 }
 cerr<<"Time limit: "<<c.cycles<<" samples "<<samples<<" cd "<<int(c.mem[0xcd])<<" pc "<<hex<<c.PC<<endl;return 6;
}
