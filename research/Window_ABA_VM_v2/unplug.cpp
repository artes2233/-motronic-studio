// VM-only scheduling experiment. The host can request only one fixed read.
#define main unused_studio_main
#include "studio_m50_cycle_host.cpp"
#undef main
using Bytes=vector<u8>;
static FILE* logf1;
static void ev(u64 t,const char *s,unsigned a=0,unsigned b=0){
 if(logf1)fprintf(logf1,"%llu,%s,%u,%u\n",t,s,a,b);
}
static u8 sum8(const Bytes& b,int start){
 unsigned n=0;for(size_t i=start;i+1<b.size();i++)n+=b[i];return u8(n);
}
#include "client.hpp"
// Explicit replacement of the ECU-side decision at FD28 only in experimental runs.
// The original status register, TI timing, serial hardware, command parser and
// reply assembly run unchanged. No synthetic response bytes are generated.
struct Window {
 u64 width,deadline=0,previous=0;
 bool due=false,boundary=false;
 unsigned every=1,frames=0,count=0,timeouts=0,expiredEcho=0;
 Window(u64 w):width(w){}
 void finished(mcs96_device& c){
  // firmware's own TX counter wraps to zero at the last byte of a packet.
  if(width && c.mem[0x4804]==0 && c.mem[0x480d]==0){
   if(previous==26 && (++frames%every)==0){
    deadline=c.cycles+width;boundary=true;count++;ev(c.cycles,"window",count);
   }
   previous=0;
  }
 }
 void on_send(){++previous;}
 void decide(mcs96_device& c){
  if(!width)return;
  // Poll already sampled RI and TI. FD28 has just retired.
  if(c.PC!=0xfd2b&&c.PC!=0xfd2e)throw runtime_error("branch");
  if(!boundary)return;
  due|=c.PC==0xfd2e;
  if(!c.busy&&!c.rx_unread&&c.mem[0x480b]){
    c.mem[0x480b]=0;expiredEcho++;ev(c.cycles,"expire_echo");
  }
  if(c.mem[0x4806]&&c.cycles<deadline){
    // Absolute limit from start of this slot, never renewed by junk.
    if(deadline==anchor+width)deadline=anchor+520000;
  }
  if(c.mem[0x480d]){
   // A reply starts at counter 1. State 0 would emit a stray AA.
   if(c.mem[0x4804]==0){c.mem[0x4804]=1;c.mem[0x4805]=0;ev(c.cycles,"reply_slot");}
   deadline=c.cycles;
  }
  if(c.cycles>=deadline&&due&&!c.busy){
   if(c.mem[0x4806]){
    c.mem[0x4806]=0;timeouts++;ev(c.cycles,"abandon_partial");
   }
   c.PC=0xfd2e;boundary=due=false;ev(c.cycles,"resume");
  }else c.PC=0xfd2b;
 }
 u64 anchor=0;
};

int main(int argc,char**argv){
 if(argc!=10)return 2;
 string profile=argv[1],plan=argv[7];
 auto rom=readfile(argv[2]),mask=readfile(argv[3]);
 assert(rom.size()==32768&&mask.size()==8192);
 mcs96_device c;
 copy(rom.begin(),rom.end(),c.mem.begin()+32768);
 copy(mask.begin(),mask.end(),c.mem.begin()+8192);
 c.device_reset();c.echo=atoi(argv[5]);c.external_p23=1;c.mux_enabled=true;
 for(auto e:scenario(argv[4]))apply_event(c,e);
 ModelCrank crank;crank.half=0;
 c.analog[0]=400;c.analog[2]=(profile=="P951"?406:225);c.analog[3]=520;
 c.analog[6]=512;c.mux_analog[0]=728;c.mux_analog[1]=260;
 c.context=&crank;c.inject=[](mcs96_device&d,void*p){((ModelCrank*)p)->advance(d);};
 bool entered=false;u64 wake=0;
 int every=atoi(argv[6]);Window window(every?112000:0);window.every=every;
 Client client(plan);
 logf1=fopen(argv[9],"w");assert(logf1);fprintf(logf1,"tick,event,value,aux\n");
 unsigned overlap=0;
 while(c.cycles<8000000ull*atoi(argv[8])){
  if(!crank.half&&c.cycles>=500000)crank.set(c,1800000);
  if(profile=="ZERO"&&!entered&&(c.con&8)){if(!wake)wake=c.cycles+9000;if(c.cycles>=wake){c.receive(0xa5);entered=true;ev(c.cycles,"entry");}}
  int v=client.disconnected?-1:client.outbound(c.cycles);
  if(v>=0){if(c.busy)overlap++;c.receive(v);}
  auto tx=c.output.size();
  auto hi=c.mem[0x49],cal=c.mem[0x582c];
  step(c);c.board.advance(c.cycles);
  if(c.PPC==0xfd28)window.decide(c);
  if(c.PPC==0xfaac)ev(c.cycles,"parse",c.mem[0x1e]);
  if(c.PPC==0xff50)ev(c.cycles,"guest_read",c.mem[0x1e],c.OP1);
  if(cal!=c.mem[0x582c])ev(c.cycles,"cell_change",c.mem[0x582c],c.PPC);
  if((plan=="aba"||plan=="loss")&&c.cycles>1000000){
   if((c.PPC==0x3703||c.PPC==0x3722)&&(c.OP1==0x582c||c.OP1==0xf22c)){
    u8 raw=c.PPC==0x3703?u8(hi-c.mem[0x49]):u8(c.mem[0x49]-hi);
    assert(c.PC==c.PPC+3&&raw==c.mem[c.OP1]);
    ev(c.cycles,c.PPC==0x3703?"read3703":"read3722",raw,c.OP1);
   }
   if((c.PPC==0x369b||c.PPC==0x36a5)&&c.PC==0xc319)
    ev(c.cycles,"result",c.mem[0x48]+256*c.mem[0x49],256*c.mem[0xcd]+c.mem[0xcb]);
  }
  if(c.output.size()!=tx){
   ev(c.cycles,"TX",c.output.back());window.on_send();
   auto before=window.count;window.finished(c);if(before!=window.count)window.anchor=c.cycles;
   if(!client.disconnected)client.on_byte(c.cycles,c.output.back());
  }
  assert(!c.resets&&!c.wd_resets&&!c.collisions&&!c.capture_drops);
 }
 assert(equal(rom.begin(),rom.end(),c.mem.begin()+32768)&&equal(mask.begin(),mask.end(),c.mem.begin()+8192));
 ev(c.cycles,"end",c.mem[0x582c],c.mem[0x6e]+256*c.mem[0x6f]);
 assert(client.disconnected&&c.cycles-client.disconnected>40000000);double hz=8000000.*(client.frames-1)/(client.last-client.first);
 cout<<client.frames<<","<<hz<<","<<window.count<<","<<client.commands<<","<<client.reads<<","<<client.phase<<","<<client.failed<<","<<client.cancelled<<","<<c.overruns<<","<<overlap<<","<<window.timeouts<<","<<int(c.mem[0x582c])<<","<<client.waiting<<"\n";
}
