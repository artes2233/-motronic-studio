#include "core58.inc"
#include <iostream>
int main(int argc,char**argv){
 assert(argc==3);mcs96_device c;
 std::ifstream r(argv[1],std::ios::binary),m(argv[2],std::ios::binary);
 r.read((char*)c.mem.data()+0x8000,32768);m.read((char*)c.mem.data()+0x2000,8192);
 assert(r.gcount()==32768&&m.gcount()==8192);
 c.device_reset();
 std::cout<<"R49,W4472,ADD465B,DIVISOR,QUOT,REMAINDER,OUT44CC,STEPS\n";
 for(unsigned z:{0u,1u,20u,56u,60u,80u,128u,255u})
  for(unsigned speed:{0u,1u,4000u,24615u,26000u,65535u})
   for(unsigned add:{0u,3u,255u}){
    c.PC=0xc33e;c.inst_state=c.STATE_FETCH;c.PSW=0;
    c.reg_w16(0x68,0xea00);c.reg_w8(0x49,z);
    c.mem[0x4472]=speed&255;c.mem[0x4473]=speed>>8;c.mem[0x465b]=add;
    c.mem[0x44cc]=0xa5;c.mem[0x44cd]=0x5a;
    unsigned n=0,q=65536,rem=65536;
    for(;c.PC!=0xc35b&&n<40;n++){
      if(c.PC==0xc34e){q=c.reg_r16(0x1c);rem=c.reg_r16(0x1e);}
      step(c);
    }
    assert(c.PC==0xc35b&&q<65536&&rem<65536);
    std::cout<<z<<','<<speed<<','<<add<<','<<c.any_r16(0xea16)<<','<<q<<','<<rem<<','<<c.any_r16(0x44cc)<<','<<n<<'\n';
   }
}
