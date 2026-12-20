#include "core58.inc"
#include <iostream>
int main(int argc,char**argv){
 assert(argc==3);mcs96_device base;std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);rom.read((char*)base.mem.data()+0x8000,32768);mask.read((char*)base.mem.data()+0x2000,8192);assert(rom&&mask);
 unsigned n=0,err=0,sat=0,steps=0;
 for(unsigned x:{0u,1u,2u,255u,256u,1023u,32767u,32768u,65534u,65535u})for(unsigned k:{0u,1u,2u,255u,256u,257u,1024u,32768u,65535u})for(unsigned s=0;s<256;s++){
 auto c=base;c.device_reset();c.PC=0xe40b;c.PSW=0;c.cycles=0;c.inst_state=c.STATE_FETCH;c.reg_w16(0x42,x);c.any_w16(0x44e2,k);c.any_w8(0x464e,s);
 unsigned shift=(256-s)&31;uint32_t p=uint32_t(x)*k,q=p>>shift;unsigned expected=std::min(q,65535u);int j=0;while(c.PC!=0xe42a&&c.PC!=0xe4d5&&j++<20)step(c);
 bool ok=c.reg_r16(0x42)==expected&&c.reg_r16(0x38)==(q&65535)&&c.reg_r16(0x3a)==(q>>16)&&c.reg_r8(0x3c)==((256-s)&255)&&c.PC==(q>65535?0xe4d5:0xe42a); if(!ok&&err<5)std::cerr<<x<<','<<k<<','<<s<<','<<expected<<','<<c.reg_r16(0x42)<<','<<std::hex<<c.PC<<std::dec<<'\n';err+=!ok;n++;sat+=q>65535;steps+=j;
 }
 std::cout<<"cases,errors,saturated,steps\n"<<n<<','<<err<<','<<sat<<','<<steps<<'\n';return err?1:0;
}
