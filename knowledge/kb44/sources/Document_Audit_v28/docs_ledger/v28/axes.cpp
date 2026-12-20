#include "core58.inc"
#include <iostream>
#include <cassert>
struct Axis {int i,f,d;};
static Axis bracket(const u8*p,int x){int n=p[1];int v=256;for(int i=0;i<n;i++)v-=p[2+i];if(x<=v)return {0,0,1};for(int i=0;i<n-1;i++){int d=p[2+i];if(x<v+d)return {i,x-v,d};v+=d;}return {n-1,0,1};}
static int interp(int a,int b,int f,int d){return a+(b-a)*f/d;}
static void load(mcs96_device&c,const char*p,unsigned a,unsigned n){std::ifstream f(p,std::ios::binary);f.read((char*)c.mem.data()+a,n);assert(f.gcount()==n);}
int main(int argc,char**argv){
 assert(argc==3);mcs96_device base;load(base,argv[1],0x8000,32768);load(base,argv[2],0x2000,8192);
 auto* y=base.mem.data()+0xf20a;auto* x=base.mem.data()+0xf212;auto* body=base.mem.data()+0xf21b;
 assert(y[0]==0xcd&&y[1]==6&&x[0]==0xcb&&x[1]==7);
 std::cout<<"cd,cb,vm_q8,oracle_q8,ram4663,steps\n";
 unsigned cases=0,errors=0;for(int a=0;a<256;a++)for(int b=0;b<256;b++){
  mcs96_device c=base;c.device_reset();c.cycles=0;c.PSW=0;c.PC=0xc312;c.inst_state=c.STATE_FETCH;c.reg_w16(0x18,0x5f00);c.reg_w16(0x68,0xea00);c.reg_w16(0x6a,0xeafe);c.reg_w16(0x6c,0xebfa);c.reg_w16(0x6e,0xf8ce);c.reg_w8(0xcd,a);c.reg_w8(0xcb,b);
  int n=0;while(c.PC!=0xc31e&&n++<300)step(c);if(c.PC!=0xc31e){std::cerr<<"bad PC "<<std::hex<<c.PC<<"\n";return 2;}
  Axis ay=bracket(y,a),ax=bracket(x,b);
  auto row=[&](int i){int j=ax.i;return interp(256*body[i*7+j],256*body[i*7+std::min(j+1,6)],ax.f,ax.d);};
  int oracle=interp(row(ay.i),row(std::min(ay.i+1,5)),ay.f,ay.d);
  int vm=c.reg_r16(0x48);int stored=c.any_r8(0x4663);
  if(vm!=oracle||stored!=(oracle>>8)){if(errors++<20)std::cerr<<"mismatch "<<a<<" "<<b<<" "<<vm<<" "<<oracle<<" "<<stored<<"\n";}
  std::cout<<a<<","<<b<<","<<vm<<","<<oracle<<","<<stored<<","<<n<<"\n";++cases;
 }
 std::cerr<<"cases="<<cases<<" errors="<<errors<<"\n";
 return errors?1:0;
}
