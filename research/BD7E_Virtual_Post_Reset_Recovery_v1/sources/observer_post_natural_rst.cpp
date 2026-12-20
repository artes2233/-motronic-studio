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
 std::deque<std::pair<u64,unsigned>> edges; u64 next=183000,rise=0,events=0; unsigned rev=0,slot=1,half=3000;bool phase_present=true,reference_phase_clock=false,relative_phase_active=false;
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
   if(slot<=116){ d.hsi_pin(1,slot%2);++events;edges.emplace_back(d.cycles,slot%2);if(edges.size()>126)edges.pop_front(); }
   if(phase_present&&slot==((reference_phase_clock||relative_phase_active)?43u:3u)&&(rev%2)){ d.external_p23=0;rise=next+(reference_phase_clock?5000u:relative_phase_active?(half*10u+1u)/3u:7500u); }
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
 if(argc!=2)return 1;
 mcs96_device c;
 auto rom=readfile("7951.bin"),mask=readfile("mask.bin");
 if(rom.size()!=32768||mask.size()!=8192)return 2;
 auto changes=scenario(argv[1]);
 if(std::any_of(changes.begin(),changes.end(),[](const Change& y){return y.t!=0 || (y.kind=="BUS"&&y.v!=1);}))return 7;
 copy(rom.begin(),rom.end(),c.mem.begin()+32768);
 copy(mask.begin(),mask.end(),c.mem.begin()+8192);
 c.device_reset();c.echo=false;c.serial_observer=serial_record;c.mux_enabled=true;c.external_p23=1;
 ModelCrank crank;crank.half=0;
 IdealRx irx;size_t ev=0;
 std::function<void(mcs96_device&)> feed=[&](mcs96_device& dev){
   while(ev<changes.size()&&changes[ev].t<=dev.cycles)apply_event(dev,changes[ev++]);
   crank.advance(dev);irx.advance(dev);
 };
 c.inject=[](mcs96_device& d,void* p){(*static_cast<std::function<void(mcs96_device&)>*>(p))(d);};
 c.context=&feed;feed(c);
 u64 total=0,last=0,close_at=0,t_next=0; unsigned scans=0,epoch=0;
 bool link=false,close_seen=false,observed_reset=false;
 u64 fenced_edges=0,reset_tick=0;
 auto pins=[&](){return equal(rom.begin(),rom.end(),c.mem.begin()+32768)&&equal(mask.begin(),mask.end(),c.mem.begin()+8192);};
 auto out=[&](const char* k){
   std::cout<<k<<' '<<c.cycles<<' '<<total<<' '<<crank.events<<' '<<c.resets<<' '<<c.wd_resets<<std::endl;
 };
 out("POWERED");
 for(unsigned i=0;i<25000000&&c.cycles<281000000;i++){
  if(c.cycles>=t_next){
    std::cout<<"PLANT "<<scans<<' '<<t_next<<' '<<c.cycles<<' '<<crank.events<<' '<<total<<std::endl;
    unsigned action,rpm,phase; unsigned values[6]{};
    if(!(cin>>action>>rpm>>phase)||action>2||rpm>6800000||phase>1)return 4;
    for(unsigned &u:values)if(!(cin>>u)||u>1023)return 4;
    if(action==2){
      if(link||irx.next!=irx.q.size()||ev<changes.size()||!pins()||!observed_reset||c.resets!=1||crank.events!=fenced_edges)return 7;
      out("POWER_OFF");return 0;
    }
    if(action==1){
      if(link||irx.next!=irx.q.size()||ev<changes.size()||rpm>=1800000||epoch>=2)return 7;
      if(epoch==1&&(!observed_reset||rpm!=0||crank.events!=fenced_edges||c.cycles<reset_tick+24000000))return 7;
      u64 start=t_next+68182;
      const unsigned levels[10]={0,0,0,0,0,1,0,0,0,1};
      for(unsigned j=0;j<10;j++)changes.push_back({start+1600000ull*j,"BUS",24640,levels[j]});
      std::cout<<"WAKE "<<++epoch<<' '<<t_next<<' '<<start<<' '<<c.cycles<<std::endl;
      link=true;
    }
    if(observed_reset&&(rpm>=40000||crank.events!=fenced_edges))return 7;
    c.analog[0]=values[0];c.analog[2]=values[1];c.analog[3]=values[2];c.analog[6]=values[3];
    c.mux_analog[0]=values[4];c.mux_analog[1]=values[5]; crank.set(c,rpm);
    if(crank.phase_present&&!phase){c.external_p23=1;crank.rise=0;}
    crank.phase_present=phase!=0;
    std::cerr<<"PLANT_APPLIED,"<<scans<<','<<t_next<<','<<c.cycles<<','<<rpm<<','<<crank.events<<','<<total<<','<<phase;
    for(unsigned v:values)std::cerr<<','<<v;
    std::cerr<<'\n';
    if(scans%9==0&&!crank.edges.empty()){
      std::cerr<<"MODEL_HSI1_EDGE_WINDOW,"<<scans<<','<<c.cycles<<','<<crank.events;
      for(const auto& x:crank.edges)std::cerr<<','<<x.first<<':'<<x.second;
      std::cerr<<'\n';
    }
    ++scans;t_next+=320000;
  }
  auto pc=c.PC;step(c);++total;c.board.advance(c.cycles);
  // Sole bounded observation window after an exact guest-instruction RST.
  // The real core already consumed the reset. No guest reset/PC/state override.
  // Discard only the old virtual transport projection; never resume epoch 1.
  if(c.resets!=(observed_reset?1u:0u)||c.wd_resets||c.capture_drops||c.overruns||c.collisions){
    if(!observed_reset && link && epoch==1 && c.resets==1 && !c.wd_resets && !c.capture_drops &&
       !c.overruns && !c.collisions && pc==0xbd7e && c.reset_pc==0xbd7e && c.PC==0x2080 &&
       c.cycles==118339190 && crank.half==0 && crank.events==14815 && ev==changes.size() && pins()){
      observed_reset=true;reset_tick=c.cycles;fenced_edges=crank.events;
      const auto pending=irx.q.size()-irx.next;
      const unsigned residue=irx.pos, prior_tx=(frame.valid&&frame.start!=last);
      irx.next=irx.q.size();irx.pos=0;frame.valid=false;
      link=false;close_at=0;close_seen=false;
      std::cout<<"NATIVE_RST_FENCE "<<epoch<<' '<<c.cycles<<' '<<total<<' '<<crank.events<<' '
               <<c.reset_pc<<' '<<c.PC<<' '<<c.resets<<' '<<pending<<' '<<residue<<' '<<prior_tx<<std::endl;
      std::cerr<<"EXPECTED_RST_OBSERVED,"<<c.cycles<<','<<c.reset_pc<<','<<c.PC<<','<<total<<','<<crank.events<<','
               <<c.resets<<','<<c.wd_resets<<','<<c.capture_drops<<','<<c.overruns<<','<<c.collisions<<"\n";
      continue;
    }
    std::cerr<<"VM_FAULT,"<<c.cycles<<','<<c.reset_pc<<','<<c.resets<<','<<c.wd_resets<<','<<c.capture_drops<<','<<c.overruns<<','<<c.collisions<<'\n';
    return 3;
  }
  if(close_at&&pc==0x26ad)close_seen=true;
  if(close_seen&&pc==0x26b0&&irx.next==irx.q.size()){
    if(!pins())return 8;
    std::cout<<"EPOCH_CLOSE "<<epoch<<' '<<c.cycles<<' '<<total<<' '<<crank.events<<' '<<c.resets<<' '<<c.wd_resets<<std::endl;
    close_seen=false;close_at=0;link=false;
  }
  if(frame.valid&&frame.start!=last&&c.cycles>=frame.start+10*frame.bit){
    if(!link){
      std::cerr<<"UNSOLICITED_AFTER_FENCE,"<<c.cycles<<'\n';
      return 7;
    }
    last=frame.start;
    std::cout<<"RX "<<c.cycles<<' '<<decode8(frame)<<std::endl;
    int val,delay,finish;
    if(!(cin>>val>>delay>>finish)||val< -1||val>255||delay<3200||delay>2000000||(finish!=0&&finish!=1)||(finish&&val<0))return 4;
    if(val>=0){
      irx.schedule(c.cycles+delay,val,false);
      if(finish)close_at=c.cycles;
    }
  }
 }
 std::cerr<<"BOUNDED_CAP,"<<c.cycles<<','<<total<<','<<crank.events<<','<<scans<<std::endl;
 return 6;
}

