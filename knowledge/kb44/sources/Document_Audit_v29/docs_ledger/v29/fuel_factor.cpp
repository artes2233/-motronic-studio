#include "core58.inc"
#include <iostream>
int main(int argc,char**argv){assert(argc==3);mcs96_device base;std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);rom.read((char*)base.mem.data()+0x8000,32768);mask.read((char*)base.mem.data()+0x2000,8192);
unsigned fail=0,cases=0;
for(unsigned raw=0;raw<256;raw++)for(unsigned frac: {0u,64u,128u,255u})for(unsigned mant:{1u,123u,0x8000u,0xffffu}){
 mcs96_device c=base;c.device_reset();c.PC=0x9a55;c.PSW=0;c.cycles=0;c.inst_state=c.STATE_FETCH;c.reg_w16(0x1e,mant);c.reg_w16(0x48,raw*256+frac);step(c);
 unsigned v=c.reg_r16(0x1c)|(unsigned(c.reg_r16(0x1e))<<16);
 fail+=v!=mant*(raw*256+frac)||c.PC!=0x9a59;cases++;
}
std::cout<<"cases,errors\n"<<cases<<","<<fail<<"\n";return fail?1:0;}
