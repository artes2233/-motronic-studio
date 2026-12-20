#include "core58.inc"
#include <iostream>
#include <random>
struct Br{int i,f,d;};
Br bracket(const u8*p,int x){int n=p[1],v=256;for(int i=0;i<n;i++)v-=p[2+i];if(x<=v)return {0,0,1};for(int i=0;i<n-1;i++){int d=p[2+i];if(x<v+d)return {i,x-v,d};v+=d;}return {n-1,0,1};}
int lerp(int a,int b,Br r){return a+(b-a)*r.f/r.d;}
mcs96_device init(const mcs96_device&base,unsigned pc){
 auto c=base;c.device_reset();c.PC=pc;c.PSW=0;c.cycles=0;c.inst_state=c.STATE_FETCH;c.reg_w16(0x18,0x5f00);c.any_w16(0x5f00,0x8000);
 c.reg_w16(0x68,0xea00);c.reg_w16(0x6a,0xeafe);c.reg_w16(0x6c,0xebfa);c.reg_w16(0x6e,0xf8ce);return c;
}
int main(int argc,char**argv){
 assert(argc==3);mcs96_device base;
 std::ifstream r(argv[1],std::ios::binary),m(argv[2],std::ios::binary);
 r.read((char*)base.mem.data()+0x8000,32768);m.read((char*)base.mem.data()+0x2000,8192);
 assert(r.gcount()==32768&&m.gcount()==8192);
 unsigned err=0,n=0,steps=0,z=0;
 std::cout<<"kind;input1;input2;b61;expect;actual;q8_expect;q8_actual;steps\n";
 auto integrate=[&](unsigned x,unsigned a,bool sub){
  auto c=init(base,sub?0xd00d:0xcffc);c.reg_w16(0x1c,a);c.any_w16(0x44f0,x);
  unsigned exp=sub?((a&&x>=a)?x-a:0):std::min(x+a,65535u);
  unsigned j=0;while(c.PC!=0x8000&&j<20){step(c);++j;}
  unsigned actual=c.any_r16(0x44f0);
  bool ok=c.PC==0x8000&&actual==exp&&c.any_r8(0x44f1)==(exp>>8);
  if(!ok&&err<5)std::cerr<<"integrator mismatch "<<x<<','<<a<<','<<sub<<','<<exp<<','<<actual<<'\n';
  err+=!ok;++n;steps+=j;z+=sub&&a==0&&x;
  std::cout<<(sub?"sub":"add")<<';'<<x<<';'<<a<<";;"<<exp<<';'<<actual<<";;;"<<j<<'\n';
 };
 for(unsigned x:{0u,1u,2u,20u,21u,22u,42u,43u,44u,251u,252u,253u,255u,256u,32767u,32768u,65534u,65535u})
 for(unsigned a:{0u,1u,2u,20u,21u,22u,42u,43u,44u,251u,252u,253u,255u,256u,32767u,32768u,65534u,65535u})
 for(bool sub:{false,true})integrate(x,a,sub);
 std::mt19937 g(405);for(unsigned i=0;i<8192;i++){unsigned x=g()&65535,a=g()&65535;integrate(x,a,i&1);}
 std::cerr<<"integrator="<<n<<" errors="<<err<<" steps="<<steps<<" zero_sub_nonzero_acc="<<z<<"\n";
 unsigned integrated=n,ist=steps;
 const unsigned desc=base.any_r16(0x829e),table=base.any_r16(0xf8ce +(desc&0x1ffe));
 assert(desc==0x20ba&&table==0xf838);
 auto*p=base.mem.data()+table;int ny=p[1];auto*q=p+2+ny;int nx=q[1];auto*body=q+2+nx;
 auto map=[&](unsigned x,unsigned y,bool mode,unsigned artificial){
  auto c=init(base,0xb86f);
  const unsigned rb=mode?2:0;
  c.reg_w8(0xb6,rb);c.reg_w8(p[0],x);c.reg_w8(q[0],y);
  if(artificial){c.reg_w16(0x68,0x4e00);c.any_w8(0x4ed8,x);}
  auto a=bracket(p,x),b=bracket(q,y);
  auto row=[&](int i){return lerp(256*body[i*nx+b.i],256*body[i*nx+std::min(b.i+1,nx-1)],b);};
  int expq=lerp(row(a.i),row(std::min(a.i+1,ny-1)),a);
  int exp=mode?(artificial?x:base.mem[0xead8]):(expq>>8);
  unsigned j=0,call=0;while(c.PC!=0xb885&&j<2000){call+=c.PC==0x363d;step(c);j++;}
  const int actual=c.any_r8(0x46d0),qout=c.reg_r16(0x48);
  bool ok=c.PC==0xb885&&actual==exp&&(mode?call==0:(call==1&&qout==expq));
  if(!ok&&err<5)std::cerr<<"map mismatch "<<x<<','<<y<<','<<mode<<','<<expq<<','<<qout<<','<<exp<<','<<actual<<'\n';
  err+=!ok;++n;steps+=j;
  std::cout<<"map;"<<x<<';'<<y<<';'<<mode<<';'<<exp<<';'<<actual<<';'<<(mode?0:expq)<<';'<<qout<<';'<<j<<'\n';
 };
 for(unsigned x=0;x<256;x++)for(unsigned y=0;y<256;y++)map(x,y,false,0);
 for(unsigned x=0;x<256;x++){map(x,255-x,true,0);map(x,255-x,true,1);}
 std::cerr<<"map="<<n-integrated<<" errors_total="<<err<<" map_steps="<<steps-ist<<" axes_regs="<<std::hex<<unsigned(p[0])<<','<<unsigned(q[0])<<std::dec<<" dims="<<ny<<','<<nx<<"\n";
 return err?1:0;
}
