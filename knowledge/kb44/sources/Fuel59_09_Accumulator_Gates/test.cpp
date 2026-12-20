#include "core58.inc"
#include <cstdlib>
#include <cstring>
#include <limits>
struct Inputs {unsigned b6, release, cfg, idx, mask, rpm, v; u32 seed;};
static std::array<u8,32768> image;
static unsigned long long total=0,skip_count=0,special_count=0,masked_count=0,cap_count=0,release_count=0,store_count=0;
static void test(Inputs in){
 mcs96_device c; std::copy(image.begin(),image.end(),c.mem.begin()+0x8000);c.device_reset();c.PC=0xe518;
 c.reg_w8(0xb6,in.b6);c.reg_w8(0x9c,0xa4|in.release);c.any_w8(0x4004,in.cfg);c.reg_w16(0x8e,in.idx);c.reg_w8(0xda,in.mask);c.any_w16(0x4472,in.rpm);c.reg_w16(0x42,in.v);c.any_w16(0x44da,in.seed);c.any_w16(0x44dc,in.seed>>16);c.any_w8(0x4648,0x5a);
 bool skip=(in.b6&8)!=0, special=!skip&&(in.b6&4)!=0;
 bool masked=!skip&&!special&&!(in.cfg&0x40)&&(in.mask&image[0x176+in.idx]);
 unsigned cap=in.rpm?unsigned(std::min<uint64_t>(65535,240000000ull/in.rpm)):65535;
 u32 increment=skip||masked?0:special?u32(6*int(int16_t(in.v))):std::min(in.v,cap);
 u32 sum=in.seed+increment;
 unsigned q=!skip&&in.release?std::min(255u,sum>>8):0;
 u32 expected=sum-256u*q; unsigned expected_q=(!skip&&in.release)?q:0x5a;
 bool seen_div=false,seen_release=false,seen_store=false,seen_special=false,seen_mask=false; unsigned steps=0;
 while(c.PC!=0xe594&&steps++<45){
  seen_div|=c.PC==0xe54d; seen_release|=c.PC==0xe56f;seen_store|=c.PC==0xe587;seen_special|=c.PC==0xe51e;seen_mask|=c.PC==0xe53d;
  step(c);
 }
 u32 got=c.any_r16(0x44da)|(u32(c.any_r16(0x44dc))<<16);unsigned got_q=c.any_r8(0x4648);
 if(c.PC!=0xe594||got!=expected||got_q!=expected_q||c.reg_r8(0x9c)!=0xa4||c.reg_r16(0x42)!=in.v||seen_div!=(!skip&&!special&&!masked)||seen_release!=(!skip&&bool(in.release))||seen_store!=!skip||seen_special!=special||seen_mask!=(!skip&&!special&&!(in.cfg&0x40))){
  printf("FAIL pc=%04x b6=%02x rel=%u cfg=%02x idx=%u mask=%02x rpm=%u v=%u seed=%08x got=%08x expected=%08x q=%u eq=%u div=%d relpath=%d store=%d special=%d maskpath=%d\n",c.PC,in.b6,in.release,in.cfg,in.idx,in.mask,in.rpm,in.v,in.seed,got,expected,got_q,expected_q,seen_div,seen_release,seen_store,seen_special,seen_mask);exit(1);
 }
 ++total;skip_count+=skip;special_count+=special;masked_count+=masked;cap_count+=!skip&&!special&&!masked&&in.v>cap;release_count+=seen_release;store_count+=seen_store;
}
int main(int argc,char**argv){
 if(argc!=2)return 2; std::ifstream f(argv[1],std::ios::binary);f.read((char*)image.data(),image.size());if(f.gcount()!=image.size()||f.peek()!=EOF)return 2;
 printf("source=%s table8176=",argv[1]);for(unsigned i=0;i<8;++i)printf("%02x",image[0x176+i]);puts("");
 // Native mask x all RDA, both gate/release values, boundary divisor and R42.
 for(unsigned idx=0;idx<8;idx++)for(unsigned mask=0;mask<256;mask++)for(unsigned cfg:{0u,0x40u})for(unsigned release=0;release<2;release++)for(unsigned rpm:{0u,1u,3662u,3663u,6000u,65535u})for(unsigned v:{0u,500u,32768u,65535u}){
  u32 seed=(mask&1)?0xffffff00u+idx:0x12340000u+(mask<<8)+idx;
  test({0,release,cfg,idx,mask,rpm,v,seed});
 }
 printf("native mask/branches: %llu PASS\n",total);
 // Exhaustive divisor and 3 values around each native arithmetic cap, both release gates.
 auto before=total;
 for(unsigned rpm=0;rpm<65536;rpm++){
  unsigned cap=rpm?unsigned(std::min<uint64_t>(65535,240000000ull/rpm)):65535;
  for(unsigned v:{cap?cap-1:0,cap,std::min(cap+1,65535u)})for(unsigned release=0;release<2;release++)test({0,release,0x40,0,255,rpm,v,0xfffeffffu});
 }
 printf("full divisor / cap boundary: %llu PASS\n",total-before);
 // Integrate gating and known special path with the release and store logic, not a re-run of Fuel59_08 exhaustive matrix.
 before=total;
 for(unsigned b6:{4u,8u,12u})for(unsigned release=0;release<2;release++)for(unsigned cfg:{0u,0x40u})for(unsigned v:{0u,1u,500u,32767u,32768u,65535u})for(u32 seed:{0u,255u,65535u,0xfffffff0u})test({b6,release,cfg,0,1,6000,v,seed});
 printf("special/skip integration: %llu PASS\n",total-before);
 printf("TOTAL=%llu PASS skip=%llu special=%llu masked=%llu cap=%llu release=%llu stored=%llu\n",total,skip_count,special_count,masked_count,cap_count,release_count,store_count);
}
