#include "core58.inc"
#include <iostream>
#include <random>
static int map1(const u8* p,int x){
 int n=p[1],z=256;for(int i=0;i<n;i++)z-=p[2+i];
 auto b=p+2+n;if(x<=z)return b[0];
 for(int i=0;i<n-1;i++){int d=p[2+i];if(x<z+d)return (b[i]*256+(b[i+1]-b[i])*256*(x-z)/d)>>8;z+=d;}
 return b[n-1];
}
int main(int argc,char**argv){assert(argc==3);mcs96_device c;std::ifstream r(argv[1],std::ios::binary),m(argv[2],std::ios::binary);
 r.read((char*)&c.mem[0x8000],32768);m.read((char*)&c.mem[0x2000],8192);assert(r.gcount()==32768&&m.gcount()==8192);c.device_reset();
 auto begin=[&](unsigned pc){c.PC=pc;c.PSW=0;c.inst_state=c.STATE_FETCH;c.reg_w16(0x18,0x4f00);c.reg_w16(0x68,0xea00);c.reg_w16(0x6a,0xeafe);c.reg_w16(0x6c,0xebfa);c.reg_w16(0x6e,0xf8ce);};
 uint64_t ins=0,n=0,adds=0,saturated=0,coeffsat=0,negative=0,positive=0;
 auto trace=[&](unsigned stop){unsigned k=0;while(c.PC!=stop&&k<250){step(c);k++;}if(c.PC!=stop){std::cerr<<"PC "<<std::hex<<c.PC<<" expected "<<stop<<'\n';exit(1);}ins+=k;};
 for(unsigned input=0;input<256;input++)for(unsigned rpm:{32u,33u,100u,500u,1000u,2300u,4096u,5333u,8000u,12000u,16000u,32768u,65535u}){
  begin(0x9608); c.reg_w8(0x1c,input);c.any_w16(0x4472,rpm);c.any_w16(0x44d6,0xbeef);
  int b=map1(&c.mem[0xef58],input);
  unsigned y=std::min(576u,unsigned(abs(b-128))*40000/rpm);
  negative+=b<128;positive+=b>128;
  unsigned want=y|(b<128?0x8000:0);
  trace(0x963c);if(c.any_r16(0x44d6)!=want){std::cerr<<"44D6 mismatch "<<input<<','<<rpm<<','<<b<<','<<want<<','<<c.any_r16(0x44d6)<<'\n';return 1;}n++;
 }
 std::cout<<"44D6 subpath PASS n="<<n<<" negative="<<negative<<" positive="<<positive<<" instructions="<<ins<<'\n';
 for(unsigned v=0;v<256;v++){
  begin(0x95ca);c.reg_w16(0x48,v*256+v);c.any_w16(0x44d6,0xffff);trace(0x963c);assert(c.any_r16(0x44d6)==0);
 }
 auto prior=n; n=0;
 auto one=[&](unsigned status,unsigned start,unsigned now,unsigned h0,unsigned h1,unsigned a,unsigned b,unsigned prev,bool flag){
  begin(0xc564);c.any_w16(0x4f00,0x7f00);
  c.reg_w8(0xb6,start?4:0);c.reg_w8(0xc5,flag?8:0);c.any_w8(0x4006,status);
  c.any_w8(0x4663,now);c.any_w8(0x455c,h0);c.any_w8(0x455d,h1);c.any_w8(0x4664,0x7f);
  c.any_w8(0x4665,a);c.any_w8(0x4666,b);c.any_w16(0x455a,prev);
  unsigned x=h0,y=h1,delta=0x7f,result=prev;bool changed=flag;
  if(status&1){x=y=255;delta=0;}else if(start){x=y=now;result=0;}else{
   x=now;y=h0;int d=int(now)-int(h1);delta=d>0?d:0;
   if(delta>c.mem[0xea76]){
    uint32_t z=2*a*b;coeffsat+=z>65535;unsigned q=std::min<uint32_t>(65535,z)>>8;
    unsigned s=prev+delta*q; adds++;saturated+=s>65535;result=std::min(65535u,s);changed=true;
   }
  }
  trace(0x7f00); n++;
  if(c.any_r16(0x455a)!=result||c.any_r8(0x455c)!=x||c.any_r8(0x455d)!=y||c.any_r8(0x4664)!=delta||bool(c.reg_r8(0xc5)&8)!=changed){
    std::cerr<<"455A fail "<<status<<','<<start<<','<<now<<','<<h0<<','<<h1<<','<<a<<','<<b<<','<<prev<<", got "<<c.any_r16(0x455a)<<','<<c.any_r8(0x455c)<<','<<c.any_r8(0x455d)<<','<<c.any_r8(0x4664)<<" exp "<<result<<','<<x<<','<<y<<','<<delta<<'\n';exit(1);
  }
 };
 for(unsigned s:{0u,1u,4u})for(unsigned z:{0u,1u})for(unsigned f:{0u,1u})for(unsigned now:{0u,1u,3u,4u,8u,9u,127u,128u,254u,255u})for(unsigned h0:{0u,33u,255u})for(unsigned h1:{0u,1u,127u,255u})for(unsigned a:{0u,1u,64u,127u,128u,255u})for(unsigned b:{0u,1u,127u,128u,255u})for(unsigned p:{0u,255u,65500u,65535u})
   one(s,z,now,h0,h1,a,b,p,f);
 std::cout<<"455A PASS n="<<n<<" added="<<adds<<" accsat="<<saturated<<" coeffsat="<<coeffsat<<" combined_instructions="<<ins<<" total_vectors="<<prior+n+256<<'\n';
}
