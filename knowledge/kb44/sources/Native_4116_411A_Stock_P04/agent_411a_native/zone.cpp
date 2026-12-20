#include <iostream>
#include "core58.inc"
int main(int n,char** argv){
 assert(n==3);
 mcs96_device c;std::ifstream f(argv[1],std::ios::binary), m(argv[2],std::ios::binary);
 f.read((char*)&c.mem[0x8000],32768);m.read((char*)&c.mem[0x2000],8192);assert(f.gcount()==32768&&m.gcount()==8192);c.device_reset();
 unsigned stock0=0,control0=0,part=0;
 unsigned ea26=c.reg_r16(0x68);(void)ea26;
 for(unsigned d2=0;d2<256;d2++){
  for(unsigned hi:{2u,3u}){
   c.PC=0xcd2f;c.inst_state=c.STATE_FETCH;c.PSW=0;c.reg_w16(0x68,hi==2?0xea00:0x4800);
   if(hi==3){c.mem[0x48ce]=2;c.mem[0x48cf]=3;}
   c.reg_w8(0xd2,d2);c.reg_w8(0xc2,0);c.reg_w16(0x18,0x4f00);unsigned k=0;
   while(c.PC!=0xcd3d&&c.PC!=0xcd46&&k++<12)step(c);
   bool accepted=c.PC==0xcd3d;assert(accepted==(hi==3&&d2==2));(hi==2?stock0:control0)+=accepted;
  }
 }
 for(unsigned cd:{21u,22u,199u,200u,201u})for(unsigned maf=0;maf<150;maf++){
  c.PC=0xcd0e;c.inst_state=c.STATE_FETCH;c.PSW=0;c.reg_w16(0x68,0xea00);
  c.reg_w8(0xcd,cd);c.reg_w16(0x8c,maf);c.reg_w8(0xc2,0);unsigned k=0;
  while(c.PC!=0xcd1c&&c.PC!=0xcd21&&c.PC!=0xcd40&&k++<12)step(c);
  bool accepted=c.PC==0xcd1c;auto gate=c.any_r16(0xea26);
  assert(accepted==(cd<22&&maf<gate));part+=accepted;
 }
 std::cout<<"stock CE=2 CF=2 eligible out of 256: "<<stock0<<"\nsynthetic control CE=2 CF=3 eligible out of 256: "<<control0<<"\nCD0E zone hits across 750: "<<part<<"\n";
}
