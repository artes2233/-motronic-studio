#include "core58.inc"
int main(){
 std::array<u8,32768>b{};std::ifstream f("7951.bin",std::ios::binary);f.read((char*)b.data(),b.size());assert(f.gcount()==b.size());
 unsigned n=0,raise=0,clear=0; unsigned hi=b[0x6bb4]|(b[0x6bb5]<<8),lo=b[0x6bb6]|(b[0x6bb7]<<8),slope=b[0x6bb8]|(b[0x6bb9]<<8),limit=b[0x6bd4]; printf("native upper=%u lower=%u slope=%u count=%u\n",hi,lo,slope,limit);
 for(unsigned raw:{0u,lo-1,lo,lo+1,575u,576u,hi-1,hi,hi+1,65535u})for(unsigned speed:{0u,3200u,12000u,24000u,65535u})for(unsigned count:{0u,limit-1,limit,limit+1,255u})for(unsigned b62:{0u,1u})for(unsigned prev:{0u,1u}){
  mcs96_device c;std::copy(b.begin(),b.end(),c.mem.begin()+0x8000);c.PC=0xc35b;c.reg_w16(0x6a,0xeafe);c.reg_w16(0x68,0xea00);c.reg_w16(0x18,0x47f0);
  c.any_w16(0x457c,raw);c.any_w16(0x4472,speed);c.any_w8(0x46c6,count);c.reg_w8(0xb6,b62?4:0);c.reg_w8(0x27,1|(prev?4:0));c.reg_w8(0xcd,70);c.reg_w8(0xcb,90);
  int stop=0xc42e;unsigned counter=count,reason=0;
  if(!b62){
   if(raw<lo){if(!prev){stop=0xa72f;reason=2;}}
   else if(raw>hi){if(!prev){stop=0xa72f;reason=1;}}
   else if(raw>speed*slope/65536u){unsigned t=(count+1)&255;if(t>limit){if(!prev){stop=0xa72f;reason=1;}}else counter=t;}
   else {counter=0;if(prev)stop=0xa79e;}
  }
  unsigned steps=0;while(c.PC!=0xc42e&&c.PC!=0xa72f&&c.PC!=0xa79e&&steps++<40)step(c);
  if(c.PC!=stop||c.any_r8(0x46c6)!=counter){printf("FAIL raw=%u rpm=%u counter=%u b62=%u prev=%u stop=%04x expected=%04x cnt=%u expected=%u\n",raw,speed,count,b62,prev,c.PC,stop,c.any_r8(0x46c6),counter);return 1;}
  if(stop==0xa72f){assert(c.reg_r8(0x54)==0x29&&c.reg_r8(0x55)==(0x10|reason)&&c.reg_r8(0x56)==70&&c.reg_r8(0x57)==90);raise++;}
  if(stop==0xa79e){assert(c.reg_r16(0x54)==0x29);clear++;}
  n++;
 }
 printf("C35B diagnostic branching: %u cases PASS; A72F entries=%u A79E entries=%u; DTC body not executed\n",n,raise,clear);
}
