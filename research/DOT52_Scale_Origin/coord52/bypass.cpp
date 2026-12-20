#include "core58.inc"
#include <iostream>
int main(int argc,char**argv){
 assert(argc==3);mcs96_device base;std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);rom.read((char*)base.mem.data()+0x8000,32768);mask.read((char*)base.mem.data()+0x2000,8192);
 unsigned cases=0,steps=0,errors=0;
 for(unsigned d4:{0u,1u,16383u,16384u,32767u,32768u,32769u,65534u,65535u})for(unsigned sh=0;sh<256;sh++)for(bool startup:{false,true}){
  auto c=base;c.device_reset();c.PC=0xc5e2;c.PSW=0;c.cycles=0;c.inst_state=c.STATE_FETCH;c.any_w16(0x44d4,d4);c.any_w8(0x464a,sh);c.reg_w8(0xb6,startup?4:0);c.reg_w8(0xc5,0x55);c.any_w16(0x44d6,0x1234);c.any_w16(0x411a,0xbeef);
  unsigned k=0;while(c.PC!=0xc604&&k<20){step(c);++k;}
  bool ok=c.PC==0xc604&&c.any_r16(0x44e2)==d4&&c.any_r8(0x464e)==sh&&c.reg_r8(0xc5)==(startup?0xd5:0x55)&&c.any_r16(0x411a)==0xbeef;
  errors+=!ok;steps+=k;cases++;
 }
 std::cout<<"cases="<<cases<<" steps="<<steps<<" errors="<<errors<<"\n";return errors?1:0;
}
