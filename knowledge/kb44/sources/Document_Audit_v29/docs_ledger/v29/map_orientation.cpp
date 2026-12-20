#include "core58.inc"
#include <iostream>
struct Br{int i,f,d;};
Br bracket(const u8*p,int x){int n=p[1],v=256;for(int i=0;i<n;i++)v-=p[2+i];if(x<=v)return {0,0,1};for(int i=0;i<n-1;i++){int d=p[2+i];if(x<v+d)return {i,x-v,d};v+=d;}return {n-1,0,1};}
int lerp(int a,int b,Br r){return a+(b-a)*r.f/r.d;}
void load(mcs96_device&c,const char*p,unsigned a,unsigned n){std::ifstream f(p,std::ios::binary);f.read((char*)c.mem.data()+a,n);assert(f.gcount()==n);}
void init(mcs96_device&c,int pc){c.device_reset();c.cycles=0;c.PSW=0;c.PC=pc;c.inst_state=c.STATE_FETCH;c.reg_w16(0x18,0x5f00);c.any_w16(0x5f00,0x8000);c.reg_w16(0x68,0xea00);c.reg_w16(0x6a,0xeafe);c.reg_w16(0x6c,0xebfa);c.reg_w16(0x6e,0xf8ce);}
int main(int argc,char**argv){
 assert(argc==3);mcs96_device base;load(base,argv[1],0x8000,32768);load(base,argv[2],0x2000,8192);
 std::cout<<"desc,table_cpu,cases,errors,transposed_mismatches,steps\n";
 for(int desc: {0x8228,0x8252,0x8254}){
  int d=base.any_r16(desc),table=base.any_r16(0xf8ce +(d&0x1ffe));auto*p=base.mem.data()+table;int ny=p[1];auto*q=p+2+ny;int nx=q[1];auto*body=q+2+nx;
  unsigned errs=0,wrong=0;uint64_t steps=0;
  for(int x=0;x<256;x++)for(int y=0;y<256;y++){
   mcs96_device c=base;init(c,0x363d);c.reg_w16(0x1a,desc);c.reg_w8(p[0],x);c.reg_w8(q[0],y);int n=0;while(c.PC!=0x8000&&n++<300)step(c);steps+=n;
   auto a=bracket(p,x),b=bracket(q,y);
   auto row=[&](int i,bool trans){auto cell=[&](int j){return 256*body[trans?j*ny+i:i*nx+j];};return lerp(cell(b.i),cell(std::min(b.i+1,nx-1)),b);};
   int exp=lerp(row(a.i,false),row(std::min(a.i+1,ny-1),false),a);
   int other=lerp(row(a.i,true),row(std::min(a.i+1,ny-1),true),a);
   errs+=c.PC!=0x8000||c.reg_r16(0x48)!=exp;wrong+=c.reg_r16(0x48)!=other;
  }
  std::cout<<std::hex<<desc<<","<<table<<std::dec<<",65536,"<<errs<<","<<wrong<<","<<steps<<"\n";
  if(errs)return 1;
 }
}
