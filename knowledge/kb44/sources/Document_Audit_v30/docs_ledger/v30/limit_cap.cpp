#include "core58.inc"
#include <iostream>
#include <random>
int main(int argc,char**argv){
 assert(argc==3);mcs96_device base;std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);rom.read((char*)base.mem.data()+0x8000,32768);mask.read((char*)base.mem.data()+0x2000,8192);
 std::mt19937 rng(405); unsigned errors=0,cases=0,steps=0,cap=0;
 for(unsigned limit:{40960u,45875u})for(int i=0;i<4096;i++){
  auto c=base;c.device_reset();c.PC=0xca96;c.PSW=0;c.cycles=0;c.inst_state=c.STATE_FETCH;unsigned r=rng()&65535,d=rng()&65535;
  c.reg_w16(0x26,r);c.reg_w16(0x1c,d);c.any_w16(0x44e0,limit);
  int n=0;while(c.PC!=0xcaa7&&c.PC!=0xcabe&&n++<10)step(c);
  unsigned expect=std::min(limit,r+d);
  errors+=c.reg_r16(0x26)!=expect||(c.PC!=0xcaa7&&c.PC!=0xcabe);steps+=n;cases++;cap+=(r+d>limit);
 }
 std::cout<<"cases,errors,steps,capped\n"<<cases<<","<<errors<<","<<steps<<","<<cap<<"\n";return errors?1:0;
}
