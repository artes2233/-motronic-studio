#include "core58.inc"
#include <iostream>
int main(int argc,char**argv){
 assert(argc==3);
 mcs96_device c;
 std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);
 rom.read((char*)c.mem.data()+0x8000,32768);mask.read((char*)c.mem.data()+0x2000,8192);
 assert(rom.gcount()==32768&&mask.gcount()==8192);
 assert(c.any_r16(0xea18)==0x6590);
 const unsigned ramBase=0x5000;
 c.mem[ramBase+0x18]=0x90;c.mem[ramBase+0x19]=0x6d;
 std::cout<<"base,BC,R40,loaded_limit,C5,steps\n";
 for(unsigned base:{0xea00u,ramBase})for(unsigned b:{0u,2u})
  for(unsigned v:{0u,25999u,26000u,26001u,27200u,27201u,28047u,28048u,28049u,65535u}){
   c.PC=0xe07f;c.PSW=0;c.inst_state=c.STATE_FETCH;
   c.reg_w16(0x68,base);c.reg_w16(0x40,v);c.reg_w8(0xbc,b);c.reg_w8(0xc5,0xff);
   unsigned j=0;for(;c.PC!=0xe08e&&j<12;j++)step(c);
   assert(c.PC==0xe08e);
   std::cout<<base<<','<<b<<','<<v<<','<<c.any_r16(base+0x18)<<','<<unsigned(c.reg_r8(0xc5))<<','<<j<<'\n';
  }
 assert(c.any_r16(0xea18)==0x6590);
}
