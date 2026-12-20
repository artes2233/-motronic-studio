#define main original_main
#include "studio_m50_cycle_host.cpp"
#undef main
static mcs96_device c;
static void record(const char* event,unsigned value){
 printf("%llu,%s,%04x,%02x,%02x,%u,%u,%u,%u,%02x,%04x\n",c.cycles,event,c.PPC,value,c.mem[0x1d],c.mem[0x480b],c.busy,c.rx_unread,c.overruns,c.con,c.baud);
}
int main(int argc,char**argv){
 if(argc!=6)return 2;
 auto rom=readfile(argv[1]),mask=readfile(argv[2]);
 assert(rom.size()==32768&&mask.size()==8192);
 copy(rom.begin(),rom.end(),c.mem.begin()+0x8000);
 copy(mask.begin(),mask.end(),c.mem.begin()+0x2000);
 c.device_reset();c.echo=atoi(argv[4])==1;c.external_p23=1;c.mux_enabled=true;
 for(auto e:scenario(argv[3]))apply_event(c,e);
 ModelCrank crank;crank.half=0;
 c.analog[0]=400;c.analog[2]=225;c.analog[3]=520;c.analog[6]=512;c.mux_analog[0]=728;c.mux_analog[1]=260;
 c.context=&crank;c.inject=[](mcs96_device&d,void*p){((ModelCrank*)p)->advance(d);};
 bool zero=string(argv[1]).find("ZERO")!=string::npos,entered=false;
 const u8 readOnly[]={0x52,0x2c,0x58,0x01,0x27};
 const string policy=argv[5];
 unsigned n=0;u64 wake=0,next=3500000,idle=0;
 printf("tick,event,pc,value,r1d,flag480b,busy,rx_pending,overruns,con,baud\n");
 while(c.cycles<12000000){
  if(!crank.half&&c.cycles>=500000)crank.set(c,1800000);
  if(zero&&!entered&&(c.con&8)){if(!wake)wake=c.cycles+9000;if(c.cycles>=wake){c.receive(0xa5);entered=true;record("enter",0xa5);}}
  if(policy!="passive"&&n<15&&c.cycles>=next&&!c.busy&&c.cycles-idle>=6000&&
     (policy=="quiet"||(!c.rx_unread&&!c.mem[0x480b]))){
   record("request",readOnly[n%5]);c.receive(readOnly[n%5]);n++;
   next=c.cycles+(n%5?50000:1800000);
  }
  auto tx=c.output.size();bool ti=c.ti_raised;
  step(c);c.board.advance(c.cycles);
  if(!ti&&c.ti_raised)record("TI",c.status);
  if(c.output.size()!=tx){idle=c.cycles;record("TX",c.output.back());}
  switch(c.PPC){
   case 0xfa8e:record("poll",c.mem[0x1d]);break;
   case 0xfa97:record("RX",c.mem[0x1e]);break;
   case 0xfaa4:record("discard",c.mem[0x1e]);break;
   case 0xfaac:record("parser",c.mem[0x1e]);break;
   case 0xfd28:record("testTI",c.mem[0x1d]);break;
   case 0xfd9e:record("send",c.mem[0x1e]);break;
   case 0xfda4:record("arm",c.mem[0x1c]);break;
  }
  assert(!c.resets&&!c.wd_resets&&!c.collisions&&!c.capture_drops);
 }
 assert(equal(rom.begin(),rom.end(),c.mem.begin()+32768)&&equal(mask.begin(),mask.end(),c.mem.begin()+8192));
 record("end",n);
}
