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
// No CPU, registers, RAM, emulated state or callbacks from the scheduler.
struct Client {
 u64 delay,space,next=0,prev=0;
 string plan;Bytes stream,queue;
 unsigned frames=0,attempts=0,received=0,wrong=0,lost=0,unexpected=0,invalid=0;
 bool expecting=false,good=false;
 unsigned limit=0,after_fault=0,recovered=0;bool awaiting_recovery=false;
 u64 latency=0,first=0,last=0,started=0;
 Client(u64 d,u64 s,string p):delay(d),space(s),plan(p){}
 void on_byte(u64 t,u8 b){
  stream.push_back(b);
  while(stream.size()){
   if(stream[0]==0xaa){
    if(stream.size()<2)return;
    if(stream[1]==0x55){
     if(stream.size()<26)return;
     if(stream[25]==sum8(stream,2)){
      stream.clear();if(!first)first=t;last=t;
      frames++;ev(t,"AA55",frames);
      if(expecting){if(good)lost++;expecting=false;}
      if(awaiting_recovery){after_fault++;awaiting_recovery=false;}
      if(attempts>=limit||plan=="idle"||frames<3||frames%2==0)return;
      if(!queue.empty()){invalid++;return;}
      queue={0x52,0x2c,0x58,1,0x27};
      ++attempts;good=true;
      if(plan=="fault"&&attempts%3!=0){
       good=false;awaiting_recovery=true;
       if(attempts%3==1)queue.resize(1+((attempts/3)%4));
       else queue.back()^=1;
      }
      next=t+delay;started=t;expecting=true;
      ev(t,good?"request":queue.size()==5?"bad_xor":"truncated",attempts,queue.size());return;
     }
     invalid++;
    }
   }else if(stream[0]==0x5b){
    if(stream.size()<6)return;
    if(stream[1]==0x2c&&stream[2]==0x58&&stream[3]==1&&stream[5]==sum8(stream,1)){
     ev(t,"reply",stream[4],attempts);
     if(!expecting||!good||!queue.empty())unexpected++;
     else if(stream[4]!=0x55)wrong++;
     else {received++;latency=max(latency,t-started);if(plan=="fault")recovered++;}
     expecting=false;stream.clear();return;
    }
    invalid++;
   }
   stream.erase(stream.begin());
  }
 }
 int outbound(u64 t){
  if(queue.empty()||t<next)return -1;
  u8 b=queue.front();queue.erase(queue.begin());next=t+space;ev(t,"client_byte",b,attempts);return b;
 }
};
// Explicit replacement of the ECU-side decision at FD28 only in experimental runs.
// The original status register, TI timing, serial hardware, command parser and
// reply assembly run unchanged. No synthetic response bytes are generated.
struct Window {
 u64 width,deadline=0,previous=0;
 bool due=false,boundary=false;
 unsigned count=0,timeouts=0,expiredEcho=0;
 Window(u64 w):width(w){}
 void finished(mcs96_device& c){
  // firmware's own TX counter wraps to zero at the last byte of a packet.
  if(width && c.mem[0x4804]==0 && c.mem[0x480d]==0){
   if(previous==26){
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
 if(argc!=12)return 2;
 auto rom=readfile(argv[1]),mask=readfile(argv[2]);
 assert(rom.size()==32768&&mask.size()==8192);
 mcs96_device c;
 copy(rom.begin(),rom.end(),c.mem.begin()+32768);copy(mask.begin(),mask.end(),c.mem.begin()+8192);
 c.device_reset();c.echo=atoi(argv[4]);c.external_p23=1;c.mux_enabled=true;
 for(auto e:scenario(argv[3]))apply_event(c,e);
 ModelCrank crank;crank.half=0;
 c.analog[0]=400;c.analog[2]=225;c.analog[3]=520;c.analog[6]=512;c.mux_analog[0]=728;c.mux_analog[1]=260;
 c.context=&crank;c.inject=[](mcs96_device&d,void*p){((ModelCrank*)p)->advance(d);};
 bool zero=string(argv[1]).find("ZERO")!=string::npos,entered=false;
 Window window(8000ull*atoi(argv[5]));
 Client client(8000ull*atoi(argv[6]),8000ull*atoi(argv[7]),argv[8]);
 client.limit=atoi(argv[11]);
 if(string(argv[10])!="-"){logf1=fopen(argv[10],"w");assert(logf1);fprintf(logf1,"tick,event,value,aux\n");}
 unsigned parsed=0;u64 wake=0;unsigned reads=0,overlap=0;
 while(c.cycles<strtoull(argv[9],nullptr,10)){
  if(!crank.half&&c.cycles>=500000)crank.set(c,1800000);
  if(zero&&!entered&&(c.con&8)){if(!wake)wake=c.cycles+9000;if(c.cycles>=wake){c.receive(0xa5);entered=true;ev(c.cycles,"entry");}}
  int v=client.outbound(c.cycles);
  if(v>=0){if(c.busy)overlap++;c.receive(v);}
  auto tx=c.output.size();
  step(c);c.board.advance(c.cycles);
  if(c.PPC==0xfd28)window.decide(c);
  if(c.PPC==0xfaac){parsed++;ev(c.cycles,"parse",c.mem[0x1e]);}
  if(c.PPC==0xff50){reads++;ev(c.cycles,"guest_read",c.mem[0x1e]);}
  if(c.output.size()!=tx){
   ev(c.cycles,"TX",c.output.back());window.on_send();
   auto before=window.count;window.finished(c);if(before!=window.count)window.anchor=c.cycles;
   client.on_byte(c.cycles,c.output.back());
  }
  if(client.limit<240 && client.limit && client.attempts==client.limit && client.frames>=2*client.limit+4)break;
  assert(!c.resets&&!c.wd_resets&&!c.collisions&&!c.capture_drops);
 }
 assert(!c.resets&&!c.wd_resets&&!c.collisions&&!c.capture_drops);
 assert(equal(rom.begin(),rom.end(),c.mem.begin()+32768)&&equal(mask.begin(),mask.end(),c.mem.begin()+8192));
 assert(c.mem[0x582c]==85);
 double hz=8000000.*(client.frames-1)/(client.last-client.first);
 cout<<client.frames<<","<<hz<<","<<window.count<<","<<client.attempts<<","<<client.received<<","<<client.lost<<","<<client.wrong<<","<<client.unexpected<<","<<client.invalid<<","<<c.overruns<<","<<overlap<<","<<window.timeouts<<","<<client.after_fault<<","<<client.latency<<","<<parsed<<","<<reads<<","<<client.expecting<<"\n";
}
