#include "core_map_observer.inc"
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

static ofstream calls_out,map_reads;
static unsigned active_map=0,next_map=0,read_count=0;
static void map_data_record(u64 t,u16 pc,u16 a,u8 v){
 if(!active_map || pc<0x363d || pc>0x3725)return;
 if(++read_count>400000)throw runtime_error("map witness cap");
 map_reads<<dec<<active_map<<';'<<t<<';'<<hex<<pc<<';'<<a<<dec<<';'<<unsigned(v)<<'\n';
}
static ofstream adc_out,write_out,step_out,mux_publish,mux_consumers,select_out;
struct AdcEvent {unsigned id=0,ch=0,raw=0;u64 req=0,at=0,applied=0;bool sampled=false;};
struct InteractiveADC {
 vector<AdcEvent> q;array<AdcEvent,16> active{}; // ids0..7 ADC,8..15 MUX
 array<u64,16> seen_cycle{};array<unsigned,16> seen_raw{};array<bool,16> seen{};
 unsigned accepted=0,applied=0,sampled=0,superseded=0;
 static void event(const char* tag,const AdcEvent&e,u64 t,int actual=-1,u16 pc=0){
   step_out<<tag<<';'<<dec<<e.id<<';'<<e.req<<';'<<e.at<<';'<<t<<';'<<e.ch<<';'<<e.raw<<';'
           <<actual<<';'<<hex<<pc<<'\n';
 }
 void queue(AdcEvent e){
   q.push_back(e);sort(q.begin(),q.end(),[](const auto&a,const auto&b){return a.at!=b.at?a.at<b.at:a.ch<b.ch;});
   ++accepted;event("QUEUED",e,e.req);
 }
 void apply(mcs96_device& d){
   assert(!q.empty()&&q.front().at<=d.cycles);
   auto e=q.front();q.erase(q.begin());auto& last=active[e.ch];
   if(last.id&&!last.sampled){++superseded;event("SUPERSEDED_NO_SAMPLE",last,d.cycles);}
   // Only the external raw analog input. No guest RAM, PC, or calibration writes.
   const bool mux=e.ch>=8; const unsigned i=e.ch&7;
   apply_event(d,Change{e.at,mux?"MUX":"ADC",i,e.raw});
   e.applied=d.cycles;last=e;++applied;
   event("APPLIED",e,d.cycles,mux?d.mux_analog[i]:d.analog[i],d.PPC);
 }
 void sample(u64 t,u16 p,unsigned ch,unsigned raw){
   seen[ch]=true;seen_raw[ch]=raw;seen_cycle[ch]=t;
   auto& e=active[ch];
   if(!e.id||e.sampled)return;
   if(t<e.applied||raw!=e.raw)throw runtime_error("ADC observer disagrees with applied stimulus");
   e.sampled=true;++sampled;event("FIRST_ADC_SAMPLE",e,t,raw,p);
 }
 void seal(u64 t){
   for(const auto&e:active)if(e.id&&!e.sampled)event("UNSAMPLED_AT_END",e,t);
   for(const auto&e:q)event("QUEUED_NOT_APPLIED_AT_END",e,t);
 }
};
static InteractiveADC* live_adc=nullptr;
static bool decimal_arg(const string& s,unsigned& v){
 if(s.empty()||s.size()>8)return false;
 for(unsigned char c:s)if(c<'0'||c>'9')return false;
 v=unsigned(stoul(s));return true;
}
static void adc_record(u64 t,u16 p,u8 c,int sel,u16 v){
 adc_out<<dec<<t<<';'<<hex<<p<<dec<<';'<<unsigned(c)<<';'<<sel<<';'<<v<<'\n';
 if(live_adc){const unsigned ch=c&7;
  if(sel < -1 || sel > 7)throw runtime_error("bad model selector");
  live_adc->sample(t,p,ch==7&&sel>=0?8+unsigned(sel):ch,v);
 }
}
static void select_record(u64 t,u16 p,u16 a,u8 v){
 select_out<<dec<<t<<';'<<hex<<p<<';'<<a<<dec<<';'<<unsigned(v)<<'\n';
}
static void write_record(u64 t,u16 p,u16 a,u8 v,bool wr){
 if(wr&&(a==0x6040||a==0x6041||a==0x6002||a==0x6009))
  write_out<<dec<<t<<';'<<hex<<p<<';'<<a<<dec<<';'<<unsigned(v)<<'\n';
}

