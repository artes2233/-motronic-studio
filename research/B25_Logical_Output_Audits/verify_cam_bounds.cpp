#include "core58.inc"
#include <cstdio>
static void require(bool v,const char *what) { if(!v)throw std::runtime_error(what); }
struct Edge { u64 at; bool fired=false; };
static void feed(mcs96_device& d,void* raw) {auto& e=*static_cast<Edge*>(raw);if(d.cycles==e.at){d.t2edge();e.fired=true;}}
static bool expire(unsigned blocked_slots,unsigned delay) {
 mcs96_device d;d.device_reset();d.t2count=0xea99;
 for(unsigned i=0;i<blocked_slots;++i)d.cam.push_back({0x48,0xfc00,0,i});
 d.hcmd=0x70;d.commit(0xea9a);require(d.holding_valid&&d.cam.size()==blocked_slots,"time write not holding-only");
 Edge e{delay};d.inject=feed;d.context=&e;d.cycles=delay;d.tick();
 require(e.fired&&d.t2count==0xea9a,"missing external T2 transition");
 const auto hso=(d.ios0&1u)!=0;
 d.cycles=delay+64;d.tick();require(((d.ios0&1u)!=0)==hso,"late action without fresh equality");return hso;
}
int main(){
 for(unsigned n=0;n<8;++n)for(unsigned t=2;t<=36;t+=2)
  require(expire(n,t)==(t>=2*(n+1)+16),"slot/edge boundary changed in model");
 require(!expire(2,12),"BD9E relative boundary not reproduced");
 require(expire(2,22),"positive CAM control failed");
 require(!expire(8,36),"holding-only executed despite full CAM");
 mcs96_device d;d.device_reset();d.cycles=VM_TIMER1_OSC_TICKS-1;d.tick();require(d.t1==0,"Timer1 too early");
 d.cycles=VM_TIMER1_OSC_TICKS;d.tick();require(d.t1==1,"wrong Timer1 period");
 d.ios0=1;d.hcmd=0x10;d.commit(3);d.cycles=3*VM_TIMER1_OSC_TICKS;d.tick();require(d.t1==3&&!(d.ios0&1u),"normal Timer1 clear failed");
 std::printf("PASS 144 Timer2 boundaries, holding and Timer1 controls (%u osc ticks)\n",VM_TIMER1_OSC_TICKS);
}
