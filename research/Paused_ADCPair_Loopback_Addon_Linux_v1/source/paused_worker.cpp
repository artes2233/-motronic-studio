#include "core58.inc"
#include <filesystem>
#include <sstream>
#include <iostream>
#include <iomanip>
#include <functional>
#include <unistd.h>
using namespace std; namespace fs=std::filesystem;
static vector<u8> readfile(fs::path p){
 ifstream in(p,ios::binary|ios::ate);if(!in||in.tellg()>65536)throw runtime_error("file missing or too large");
 vector<u8> v((size_t)in.tellg());in.seekg(0);in.read((char*)v.data(),v.size());
 if(!in)throw runtime_error("read failed");return v;
}
static constexpr unsigned LAB_HORIZON=4321019;
static unsigned decimal(const string& s,unsigned maxval){
 if(s.empty()||s.size()>8||(s.size()>1&&s[0]=='0'))throw runtime_error("not a canonical decimal");
 for(const unsigned char c:s)if(c<'0'||c>'9')throw runtime_error("not a decimal");
 const auto v=stoul(s);if(v>maxval)throw runtime_error("decimal range");
 return unsigned(v);
}
struct Change{u64 t;string kind;unsigned id,v;};
static vector<Change> scenario(fs::path p){
 vector<Change> expected={{0,"BOARD",0,32},{0,"P23",0,1}};
 const unsigned raw[]={433,222,349,444,555,666,777,888};
 for(unsigned i=0;i<8;++i)expected.push_back({0,"ADC",i,raw[i]});
 for(unsigned g=0,base=120000;base+2000<LAB_HORIZON;++g,base+=240000){
  for(unsigned k=1;k<=116&&base+2000*k<LAB_HORIZON;++k)expected.push_back({base+2000*k,"HSI",1,k&1});
  if(g&1){
   if(base+6000<LAB_HORIZON)expected.push_back({base+6000,"P23",0,0});
   if(base+11000<LAB_HORIZON)expected.push_back({base+11000,"P23",0,1});
  }
 }
 stable_sort(expected.begin()+10,expected.end(),[](const Change&a,const Change&b){
  return a.t!=b.t?a.t<b.t:a.kind=="HSI"&&b.kind=="P23";
 });
 const auto data=readfile(p);
 string bytes;
 for(const auto&e:expected)bytes+=to_string(e.t)+";"+e.kind+";"+to_string(e.id)+";"+to_string(e.v)+"\n";
 if(bytes!=string(data.begin(),data.end()))throw runtime_error("exact initial-only tape required");
 return expected;
}
static void apply_event(mcs96_device& c,const Change& e){
 if(e.kind=="P23"){c.external_p23=e.v;return;}
 if(e.kind=="BOARD"){
  if(e.t||c.board.enabled)throw runtime_error("BOARD startup only");
  c.board.configure(e.v);return;
 }
 if(e.kind=="ADC"&&!e.t&&e.id<8&&e.v<=1023){c.analog[e.id]=e.v;return;}
 if(e.kind=="HSI"&&e.id==1){c.hsi_pin(1,e.v);return;}
 throw runtime_error("unsupported initial tape event");
}


