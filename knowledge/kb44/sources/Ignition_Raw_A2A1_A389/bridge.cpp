#include "core58.inc"
#include <iostream>
int main(int argc,char**argv){
 assert(argc==3);mcs96_device base;
 std::ifstream r(argv[1],std::ios::binary),m(argv[2],std::ios::binary);
 r.read((char*)base.mem.data()+0x8000,32768);m.read((char*)base.mem.data()+0x2000,8192);
 assert(r.gcount()==32768&&m.gcount()==8192);
 unsigned n=0,err=0,steps=0;
 std::cout<<"r3a;445e;expected_r3a;actual_r3a;expected_pc;actual_pc;steps\n";
 for(unsigned a:{0u,1u,2u,127u,128u,255u,256u,32767u,32768u,32769u,32895u,32896u,33023u,33024u,65534u,65535u})
 for(unsigned k:{0u,1u,2u,127u,128u,255u,256u,32767u,32768u,32769u,32895u,32896u,33023u,33024u,65534u,65535u}){
  auto c=base;c.device_reset();c.PC=0xe657;c.PSW=0;c.cycles=0;c.inst_state=c.STATE_FETCH;
  c.reg_w16(0x3a,a); c.any_w16(0x445e,k);
  unsigned j=0;while(c.PC!=0xe669&&c.PC!=0xe721&&j<16){step(c);j++;}
  unsigned target=k?0xe721:0xe669;
  bool ok=c.PC==target&&c.reg_r16(0x3a)==std::max(a,k)&&c.reg_r16(0x3c)==k;
  err+=!ok;n++;steps+=j;
  std::cout<<a<<';'<<k<<';'<<std::max(a,k)<<';'<<c.reg_r16(0x3a)<<';'<<std::hex<<target<<';'<<c.PC<<std::dec<<';'<<j<<'\n';
 }
 std::cerr<<"cases="<<n<<" errors="<<err<<" steps="<<steps<<'\n';return err?1:0;
}
