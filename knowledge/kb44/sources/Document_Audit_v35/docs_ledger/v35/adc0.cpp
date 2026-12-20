#include "core58.inc"
#include <iostream>
static unsigned adc0_hits,adc6_hits,adc0_latched,adc6_latched;
static u64 adc0_at;
static void conv(u64 t,u16 pc,u8 cmd,int,u16 raw){
 if(pc==0xda4e){adc0_hits++;adc0_latched=raw;adc0_at=t;}
 if(pc==0xdabe){adc6_hits++;adc6_latched=raw;}
}
struct Event {int delay;unsigned initial,after; bool fired;};
static void feed(mcs96_device& c,void* opaque){
 auto& x=*static_cast<Event*>(opaque);
 if(!x.fired&&adc0_hits&&c.cycles>=adc0_at+unsigned(x.delay)){c.analog[0]=x.after;x.fired=true;}
}
int main(int argc,char**argv){
 assert(argc==3);mcs96_device c;std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);
 rom.read((char*)c.mem.data()+0x8000,32768);mask.read((char*)c.mem.data()+0x2000,8192);
 assert(rom.gcount()==32768&&mask.gcount()==8192);c.adc_observer=conv;
 std::cout<<"kind,ioc2_fast,adc0_expected,adc0_latch,adc0_final,adc6_expected,adc6_latch,delay,idx,raw_expected,raw_observed,byte4640_expected,byte4640_observed,wait_cycles,steps,ok\n";
 unsigned errors=0,steps=0,n=0;
 auto test=[&](unsigned x,unsigned y,unsigned other,int delay,bool fast){
  c.cycles=0;c.device_reset();c.PC=0xda4e;c.ioc2=fast?16:0;c.reg_w16(0x70,0x8196);c.reg_w16(0x6c,0xebfa);
  c.reg_w16(0x18,0x5000);c.reg_w16(0x88,0);c.reg_w16(0x64,0xcccc);c.reg_w16(0x66,0xbbbbu);c.reg_w16(0x8a,0xffff);
  c.analog[0]=x;c.analog[6]=y;c.analog[7]=1023-y;
  c.adc_result=0xffc7;adc0_hits=adc6_hits=adc0_latched=adc6_latched=0;adc0_at=0;
  Event ev{delay,x,other,false};c.inject=delay<0?nullptr:feed;c.context=&ev;
  unsigned idx=999,read=999,wait=999,st=0;
  while(st<512&&c.PC!=0xdae7){
   auto pc=c.PC;auto cyc=c.cycles;try{step(c);}catch(...){std::cerr<<"fail x "<<x<<" pc "<<std::hex<<pc<<" now "<<c.PC<<" sp "<<c.reg_r16(0x18)<<" st "<<st<<" wsr "<<unsigned(c.wsr)<<"\n"; throw;}++st;
   if(pc==0xdabb){idx=c.reg_r16(0x46);wait=cyc-adc0_at;}
   if(pc==0xdac7)read=c.reg_r16(0x46);
  }
  auto expected=c.any_r16(0xebfc+(x>>2)*2);
  auto rd=c.any_r8(0x4640);
  uint32_t accum=(unsigned(c.reg_r16(0x66))<<16)|c.reg_r16(0x64);
  bool ok=c.PC==0xdae7&&adc0_hits==1&&adc6_hits==1&&adc0_latched==x&&adc6_latched==y&&idx==(x>>2)&&read==expected&&rd==(y>>2)&&c.reg_r16(0x8a)==0&&accum==0xbbbbccccu+expected&&wait>=unsigned(fast?182:316)&&(delay<0||ev.fired);
  errors+=!ok;steps+=st;n++;
  std::cout<<(delay<0?"full":"sample_phase")<<','<<fast<<','<<x<<','<<adc0_latched<<','<<c.analog[0]<<','<<y<<','<<adc6_latched<<','<<delay<<','<<idx<<','<<expected<<','<<read<<','<<(y>>2)<<','<<unsigned(rd)<<','<<wait<<','<<st<<','<<ok<<'\n';
 };
 for(bool fast:{false,true}){
  for(unsigned x=0;x<1024;x++)test(x,(x*181+371)&1023,0,-1,fast);
  for(unsigned x:{0u,3u,4u,511u,512u,1020u,1023u})for(int delay:{2,16,80,180,182,184,200,314,316,318})test(x,1023-x,1023-x,delay,fast);
 }
 std::cerr<<"cases="<<n<<" steps="<<steps<<" errors="<<errors<<"\n";return errors!=0;
}
