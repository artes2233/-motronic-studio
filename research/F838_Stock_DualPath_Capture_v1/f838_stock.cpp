#include "core58.inc"
#include <filesystem>
#include <functional>
#include <iostream>
#include <sstream>
using namespace std;
namespace fs=std::filesystem;
static constexpr u64 STOP=1800019, MAX_STEPS=180000;
static constexpr unsigned TAPE_ROWS=594,TAPE_LEN=9100;
static constexpr unsigned P1=1,P2=2,D5=4,CF=8,DUAL=16;
static void need(bool x,const char* why){if(!x)throw runtime_error(why);}
static vector<u8> exact(const fs::path& p,int size){
 ifstream f(p,ios::binary|ios::ate);
 need(f&&f.tellg()==size,"exact original input size");
 f.seekg(0);vector<u8> b(size);f.read((char*)b.data(),size);need(bool(f),"original input read failed");return b;
}
struct File{
 ofstream f;unsigned rows=0,cap;
 File(fs::path p,const string& head,unsigned cap):cap(cap){
  need(!fs::exists(p),"fresh output only");
  f.open(p,ios::binary);f.exceptions(ios::badbit|ios::failbit);f<<head<<'\n';
 }
 ofstream& line(){need(++rows<=cap,"bounded observer row limit");return f;}
 void close(){f.flush();f.close();}
};
struct Input{u64 tick;string kind;unsigned id,raw;};
static vector<Input> tape(const fs::path& p){
 ifstream f(p,ios::binary|ios::ate);need(f&&f.tellg()==TAPE_LEN,"fixed sensor tape length");f.seekg(0);
 vector<Input> v;string l;
 while(getline(f,l)){
  replace(l.begin(),l.end(),';',' ');istringstream i(l);Input x{};string extra;
  need(bool(i>>x.tick>>x.kind>>x.id>>x.raw)&&!(i>>extra),"exact sensor tape syntax");
  need(x.tick<STOP&&(v.empty()||v.back().tick<=x.tick)&&v.size()<TAPE_ROWS,"sensor tape cursor");
  const bool ok=(x.kind=="BOARD"&&v.empty()&&!x.tick&&!x.id&&x.raw==32)||
     (x.kind=="ADC"&&x.id<8&&x.raw<1024)||(x.kind=="P23"&&!x.id&&x.raw<=1)||
     (x.kind=="HSI"&&x.id==1&&x.raw<=1);
  need(ok,"external input not in sensor-only scope");v.push_back(x);
 }
 need(v.size()==TAPE_ROWS,"exact sensor tape count");return v;
}
static unsigned w(const mcs96_device& c,unsigned a){return c.mem[a]|(unsigned(c.mem[u16(a+1)])<<8);}
static constexpr array<const char*,25> fields{"r1a","r1c","r20","r27","r48","r4c","r4e","r50","r52","r54","r56","r58","r5a",
 "r6e","b6","cd","d2","d4","sp","stack_word","ram46d0","ram46d1","ram44f1","b9","be"};
