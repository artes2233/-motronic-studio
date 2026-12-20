#include "core58.inc"
#include <iostream>
#include <iomanip>
#include <cstring>
#include <cstdlib>
#include <limits>
using namespace std;
static constexpr u16 handlerA=0x7000,handlerU=0x7010;
struct Event {u64 t; bool fired=false;};
static void inject_rx(mcs96_device& c,void* p){auto &e=*static_cast<Event*>(p);if(!e.fired&&c.cycles>=e.t){e.fired=true;c.receive(0x55);}}
static void load(const char* path, u8* p, size_t n){ifstream f(path,ios::binary);f.read((char*)p,n);assert(f.gcount()==long(n)&&f.peek()==EOF);}
struct Result {u32 data;u16 flags;u8 v20,v21,v27;unsigned steps,pre,live,post,restored,adjacent,nlive,delay;u64 cycles,trace;};
static Result run(const array<u8,65536>& image,u16 site,u32 data,u16 sp,u16 initial,int offset,int delta){
 mcs96_device c; c.mem=image;c.cycles=1000;c.device_reset();c.PC=site;c.reg_w16(0x18,sp);c.PSW=initial|c.F_I|0x42;c.mask1=0;c.con=0x1b;c.reg_w16(0x1c,data);c.reg_w16(0x1e,data>>16);c.mem[0x20]=0x80;c.mem[0x21]=0x25;c.mem[0x27]=0x99;c.mem[0x464a]=0x81;
 const u16 end=site+(site==0xc6cf?11:6); // last native instruction ends here
 // Replace only continuation in private working memory; preserve original instruction slice.
 fill(c.mem.begin()+end,c.mem.begin()+end+40,0xfd);
 for(u16 a:{handlerA,handlerU}){c.mem[a]=0xf2;c.mem[a+1]=0x11;c.mem[a+2]=0x30;c.mem[a+3]=0xf3;c.mem[a+4]=0xf0;}
 c.mem[0x2002]=handlerA&255;c.mem[0x2003]=handlerA>>8;c.mem[0x200c]=handlerU&255;c.mem[0x200d]=handlerU>>8;
 Event ev{uint64_t(1000+max(0,offset+delta)),false};
 if(offset==-1){c.pending_irq|=2;}else if(offset>=0){c.adc_deadline=1000+offset;c.adc_sample=0x1234;}
 if(delta!=999){c.inject=inject_rx;c.context=&ev;}
 c.check_irq();
 Result r{};u16 savedPSW=0,savedPC=0,savedSP=0;bool in=false,normdone=false,subdone=false;unsigned a=0,u=0;u64 nend=0; r.trace=1469598103934665603ull;
 auto mix=[&](u64 v){r.trace=(r.trace^v)*1099511628211ull;};
 for(unsigned i=0;i<80&&c.PC!=end+40;i++){
  u16 prevPC=c.PC,prevPSW=c.PSW,prevSP=c.reg_r16(0x18);int prevstate=c.inst_state;u64 prevcycles=c.cycles;
  step(c);r.steps++;u16 pc=c.PPC;
  mix(pc);mix(c.PC);mix(c.PSW&~c.F_N);mix(c.reg_r16(0x18));mix(c.pending_irq);mix(c.pending1);mix(c.cycles);
  if(pc==handlerA||pc==handlerU){
   assert(!in);in=true;savedPSW=prevPSW;savedPC=prevPC;savedSP=prevSP;
   assert(prevstate==c.STATE_FETCH);assert(c.reg_r16(0x18)==prevSP-4);assert(c.any_r16(prevSP-2)==prevPC);assert(c.any_r16(prevSP-4)==prevPSW);assert(c.PSW==0);
   if(pc==handlerA)a++;else u++;
   if(!normdone)r.pre++;else if(!subdone){r.live++;if(savedPSW&c.F_N)r.nlive++;}else r.post++;
   if(normdone&&prevcycles==nend)r.adjacent++;
  }
  if(pc==handlerA+3||pc==handlerU+3){assert(in);assert(c.PSW==savedPSW);assert(c.reg_r16(0x18)==savedSP-2);assert(c.inst_state==c.STATE_FETCH_NOIRQ);r.restored++;}
  if(pc==handlerA+4||pc==handlerU+4){assert(in);assert(prevstate==c.STATE_FETCH_NOIRQ);assert(c.PC==savedPC&&c.PSW==savedPSW&&c.reg_r16(0x18)==savedSP);if(c.irq_requested)r.delay++;in=false;}
  if(pc==site){assert(!normdone);normdone=true;nend=c.cycles;unsigned count=data?__builtin_clz(data):31;u32 expect=data<<count;assert(c.reg_r16(0x1c)==u16(expect)&&c.reg_r16(0x1e)==u16(expect>>16));assert(c.reg_r8(site==0xc6cf?0x20:0x27)==count);assert(bool(c.PSW&c.F_Z)==!expect);assert(!(c.PSW&c.F_C));
#ifdef PATCH_N_ONLY
   assert(bool(c.PSW&c.F_N)==bool(expect>>31));
#else
   assert(!(c.PSW&c.F_N));
#endif
  }
  if(pc==end-3){assert(normdone);subdone=true;}
 }
 assert(c.PC==end+40&&normdone&&subdone&&!in);assert(c.reg_r16(0x18)==sp);assert(a==unsigned(offset>=-1));assert(u==unsigned(delta!=999));assert(c.pending_irq==0);assert(c.pending1==(delta==999?0:2));assert(r.restored==a+u);
 r.data=u32(c.reg_r16(0x1c))|(u32(c.reg_r16(0x1e))<<16);r.flags=c.PSW;r.v20=c.mem[0x20];r.v21=c.mem[0x21];r.v27=c.mem[0x27];r.cycles=c.cycles-1000;return r;
}
int main(int argc,char**argv){assert(argc==3);array<u8,65536> image{};load(argv[1],image.data()+0x8000,32768);load(argv[2],image.data()+0x2000,8192);cout<<"pc,input,sp,initial,offset,rx_delta,data,psw,r20,r21,r27,steps,pre,live,post,restored,adjacent,nlive,delay,cycles,trace\n";
 for(u16 site:{0x9840,0x99b7,0x9a59,0xc6cf})for(u32 data:{0u,1u,2u,0x7fffffffu,0x80000000u,0xffffffffu,0x00010000u})for(u16 sp:{0x0100,0x5000})for(u16 initial:{0u,0xf900u}){
  Result control=run(image,site,data,sp,initial,-2,999);
  for(int offset=-1;offset<=160;offset++)for(int delta:{999,-20,0,20,60}){
   Result r=run(image,site,data,sp,initial,offset,delta);
   assert(r.data==control.data&&r.flags==control.flags&&r.v20==control.v20&&r.v21==control.v21&&r.v27==control.v27);
   cout<<site<<','<<data<<','<<sp<<','<<initial<<','<<offset<<','<<delta<<','<<r.data<<','<<r.flags<<','<<unsigned(r.v20)<<','<<unsigned(r.v21)<<','<<unsigned(r.v27)<<','<<r.steps<<','<<r.pre<<','<<r.live<<','<<r.post<<','<<r.restored<<','<<r.adjacent<<','<<r.nlive<<','<<r.delay<<','<<r.cycles<<','<<r.trace<<'\n';
  }
 }
}