static ofstream consumer_bus;
static unsigned consumer_count=0;
static void consumer_record(u64 t,u16 pc,u16 a,u8 v,bool wr){
 if(!((a>=0x4526&&a<=0x452d)||a==0x46ce||a==0x4534))return;
 if(++consumer_count>50000)throw runtime_error("consumer bus cap");
 consumer_bus<<dec<<t<<';'<<hex<<pc<<';'<<a<<dec<<';'<<unsigned(v)<<';'<<(wr?"W":"R")<<'\n';
}

int main(int argc,char**argv)try{
 if(argc!=6)throw runtime_error("ROM MASK SCENARIO OUT DURATION_MODEL_CYCLES");
 auto rom=readfile(argv[1]);auto mask=readfile(argv[2]);auto events=scenario(argv[3]);
 fs::path dir=argv[4];auto stop=number(argv[5],80000000);
 if(rom.size()!=32768||mask.size()!=8192||!fs::is_directory(dir)||stop<2000000)
  throw runtime_error("wrong profile");
 if(events.size()>160000)throw runtime_error("event count limit");
 for(const auto&e:events){
  if(e.t>=stop||!(e.kind=="BOARD"||e.kind=="HSI"||e.kind=="P23"||e.kind=="ADC"||e.kind=="MUX")||
     (e.kind=="HSI"&&e.id!=1)||((e.kind=="ADC"||e.kind=="MUX")&&e.t!=0))throw runtime_error("initial-only ADC/MUX tape; runtime steps use queue");
 }
 u64 last_hsi=0;bool last_level=false,cam_pulses=false;
 for(const auto&e:events){
   if(e.kind=="P23"&&e.t)cam_pulses=true;
   if(e.kind!="HSI")continue;
   if((!last_hsi&&(e.t<120615||e.t>128000)) ||
      (last_hsi&&(e.t<=last_hsi||e.t-last_hsi>40000)) || bool(e.v)==last_level)
     throw runtime_error("HSI tape discontinuity/outside v1 clock profile");
   last_hsi=e.t;last_level=e.v;
 }
 if((last_hsi&&stop-last_hsi>40000)||(!last_hsi&&cam_pulses))
   throw runtime_error("finite HSI event horizon does not match run");
 mcs96_device c;
 copy(rom.begin(),rom.end(),c.mem.begin()+32768);copy(mask.begin(),mask.end(),c.mem.begin()+8192);
 c.device_reset();consumer_bus.open(dir/"consumer_bus.csv");if(!consumer_bus)throw runtime_error("bus open");consumer_bus<<"tick;pc;address;raw;access\n";c.ram_observer=consumer_record;c.mux_enabled=true;c.uart_factor=16;c.echo=false;
 mux_publish.open(dir/"mux_publications.csv");mux_publish<<"cycle;pc;selector;address;stored_raw8;packed_hi\n";
 mux_consumers.open(dir/"temperature_consumers.csv");mux_consumers<<"cycle;pc;address;raw\n";
 select_out.open(dir/"mux_select.csv");select_out<<"cycle;pc;address;value\n";c.mux_observer=select_record;
 if(!mux_publish||!mux_consumers||!select_out)throw runtime_error("MUX trace open");
 adc_out.open(dir/"adc_conversions.csv");adc_out<<"cycle;pc;command;selector;raw10\n";c.adc_observer=adc_record;
 write_out.open(dir/"bus_outputs.csv");write_out<<"cycle;pc;address;byte\n";c.observer=write_record;
 ofstream cam(dir/"cam_phase_native.csv");
 if(!cam)throw runtime_error("P23 phase trace open");
 cam<<"cycle;actual_pc;next;p23_level;before_a8;after_a8;before_a9;after_a9;cd;word4472;t2;slot;400e;before_b6\n";
 ofstream d9log(dir/"d9_native.csv");
 if(!d9log)throw runtime_error("D9 trace open");
 d9log<<"cycle;pc;next;before_d9;after_d9;before_d7;after_d7;before_r24;after_r24;before_r38;after_r38;word4472;cd;d4;b6;b7;b8;c7;a8;r68;calbd;psw\n";
 ofstream idle(dir/"idle_gate.csv");
 if(!idle)throw runtime_error("idle observer open");
 idle<<"cycle;point;next;old_b6;b6;r27;a8;a9;4006;400e;400f;bd;cd;d0;d2;d4;w4472;r8c;r1c;457c;463c;463d;46d0;46d1;44f0;44d8\n";
 ofstream trace(dir/"trace.csv"),frames(dir/"exchange.csv"),speed(dir/"speed.csv"),maps(dir/"maps.csv"),diag(dir/"diagnostics.csv"),stats(dir/"engine_status.csv");
 if(!trace||!frames||!speed||!maps||!diag||!adc_out||!write_out||!stats)throw runtime_error("output open");
 trace<<"step;cycles;pc_hex;timer2;D2;D4;D5;CB;CD;R8C;4006;44CC;457C;44D0;44DE;4114;4643;R68;B6;B7;C1;C2;baud;watchdog;4472;44CE;44D8;4649;A8;A9;400E;46CE;4526;4528;452A;452C;D0;400F;BD;463C;463D;46D0;46D1;44F0\n";
 frames<<"ack_cycle;length;data_hex;command_hex;low3;word_le_raw;ram44d8;ram4649;ram457c;ram4006\n";
 speed<<"cycle;pc;word4472_raw;cd_raw;timer1;timer2\n";
 maps<<"cycle;kind;pc;axis_d2;axis_cd;axis_c9;descriptor_raw;table_ptr;result_q8_8;consumer_before_or_after\n";
 diag<<"cycle;pc;kind;token_raw;4006;4007;400e;a8;a9;dtc_end_raw\n";
 stats<<"cycle;address;raw_value\n";
 auto w=[&](u16 a){return unsigned(c.mem[a])+256u*c.mem[a+1];};
 auto r=[&](u16 a){return unsigned(c.mem[a]);};
 auto summary=ofstream(dir/"summary.txt");
 if(!summary)throw runtime_error("summary open");
 step_out.open(dir/"adc_requests.csv");
 if(!step_out)throw runtime_error("audit open");
 step_out<<"event;id;host_cycle;target_cycle;actual_cycle;channel;requested_raw;observed_raw;pc_hex\n";
 InteractiveADC sensor;live_adc=&sensor;
 size_t ev=0;function<void(mcs96_device&)> feed=[&](mcs96_device& d){
  for(;;){
   bool base_ready=ev<events.size()&&events[ev].t<=d.cycles;
   bool step_ready=!sensor.q.empty()&&sensor.q.front().at<=d.cycles;
   if(!base_ready&&!step_ready)break;
   // Same-cycle scheduled ADC precedes HSI/P23 as in the static bench tape.
   if(step_ready&&(!base_ready||sensor.q.front().at<=events[ev].t))sensor.apply(d);
   else apply_event(d,events[ev++]);
  }
 };
 c.inject=[](mcs96_device& d,void*p){(*static_cast<function<void(mcs96_device&)>*>(p))(d);};c.context=&feed;feed(c);
 unsigned n=0;u64 sampled=0;unsigned emitted=0;bool failed=false;
 auto row=[&](){
  trace<<dec<<n<<';'<<c.cycles<<';'<<hex<<c.PC<<dec<<';'<<c.t2count;
  for(auto a:{r(0xd2),r(0xd4),r(0xd5),r(0xcb),r(0xcd),w(0x8c),r(0x4006),w(0x44cc),w(0x457c),w(0x44d0),w(0x44de),
        w(0x4114),r(0x4643),w(0x68),r(0xb6),r(0xb7),r(0xc1),r(0xc2),unsigned(c.baud),c.wd_resets,w(0x4472),w(0x44ce),w(0x44d8),
        r(0x4649),r(0xa8),r(0xa9),r(0x400e),r(0x46ce),w(0x4526),w(0x4528),w(0x452a),w(0x452c),r(0xd0),r(0x400f),r(0xbd),r(0x463c),r(0x463d),r(0x46d0),r(0x46d1),w(0x44f0)})trace<<';'<<a;
  trace<<'\n';
 };
 u16 candidate=0,candidate_id=0;
 auto map=[&](u64 t,const char* name,u16 p,u16 id,u16 tbl,u16 q,u16 consumer){
  maps<<dec<<t<<';'<<name<<';'<<hex<<p<<dec<<';'<<r(0xd2)<<';'<<r(0xcd)<<';'<<r(0xc9)<<';'<<hex
      <<id<<';'<<tbl<<dec<<';'<<q<<';'<<consumer<<'\n';
 };
 calls_out.open(dir/"map_calls.csv");map_reads.open(dir/"map_data_reads.csv");
 if(!calls_out||!map_reads)throw runtime_error("map witness open");
 calls_out<<"id;call_tick;entry_tick;return_tick;call_pc;return_pc;descriptor_addr;descriptor_raw;catalog_base;result_raw;sp;status\n";
 map_reads<<"id;tick;pc;address;raw\n";
 c.map_data_observer=map_data_record;
 struct MapFrame {unsigned id,sp,ret,desc,raw,base,caller;u64 call,entry;};
 vector<MapFrame> map_stack;
 unsigned nested_count=0;
 ofstream filter(dir/"bcf7_context.csv");
 if(!filter)throw runtime_error("filter observer open");
 filter<<"tick;pc;sp;return_word;R50;R52;R54;R56;R57;R6A;word4526;word4528;byte4576;C5;R48;R68\n";
 unsigned filter_rows=0;
 ofstream ctx(dir/"consumer_context.csv"); if(!ctx)throw runtime_error("ctx open");
 ctx<<"tick;pc;next_pc;R27_pre;R27_post;R53_pre;R53_post;R1E_pre;R1E_post;R6A;RCD;A7;B7;word4528;word452C;byte46CE;byte4534;byteE8;byteF0;byteEC\n";
 unsigned ctx_count=0;
 auto advance=[&](unsigned limit){
 while(c.cycles<limit&&n<14000000){
  if(!n||c.cycles>=sampled){
   row();sampled=c.cycles+16000;
   for(auto a:{0x463c,0x463d,0x463e,0x463f,0x4640,0x4641,0x4642,0x4643,0x4649,0x46ce})
    stats<<dec<<c.cycles<<';'<<hex<<a<<dec<<';'<<r(a)<<'\n';
  }
  auto p=c.PC;auto t=c.cycles;auto f6=r(0x4006),f7=r(0x4007),fe=r(0x400e),oldEnd=w(0x4102),a8=r(0xa8),oldB6=r(0xb6),oldR1C=w(0x1c),beforeA9=r(0xa9);
  auto p23=c.external_p23;
  auto beforeD9=r(0xd9),beforeD7=r(0xd7),beforeR24=r(0x24),beforeR38=r(0x38);
  auto preSP=w(0x18),preDescriptor=w(0x1a);
  bool observe_filter=(p==0x9375 || (p==0xbcf7 && w(preSP)==0x9378) || p==0x9378 || p==0x937d || p==0x9382);
  array<unsigned,14> fpre{};
  if(observe_filter) fpre={preSP,w(preSP),w(0x50),w(0x52),w(0x54),r(0x56),r(0x57),w(0x6a),w(0x4526),w(0x4528),r(0x4576),r(0xc5),w(0x48),w(0x68)};
  bool targetpc=(p>=0x9382&&p<=0x93d0)||(p>=0xc922&&p<=0xc945)||p==0xc947||p==0xc968||p==0xc97a||p==0xc97f||p==0xc9b6;
  unsigned pre27=r(0x27),pre53=r(0x53),pre1e=r(0x1e);
  step(c);++n;
  if(targetpc&&c.PPC==p){
   if(++ctx_count>50000)throw runtime_error("consumer ctx cap");
   ctx<<dec<<t<<';'<<hex<<p<<';'<<c.PC<<dec;
   for(auto x:{pre27,r(0x27),pre53,r(0x53),pre1e,r(0x1e),w(0x6a),r(0xcd),r(0xa7),r(0xb7),w(0x4528),w(0x452c),r(0x46ce),r(0x4534),r((w(0x6a)+0xe8)&0xffff),r((w(0x6a)+0xf0)&0xffff),r((w(0x6a)+0xec)&0xffff)})ctx<<';'<<x;
   ctx<<'\n';
  }
  if(observe_filter && c.PPC==p){
    if(++filter_rows>20000)throw runtime_error("filter observation cap");
    filter<<dec<<t<<';'<<hex<<p<<dec;
    for(auto f:fpre)filter<<';'<<f;
    filter<<'\n';
  }
  if(c.PPC==p && c.PC==0x363d && w(0x18)+2==preSP){
   unsigned sp=w(0x18),ret=w(sp);
   if(!map_stack.empty())++nested_count;
   unsigned id=(p==0x935b||p==0x9a52)?++next_map:0;
   if(id && ret!=p+3)throw runtime_error("unexpected selected map return");

   map_stack.push_back({id,sp,ret,preDescriptor,w(preDescriptor),w(0x6e),p,t,c.cycles});
   active_map=id;
  }
  if(!map_stack.empty() && c.PPC==p){
   auto m=map_stack.back();
   if(c.PC==m.ret && preSP==m.sp && w(0x18)==m.sp+2){
    if(m.id)calls_out<<dec<<m.id<<';'<<m.call<<';'<<m.entry<<';'<<c.cycles<<';'<<hex<<m.caller<<';'<<m.ret<<';'<<m.desc<<';'<<m.raw<<';'<<m.base<<dec<<';'<<w(0x48)<<';'<<m.sp<<";RETURNED\n";
    map_stack.pop_back();active_map=map_stack.empty()?0:map_stack.back().id;
   }
  }
  if(c.board.enabled)c.board.advance(c.cycles);
  if(c.PPC==p){
   if((p>=0xb783&&p<=0xb86e)||p==0xde41||p==0xde44||p==0xde49||p==0xde4c||p==0xde51||beforeD9!=r(0xd9)){
    d9log<<dec<<t<<';'<<hex<<p<<';'<<c.PC<<dec;
    for(auto z:{beforeD9,r(0xd9),beforeD7,r(0xd7),beforeR24,r(0x24),beforeR38,r(0x38),w(0x4472),r(0xcd),r(0xd4),r(0xb6),r(0xb7),r(0xb8),r(0xc7),r(0xa8),w(0x68),r((w(0x68)+0xbd)&0xffff),unsigned(c.PSW)})d9log<<';'<<z;
    d9log<<'\n';
   }
   if(p==0xe195||p==0xe198||p==0xe1ab||p==0xe1c2||p==0xe1c5||p==0xe1c8||p==0xe1cb||
      p==0xe1cd||p==0xe1d0||p==0xe1de||p==0x9297){
    cam<<dec<<t<<';'<<hex<<p<<';'<<c.PC<<dec<<';'<<p23<<';'<<a8<<';'<<r(0xa8)<<';'<<beforeA9<<';'
       <<r(0xa9)<<';'<<r(0xcd)<<';'<<w(0x4472)<<';'<<c.t2count<<';'<<r(0x8e)<<';'<<r(0x400e)<<';'<<oldB6<<'\n';
   }
   if(oldB6!=r(0xb6)||p==0xc12f||p==0xc135||p==0xc138||p==0xc13a||p==0xc160||p==0xc165||p==0xc168||p==0xc16f||
       p==0xb87b||p==0xb880||p==0xcfde||p==0xe1cb){
    idle<<dec<<t<<';'<<hex<<p<<';'<<c.PC<<dec;
    for(auto z:{oldB6,r(0xb6),r(0x27),r(0xa8),r(0xa9),r(0x4006),r(0x400e),r(0x400f),r(0xbd),r(0xcd),
                r(0xd0),r(0xd2),r(0xd4),w(0x4472),w(0x8c),oldR1C,w(0x457c),r(0x463c),r(0x463d),
                r(0x46d0),r(0x46d1),w(0x44f0),w(0x44d8)})idle<<';'<<z;
    idle<<'\n';
   }
   if(p==0xdae4){auto a=w(0x44);if(a==0x463c||a==0x463d||a==0x4644||a==0x463f||a==0x463e||a==0x4640||a==0x4624)
    mux_publish<<dec<<t<<';'<<hex<<p<<dec<<';'<<c.mux_sel<<';'<<hex<<a<<dec<<';'<<r(a)<<';'<<unsigned(c.adc_result>>8)<<'\n';}
   if(p==0x90df||p==0x913e||p==0x913b||p==0x91aa){
    auto a=p==0x90df?0x463c:p==0x913e?0x463d:p==0x913b?0x00d0:0x00d4;
    mux_consumers<<dec<<t<<';'<<hex<<p<<';'<<a<<dec<<';'<<(p==0x90df||p==0x913e?r(0x27):r(a))<<'\n';
   }
   if(p==0xe05b||p==0x8b83||p==0xde84)
    speed<<dec<<t<<';'<<hex<<p<<dec<<';'<<w(0x4472)<<';'<<r(0xcd)<<';'<<c.t1<<';'<<c.t2count<<'\n';
   if(p==0x935e)map(t,"table_read_f8c4",p,0x82ca,0xf8c4,w(0x48),w(0x54));
   if(p==0x937d)map(t,"filter_store_4528",p,0x82ca,0xf8c4,w(0x48),w(0x4528));
   if(p==0x9a52){
    candidate_id=w(0x1a);
    if(candidate_id<0xfffe){auto a=w(0x6e)+(w(candidate_id)&0x1ffe);candidate=a<65535?w(a):0;}
   }
   if(p==0x9a55)map(t,"base_map_q8_8",p,candidate_id,candidate,w(0x48),w(0x48));
  }
  if(f6!=r(0x4006)||f7!=r(0x4007)||fe!=r(0x400e)||oldEnd!=w(0x4102)||a8!=r(0xa8)||p==0xa72f||p==0xa79e){
   diag<<dec<<t<<';'<<hex<<c.PPC<<';'<<(p==0xa72f&&c.PPC==p?"entry_add":p==0xa79e&&c.PPC==p?"entry_clear":"state_changed")
       <<';'<<w(0x54)<<';'<<r(0x4006)<<';'<<r(0x4007)<<';'<<r(0x400e)<<';'<<r(0xa8)<<';'<<r(0xa9)<<';'<<w(0x4102)<<'\n';
  }
  auto&b=c.board;
  if(b.enabled&&emitted!=b.frames+b.stream){
   emitted=b.frames+b.stream;
   frames<<dec<<b.stamp<<';'<<b.size<<';';
   for(unsigned j=0;j<b.size;++j)frames<<hex<<setw(2)<<setfill('0')<<unsigned(b.complete[j]);
   if(b.size==5)frames<<';'<<hex<<unsigned(b.complete[2])<<';'<<dec<<(b.complete[2]&7)<<';'<<unsigned(b.complete[3]+256*b.complete[4]);
   else frames<<";;;";
   frames<<dec<<';'<<w(0x44d8)<<';'<<r(0x4649)<<';'<<w(0x457c)<<';'<<r(0x4006)<<'\n';
  }
  if(c.resets||c.wd_resets||c.capture_drops||c.overwritten||c.overruns||c.collisions){failed=true;break;}
 }
 if(n>=14000000&&c.cycles<limit)failed=true;
 };
 unsigned last_id=0,requests=0;bool finishing=false;
 auto state=[&](const char* status,unsigned id){
   cout<<"{\"status\":\""<<status<<"\",\"id\":"<<dec<<id
       <<",\"model_cycle\":"<<c.cycles<<",\"horizon\":"<<stop
       <<",\"steps\":"<<n<<",\"pending\":"<<sensor.q.size()<<",\"applied\":"<<sensor.applied
       <<",\"sampled\":"<<sensor.sampled<<",\"superseded\":"<<sensor.superseded
       <<",\"rpm_word_4472_raw\":"<<w(0x4472)<<",\"maf_457c_raw\":"<<w(0x457c)
       <<",\"effective_r8c_raw\":"<<w(0x8c)<<",\"final_44d8_raw\":"<<w(0x44d8)
       <<",\"flags_4006_raw\":"<<r(0x4006)<<",\"adc\":[";
   for(unsigned ch=0;ch<8;++ch){
    if(ch)cout<<',';
    cout<<"{\"channel\":"<<ch<<",\"external_raw10\":"<<c.analog[ch]<<",\"sample_raw10\":";
    if(sensor.seen[ch])cout<<sensor.seen_raw[ch]<<",\"sample_cycle\":"<<sensor.seen_cycle[ch];
    else cout<<"null,\"sample_cycle\":null";
    cout<<'}';
   }
   cout<<"],\"mux_model\":true,\"mux\":[";
   for(unsigned ch=0;ch<8;++ch){
    if(ch)cout<<',';
    cout<<"{\"slot\":"<<ch<<",\"external_raw10\":"<<c.mux_analog[ch]<<",\"sample_raw10\":";
    if(sensor.seen[ch+8])cout<<sensor.seen_raw[ch+8]<<",\"sample_cycle\":"<<sensor.seen_cycle[ch+8];
    else cout<<"null,\"sample_cycle\":null";
    cout<<'}';
   }
   cout<<"],\"xram_raw\":{\"463C\":"<<r(0x463c)<<",\"463D\":"<<r(0x463d)
       <<",\"463F\":"<<r(0x463f)<<",\"4644\":"<<r(0x4644)<<"}}\n"<<flush;
 };
 cout<<"{\"status\":\"READY\",\"protocol\":\"motronic405-vm-mux-live-v1\",\"model_cycle\":0,\"horizon\":"<<stop<<"}\n"<<flush;
 auto bounded_line=[](string& s){
   s.clear();
   for(char ch;cin.get(ch);){
    if(ch=='\n')return true;
    if(s.size()>=128)throw runtime_error("oversized local command");
    s.push_back(ch);
   }
   if(!s.empty())throw runtime_error("partial local command");
   return false;
 };
 for(string line;!finishing&&!failed&&bounded_line(line);){
   if(++requests>256)throw runtime_error("bounded local command session");
   istringstream f(line);string op,id_s,a_s,b_s,c_s,extra;unsigned id=0,a=0,b=0,x=0;
   if(!(f>>op>>id_s)||!decimal_arg(id_s,id)||id==0||id>65535){state("BAD_REQUEST",0);continue;}
   if(id<=last_id){state("REPLAY_REJECTED",id);continue;} last_id=id;
   if(op=="STATUS"){
      if(f>>extra){state("BAD_REQUEST",id);continue;}
      state("STATUS",id);
   }else if(op=="RUN"){
      if(!(f>>a_s)||!decimal_arg(a_s,a)||(f>>extra)){state("BAD_REQUEST",id);continue;}
      if(a<=c.cycles||a>stop){state("RANGE_REJECTED",id);continue;}
      advance(a);
      state(failed?"VM_INCOMPLETE":"REACHED",id);
   }else if(op=="STEP"||op=="MUXSTEP"){
      if(!(f>>a_s>>b_s>>c_s)||!decimal_arg(a_s,a)||!decimal_arg(b_s,b)||!decimal_arg(c_s,x)||(f>>extra)){
       state("BAD_REQUEST",id);continue;
      }
      if(a<=c.cycles||a>=stop||b>7||x>1023){state("RANGE_REJECTED",id);continue;}
      if(op=="MUXSTEP")b+=8;
      if(sensor.q.size()>=16||sensor.accepted>=64){state("QUEUE_CAP",id);continue;}
      if(any_of(sensor.q.begin(),sensor.q.end(),[&](const auto&e){return e.at==a&&e.ch==b;})){
       state("SLOT_CONFLICT",id);continue;
      }
      sensor.queue(AdcEvent{id,b,x,c.cycles,a,0,false});state("QUEUED",id);
   }else if(op=="FINISH"){
      if(f>>extra){state("BAD_REQUEST",id);continue;}
      if(c.cycles<stop||!sensor.q.empty()){state("NOT_AT_HORIZON",id);continue;}
      finishing=true;
   }else state("BAD_REQUEST",id);
 }
 for(auto m:map_stack)if(m.id)calls_out<<dec<<m.id<<';'<<m.call<<';'<<m.entry<<';'<<c.cycles<<';'<<hex<<m.caller<<';'<<m.ret<<';'<<m.desc<<';'<<m.raw<<';'<<m.base<<dec<<';'<<w(0x48)<<';'<<m.sp<<";INCOMPLETE\n";
 ofstream mapstats(dir/"map_observer_stats.txt");
 mapstats<<"selected_calls="<<next_map<<" nested_calls="<<nested_count<<" data_reads="<<read_count<<" open_frames="<<map_stack.size()<<"\n";
 sensor.seal(c.cycles);row();
 if(!equal(rom.begin(),rom.end(),c.mem.begin()+32768))throw runtime_error("stock ROM bytes changed");
 mcs96_device test;test.mem=c.mem;test.device_reset();test.PC=0xb63e;test.reg_w16(24,0xfc);
 for(unsigned j=0;j<250000&&test.PC!=0xb732&&test.PC!=0xb74f&&test.PC!=0xb755&&test.PC!=0xb75b;j++)step(test);
 bool checksum=test.PC==0xb732&&test.reg_r16(38)==(unsigned(rom[0x799c])*256u+rom[0x799d]);
 ostringstream report;report<<"status="<<(finishing&&!failed&&checksum&&c.cycles>=stop&&ev==events.size()?"complete":"incomplete")<<" steps="<<n<<" model_cycles="<<c.cycles
 << " events="<<ev<<'/'<<events.size()<<" resets="<<c.resets<<" watchdog="<<c.wd_resets<<" HSI_lost="<<c.capture_drops
 << " HSO_overwrite="<<c.overwritten<<" overruns="<<c.overruns<<" collisions="<<c.collisions<<" ROM_check="<<(checksum?"PASS":"FAIL")
 << " final_4472_raw="<<w(0x4472)<<" final_CD_raw="<<r(0xcd)<<" board_frames="<<emitted<<" mask=stock_405 offline_no_uart_client=1\n";
 summary<<report.str();
 const bool sealed=finishing&&!failed&&checksum&&c.cycles>=stop&&ev==events.size()&&sensor.q.empty();
 if(finishing)state(sealed?"SEALED_STOCK":"VM_INCOMPLETE",last_id);
 return sealed?0:1;
}catch(exception&e){cerr<<e.what()<<'\n';return 2;}

