#include "core58.inc"
#include <iostream>
#include <random>
#include <iomanip>
#include <map>
#include <set>
struct Expect {uint32_t state; unsigned remaining; unsigned equal,up,down,carry,borrow;};
Expect oracle(uint32_t s, uint16_t t, unsigned k, unsigned n){
 Expect o{s,n,0,0,0,0,0};
 for(;o.remaining;--o.remaining){
  uint32_t high=o.state>>16; int64_t delta=int64_t(t)-high;
  if(!delta){o.state=(o.state&0xffff0000u)|0x8000u;o.equal++;break;}
  uint64_t mag=uint64_t(delta>0?delta:-delta)*k;
  if(delta>0){o.up++;if((o.state&65535)+(mag&65535)>65535)o.carry++;}else{o.down++;if((o.state&65535)<(mag&65535))o.borrow++;}
  o.state=uint32_t(int64_t(o.state)+delta*k);
 }
 return o;
}
int main(int argc,char**argv){
 if(argc!=4)return 2; unsigned base=std::stoul(argv[3],nullptr,16); if(base!=0xea00&&base!=0xeafe)return 2;
 mcs96_device c; std::ifstream f(argv[1],std::ios::binary),g(argv[2],std::ios::binary);
 f.read((char*)c.mem.data()+0x8000,32768); if(f.gcount()!=32768)return 3;
 g.read((char*)c.mem.data()+0x2000,8192);if(g.gcount()!=8192)return 4;
 auto original=c.mem; unsigned kstock=c.mem[base+0xe5];
 uint64_t cases=0,steps=0,zero=0,eq=0,up=0,down=0,carry=0,borrow=0;
 std::map<unsigned,uint64_t> hits;std::mt19937 rng(0x405bcf7);
 auto trial=[&](uint32_t s,uint16_t target,unsigned n){
   auto e=oracle(s,(target&0xff00)|0x80,kstock,n);
   c.device_reset();c.PSW=0;c.PC=0x9361;c.inst_state=c.STATE_FETCH;
   c.reg_w16(0x18,0x47f0);c.reg_w16(0x6a,base);c.reg_w16(0x54,target);
   c.mem[0x4576]=n; c.mem[0x4526]=s;c.mem[0x4527]=s>>8;c.mem[0x4528]=s>>16;c.mem[0x4529]=s>>24;
   unsigned j=0;
   while(c.PC!=0x9382 && j<5000){hits[c.PC]++;step(c);j++;}
   uint32_t got=uint32_t(c.mem[0x4526])|(uint32_t(c.mem[0x4527])<<8)|(uint32_t(c.mem[0x4528])<<16)|(uint32_t(c.mem[0x4529])<<24);
   if(c.PC!=0x9382||got!=e.state||c.reg_r8(0x57)!=e.remaining||c.reg_r16(0x18)!=0x47f0){
     std::cerr<<"FAIL s="<<s<<" target="<<target<<" n="<<n<<" got="<<got<<" expected="<<e.state<<" remain="<<unsigned(c.reg_r8(0x57))<<" expected_remaining="<<e.remaining<<" PC="<<std::hex<<c.PC<<"\n";exit(1);}
   cases++;steps+=j;zero+=n==0;eq+=e.equal;up+=e.up;down+=e.down;carry+=e.carry;borrow+=e.borrow;
 };
 for(unsigned hi:{0u,1u,0x7fu,0x80u,0x81u,0xffu,0x100u,0x7fffu,0x8000u,0xff7fu,0xff80u,0xff81u,0xffffu})
 for(unsigned lo:{0u,1u,0x7fffu,0x8000u,0xfffeu,0xffffu})
 for(unsigned t:{0u,0x80u,0x100u,0x7f00u,0x8000u,0xff00u,0xffffu})
 for(unsigned n:{0u,1u,2u,3u,16u,255u})trial((hi<<16)|lo,t,n);
 for(unsigned j=0;j<2048;j++){uint32_t s=rng();uint16_t t=rng();unsigned n=rng()%32;trial(s,t,n);}
 if(!std::equal(original.begin()+0x8000,original.end(),c.mem.begin()+0x8000)||!std::equal(original.begin()+0x2000,original.begin()+0x4000,c.mem.begin()+0x2000))return 5;
 std::cout<<"PASS cases="<<cases<<" instructions="<<steps<<" k="<<kstock<<" zero="<<zero<<" equality="<<eq<<" up="<<up<<" down="<<down<<" carry="<<carry<<" borrow="<<borrow<<" ROM_unchanged=1\n";
 for(auto [pc,num]:hits)std::cout<<std::hex<<pc<<std::dec<<","<<num<<"\n";
}
