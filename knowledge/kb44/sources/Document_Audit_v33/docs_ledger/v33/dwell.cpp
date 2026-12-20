#include "core58.inc"
#include <iostream>
int main(int argc,char**argv){
 assert(argc==3);mcs96_device c;std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);
 rom.read((char*)c.mem.data()+0x8000,32768);mask.read((char*)c.mem.data()+0x2000,8192);
 assert(rom.gcount()==32768&&mask.gcount()==8192);c.device_reset();c.reg_w16(0x18,0x5000);
 c.reg_w16(0x6e,0xf8ce);
 unsigned errors=0,steps=0,n=0;
 std::cout<<"mode,cd,d5,hi4472,candidate,observed_candidate,ram4646,ram4456,ram445a,steps,ok\n";
 auto go=[&](unsigned end){unsigned count=0;while(c.PC!=end&&count<1024){step(c);count++;} return count;};
 auto run=[&](unsigned x,unsigned y,unsigned hi,unsigned candidate,bool synth){
  c.PSW=0;c.pending_irq=0;c.inst_state=c.STATE_FETCH;c.PC=synth?0xa390:0xa389;
  c.reg_w8(0xcd,x);c.reg_w8(0xd5,y);c.reg_w8(0x49,candidate);c.any_w16(0x4472,hi<<8);
  unsigned st=go(0xa390),observed=c.reg_r8(0x49);bool reached=c.PC==0xa390;
  st+=go(0xa3c9);
  unsigned bound=(hi>>3)+1;
  unsigned a=c.any_r8(0x4646),b=c.any_r16(0x4456),d=c.any_r16(0x445a);
  unsigned q=((bound>>2)&254)+2,e=(q<<8)|(q<<2);
  bool ok=reached&&c.PC==0xa3c9&&observed==candidate&&a==bound&&b==e&&d==std::max(bound,candidate);
  errors+=!ok;steps+=st;n++;
  std::cout<<(synth?"core":"native")<<','<<x<<','<<y<<','<<hi<<','<<candidate<<','<<observed<<','<<a<<','<<b<<','<<d<<','<<st<<','<<ok<<'\n';
 };
 auto byte=[&](unsigned a){return unsigned(c.mem[a]);};
 auto w=[&](unsigned a){return byte(a)|(byte(a+1)<<8);};
 assert(w(0x8284)==0x207c&&w(0xf8ce +(w(0x8284)&0x1ffe))==0xf58f);
 assert(byte(0xf58f)==0xcd&&byte(0xf590)==12&&byte(0xf59d)==0xd5&&byte(0xf59e)==7);
 unsigned x[12],y[7],s=0;
 for(int i=11;i>=0;i--){s+=byte(0xf591+i);x[i]=256-s;}
 s=0;for(int i=6;i>=0;i--){s+=byte(0xf59f+i);y[i]=256-s;}
 for(unsigned i=0;i<12;i++)for(unsigned j=0;j<7;j++)
  for(unsigned hi:{0u,7u,8u,31u,63u,127u,191u,255u})
   run(x[i],y[j],hi,byte(0xf5a6+i*7+j),false);
 for(unsigned hi=0;hi<256;hi++)for(unsigned q=0;q<256;q++)run(0,0,hi,q,true);
 unsigned nc=0,ns=0,ne=0;
 auto testpair=[&](unsigned lead,unsigned charge,unsigned hi){
  c.PSW=0;c.pending_irq=0;c.inst_state=c.STATE_FETCH;c.PC=0xe74f;
  unsigned lb=(hi>>3)+1,inc=((lb>>2)&254)+2;
  c.reg_w16(0x3e,lead); c.any_w16(0x445a,charge);
  c.any_w8(0x4646,lb);c.any_w16(0x4456,(inc<<8)|(inc<<2));
  unsigned st=go(0xe759);
  const unsigned diff=lead>charge?lead-charge:0u;
  bool ok=c.PC==0xe759&&c.reg_r16(0x3a)==diff&&c.reg_r16(0x3e)==lead;
  st+=go(0xe7a0);
  auto quant=[&](unsigned v){
   unsigned low=v&7,high=(v>>2)&65534;
   if(low<=lb){low=(low+(inc<<2))&255;high=high>=inc?high-inc:0;}
   return std::pair{low,high};
  };
  auto [lo1,up1]=quant(diff);auto [lo2,up2]=quant(lead);
  ok&=c.PC==0xe7a0&&c.reg_r8(0x3c)==lo1&&c.reg_r16(0x3a)==up1&&c.reg_r8(0x40)==lo2&&c.reg_r16(0x3e)==up2;
  ns+=st;nc++;ne+=!ok;
  if(!ok&&ne<4)std::cerr<<"fail quant "<<lead<<','<<charge<<','<<hi<<','<<lo1<<','<<up1<<','<<lo2<<','<<up2<<" actual "<<unsigned(c.reg_r8(0x3c))<<','<<c.reg_r16(0x3a)<<','<<unsigned(c.reg_r8(0x40))<<','<<c.reg_r16(0x3e)<<'\n';
 };
 for(unsigned h=0;h<256;h++)for(unsigned q=0;q<256;q++)for(unsigned lead:{0u,7u,8u,255u,256u,32768u,65535u})testpair(lead,q,h);
 std::cerr<<"CONSUMER cases="<<nc<<" steps="<<ns<<" errors="<<ne<<'\n';
 errors+=ne;
 std::cerr<<"ROM cases="<<n<<" steps="<<steps<<" errors="<<errors<<" SP="<<std::hex<<c.reg_r16(0x18)<<'\n';
 return errors!=0;
}
