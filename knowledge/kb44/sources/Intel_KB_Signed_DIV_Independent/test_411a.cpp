#include "core58.inc"
#include <iostream>
#include <map>
#include <random>
#include <cstdlib>
struct Result {int value; unsigned raw, kind;};
// kind 0 normal; 1 zero divisor; 2 quotient overflow; 3 addition overflow.
Result oracle(int a,int b,unsigned speed,bool intel){
 unsigned d=speed/2;int q=d?a*2000/int(d):0;unsigned kind=0;int x;
 if(!d)kind=1;else if(q < (intel?-32767:-32768)||q>32767)kind=2;
 else if(q+b<-32768||q+b>32767)kind=3;
 if(kind)x=a<0?-32767:32767;else x=q+b;
 unsigned mag=(unsigned(std::abs(x))*1023u)>>16;
 return {x,mag|(x<0?0x8000u:0u),kind};
}
int main(int argc,char**argv){
 assert(argc==4);bool intel=std::string(argv[3])=="intel";mcs96_device c;
 std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);
 rom.read((char*)c.mem.data()+0x8000,32768);mask.read((char*)c.mem.data()+0x2000,8192);assert(rom.gcount()==32768&&mask.gcount()==8192);
 unsigned long long n=0,steps=0,differences=0,docBoundary=0,signzero=0;std::map<unsigned,unsigned long long> coverage,kinds;
 std::cout<<"a_4116;b_4118;speed_4472;observed;expected_vm;expected_intel;div_q;pc_path\n";
 auto test=[&](int a,int b,unsigned speed){
  c.PC=0xcca3;c.PSW=0;c.inst_state=c.STATE_FETCH;c.pending_irq=c.pending1=0;c.irq_requested=false;c.wsr=0;c.reg_w16(0x18,0x5f00);
  c.any_w16(0x4116,u16(a));c.any_w16(0x4118,u16(b));c.any_w16(0x4472,speed);c.any_w16(0x411a,0xaaaa);
  auto expected=oracle(a,b,speed,intel),v=oracle(a,b,speed,false),o=oracle(a,b,speed,true);unsigned j=0;bool div_over=false,clamp=false,second_jvt=false;
  while(c.PC!=0xcce9&&c.PC!=0xccf3&&j<32){coverage[c.PC]++;clamp|=c.PC==0xccce;second_jvt|=c.PC==0xccc4;step(c);++j;if(c.PC==0xccbb)div_over=bool(c.PSW&c.F_VT);}
  unsigned actual=c.any_r16(0x411a);int q=speed/2?a*2000/int(speed/2):0;
  bool pass=(c.PC==0xcce9||c.PC==0xccf3)&&actual==expected.raw&&clamp==(expected.kind!=0)&&div_over==(expected.kind==1||expected.kind==2)&&second_jvt==(expected.kind==3)&&c.any_r16(0x4116)==u16(a)&&c.any_r16(0x4118)==u16(b);
  if(!pass){std::cerr<<"FAIL "<<a<<' '<<b<<' '<<speed<<" actual="<<actual<<" expect="<<expected.raw<<" pc="<<std::hex<<c.PC<<std::dec<<" clamp="<<clamp<<" div_over="<<div_over<<" second_jvt="<<second_jvt<<" kind="<<expected.kind<<'\n';exit(1);}
  ++n;steps+=j;kinds[expected.kind]++;signzero+=actual==0x8000;docBoundary+=speed/2&&q==-32768;
  if(v.raw!=o.raw){differences++;std::cout<<a<<';'<<b<<';'<<speed<<';'<<actual<<';'<<v.raw<<';'<<o.raw<<';'<<q<<';'<<std::hex<<c.PC<<std::dec<<'\n';}
 };
 for(int a=-32768;a<=32767;a++)test(a,0,5333);
 for(int b=-32768;b<=32767;b++){test(-2048,b,250);test(2048,b,250);test(-2048,b,251);}
 for(int a:{-32768,-32767,-16384,-4096,-2049,-2048,-2047,-1024,-1,0,1,1024,2047,2048,2049,4096,16384,32766,32767})
 for(int b:{-32768,-32767,-20000,-1024,-1,0,1,1024,20000,32766,32767})
 for(unsigned speed:{0u,1u,2u,3u,124u,125u,249u,250u,251u,500u,1000u,2000u,4000u,5333u,65535u})test(a,b,speed);
 std::mt19937 gen(405);for(int i=0;i<20000;i++){int a=int16_t(gen()),b=int16_t(gen());unsigned s=gen()&65535;test(a,b,s);}
 std::cerr<<"PASS mode="<<argv[3]<<" cases="<<n<<" instructions="<<steps<<" q_exact_minus32768="<<docBoundary<<" doc_output_differences="<<differences<<" negative_zero="<<signzero<<'\n';
 for(auto [k,count]:kinds)std::cerr<<"kind "<<k<<' '<<count<<'\n';for(auto [pc,count]:coverage)std::cerr<<"pc "<<std::hex<<pc<<std::dec<<' '<<count<<'\n';
}
