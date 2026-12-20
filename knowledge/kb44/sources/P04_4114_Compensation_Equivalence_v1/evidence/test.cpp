#include "core58.inc"
#include <iostream>
#include <algorithm>
#include <set>
static int s16(unsigned a){return int(a&65535)-(a&32768?65536:0);}
static unsigned out(int x,int d,unsigned b){return std::clamp(int(b)+std::clamp(x+d,-32768,32767),0,65535);}
static unsigned steps=0;
static void exec_range(mcs96_device& c,unsigned start,unsigned stop){c.PC=start;c.inst_state=c.STATE_FETCH;c.PSW=0;unsigned k=0;while(c.PC!=stop&&k<30){step(c);++k;}assert(c.PC==stop);steps+=k;}
static unsigned calc(mcs96_device&c,int x,int d,unsigned b){c.reg_w16(0x1e,uint16_t(x));c.any_w16(0x4114,uint16_t(d));c.any_w16(0x44de,b);exec_range(c,0xc6a5,0xc6c9);unsigned r=c.reg_r16(0x20);assert(r==out(x,d,b));return r;}
int main(int argc,char**argv){assert(argc==3);mcs96_device c;std::ifstream f(argv[1],std::ios::binary),m(argv[2],std::ios::binary);f.read((char*)&c.mem[0x8000],32768);m.read((char*)&c.mem[0x2000],8192);assert(f.gcount()==32768&&m.gcount()==8192);c.device_reset();unsigned cases=0,neq=0;
 auto test=[&](int a,int d,unsigned b,bool full,const char* tag){c.any_w16(0x4114,uint16_t(a));c.any_w16(0x44de,b);c.reg_w16(0x26,uint16_t(d));c.reg_w16(0x24,0x1234);exec_range(c,0xcc21,0xcc3d);unsigned nb=c.any_r16(0x44de);assert(nb==unsigned(uint16_t(b+a-d)));assert(c.any_r16(0x4114)==uint16_t(d));assert(c.any_r16(0x4112)==0x1234);unsigned n=0,delta=0;int first=0,firstold=0,firstnew=0;std::set<int> vals={-32768,-32767,-1,0,1,32766,32767};for(int z:{-32768-a,-32768-d,32767-a,32767-d,-int(b)-a,-int(nb)-d,65535-int(b)-a,65535-int(nb)-d})for(int j=-1;j<=1;j++)if(z+j>=-32768&&z+j<=32767)vals.insert(z+j);auto one=[&](int x){unsigned old=calc(c,x,a,b),now=calc(c,x,d,nb);if(old!=now){if(!delta){first=x;firstold=old;firstnew=now;}++delta;}++n;};if(full){for(int x=-32768;x<=32767;++x)one(x);}else for(int x:vals)one(x);cases+=n;neq+=delta;std::cout<<tag<<','<<a<<','<<d<<','<<b<<','<<nb<<','<<n<<','<<delta<<','<<first<<','<<firstold<<','<<firstnew<<'\n';};
 std::cout<<"tag,old4114,new4114,old44de,new44de,paired_cases,different,first_x,first_old,first_new\n";
 for(int i=0;i<30;i++)test(-256*i,-256*(i+1),24576,i==0||i==29,"native_state");
 test(0,-256,40000,true,"synthetic_signed_clip");test(0,-256,65500,true,"synthetic_wrap");test(0,256,20,true,"synthetic_wrap_reverse");test(0,256,30000,true,"synthetic_positive_clip");
 std::cerr<<"PASS pairs="<<cases<<" different="<<neq<<" instructions="<<steps<<"\n";
}
