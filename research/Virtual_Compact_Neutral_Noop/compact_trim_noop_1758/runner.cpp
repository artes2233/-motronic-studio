// Virtual stock compact diagnostic-entry smoke. No hardware backend.
#include "core58.inc"
#include <filesystem>
#include <iostream>
#include <sstream>
#include <iomanip>
using namespace std;
namespace fs=std::filesystem;
static ofstream ser,trimlog;
static const mcs96_device* observe_dev;
static bool unexpected_trim=false,enabled_noop=false;
static unsigned post_init_writes=0;
static void trim_record(u64 t,u16 pc,u16 a,u8 v,bool wr){
 if(a<0x4303||a>0x430e)return;
 const auto &c=*observe_dev;
 trimlog<<dec<<t<<';'<<hex<<pc<<';'<<(wr?'W':'R')<<';'<<a<<';'<<unsigned(v)<<';'<<unsigned(c.mem[0xc7])
  <<';'<<unsigned(c.mem[0xb9])<<';'<<unsigned(c.mem[0x68]+256*c.mem[0x69])<<'\n';
 const u8 neutral=a==0x4303?0x1e:a<=0x4306?0x80:0;
 bool named_consumer=pc==0xa362||pc==0x9b83||pc==0xb7ba||pc==0xd3ba||pc==0xe634;
 // Initial RAM setup writes before any trim enable are not live corrections.
 if(wr&&(c.mem[0xb9]&4)){
  ++post_init_writes;
  if(!enabled_noop||pc!=0x2730||a!=0x4304||v!=0x80||post_init_writes!=1)unexpected_trim=true;
 }
 if(!wr&&named_consumer&&v!=neutral)unexpected_trim=true;
}
static void txlog(u64 t,u16 pc,u8 a,u8 v,u8 con,u16 baud,bool busy,u64 deadline){
 ser<<dec<<t<<';'<<hex<<pc<<';'<<unsigned(a)<<';'<<unsigned(v)<<';'<<unsigned(con)<<';'<<baud<<';'<<dec<<busy<<';'<<deadline<<'\n';
}
struct Input{u64 t;string kind;unsigned i,v;};
static vector<Input> read_inputs(const char* f){
 ifstream in(f); if(!in)throw runtime_error("scenario missing");
 vector<Input> r;string line;
 while(getline(in,line)){
  replace(line.begin(),line.end(),';',' ');istringstream s(line);Input x;string extra;
  if(!(s>>x.t>>x.kind>>x.i>>x.v)||(s>>extra))throw runtime_error("bad input");
  if(!((x.kind=="ADC"&&x.i<8&&x.v<1024)||(x.kind=="P23"&&x.i==0&&x.v<=1)||(x.kind=="HSI"&&x.i==1&&x.v<=1)||
       (x.kind=="BOARD"&&x.t==0&&x.i==0&&x.v==32)) || (!r.empty()&&r.back().t>x.t))
     throw runtime_error("input domain");
  r.push_back(x);
 }
 return r;
}
static void apply_input(mcs96_device& c,const Input& e){
 if(e.kind=="ADC")c.analog[e.i]=e.v;
 if(e.kind=="HSI")c.hsi_pin(e.i,e.v);
 if(e.kind=="P23")c.external_p23=e.v;
 if(e.kind=="BOARD")c.board.configure(e.v);
}
struct RX{
 struct R { u64 start;u8 value; };
 static constexpr u64 bit=128; // exact external fixture bit, tau units, conditional modeled divider
 vector<R> q; size_t i=0;unsigned pos=0;bool drop=false;u8 val=0;bool ninth=false;
 ofstream &f;
 explicit RX(ofstream& s):f(s){}
 static unsigned line(const R& r,u64 t){
  if(t<r.start)return 1; u64 x=(t-r.start)/bit;
  return x==0?0:x<=8?(r.value>>(x-1))&1:x==9?0:1;
 }
 void schedule(u64 t,u8 v){
  if(!q.empty()&&t<q.back().start+11*bit)throw runtime_error("tester overlap");
  q.push_back({t,v});f<<"tx;"<<q.size()<<';'<<t<<";0;0;"<<unsigned(v)<<";0;0;0\n";
 }
 void feed(mcs96_device& d){
  while(i<q.size()){
   auto r=q[i];u64 due=r.start+pos*bit+(pos?bit/2:0);
   if(3*d.cycles<due)return;
   if(pos==0){val=0;ninth=false;drop=(d.con&0x0b)!=0x0b||d.baud!=0x8000;}
   auto b=line(r,due);
   if((d.con&0x0b)!=0x0b||d.baud!=0x8000)drop=true;
   if(pos>=1&&pos<=8)val|=b<<(pos-1);
   if(pos==9)ninth=b;
   f<<"sample;"<<i+1<<';'<<r.start<<';'<<pos<<';'<<due<<';'<<b<<';'<<3*d.cycles<<';'<<unsigned(d.con)<<';'<<d.baud<<'\n';
   if(pos==10){
    if(!drop){d.receive9(val,ninth,!b);f<<"arrived;"<<i+1<<';'<<r.start<<';'<<pos<<';'<<due<<';'<<unsigned(val)<<';'<<3*d.cycles<<';'<<unsigned(d.con)<<';'<<d.baud<<'\n';}
    else f<<"dropped;"<<i+1<<';'<<r.start<<";0;0;0;0;0;0\n";
    ++i;pos=0;
   }else ++pos;
  }
 }
};
static unsigned w(const mcs96_device& d,unsigned a){return d.mem[a]+256*d.mem[a+1];}
int main(int argc,char**argv){
 if(argc!=6)return 1;
 fs::path out(argv[4]); if(!fs::create_directory(out))return 2;
 auto mode=string(argv[5]);if(mode!="control"&&mode!="neutral_noop")return 3;
 enabled_noop=mode=="neutral_noop";
 auto e=read_inputs(argv[3]);
 mcs96_device c;
 {ifstream a(argv[1],ios::binary), b(argv[2],ios::binary);
  a.read((char*)c.mem.data()+0x8000,0x8000);
  b.read((char*)c.mem.data()+0x2000,0x2000);
  if(a.gcount()!=0x8000||b.gcount()!=0x2000)return 4;
  if(c.mem[0xeaf8]!=0xfc||c.mem[0xf99c]!=0xcf||c.mem[0xf99d]!=0xf8)return 5;
  unsigned sum=0;for(unsigned i=0xea00;i<0xf99c;i++)sum=(sum+c.mem[i])&65535;
  if(sum!=0xcff8)return 6;
 }
 array<u8,0x8000> exact_rom;
 copy_n(c.mem.begin()+0x8000,0x8000,exact_rom.begin());
 c.device_reset();c.echo=false;c.uart_factor=43;
 // External released-high modeled line. This is not ECU RAM or UART register injection.
 c.input_bus[0x40]=2;
 ser.open(out/"serial.csv");ser<<"cycle;pc;addr;value;con_before;baud_before;busy_before;deadline\n";
 c.serial_observer=txlog;
 trimlog.open(out/"trim.csv");trimlog<<"cycle;pc;rw;address;value;c7;b9;r68\n";
 observe_dev=&c;c.ram_observer=trim_record;
 ofstream f(out/"wire_in.csv");f<<"event;packet;start_tau;bit;due_tau;value;observed_tau;con;baud\n";
 RX tester(f);size_t ei=0;
 struct Context{vector<Input>& e;size_t& ei;RX& tester;};
 Context x{e,ei,tester};
 auto feed=[](mcs96_device& d,void* q){auto& x=*static_cast<Context*>(q);while(x.ei<x.e.size()&&x.e[x.ei].t<=d.cycles)apply_input(d,x.e[x.ei++]);x.tester.feed(d);};
 c.inject=feed;c.context=&x;feed(c,&x);
 ofstream pc(out/"native.csv");
 pc<<"cycle;pc;next;preC6;postC6;preC7;postC7;preB9;postB9;raw4472;spcon;baud;source;value;ptr_after;adctrl;state;ddesc;interrupt_mask;status;r1e_pre;r21_pre;internal_e2_pre\n";
 ofstream summary(out/"summary.txt");ofstream raw(out/"uart.bin",ios::binary);
 vector<unsigned> counts(65536);
 // Both cases configure the same single diagnostic read descriptor: slot0 -> 4304.
 // Treatment only sends one exact no-op byte that equals the neutral value already present.
 // Deliberately no arbitrary-address, arbitrary-value, retry, or physical transport API.
 const vector<u8> request{6,1,1,1,0x43,0x04,3};
 const vector<u8> noop{8,3,2,0x53,1,0,2,0x80,3};
 unsigned n=0;size_t seen=0;unsigned ack=0,noop_ack=0,bcount=0,bursts=0;string status="time_limit";
 bool noop_issued=false;
 tester.schedule(6600000,request[0]);
 auto is_watch=[](u16 p){switch(p){
   case 0x21c8:case 0x21cd:case 0x241f:case 0x24af:case 0x2511:case 0x257c:case 0x25f6:
   case 0x2602:case 0x26bc:case 0x26c3:case 0x26d5:case 0x26f4:
   case 0x271b:case 0x2725:case 0x2730:case 0x2bc7:case 0x2bca:case 0x2bcd:case 0x282b:case 0x2c18:case 0x2c1b:case 0x21e9:case 0x21ec:
   case 0x21f2:case 0x21fc:case 0x224e:case 0x225c:case 0x2261:case 0x2273:case 0x2284:
   case 0x228e:case 0x2297:case 0xe9ad:case 0xe9b9:case 0x2ec5:case 0x2ecb:case 0x2ed4:
   case 0x3048:case 0x230a:
   case 0x8dec:case 0x8df1:case 0x8df4:case 0x8df7:case 0x8dfc:
   case 0xb466:case 0xb63e:case 0xb732:case 0xb74f:case 0xb755:case 0xb75b:
   return true;default:return false;
  }};
 try{
  for(n=0;n<700000&&c.cycles<9000000;n++){
   u16 p=c.PC;u64 t=c.cycles;auto b6=c.mem[0xc6],b7=c.mem[0xc7],b9=c.mem[0xb9];
   unsigned src=w(c,0x78),rr=w(c,0x4472),stk=c.PSW&255;
   unsigned watched=p==0x21c8||p==0x24af||p==0x2511?c.rx:c.mem[src];
   unsigned r1e=w(c,0x1e),r21=c.mem[0x21],rE2=c.mem[0xe2];
   if(p==0x2730 && (!enabled_noop||!noop_issued||post_init_writes||r1e!=0x4304||r21!=0x80
      ||!(b6&1)||(b7&1)||!(b7&4)||!(b9&4)))throw runtime_error("guard: prohibited write state");
   if(p==0x282b||p==0x2751||p==0x2779||p==0x278d||p==0x27d8||p==0x27f1||p==0x280a)
      throw runtime_error("guard: alternate store path");
   auto r=c.resets;
   step(c);
   if(c.PPC==p){
    ++counts[p];
    if(is_watch(p)){
     pc<<dec<<t<<';'<<hex<<p<<';'<<c.PC<<';'<<unsigned(b6)<<';'<<unsigned(c.mem[0xc6])<<';'<<unsigned(b7)<<';'<<unsigned(c.mem[0xc7])<<';'
       <<unsigned(b9)<<';'<<unsigned(c.mem[0xb9])<<';'<<rr<<';'<<unsigned(c.con)<<';'<<c.baud<<';'<<src<<';'<<watched<<';'<<w(c,0x7a)
       <<';'<<unsigned(c.adcmd)<<';'<<unsigned(c.mem[0x4673])<<';'<<w(c,0x4508)<<';'<<stk<<';'<<unsigned(c.status)
       <<';'<<r1e<<';'<<r21<<';'<<rE2<<'\n';
    }
    if(p==0x2ed4)++bursts;
   }
   if(unexpected_trim){status="nonneutral_trim_unexpected";break;}
   if(r!=c.resets){status="reset_fail";break;}
   while(seen<c.output.size()){
    u8 value=c.output[seen++];
    if(ack<request.size()-1){
     if(value!=u8(~request[ack]))throw runtime_error("guard: unexpected read-descriptor complement");
     ++ack;tester.schedule(3*c.cycles+45600,request[ack]);
    }else if(noop_issued&&noop_ack<noop.size()-1){
     if(value!=u8(~noop[noop_ack]))throw runtime_error("guard: unexpected no-op complement");
     ++noop_ack;tester.schedule(3*c.cycles+45600,noop[noop_ack]);
    }else{
     if(bcount%8==0 && value!=0x80)throw runtime_error("guard: no neutral readback");
     ++bcount;
     // Causality of sending is only after the second externally received full 8-byte group.
     if(enabled_noop && !noop_issued && bcount==16){
       noop_issued=true;tester.schedule(3*c.cycles+45600,noop[0]);
     }
    }
   }
   if(bursts>=4&&bcount>=32 && !(c.mem[0xc7]&32)){
     if(enabled_noop&&(post_init_writes!=1||noop_ack!=8||tester.i!=16))
        throw runtime_error("guard: no-op not complete");
     if(!enabled_noop&&post_init_writes)throw runtime_error("guard: control wrote");
     status="four_complete";break;
   }
  }
 }catch(const exception& er){status=string("exception: ")+er.what();}
 if(!equal(exact_rom.begin(),exact_rom.end(),c.mem.begin()+0x8000))status="ROM_changed";
 summary<<"status="<<status<<" steps="<<n<<" cycles="<<c.cycles<<" ack="<<ack<<" bursts="<<bursts<<" rx="<<tester.i
        <<" software_resets="<<c.resets<<" watchdog_resets="<<c.wd_resets<<" overrun="<<c.overruns<<" collision="<<c.collisions
        <<" hsi_lost="<<c.capture_drops<<" uart_bytes="<<c.output.size()<<" noop_ack="<<noop_ack
        <<" readback_data_bytes="<<bcount<<" post_init_trim_writes="<<post_init_writes<<" final_C6_hex="<<hex<<unsigned(c.mem[0xc6])
        <<" final_C7_hex="<<unsigned(c.mem[0xc7])<<" final_B9_hex="<<unsigned(c.mem[0xb9])<<dec<<'\n';
 summary<<"final_r68_hex="<<hex<<w(c,0x68)<<" selected_f8_byte_hex="<<unsigned(c.mem[(w(c,0x68)+0xf8)&65535])
   <<" final_4004_hex="<<unsigned(c.mem[0x4004])<<dec<<'\n';
 for(unsigned i=0;i<counts.size();++i)if(counts[i])summary<<hex<<i<<';'<<dec<<counts[i]<<'\n';
 raw.write((char*)c.output.data(),c.output.size());
 cout<<status<<'\n';return 0;
}


