#include "core58.inc"
#include <iostream>
#include <array>
int main(int argc,char**argv){
 assert(argc==3);mcs96_device base;std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);rom.read((char*)base.mem.data()+0x8000,32768);mask.read((char*)base.mem.data()+0x2000,8192);
 unsigned errors=0,steps=0,cases=0,sat1=0,sat2=0,zeros=0; 
 std::array<unsigned,9> v={0,1,0x3fff,0x4000,0x7fff,0x8000,0x8001,0xfffe,0xffff};
 std::cout<<"w44ea,w4114,w44de,w44d4,b464a,b6_2,expected_signed,expected_sum,expected_norm,expected_shift,actual_word,actual_shift,flag,steps,error\n";
 for(unsigned ea:v)for(unsigned i:v)for(unsigned de:v)for(unsigned d4:v)for(unsigned sh:{0u,1u,15u,31u,255u})for(bool startup:{false,true}){
   auto c=base;c.device_reset();c.PC=0xc69d;c.PSW=0;c.cycles=0;c.inst_state=c.STATE_FETCH;c.any_w16(0x44ea,ea);c.any_w16(0x4114,i);c.any_w16(0x44de,de);c.any_w16(0x44d4,d4);c.any_w8(0x464a,sh);c.reg_w8(0xb6,startup?4:0);c.reg_w8(0xc5,0x55);
   int z=int(ea)-32768+int(int16_t(i)),s=std::clamp(z,-32768,32767),q=std::clamp(int(de)+s,0,65535);
   uint32_t product=uint32_t(q)*d4,norm=product;unsigned n=product?__builtin_clz(product):31;if(n>31)n=31;norm<<=n;
   unsigned expected=(norm>>16),exp=(sh-n+1)&255;
   unsigned k=0;while(c.PC!=0xc6ee&&c.PC!=0xc6fe&&k<50){step(c);k++;}
   unsigned act=c.any_r16(0x44e2),ash=c.any_r8(0x464e),flag=c.reg_r8(0xc5);
   bool ok=act==expected&&ash==exp&&flag==(startup?0xd5:0x55)&&(c.PC==(startup?0xc6fe:0xc6ee));
   errors+=!ok;steps+=k;cases++;sat1+=(z!=s);sat2+=(int(de)+s!=q);zeros+=(product==0);
   if(!ok||cases<=200)std::cout<<ea<<","<<i<<","<<de<<","<<d4<<","<<sh<<","<<startup<<","<<s<<","<<q<<","<<expected<<","<<exp<<","<<act<<","<<ash<<","<<flag<<","<<k<<","<<!ok<<"\n";
 }
 std::cerr<<"cases="<<cases<<" steps="<<steps<<" errors="<<errors<<" signed_saturation="<<sat1<<" unsigned_saturation="<<sat2<<" zero_product="<<zeros<<"\n";return errors?1:0;
}