#include "bounded.inc"
static bounded::File adc_out,write_out,life_out,ram_out,read_out;
static u64 life_seq=0;
static void track_sample(char,u16,u16);
static void life_record(u64 t,u16 p,const char* kind,u16 a,u16 v,int aux){
 char code=kind[0]=='r'?(kind[1]=='a'?(kind[4]=='r'?'r':'w'):kind[2]=='a'?'R':'Z'):kind[0]=='o'?'O':kind[0]=='s'?'S':kind[0]=='b'?'B':kind[0]=='c'?'C':'A';
 auto& out=(code=='r'||code=='w')?ram_out:(code=='R'?read_out:life_out);
 out<<dec<<++life_seq<<';'<<t<<';'<<hex<<p<<dec<<';'<<code<<';'<<hex<<a<<dec<<';'<<v<<';'<<aux<<'\n';
 track_sample(code,a,v);
}
static bool changed[2]{false,false};
static bool seen_pair[2]{false,false};
static unsigned target_raw[2]{0,0};
static void track_sample(char code,u16 a,u16 v){
 if(code!='S')return;
 for(unsigned j=0;j<2;++j)if((a&7)==j*2&&changed[j]&&v==target_raw[j])seen_pair[j]=true;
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
 fs::path dir=argv[4];auto stop=decimal(argv[5],LAB_HORIZON);
 if(rom.size()!=32768||mask.size()!=8192||!fs::is_directory(dir)||stop!=LAB_HORIZON)
  throw runtime_error("wrong paused model profile");
 mcs96_device c;
 copy(rom.begin(),rom.end(),c.mem.begin()+32768);copy(mask.begin(),mask.end(),c.mem.begin()+8192);
 life_out.open(dir/"adc_lifecycle.csv");life_out<<"seq;cycle;pc;kind;address_hex;value;aux\n";
 ram_out.open(dir/"adc_ram_access.csv");ram_out<<"seq;cycle;pc;kind;address_hex;value;aux\n";
 read_out.open(dir/"adc_result_reads.csv");read_out<<"seq;cycle;pc;kind;address_hex;value;aux\n";
 c.adc_lifecycle=life_record;
 c.device_reset();c.mux_enabled=false;c.uart_factor=16;c.echo=false;
 adc_out.open(dir/"adc_conversions.csv");adc_out<<"cycle;pc;command;selector;raw10\n";c.adc_observer=adc_record;
 write_out.open(dir/"bus_outputs.csv");write_out<<"cycle;pc;address;byte\n";c.observer=write_record;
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
 bounded::File inputs(dir/"live_inputs.csv"),boundaries(dir/"live_boundaries.csv"),resume(dir/"live_resume.csv");
 inputs<<"event;revision;queued_tick;target_tick;actual_tick;channel;old_raw10;new_raw10;native_seq;pc_hex\n";
 boundaries<<"status;revision;pid;cycle;steps;pc_hex;native_seq;pending;applied_pairs;raw0;raw2;sample_seen;fingerprint\n";
 resume<<"revision;from_step;from_cycle;from_pc_hex;from_native_seq;first_done_step;first_done_cycle;executed_pc_hex;next_pc_hex;first_done_native_seq\n";
 struct Pair{unsigned rev=0,target=0,old0=0,old2=0,new0=0,new2=0;u64 queued=0;};
 Pair pending;unsigned applied=0,queued=0,expected_resume=0;
 size_t ev=0;function<void(mcs96_device&)> feed=[&](mcs96_device& d){
  while(true){
   bool a=ev<events.size()&&events[ev].t<=d.cycles;
   bool b=pending.rev&&pending.target<=d.cycles;
   if(!a&&!b)break;
   if(b&&(!a||pending.target<events[ev].t)){
    const auto p=pending;
    if(d.analog[0]!=p.old0||d.analog[2]!=p.old2)throw runtime_error("paired expected-old mismatch");
    d.analog[0]=p.new0;d.analog[2]=p.new2;
    target_raw[0]=p.new0;target_raw[1]=p.new2;changed[0]=changed[1]=true;seen_pair[0]=seen_pair[1]=false;
    for(unsigned j=0;j<2;++j){
     unsigned ch=j*2,v=j?p.new2:p.new0,old=j?p.old2:p.old0;
     life_record(d.cycles,d.PPC,"apply",ch,v,int(p.target));
     inputs<<"APPLIED;"<<dec<<p.rev<<';'<<p.queued<<';'<<p.target<<';'<<d.cycles<<';'<<ch<<';'<<old<<';'<<v<<';'<<life_seq<<';'<<hex<<d.PPC<<'\n';
    }
    pending={};++applied;
   }else{
    const auto& e=events[ev++];apply_event(d,e);
    if(e.kind=="ADC")life_record(d.cycles,d.PPC,"apply",e.id,e.v,int(e.t));
   }
  }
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
 auto advance=[&](unsigned target,unsigned revision){
 expected_resume=revision;
 while(c.cycles<target&&n<500000){
  if(!n||c.cycles>=sampled){
   row();sampled=c.cycles+16000;
   for(auto a:{0x463c,0x463d,0x463e,0x463f,0x4640,0x4641,0x4642,0x4643,0x4649,0x46ce})
    stats<<dec<<c.cycles<<';'<<hex<<a<<dec<<';'<<r(a)<<'\n';
  }
  auto p=c.PC;auto t=c.cycles;auto f6=r(0x4006),f7=r(0x4007),fe=r(0x400e),oldEnd=w(0x4102),a8=r(0xa8);
  const u64 before_seq=life_seq;const unsigned before_step=n;
  step(c);++n;
  if(expected_resume){
   resume<<dec<<expected_resume<<';'<<before_step<<';'<<t<<';'<<hex<<p<<dec<<';'<<before_seq
         <<';'<<n<<';'<<c.cycles<<';'<<hex<<c.PPC<<';'<<c.PC<<dec<<';'<<life_seq<<'\n';
   expected_resume=0;
  }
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
 if(n>=500000&&c.cycles<target)failed=true;
 };
 auto fingerprint=[&](){
  // Continuity observation, not cryptographic attestation and not a RAM dump.
  u64 d=14695981039346656037ULL;
  auto byte=[&](unsigned b){d^=b&255;d*=1099511628211ULL;};
  auto word=[&](u64 x){for(unsigned i=0;i<8;++i)byte(unsigned(x>>(8*i)));};
  for(const auto x:c.mem)byte(x);
  for(const auto x:c.analog)word(x);
  for(const u64 x:{u64(c.PC),u64(c.PPC),u64(c.PSW),u64(c.inst_state),u64(c.cycles),u64(n),life_seq,
      u64(c.t1),u64(c.t2count),u64(c.adc_result),u64(c.adc_deadline),u64(c.busy_at),u64(c.pending_irq)})word(x);
  ostringstream s;s<<hex<<setw(16)<<setfill('0')<<d;return s.str();
 };
 auto state=[&](const string& name,unsigned rev,bool sealed=false){
  const auto fp=fingerprint();ostringstream pc;pc<<hex<<c.PC;
  const unsigned sampled_bits=(seen_pair[0]?1u:0u)|(seen_pair[1]?2u:0u);
  boundaries<<name<<';'<<dec<<rev<<';'<<getpid()<<';'<<c.cycles<<';'<<n<<';'<<pc.str()<<';'<<life_seq
            <<';'<<bool(pending.rev)<<';'<<applied<<';'<<c.analog[0]<<';'<<c.analog[2]<<';'<<sampled_bits<<';'<<fp<<'\n';
  if(!sealed){boundaries.flush();inputs.flush();resume.flush();life_out.flush();read_out.flush();ram_out.flush();}
  else boundaries.finish();
  cout<<"{\"status\":\""<<name<<"\",\"revision\":"<<dec<<rev<<",\"pid\":"<<getpid()<<",\"horizon\":"<<stop
      <<",\"cycle\":"<<c.cycles<<",\"steps\":"<<n<<",\"pc_hex\":\""<<pc.str()<<"\",\"native_seq\":"<<life_seq
      <<",\"pending\":"<<bool(pending.rev)<<",\"applied_pairs\":"<<applied<<",\"raw0\":"<<c.analog[0]
      <<",\"raw2\":"<<c.analog[2]<<",\"sample_seen\":"<<sampled_bits<<",\"fingerprint\":\""<<fp<<"\"}\n"<<flush;
 };
 auto bounded_line=[](string& s){
  s.clear();
  for(char ch;cin.get(ch);){
   if(ch=='\n')return true;
   if(s.size()>=110||ch<32||ch>126)throw runtime_error("invalid command frame");
   s.push_back(ch);
  }
  if(!s.empty())throw runtime_error("partial command frame");
  return false;
 };
 unsigned rev=0;bool finishing=false;
 state("READY",0);
 for(string line;!finishing&&!failed&&bounded_line(line);){
  if(rev>=20)throw runtime_error("command cap");
  istringstream x(line);string op,r,p,o0,o2,v0,v2,extra;
  if(!(x>>op>>r)||decimal(r,20)!=rev+1)throw runtime_error("wrong or repeated revision");
  ++rev;
  if(op=="OBS"){
   if(x>>extra)throw runtime_error("unexpected OBS argument");
   state("PAUSED",rev);
  }else if(op=="ADVANCE"){
   if(!(x>>p)||(x>>extra))throw runtime_error("ADVANCE arguments");
   const unsigned target=decimal(p,LAB_HORIZON);
   if(target<=c.cycles)throw runtime_error("ADVANCE is not future");
   advance(target,rev);
   if(failed||c.cycles<target||c.cycles>target+128)throw runtime_error("advance limit or native fault");
   state("PAUSED",rev);
  }else if(op=="QUEUE"){
   if(!(x>>p>>o0>>o2>>v0>>v2)||(x>>extra))throw runtime_error("QUEUE arguments");
   const unsigned t=decimal(p,LAB_HORIZON),o_0=decimal(o0,1023),o_2=decimal(o2,1023),
       v_0=decimal(v0,767),v_2=decimal(v2,767);
   if(!n||t<c.cycles+1024||t>stop-200000||!(t&1)||queued>=2||pending.rev||
      (applied&&!(seen_pair[0]&&seen_pair[1]))||o_0!=c.analog[0]||o_2!=c.analog[2]||
      v_0<256||v_2<256||v_0==o_0||v_2==o_2)throw runtime_error("pair rejected");
   pending={rev,t,o_0,o_2,v_0,v_2,c.cycles};++queued;
   for(unsigned j=0;j<2;++j)inputs<<"QUEUED;"<<dec<<rev<<';'<<c.cycles<<';'<<t<<';'<<c.cycles<<';'<<j*2
        <<';'<<(j?o_2:o_0)<<';'<<(j?v_2:v_0)<<";0;"<<hex<<c.PC<<'\n';
   state("QUEUED",rev);
  }else if(op=="SEAL"){
   if((x>>extra)||c.cycles<stop||pending.rev||!applied||queued!=applied||!seen_pair[0]||!seen_pair[1]||ev!=events.size())
    throw runtime_error("seal rejected");
   finishing=true;
  }else throw runtime_error("unexpected live command");
 }
 if(!finishing||failed)throw runtime_error("unsealed worker");
 row();
 const bool pins=equal(rom.begin(),rom.end(),c.mem.begin()+32768)&&equal(mask.begin(),mask.end(),c.mem.begin()+8192);
 if(!pins)throw runtime_error("stock guest ROM or mask changed");
 ostringstream report;
 report<<"status=complete steps="<<n<<" model_cycles="<<c.cycles
       <<" events="<<ev+2*applied<<'/'<<events.size()+2*queued<<" resets="<<c.resets<<" watchdog="<<c.wd_resets
       <<" HSI_lost="<<c.capture_drops<<" HSO_overwrite="<<c.overwritten<<" overruns="<<c.overruns<<" collisions="<<c.collisions
       <<" ROM_check=PASS final_4472_raw="<<w(0x4472)<<" final_CD_raw="<<r(0xcd)<<" board_frames="<<emitted
       <<" mask=stock_B25 offline_no_uart_client=1\n";
 summary<<report.str();
 for(auto* f:{&trace,&frames,&speed,&maps,&diag,&stats,&summary,&adc_out,&write_out,&life_out,&ram_out,&read_out,&inputs,&resume})f->finish();
 state("SEALED",rev,true);
 return 0;


}catch(exception&e){cerr<<e.what()<<'\n';return 2;}

