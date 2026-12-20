#include "core58.inc"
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

#include "bounded.inc"
static bounded::File adc_out,write_out,operands,accesses;
static void ram_record(u64 t,u16 p,u16 a,u8 v,bool wr){
 if((wr&&(a==0x44d8||a==0x44d9||a==0x4490||a==0x4491)) || (t>=35000000 && p>=0xe2e0 && p<0xe500))
  accesses<<dec<<t<<';'<<hex<<p<<';'<<a<<dec<<';'<<unsigned(v)<<';'<<wr<<'\n';
}

static void adc_record(u64 t,u16 p,u8 c,int sel,u16 v){
 adc_out<<dec<<t<<';'<<hex<<p<<dec<<';'<<unsigned(c)<<';'<<sel<<';'<<v<<'\n';
}
static void write_record(u64 t,u16 p,u16 a,u8 v,bool wr){
 if(wr&&(a==0x6040||a==0x6041||a==0x6002||a==0x6009))
  write_out<<dec<<t<<';'<<hex<<p<<';'<<a<<dec<<';'<<unsigned(v)<<'\n';
}
int main(int argc,char**argv)try{
 if(argc!=6)throw runtime_error("ROM MASK SCENARIO OUT DURATION_MODEL_CYCLES");
 auto rom=readfile(argv[1]);auto mask=readfile(argv[2]);auto events=scenario(argv[3]);
 fs::path dir=argv[4];auto stop=number(argv[5],80000000);
 if(rom.size()!=32768||mask.size()!=8192||!fs::is_directory(dir)||stop<2000000)
  throw runtime_error("wrong profile");
 if(events.size()>160000)throw runtime_error("event count limit");
 for(const auto&e:events){
  if(e.t>=stop||!(e.kind=="BOARD"||e.kind=="HSI"||e.kind=="P23"||e.kind=="ADC")||
     (e.kind=="HSI"&&e.id!=1))throw runtime_error("expected only synthetic HSI1/P23/ADC/BOARD");
 }
 mcs96_device c;
 copy(rom.begin(),rom.end(),c.mem.begin()+32768);copy(mask.begin(),mask.end(),c.mem.begin()+8192);
 c.device_reset();c.mux_enabled=false;c.uart_factor=16;c.echo=false;
 adc_out.open(dir/"adc_conversions.csv");adc_out<<"cycle;pc;command;selector;raw10\n";c.adc_observer=adc_record;
 write_out.open(dir/"bus_outputs.csv");write_out<<"cycle;pc;address;byte\n";c.observer=write_record;
 operands.open(dir/"operands.csv"); accesses.open(dir/"accesses.csv");c.ram_observer=ram_record;
 accesses<<"tick;pc;addr;byte;write\n";
 operands<<"tick;pc;post_tick;next_pc;psw_pre;psw_post";
 for(auto a:{0x20,0x22,0x24,0x26,0x28,0x2a,0x2c,0x2e,0x30,0x32,0x34,0x36,0x38,0x3a,0x3c,0x3e,0x40,0x42,0x44,0x46,0x48,0x4a,0x4c,0x4e,0x50,0x52,0x54,0x8c,0x4112,0x4114,0x4116,0x4118,0x411a,0x44ce,0x44d0,0x44d2,0x44d4,0x44d6,0x44d8,0x44da,0x44dc,0x44de,0x44e0,0x44e2,0x44e4,0x44e6,0x44e8,0x44ea,0x44ec,0x44ee,0x44f0,0x44f2,0x44f4,0x44f6,0x44f8,0x44fa,0x44fc,0x44fe})operands<<";pre_"<<hex<<a<<";post_"<<a;
 operands<<dec<<'\n';
 bounded::File trace(dir/"trace.csv"),frames(dir/"exchange.csv"),speed(dir/"speed.csv"),maps(dir/"maps.csv"),diag(dir/"diagnostics.csv"),stats(dir/"engine_status.csv");
 if(!trace||!frames||!speed||!maps||!diag||!adc_out||!write_out||!stats)throw runtime_error("output open");
 trace<<"step;cycles;pc_hex;timer2;D2;D4;D5;CB;CD;R8C;4006;44CC;457C;44D0;44DE;4114;4643;R68;B6;B7;C1;C2;baud;watchdog;4472;44CE;44D8;4649;A8;A9;400E;46CE;4526;4528;452A;452C\n";
 frames<<"ack_cycle;length;data_hex;command_hex;low3;word_le_raw;ram44d8;ram4649;ram457c;ram4006\n";
 speed<<"cycle;pc;word4472_raw;cd_raw;timer1;timer2\n";
 maps<<"cycle;kind;pc;axis_d2;axis_cd;axis_c9;descriptor_raw;table_ptr;result_q8_8;consumer_before_or_after\n";
 diag<<"cycle;pc;kind;token_raw;4006;4007;400e;a8;a9;dtc_end_raw\n";
 stats<<"cycle;address;raw_value\n";
 auto w=[&](u16 a){return unsigned(c.mem[a])+256u*c.mem[a+1];};
 auto r=[&](u16 a){return unsigned(c.mem[a]);};
 bounded::File summary(dir/"summary.txt");
 if(!summary)throw runtime_error("summary open");
 size_t ev=0;function<void(mcs96_device&)> feed=[&](mcs96_device& d){
  while(ev<events.size()&&events[ev].t<=d.cycles)apply_event(d,events[ev++]);
 };
 c.inject=[](mcs96_device& d,void*p){(*static_cast<function<void(mcs96_device&)>*>(p))(d);};c.context=&feed;feed(c);
 unsigned n=0;u64 sampled=0;unsigned emitted=0;bool failed=false;
 auto row=[&](){
  trace<<dec<<n<<';'<<c.cycles<<';'<<hex<<c.PC<<dec<<';'<<c.t2count;
  for(auto a:{r(0xd2),r(0xd4),r(0xd5),r(0xcb),r(0xcd),w(0x8c),r(0x4006),w(0x44cc),w(0x457c),w(0x44d0),w(0x44de),
        w(0x4114),r(0x4643),w(0x68),r(0xb6),r(0xb7),r(0xc1),r(0xc2),unsigned(c.baud),c.wd_resets,w(0x4472),w(0x44ce),w(0x44d8),
        r(0x4649),r(0xa8),r(0xa9),r(0x400e),r(0x46ce),w(0x4526),w(0x4528),w(0x452a),w(0x452c)})trace<<';'<<a;
  trace<<'\n';
 };
 u16 candidate=0,candidate_id=0;
 auto map=[&](u64 t,const char* name,u16 p,u16 id,u16 tbl,u16 q,u16 consumer){
  maps<<dec<<t<<';'<<name<<';'<<hex<<p<<dec<<';'<<r(0xd2)<<';'<<r(0xcd)<<';'<<r(0xc9)<<';'<<hex
      <<id<<';'<<tbl<<dec<<';'<<q<<';'<<consumer<<'\n';
 };
 while(c.cycles<stop&&n<14000000){
  if(!n||c.cycles>=sampled){
   row();sampled=c.cycles+16000;
   for(auto a:{0x463c,0x463d,0x463e,0x463f,0x4640,0x4641,0x4642,0x4643,0x4649,0x46ce})
    stats<<dec<<c.cycles<<';'<<hex<<a<<dec<<';'<<r(a)<<'\n';
  }
  auto p=c.PC;auto t=c.cycles;auto f6=r(0x4006),f7=r(0x4007),fe=r(0x400e),oldEnd=w(0x4102),a8=r(0xa8);
  const bool capture=t>=35000000 && p>=0xe2e0 && p<0xe500;
  static const vector<u16> fields={0x20,0x22,0x24,0x26,0x28,0x2a,0x2c,0x2e,0x30,0x32,0x34,0x36,0x38,0x3a,0x3c,0x3e,0x40,0x42,0x44,0x46,0x48,0x4a,0x4c,0x4e,0x50,0x52,0x54,0x8c,0x4112,0x4114,0x4116,0x4118,0x411a,0x44ce,0x44d0,0x44d2,0x44d4,0x44d6,0x44d8,0x44da,0x44dc,0x44de,0x44e0,0x44e2,0x44e4,0x44e6,0x44e8,0x44ea,0x44ec,0x44ee,0x44f0,0x44f2,0x44f4,0x44f6,0x44f8,0x44fa,0x44fc,0x44fe};
  vector<unsigned> pre;unsigned psw=c.PSW;if(capture)for(auto a:fields)pre.push_back(w(a));
  step(c);++n;
  if(capture && c.PPC==p){operands<<dec<<t<<';'<<hex<<p<<dec<<';'<<c.cycles<<';'<<hex<<c.PC<<dec<<';'<<psw<<';'<<unsigned(c.PSW);for(size_t i=0;i<fields.size();++i)operands<<';'<<pre[i]<<';'<<w(fields[i]);operands<<'\n';}
  if(c.board.enabled)c.board.advance(c.cycles);
  if(c.PPC==p){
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
 row();
 if(!equal(rom.begin(),rom.end(),c.mem.begin()+32768))throw runtime_error("stock ROM bytes changed");
 mcs96_device test;test.mem=c.mem;test.device_reset();test.PC=0xb63e;test.reg_w16(24,0xfc);
 for(unsigned j=0;j<250000&&test.PC!=0xb732&&test.PC!=0xb74f&&test.PC!=0xb755&&test.PC!=0xb75b;j++)step(test);
 bool checksum=test.PC==0xb732&&test.reg_r16(38)==0xcf78;
 ostringstream report;report<<"status="<<(!failed&&checksum&&c.cycles>=stop&&ev==events.size()?"complete":"incomplete")<<" steps="<<n<<" model_cycles="<<c.cycles
 << " events="<<ev<<'/'<<events.size()<<" resets="<<c.resets<<" watchdog="<<c.wd_resets<<" HSI_lost="<<c.capture_drops
 << " HSO_overwrite="<<c.overwritten<<" overruns="<<c.overruns<<" collisions="<<c.collisions<<" ROM_check="<<(checksum?"PASS":"FAIL")
 << " final_4472_raw="<<w(0x4472)<<" final_CD_raw="<<r(0xcd)<<" board_frames="<<emitted<<" mask=stock_B25 offline_no_uart_client=1\n";
 summary<<report.str();
 for(auto* f:{&trace,&frames,&speed,&maps,&diag,&stats,&summary,&adc_out,&write_out,&operands,&accesses})f->finish();
 cout<<report.str();
 return !(!failed&&checksum&&c.cycles>=stop&&ev==events.size());
}catch(exception&e){cerr<<e.what()<<'\n';return 2;}

