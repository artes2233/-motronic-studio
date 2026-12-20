#include "core58.inc"
#include <iostream>
#include <set>
void load(mcs96_device&c,const char*p,unsigned a,unsigned n){std::ifstream f(p,std::ios::binary);f.read((char*)c.mem.data()+a,n);assert(f.gcount()==n);}
int main(int argc,char**argv){assert(argc==3);mcs96_device base;load(base,argv[1],0x8000,32768);load(base,argv[2],0x2000,8192);
 const unsigned k=base.mem[0xfe57],hi=base.mem[0xebe7],lo=base.mem[0xebe8],reload=base.mem[0xebe9]|(base.mem[0xebeb]<<8),def=base.any_r16(0xebc4),alt=base.any_r16(0xebc0);
 std::cout<<"raw,guard,registered,high_timer,low_timer,normalization,route,limit,stop,steps,errors\n";
 uint64_t cases=0,errs=0;
 for(unsigned raw=0;raw<256;raw++)for(unsigned guard=0;guard<5;guard++)for(unsigned reg=0;reg<2;reg++)for(unsigned ht=0;ht<2;ht++)for(unsigned lt=0;lt<2;lt++){
  mcs96_device c=base;c.device_reset();c.PC=0xc766;c.PSW=0;c.cycles=0;c.inst_state=c.STATE_FETCH;c.reg_w16(0x18,0x5f00);c.reg_w16(0x68,0xea00);c.reg_w16(0x6a,0xeafe);
  c.any_w8(0x4640,raw);c.any_w8(0x4007,reg);c.reg_w8(0xbe,32);c.reg_w8(0xbd,2);
  if(guard==1)c.reg_w8(0xc5,2);if(guard==2)c.reg_w8(0xc5,64);if(guard==3)c.reg_w8(0xb6,4);if(guard==4)c.reg_w8(0xc1,128);
  c.any_w8(0x4532,ht);c.any_w8(0x4533,lt);c.any_w8(0x4535,7);c.any_w8(0x4536,0);c.any_w8(0x4537,0);
  unsigned n=0;std::set<unsigned> pcs;while(c.PC!=0xc8c7&&c.PC!=0xa72f&&n++<200){pcs.insert(c.PC);step(c);}
  unsigned norm=(raw*k>>8)+(raw>>1),exp=std::min(255u,norm),lim=def;
  int route=exp>hi?2:(!guard&&exp<lo?1:0);
  bool ok=(route==2)==bool(pcs.count(0xc805))&&(route==1)==bool(pcs.count(0xc7e4))&&(route==0)==bool(pcs.count(0xc7c9));
  if(route==0)ok&=c.any_r16(0x4532)==reload&&c.any_r8(0x4535)==base.mem[0xebec];
  if(route==1&&!reg){if(!lt)lim=alt;else ok&=c.any_r8(0x4533)==0;}
  if(route==2&&!reg){if(ht)ok&=c.any_r8(0x4532)==0;else ok&=c.PC==0xa72f&&c.reg_r16(0x54)==((base.any_r16(0xeb14)&0x10ff)|0x100);}
  ok&=c.any_r16(0x44e0)==lim;
  if(c.PC==0xc8c7)ok&=(c.any_r8(0x4643)==exp);else ok&=route==2&&!reg&&!ht&&c.PC==0xa72f;
  errs+=!ok;cases++;
  std::cout<<raw<<","<<guard<<","<<reg<<","<<ht<<","<<lt<<","<<exp<<","<<route<<","<<c.any_r16(0x44e0)<<","<<std::hex<<c.PC<<std::dec<<","<<n<<","<<!ok<<"\n";
 }
 std::cerr<<"k="<<k<<" hi="<<hi<<" lo="<<lo<<" reload="<<reload<<" default="<<def<<" alt="<<alt<<" cases="<<cases<<" errors="<<errs<<"\n";return errs?1:0;
}
