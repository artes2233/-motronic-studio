#define main studio_orig
#include "studio_m50_cycle_host.cpp"
#undef main
static mcs96_device c;
static int target=0x582c;
static u16 word(unsigned a){return c.mem[a]|(c.mem[a+1]<<8);}
static void watch(u64 t,u16 pc,u16 a,u8 v,bool w){
 if((a>=0x581a&&a<0x5848&&pc>=0x3600&&pc<0x3800)||a==target||a==0xf22c)
 printf("%llu %s %04x %04x %02x %02x %02x %02x\n",t,w?"WR":"RD",pc,a,v,c.mem[0xcd],c.mem[0xcb],c.mem[0xd2]);
}
int main(int argc,char**argv){
 if(argc!=7)return 1;
 const bool isolated=string(argv[4])=="isolated";
 const bool echo=string(argv[4])!="noecho";
 const bool zero=string(argv[5])=="ZERO";
 const int interval=atoi(argv[6]);
 auto rom=readfile(argv[1]),mask=readfile(argv[2]);
 assert(rom.size()==32768&&mask.size()==8192);
 copy(rom.begin(),rom.end(),c.mem.begin()+32768);copy(mask.begin(),mask.end(),c.mem.begin()+8192);
 c.device_reset();
#ifdef LAB
 c.split=isolated;
#else
 assert(!isolated);
#endif
 c.echo=echo;c.mux_enabled=true;c.external_p23=1;c.ram_observer=watch;
 for(auto e:scenario(argv[3]))apply_event(c,e);
 ModelCrank crank;crank.half=0;
 c.analog[0]=400;c.analog[2]=(string(argv[5])=="P951match"?406:225);c.analog[3]=520;c.analog[6]=512;c.mux_analog[0]=728;c.mux_analog[1]=260;
 c.context=&crank;c.inject=[](mcs96_device&d,void*p){((ModelCrank*)p)->advance(d);};
 bool entered=false;
 vector<u8> pending;int k=0;u64 at=0;
 auto packet=[&](char kind,int val,bool corrupt=false){
 pending={u8(kind),u8(target),u8(target>>8),u8(val)};
 if(kind=='B'){pending[3]=1;pending.push_back(val);}
 u8 b=0;for(u8 v:pending)b^=v;pending.push_back(b^corrupt);
 at=c.cycles;
 };
 int prev=-1;size_t tx=0;
 unsigned long long next=0;
 while(c.cycles<18000000){
  if(c.con!=prev){printf("%llu CON %02x %04x %04x\n",c.cycles,c.con,c.baud,c.PC);prev=c.con;}
  if(crank.half==0&&c.cycles>=500000)crank.set(c,1800000);
  if(zero&&!entered&&(c.con&8)){if(!next)next=c.cycles+9000;if(c.cycles>=next){c.receive(0xa5);printf("%llu RX a5\n",c.cycles);entered=true;}}
  if(c.output.size()>tx)printf("%llu TX %02x\n",c.cycles,c.output[tx++]);
  if(c.cycles>=3500000+k*2000000ull && k<7){
   switch(k++){
    case 0: case 2: case 4: case 6:packet('R',1);break;
    case 1:packet('W',86,true);break;
    case 3:packet('W',86);break;
    case 5:packet('B',85);break;
   }
  }
  if(!pending.empty()&&c.cycles>=at&&(!isolated||(!c.busy&&!c.rx_unread&&!c.mem[0x480b]))){
   printf("%llu RX %02x %02x %04x\n",c.cycles,pending[0],c.con,c.baud);
   c.receive(pending[0]);pending.erase(pending.begin());at=c.cycles+interval;
  }
#ifdef LAB
  // Deliberate test double: withhold transmit-ready until RX is serviced.
  // This is not evidence for physical half-duplex timing.
  if(c.split&&c.ready&&!c.rx_unread&&pending.empty()&&!c.mem[0x480b]&&c.PC==0xfa8e){
   c.ready=false;c.status|=32;c.pending1|=1;c.pending_irq|=64;c.check_irq();
  }
#endif
  u16 pc=c.PC;
  if(pc==0xfa97)printf("%llu RX_DISPATCH %02x echo_flag=%u\n",c.cycles,c.rx,c.mem[0x480b]);
  if(pc==0xfaa4)printf("%llu ECHO_BRANCH %02x\n",c.cycles,c.mem[0x1e]);
  if(pc==0xfaac)printf("%llu ACCEPT %02x\n",c.cycles,c.mem[0x1e]);
  if(pc==0xc319)printf("%llu RAW %04x %02x %02x\n",c.cycles,word(0x48),c.mem[0xcd],c.mem[0xcb]);
  step(c);
  if((pc==0x369b||pc==0x36a5)&&c.PC>=0xc200&&c.PC<0xc400)printf("%llu RETURN %04x %04x %02x %02x\n",c.cycles,c.PC,word(0x48),c.mem[0xcd],c.mem[0xcb]);c.board.advance(c.cycles);
  if(c.resets||c.wd_resets)break;
 }
 assert(equal(rom.begin(),rom.end(),c.mem.begin()+32768));
 assert(equal(mask.begin(),mask.end(),c.mem.begin()+8192));
 printf("%llu END tx=%zu pc=%04x r68=%04x r6a=%04x r6c=%04x r6e=%04x x=%02x rst=%u wd=%u over=%u collisions=%u drops=%u\n",c.cycles,tx,c.PC,word(104),word(106),word(108),word(110),c.mem[target],c.resets,c.wd_resets,c.overruns,c.collisions,c.capture_drops);
}