using State=array<unsigned,fields.size()>;
enum {R1A,R1C,R20,R27,R48,R4C,R4E,R50,R52,R54,R56,R58,R5A,R6E,B6,CD,D2,D4,SP,RA,R46D0,R46D1,R44F1,B9,BE};
static State peek(const mcs96_device& c){
 return {w(c,0x1a),w(c,0x1c),w(c,0x20),c.mem[0x27],w(c,0x48),w(c,0x4c),w(c,0x4e),w(c,0x50),w(c,0x52),w(c,0x54),
         w(c,0x56),w(c,0x58),w(c,0x5a),w(c,0x6e),c.mem[0xb6],c.mem[0xcd],c.mem[0xd2],c.mem[0xd4],w(c,0x18),w(c,w(c,0x18)),
         c.mem[0x46d0],c.mem[0x46d1],c.mem[0x44f1],c.mem[0xb9],c.mem[0xbe]};
}
static unsigned stepno=0,scope=0,bd=0,adc=0,hsi=0,p23=0;
static unsigned lifeA=0,lifeRead=0,lifeWrite=0,desc_82c2=0,desc_82c2_lookup=0,desc_829e_lookup=0,d5bc_calls=0,dual_calls=0;
static unsigned d5_start=0,d5_return=0,cf_start=0,pub_start=0,dual_start=0;
static u16 previous=0,fetched=0;
static u64 fetched_at=0;
static bool fetched_valid=false,got1=false,got2=false,doneD5=false,doneDual=false,r1a_after_return=false;
static File *steps=nullptr,*mem=nullptr,*desc=nullptr,*life=nullptr,*entries=nullptr,*marks=nullptr,*applied=nullptr;
static void fetch(u64 t,u16 p){need(!fetched_valid,"one opcode retirement per step");fetched_valid=true;fetched_at=t;fetched=p;}
static void marker(const char* name,u64 t,u16 pc,unsigned a,unsigned b){
 marks->line()<<dec<<marks->rows<<';'<<name<<';'<<stepno<<';'<<t<<';'<<hex<<pc<<dec<<';'<<a<<';'<<b<<'\n';
}
static bool watched(u16 a){
 return (a>=0x829e&&a<=0x829f)||(a>=0x82be&&a<=0x82c5)||(a>=0xf984&&a<=0xf989);
}
static void observe(u64 t,u16 ppc,u16 req,u16 a,u8 old,u8 raw,bool wr){
 if(fetched_valid)need(ppc==fetched,"native byte access actual opcode identity");
 const auto p=fetched_valid?fetched:ppc;
 const auto phase=fetched_valid?"OP":"ENTRY";
 if(!wr&&(watched(req)||watched(a))){
  desc->line()<<dec<<desc->rows<<';'<<stepno<<';'<<t<<';'<<phase<<';'<<hex<<p<<';'<<req<<';'<<a<<dec<<';'<<unsigned(raw)<<'\n';
  if(a==0x82c2){++desc_82c2;if(fetched_valid&&p==0x3640)++desc_82c2_lookup;}
  if(a==0x829e&&fetched_valid&&p==0x3640)++desc_829e_lookup;
 }
 if(a==0x46d0||req==0x46d0){
  life->line()<<dec<<life->rows<<';'<<stepno<<';'<<t<<';'<<phase<<';'<<(wr?'W':'R')
      <<';'<<hex<<p<<';'<<req<<';'<<a<<dec<<';'<<unsigned(old)<<';'<<unsigned(raw)<<'\n';
  if(!lifeA&&fetched_valid&&p==0xb880&&wr&&(scope&P1))lifeA=life->rows;
  else if(lifeA&&wr&&!lifeWrite)lifeWrite=life->rows;
  else if(lifeA&&!lifeWrite&&!wr&&!lifeRead)lifeRead=life->rows;
 }
 if(!scope)return;
 mem->line()<<dec<<mem->rows<<';'<<scope<<';'<<stepno<<';'<<t<<';'<<phase<<';'<<(wr?'W':'R')
   <<';'<<hex<<p<<';'<<req<<';'<<a<<dec<<';'<<unsigned(old)<<';'<<unsigned(raw)<<'\n';
 if((scope&D5)&&d5_return&&fetched_valid&&wr&&(a==0x1a||a==0x1b))r1a_after_return=true;
}
static void nascent(mcs96_device& c,const Input& x,unsigned seq){
 if(x.kind=="BOARD"){c.board.configure(x.raw);++bd;}
 else if(x.kind=="ADC"){c.analog[x.id]=x.raw;++adc;}
 else if(x.kind=="P23"){c.external_p23=x.raw;++p23;}
 else if(x.kind=="HSI"){c.hsi_pin(1,x.raw);++hsi;}
 applied->line()<<dec<<seq<<';'<<x.tick<<';'<<c.cycles<<';'<<x.kind<<';'<<x.id<<';'<<x.raw<<'\n';
}
static void field_out(ofstream& f,const State& s){for(auto x:s)f<<';'<<x;}
int main(int argc,char**argv)try{
 need(argc==5,"ROM MASK EXACT_SENSOR_PREFIX NEW_OUTPUT");
 const auto rom=exact(argv[1],32768),mask=exact(argv[2],8192);
 const auto inputs=tape(argv[3]);const fs::path out(argv[4]);need(fs::create_directory(out),"new output folder");
 string head="seq;scope_mask;step;tick_before;tick_fetch;tick_after;requested_pc;exec_pc;next_pc";
 for(auto n:fields)head+=";"+string(n)+"_before";
 for(auto n:fields)head+=";"+string(n)+"_after";
 auto byte_h=";step;tick;phase;kind;pc;requested_addr;cpu_addr;old_raw;value_raw";
 File pp(out/"native_steps.csv",head,12000);
 File mm(out/"native_access.csv",string("seq;scope_mask")+byte_h,29000);
 File dd(out/"descriptor_census.csv","seq;step;tick;phase;pc;requested_addr;cpu_addr;raw",8000);
 File ll(out/"46d0_lifetime.csv",string("seq")+byte_h,9000);
 File ee(out/"lookup_entries.csv","seq;step;tick;prev_pc;actual_pc;descriptor_r1a;sp;stack_return;rw6e;cd;d2;d4;b6",2200);
 File bb(out/"boundaries.csv","seq;event;step;tick;pc;value0;value1",60);
 File in(out/"applied_inputs.csv","seq;requested_tick;applied_tick;kind;index;raw",TAPE_ROWS);
 steps=&pp;mem=&mm;desc=&dd;life=&ll;entries=&ee;marks=&bb;applied=&in;
 mcs96_device c;
 copy(rom.begin(),rom.end(),c.mem.begin()+32768);
 copy(mask.begin(),mask.end(),c.mem.begin()+8192);c.device_reset();
 c.mux_enabled=false;c.echo=false;c.uart_factor=16;
 c.f425_byte_observer=observe;c.f425_opcode_observer=fetch;
 size_t cursor=0;
 function<void(mcs96_device&)> feed=[&](mcs96_device& v){
  while(cursor<inputs.size()&&inputs[cursor].tick<=v.cycles){
   const unsigned i=++cursor;nascent(v,inputs[i-1],i);
  }
 };
 c.inject=[](mcs96_device& d,void* f){(*static_cast<function<void(mcs96_device&)>*>(f))(d);};
 c.context=&feed;feed(c);
 unsigned n=0;
 for(;c.cycles<STOP&&n<MAX_STEPS;++n){
  stepno=n;const auto p=c.PC;const auto t=c.cycles;
  State before{};
  if(scope||p==0xb86f||p==0xd5b8||p==0xcf9d||p==0x363d||c.irq_requested)before=peek(c);
  if(!(scope&(P1|P2))&&p==0xb86f&&!(before[B6]&2)&&before[CD]==33){
   if(!got1&&before[D2]==30){scope|=P1;pub_start=n;marker("OPEN_829E_KNOT",t,p,before[CD],before[D2]);}
   else if(got1&&!got2&&before[D2]!=30){scope|=P2;pub_start=n;marker("OPEN_829E_NEXT",t,p,before[CD],before[D2]);}
  }
  if(!doneD5&&!(scope&D5)&&p==0xd5b8){
   scope|=D5;d5_start=n;marker("OPEN_D5B8_COMPETING_FLOW",t,p,before[R1A],before[SP]);
  }
  if(!(scope&CF)&&!lifeRead&&lifeA&&!lifeWrite&&p==0xcf9d){
   scope|=CF;cf_start=n;marker("OPEN_PRE_FIRST_46D0_READER",t,p,before[R46D0],before[R44F1]);
  }
  if(!(scope&DUAL)&&!doneDual&&p==0x363d&&before[R1A]==0x82c2){
   scope|=DUAL;dual_start=n;marker("OPEN_ACTUAL_82C2_ENTRY",t,p,before[R1A],before[RA]);
  }
  fetched_valid=false;fetched_at=0;fetched=0;
  step(c);
  need(fetched_valid&&fetched==c.PPC&&t<=fetched_at&&fetched_at<c.cycles,"real opcode retired");
  if(fetched==0x363d){
   entries->line()<<dec<<entries->rows<<';'<<n<<';'<<fetched_at<<';'<<hex<<previous<<';'<<fetched<<';'<<before[R1A]<<';'
       <<before[SP]<<';'<<before[RA]<<';'<<before[R6E]<<dec<<';'<<before[CD]<<';'<<before[D2]<<';'<<before[D4]<<';'<<before[B6]<<'\n';
   if(previous==0xd5bc&&before[R1A]==0x82c0)++d5bc_calls;
   if(before[R1A]==0x82c2)++dual_calls;
  }
  previous=fetched;
  if(scope){
   const auto after=peek(c);
   auto& f=steps->line();
   f<<dec<<steps->rows<<';'<<scope<<';'<<n<<';'<<t<<';'<<fetched_at<<';'<<c.cycles
     <<';'<<hex<<p<<';'<<fetched<<';'<<c.PC<<dec;field_out(f,before);field_out(f,after);f<<'\n';
   if((scope&(P1|P2))&&fetched==0xb880&&c.PC==0xb885){
    if(scope&P1){got1=true;marker("CLOSE_829E_KNOT_WRITE",t,fetched,before[R46D0],after[R46D0]);}
    if(scope&P2){got2=true;marker("CLOSE_829E_NEXT_WRITE",t,fetched,before[R46D0],after[R46D0]);}
    scope&=~(P1|P2);
   }
   if((scope&D5)&&!d5_return&&c.PC==0xd5bf){d5_return=n;marker("D5BC_RETURN_SEQUENTIAL_R1A",c.cycles,c.PC,after[R1A],after[R48]);}
   if((scope&D5)&&r1a_after_return){doneD5=true;scope&=~D5;marker("D5_COMPETING_FIRST_R1A_REDEFINITION",t,fetched,before[R1A],after[R1A]);}
   if((scope&CF)&&((fetched==0xcfde&&c.PC==0xcfe3)||n-cf_start>=300)){
    scope&=~CF;marker("CLOSE_46D0_READER_PASS",t,fetched,lifeRead,after[R46D1]);
   }
   if((scope&DUAL)&&(n-dual_start>=2000||(dual_calls&&c.PC>=0x8000&&fetched>=0x363d&&fetched<0x3800))){
    scope&=~DUAL;doneDual=true;marker("CLOSE_82C2_ENTRY_WINDOW",t,fetched,after[R1A],after[R48]);
   }
   need(!(scope&(P1|P2))||n-pub_start<10000,"bounded F838 publication window");
   if((scope&D5)&&n-d5_start>=4200){scope&=~D5;doneD5=true;marker("D5_COMPETING_FORWARD_BOUND",t,fetched,after[R1A],after[R48]);}
  }
  if(c.board.enabled)c.board.advance(c.cycles);
  need(!c.resets&&!c.wd_resets&&!c.capture_drops&&!c.overwritten&&!c.overruns&&!c.collisions,"VM reset or signal loss");
 }
 need(c.cycles>=STOP&&n<MAX_STEPS&&cursor==inputs.size(),"terminal or tape incomplete");
 need(equal(rom.begin(),rom.end(),c.mem.begin()+32768)&&equal(mask.begin(),mask.end(),c.mem.begin()+8192),"original image inequality");
 need(c.output.empty(),"unexpected UART bytes without client");
 const bool complete=got1&&got2&&doneD5&&lifeRead&&lifeWrite;
 pp.close();mm.close();dd.close();ll.close();ee.close();bb.close();in.close();
 ostringstream s;
 s<<"status="<<(complete?"complete":"bounded_partial")<<" steps="<<n<<" requested_tick="<<STOP<<" terminal_tick="<<c.cycles
  <<" applied="<<cursor<<'/'<<inputs.size()<<" ADC="<<adc<<" BOARD="<<bd<<" HSI="<<hsi<<" P23="<<p23<<" steps_observed="<<pp.rows
  <<" bytes_observed="<<mm.rows<<" descriptor_rows="<<dd.rows<<" lookup_entries="<<ee.rows
  <<" data_low_82C2="<<desc_82c2<<" lookup_low_82C2="<<desc_82c2_lookup<<" lookup_entries_82C2="<<dual_calls
  <<" lookup_low_829E="<<desc_829e_lookup<<" lookup_entries_D5BC_82C0="<<d5bc_calls
  <<" first_pub_46D0_seq="<<lifeA<<" first_46D0_read_seq="<<lifeRead<<" first_46D0_overwrite_seq="<<lifeWrite
  <<" native_46D0_rows="<<ll.rows<<" no_uart_client=1 uart_output="<<c.output.size()
  <<" reset="<<c.resets<<" watchdog="<<c.wd_resets<<" HSI_lost="<<c.capture_drops<<" HSI_late="<<c.delayed_tags
  <<" HSO_overwrite="<<c.overwritten<<" overruns="<<c.overruns<<" collisions="<<c.collisions
  <<" rom_bytes_unchanged=1 mask_bytes_unchanged=1\n";
 ofstream f(out/"summary.txt",ios::binary);f.exceptions(ios::badbit|ios::failbit);f<<s.str();f.close();
 cout<<s.str();return complete?0:3;
}catch(const exception& e){cerr<<e.what()<<'\n';return 2;}
