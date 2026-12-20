#include "core58.inc"
#include <iostream>
int main(int argc,char**argv){assert(argc==3);mcs96_device base;
 std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);rom.read((char*)base.mem.data()+0x8000,32768);mask.read((char*)base.mem.data()+0x2000,8192);assert(rom.gcount()==32768&&mask.gcount()==8192);
 auto*p=base.mem.data()+0xef24;int n=p[1],v=256;for(int i=0;i<n;i++)v-=p[2+i];auto*b=p+2+n;
 std::cout<<"d4,expected_q8,actual_q8,cd_above_to_979b,cd_at_or_below_to_97a8,errors\n";
 uint64_t steps=0;unsigned errs=0;
 for(int t=0;t<256;t++){
  int lo=v,i=0;while(i<n-1&&t>=lo+p[2+i]){lo+=p[2+i];i++;}
  int q=b[i]*256;if(t>lo&&i<n-1)q+=(b[i+1]-b[i])*256*(t-lo)/p[2+i];
  unsigned below=0,above=0,e=0;unsigned got=0;
  for(int rpm=0;rpm<256;rpm++){
   mcs96_device c=base;c.device_reset();c.cycles=0;c.PSW=0;c.PC=0x976c;c.inst_state=c.STATE_FETCH;c.reg_w16(0x18,0x5f00);c.reg_w16(0x68,0xea00);c.reg_w16(0x6a,0xeafe);c.reg_w16(0x6c,0xebfa);c.reg_w16(0x6e,0xf8ce);c.reg_w16(0x1a,0x81ec);c.reg_w8(0xb6,6);c.reg_w8(0xd4,t);c.reg_w8(0xcd,rpm);
   int k=0;while(c.PC!=0x97a8&&c.PC!=0x979b&&k++<300)step(c);steps+=k;got=c.reg_r16(0x48);
   bool branch=c.PC==0x97a8;above+=branch;below+=c.PC==0x979b;
   // compare R49 - RCD; carry = no borrow, so JC means threshold >= RPM.
   if(got!=q||((rpm<=q/256)!=branch)||(c.PC!=0x97a8&&c.PC!=0x979b))e++;
  }
  std::cout<<t<<","<<q<<","<<got<<","<<below<<","<<above<<","<<e<<"\n";errs+=e;
 }
 std::cerr<<"cases=65536 errors="<<errs<<" steps="<<steps<<"\n";return errs?1:0;
}
