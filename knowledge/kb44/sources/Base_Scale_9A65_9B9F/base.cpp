#include "core58.inc"
#include <iostream>
#include <random>
#include <map>
static unsigned w(const mcs96_device& c,unsigned a){return unsigned(c.mem[a])+256u*c.mem[a+1];}
struct V{unsigned x,e,b6,cd,d2,f,c3,c7,idx,y,delay,p,ramseed,f9,k0,k1;};
struct O{unsigned x,e,delay,stored,t,index,sum,coef,start,paths;};
static O oracle(const mcs96_device& c,V v){
 unsigned x=v.x,e=v.e,delay=v.delay,stored=0x1234, paths=0,coef=0;
 auto mul=[&](unsigned b,int exp){
  uint32_t p=uint32_t(x)*b;
  const unsigned n=p?__builtin_clz(p):31;
  x=(p<<n)>>16;e=(e+exp+256-n)&255;
 };
 if(v.f){mul(v.f9<<8,0);paths|=1;}
 auto bin=[](unsigned a,unsigned threshold,unsigned sh){return a<=threshold?0u:std::min(5u,(a-threshold)>>sh);};
 const unsigned i=bin(v.cd,120,3),j=bin(v.d2,76,4);
 const unsigned ix=(v.b6&1)?0x2be + i:0x29a+6*i+j;
 const unsigned t=c.mem[0xebfa+ix],k=(v.b6&1)?v.k1:v.k0;
 const unsigned start=0x411b+v.idx+6+((v.b6&1)?v.ramseed:0);
 unsigned sum=0;
 if(v.c3&128){sum=6*v.y;paths|=2;}
 else for(unsigned j=0;j<6;j++)sum+=c.mem[start+j];
 if(sum<=t||!k){delay=3;stored=0;paths|=4;}
 else{
  coef=std::min(0x3fffu,(std::min(255u,sum-t)*k))*4;
  if(delay){--delay;paths|=8;}
  else{
   stored=coef;
   if(coef){
    unsigned b=0x8000+coef;
    if(b>=0x10000){b>>=1;e=(e+1)&255;paths|=16;}
    mul(b,1);paths|=32;
   }
  }
 }
 if(v.c7&4){mul(v.p<<8,1);paths|=64;}
 return {x,e,delay,stored,t,ix,sum,coef,start,paths};
}
int main(int argc,char**argv){
 assert(argc==3);mcs96_device base;
 std::ifstream r(argv[1],std::ios::binary),m(argv[2],std::ios::binary);
 r.read((char*)base.mem.data()+0x8000,32768);m.read((char*)base.mem.data()+0x2000,8192);
 assert(r.gcount()==32768&&m.gcount()==8192);
 const unsigned f9=base.mem[0xebf7],k0=base.mem[0xeaf0],k1=base.mem[0xeaf1];
 std::mt19937 g(405);
 std::map<unsigned,unsigned> pc,paths;
 unsigned long steps=0,n=0,err=0,alt=0;
 std::cout<<"id;word1e;exp20;b6;cd;d2;mem400f;c3;c7;mem4625;mem463a;delay;mem4304;in_r25;f9;k0;k1;table_addr;threshold;sum;coef;out44d4;out464a;out46d4;out455e;paths;steps\n";
 auto test=[&](V v,bool synthetic){
  auto c=base;c.device_reset();c.PC=0x9a65;c.PSW=0;c.cycles=0;c.inst_state=c.STATE_FETCH;
  c.reg_w16(0x68,synthetic?0x4e00:0xea00);c.reg_w16(0x6a,synthetic?0x4f00:0xeafe);c.reg_w16(0x6c,0xebfa);
  if(synthetic){c.any_w8(0x4ff9,v.f9);c.any_w8(0x4ef0,v.k0);c.any_w8(0x4ef1,v.k1);}
  c.reg_w16(0x1e,v.x);c.reg_w8(0x20,v.e);c.reg_w8(0xb6,v.b6);c.reg_w8(0xcd,v.cd);c.reg_w8(0xd2,v.d2);c.reg_w8(0xc3,v.c3);c.reg_w8(0xc7,v.c7);c.reg_w8(0x25,v.ramseed>>8);
  c.any_w8(0x400f,v.f);c.any_w8(0x4625,v.idx);c.any_w8(0x463a,v.y);
  const unsigned start=0x411b+v.idx+6+((v.b6&1)?v.ramseed:0);
  for(unsigned j=0;j<6;j++)c.any_w8(start+j,(v.y+n*(j+1))&255);
  c.any_w8(0x46d4,v.delay);c.any_w8(0x4304,v.p);c.any_w16(0x455e,0x1234);
  O q=oracle(c,v);unsigned j=0;
  auto data=[&](){return c.any_r16(0x44d4)==q.x&&c.any_r8(0x464a)==q.e&&c.any_r8(0x46d4)==q.delay&&c.any_r16(0x455e)==q.stored;};
  while(c.PC!=0x9ba4&&j<130){pc[c.PC]++;step(c);j++;}
  bool ok=c.PC==0x9ba4&&data();
  if(!ok&&err<15)std::cerr<<"mismatch case="<<n<<" expected: "<<q.x<<','<<q.e<<','<<q.delay<<','<<q.stored<<" actual "<<c.any_r16(0x44d4)<<','<<unsigned(c.any_r8(0x464a))<<','<<unsigned(c.any_r8(0x46d4))<<','<<c.any_r16(0x455e)<<" sum "<<q.sum<<" threshold "<<q.t<<" paths "<<q.paths<<'\n';
  n++;steps+=j;err+=!ok;paths[q.paths]++;alt+=synthetic;
  std::cout<<n<<';'<<v.x<<';'<<v.e<<';'<<v.b6<<';'<<v.cd<<';'<<v.d2<<';'<<v.f<<';'<<v.c3<<';'<<v.c7<<';'<<v.idx<<';'<<v.y<<';'<<v.delay<<';'<<v.p<<';'<<v.ramseed<<';'<<v.f9<<';'<<v.k0<<';'<<v.k1<<';'<<0xebfa+q.index<<';'<<q.t<<';'<<q.sum<<';'<<q.coef<<';'<<c.any_r16(0x44d4)<<';'<<unsigned(c.any_r8(0x464a))<<';'<<unsigned(c.any_r8(0x46d4))<<';'<<c.any_r16(0x455e)<<';'<<q.paths<<';'<<j<<'\n';
 };
 for(unsigned i=0;i<16384;i++){
  V v{g()&65535,g()&255,g()&1,g()&255,g()&255,g()&1,(g()&1)*128,(g()&1)*4,g()&255,g()&255,g()&3,g()&255,(g()&1)*256,f9,k0,k1};
  if(i&1){v.k0=g()&255;v.k1=g()&255;v.f9=g()&255;}
  test(v,i&1);
 }
 for(unsigned b=0;b<2;b++)for(unsigned cd:{0u,119u,120u,121u,127u,128u,159u,160u,161u,255u})for(unsigned d2:{0u,75u,76u,77u,91u,92u,155u,156u,157u,255u})for(unsigned x:{0u,1u,0x8000u,65535u})
 for(unsigned flags=0;flags<8;flags++)test(V{x,0xf0,b,cd,d2,flags&1,(flags&2)*64,(flags&4),0,255,(flags%3==1)?2u:0u,0x80,0,f9,k0,k1},false);
 std::cerr<<"cases="<<n<<" errors="<<err<<" steps="<<steps<<" synthetic="<<alt<<" f9="<<f9<<" k0="<<k0<<" k1="<<k1<<" route_masks="<<paths.size()<<'\n';
 for(auto [a,count]:pc)std::cerr<<std::hex<<a<<std::dec<<':'<<count<<'\n';
 return err?1:0;
}
