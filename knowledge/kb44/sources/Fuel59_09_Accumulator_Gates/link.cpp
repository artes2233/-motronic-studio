#include "core58.inc"
#include <cstdlib>
static std::array<u8,32768> image;
int main(int argc,char**argv){
 if(argc!=2)return 2;std::ifstream f(argv[1],std::ios::binary);f.read((char*)image.data(),image.size());if(f.gcount()!=image.size()||f.peek()!=EOF)return 2;
 unsigned minword=image[0x6a1a]+256u*image[0x6a1b];unsigned long long count=0,limited=0,masked=0,released=0,skip=0,final_overflow=0;
 for(unsigned v:{0u,1u,499u,500u,32768u,65535u})for(unsigned add:{0u,1u,500u,65535u})for(unsigned b6:{0u,4u,8u,12u})for(unsigned release:{0u,1u})for(unsigned cfg:{0u,0x40u})for(unsigned rpm:{0u,3663u,24000u,65535u})for(unsigned mask:{0u,1u})for(u32 seed:{0u,0xffu,0xfffffff0u}){
  mcs96_device c;std::copy(image.begin(),image.end(),c.mem.begin()+0x8000);c.device_reset();c.PC=(b6&4)?0xe4c9:0xe4bc;
  c.reg_w16(0x68,0xea00);c.reg_w16(0x42,v);c.any_w16(0x455a,add);c.reg_w8(0xc5,0xff);c.reg_w8(0xb8,0x80);c.reg_w8(0xb6,b6);c.reg_w8(0x9c,0xa4|release);c.any_w8(0x4004,cfg);c.reg_w16(0x8e,0);c.reg_w8(0xda,mask);c.any_w16(0x4472,rpm);c.any_w16(0x44da,seed);c.any_w16(0x44dc,seed>>16);c.any_w8(0x4648,0x5a);
  unsigned fin=std::max(minword,std::min(65535u,v+((b6&4)?0:add)));
  unsigned cap=rpm?unsigned(std::min<uint64_t>(65535,240000000ull/rpm)):65535;
  bool noacc=b6&8;bool special=!noacc&&(b6&4);bool maskgate=!noacc&&!special&&!(cfg&0x40)&&(mask&image[0x176]);
  u32 delta=noacc||maskgate?0:special?u32(6*int(int16_t(fin))):std::min(fin,cap);u32 sum=seed+delta;unsigned q=(!noacc&&release)?std::min(255u,sum>>8):0;
  unsigned steps=0;bool wrote44d8=false,cleared4648=false;
  while(c.PC!=0xe594&&steps++<55){wrote44d8|=c.PC==0xe4d5;cleared4648|=c.PC==0xe513;step(c);}
  u32 got=c.any_r16(0x44da)|(u32(c.any_r16(0x44dc))<<16);
  if(c.PC!=0xe594||!wrote44d8||!cleared4648||c.any_r16(0x44d8)!=fin||c.reg_r16(0x42)!=fin||c.any_r16(0x455a)!=0||c.reg_r8(0xc5)!=0xf7||c.reg_r8(0x9c)!=0xa4||got!=sum-256u*q||c.any_r8(0x4648)!=q||c.bus_accesses){printf("FAIL pc=%04x v=%u add=%u b6=%u release=%u cfg=%u rpm=%u mask=%u seed=%08x fin=%u gotfin=%u gotacc=%08x expacc=%08x gotq=%u expq=%u bus=%llu\n",c.PC,v,add,b6,release,cfg,rpm,mask,seed,fin,c.any_r16(0x44d8),got,sum-256u*q,c.any_r8(0x4648),q,(unsigned long long)c.bus_accesses);return 1;}
  count++;limited+=!noacc&&!special&&!maskgate&&fin>cap;masked+=maskgate;released+=!noacc&&release;skip+=noacc;final_overflow+=!(b6&4)&&v+add>65535;
 }
 printf("E4BC/E4C9..E594 integrated B8.7=1, native min=%u: %llu PASS clamp=%llu mask=%llu release=%llu skip=%llu final_overflow=%llu; external bus accesses=0 per case\n",minword,count,limited,masked,released,skip,final_overflow);
}
