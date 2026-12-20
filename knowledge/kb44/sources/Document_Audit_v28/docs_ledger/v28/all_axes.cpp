#include "core58.inc"
#include <iostream>
#include <cassert>
static void load(mcs96_device&c,const char*p,unsigned a,unsigned n){std::ifstream f(p,std::ios::binary);f.read((char*)c.mem.data()+a,n);assert(f.gcount()==n);}
struct Br{int i,f,d;};
static Br bracket(const u8*p,int x){int n=p[1],v=256;for(int i=0;i<n;i++)v-=p[2+i];if(x<=v)return {0,0,1};for(int i=0;i<n-1;i++){int d=p[2+i];if(x<v+d)return {i,x-v,d};v+=d;}return {n-1,0,1};}
int main(int argc,char**argv){
 assert(argc==4);mcs96_device base;load(base,argv[1],0x8000,32768);load(base,argv[2],0x2000,8192);std::ifstream f(argv[3]);
 unsigned table,nx,ny,axes=0,cases=0,errors=0;unsigned long long instructions=0;
 std::cout<<"table_cpu,axis_cpu,var,points,origin_native,breakpoints,ordinal,pass\n";
 while(f>>std::hex>>table>>std::dec>>nx>>ny){
  for(unsigned ordinal=0;ordinal<(ny>1?2u:1u);ordinal++){
   unsigned addr=table+(ordinal?2+nx:0);auto*p=base.mem.data()+addr;assert(p[1]==(ordinal?ny:nx));
   unsigned errors0=errors;int origin=256;for(int i=0;i<p[1];i++)origin-=p[2+i];assert(origin>=0&&origin<=255);
   for(unsigned x=0;x<256;x++){
    mcs96_device c=base;c.device_reset();c.cycles=0;c.PSW=0;c.PC=0x36a6;c.inst_state=c.STATE_FETCH;c.reg_w16(0x18,0x5f00);c.any_w16(0x5f00,0x8000);c.reg_w16(0x4c,addr);c.reg_w8(p[0],x);
    int n=0;while(c.PC!=0x8000&&n++<150)step(c);instructions+=n;
    Br b=bracket(p,x);unsigned i=c.reg_r16(0x4e),frac=c.reg_r16(0x50),den=c.reg_r16(0x54);
    if(c.PC!=0x8000||i!=unsigned(b.i)||frac!=unsigned(b.f*256)||(b.f&&den!=unsigned(256*b.d))){if(errors++<20)std::cerr<<std::hex<<addr<<" "<<unsigned(p[0])<<" "<<x<<" PC="<<c.PC<<std::dec<<" i="<<i<<" vs "<<b.i<<" f="<<frac<<" vs "<<b.f*256<<" d="<<den<<" vs "<<b.d*256<<"\n";}
    cases++;
   }
   std::cout<<std::hex<<table<<","<<addr<<","<<unsigned(p[0])<<std::dec<<","<<unsigned(p[1])<<","<<origin<<",";
   int v=origin;for(int i=0;i<p[1];i++){if(i)std::cout<<" ";std::cout<<v;v+=p[2+i];}
   std::cout<<","<<ordinal<<","<<(errors==errors0)<<"\n";axes++;
  }
 }
 std::cerr<<"axes="<<axes<<" cases="<<cases<<" errors="<<errors<<" instructions="<<instructions<<"\n";return errors?1:0;
}
