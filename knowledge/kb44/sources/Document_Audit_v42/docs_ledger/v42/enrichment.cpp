#include "core58.inc"
#include <iostream>
#include <vector>
#include <map>
struct Br{int a,b,f,d;};
static Br bracket(const u8*p,int x){int n=p[1],v=256;for(int i=0;i<n;i++)v-=p[2+i];if(x<=v)return{0,0,0,1};for(int i=0;i<n-1;i++){int d=p[2+i];if(x<v+d)return{i,i+1,x-v,d};v+=d;}return{n-1,n-1,0,1};}
static int lerp(int a,int b,Br x){return a+(b-a)*x.f/x.d;}
static unsigned q(mcs96_device& c,unsigned h,unsigned var=256){
 auto*p=c.mem.data()+h;auto yy=bracket(p,var<256?var:c.mem[p[0]]);
 if(h!=0xf043&&h!=0xf027){auto*v=p+2+p[1];return lerp(v[yy.a]*256,v[yy.b]*256,yy);}
 auto*x=p+2+p[1];auto*v=x+2+x[1];auto xx=bracket(x,c.mem[x[0]]);
 auto row=[&](int j){return lerp(v[j*x[1]+xx.a]*256,v[j*x[1]+xx.b]*256,xx);};
 return lerp(row(yy.a),row(yy.b),yy);
}
int main(int argc,char**argv){
 assert(argc==3);mcs96_device c;std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);
 rom.read((char*)c.mem.data()+0x8000,32768);mask.read((char*)c.mem.data()+0x2000,8192);
 assert(rom.gcount()==32768&&mask.gcount()==8192);std::map<std::string,unsigned> cnt;
 unsigned long long cases=0,steps=0;unsigned mx=0;
 std::cout<<"b6,d4,cd,d3,ram449a,rab,v465a,first_desc,second_desc,first_q,second_q,expected4494,actual4494,actual4496,steps\n";
 auto test=[&](unsigned f,unsigned d4,unsigned cd,unsigned d3,unsigned state,unsigned ab,unsigned v465a,bool log){
  c.cycles=0;c.device_reset();c.PC=0x9946;c.reg_w16(0x18,0x5000);
  c.reg_w16(0x68,0xea00);c.reg_w16(0x6a,0xeafe);c.reg_w16(0x6e,0xf8ce);c.reg_w16(0x24,0x13f7);
  c.reg_w8(0xb6,f);c.reg_w8(0xd4,d4);c.reg_w8(0xcd,cd);c.reg_w8(0xd3,d3);c.reg_w8(0xd2,d3^91);c.reg_w8(0xab,ab);
  c.any_w16(0x449a,state);c.mem[0x465a]=v465a;c.any_w16(0x4494,0xcccc);c.any_w16(0x4496,0xdead);
  unsigned n=0;std::vector<unsigned> ds,rq;unsigned ix=0,which=0;
  for(;c.PC!=0x99b0&&n<600;n++){
   auto pc=c.PC;
   if(pc==0x9954||pc==0x995d||pc==0x9963||pc==0x9972||pc==0x9986)ds.push_back(c.reg_r16(0x1a));
   if(pc==0x9957||pc==0x9960||pc==0x9966||pc==0x9975||pc==0x9989)rq.push_back(c.reg_r16(0x48));
   if(pc==0x9986)ix=c.mem[0x1c];
   if((f&2)&&pc==0x998c)mx=std::max(mx,unsigned(c.reg_r16(0x4a)));
   step(c);
  }
  unsigned a=0,b=0,expect=0;std::vector<unsigned> refds,refrq;
  if(f&2){
   which=ab>=v465a?0xf085:0xf08f;
   assert(ix==(ab>=v465a?ab-v465a:v465a-ab));
   a=q(c,0xf077,d4);b=q(c,which,ix);expect=std::min(65535u,32768u+((a*b)>>16));
   refds={0x8218,which==0xf085?0x821au:0x821cu};refrq={a,b};
   cnt[which==0xf085?"b6.1_nonnegative":"b6.1_negative"]++;
  }else if(!state){
   a=q(c,0xf00d,d4);b=q(c,0xf027);expect=std::min(65535u,32768u+((a*b)>>16));refds={0x8210,0x8212};refrq={a,b};cnt["clear_449a_zero"]++;
  }else{
   a=q(c,0xf01b,d4);b=q(c,0xf043);expect=(a*b)>>16;
   refds={0x8214,0x8216};refrq={a,b};cnt["clear_449a_nonzero"]++;
  }
  if(!(c.PC==0x99b0&&ds==refds&&rq==refrq&&c.any_r16(0x4494)==expect&&c.any_r16(0x4496)==0x13f7)){
   std::cerr<<"FAIL f "<<f<<" d4 "<<d4<<" cd "<<cd<<" d3 "<<d3<<" state "<<state<<" ab "<<ab<<" adc "<<v465a<<" pc "<<std::hex<<c.PC<<" expect "<<expect<<" got "<<c.any_r16(0x4494)<<" 4496 "<<c.any_r16(0x4496)<<" ds ";
   for(auto v:ds)std::cerr<<v<<' ';std::cerr<<" actual ";for(auto v:rq)std::cerr<<v<<' ';std::cerr<<" oracle ";for(auto v:refrq)std::cerr<<v<<' ';std::cerr<<'\n';std::abort();
  }
  if(log)std::cout<<f<<','<<d4<<','<<cd<<','<<d3<<','<<state<<','<<ab<<','<<v465a<<','<<refds[0]<<','<<(refds.size()==2?refds[1]:0)<<','<<a<<','<<b<<','<<expect<<','<<c.any_r16(0x4494)<<','<<c.any_r16(0x4496)<<','<<n<<'\n';
  ++cases;steps+=n;
 };
 for(unsigned d4=0;d4<256;d4++)for(unsigned f:{0u,2u})for(unsigned st:{0u,1u,256u})for(auto ab:{0u,64u,127u,128u,129u,255u})
  test(f,d4,(d4*13+ab)&255,(d4*51+ab*3)&255,st,ab,128,d4%37==0);
 for(unsigned f=0;f<256;f++)for(unsigned st:{0u,256u})for(unsigned d4:{0u,32u,120u,255u})
  test(f,d4,55,73,st,128,128,f<4);
 unsigned pn=0,ps=0;
 for(unsigned g:{0u,1u,255u})for(unsigned flags:{0u,1u,2u,3u,255u})
  for(unsigned r8c:{0u,1u,511u,32767u,32768u,65535u})
   for(unsigned r1c:{0u,1u,511u,32767u,32768u,65535u}){
    c.cycles=0;c.device_reset();c.PC=0xc160;c.reg_w8(0xb6,flags);c.reg_w16(0x8c,r8c);c.reg_w16(0x1c,r1c);c.mem[0x400f]=g;
    unsigned n=0;
    while(c.PC!=0xc174&&c.PC!=0xc18c&&n<16){step(c);++n;}
    unsigned want=!g?flags:(flags&0xfc)|(r1c>r8c?2:0);
    assert(c.PC==(g&&r1c<=r8c?0xc174:0xc18c)&&c.reg_r8(0xb6)==want);
    ++pn;ps+=n;
   }
 std::cerr<<"mode_producer_cases="<<pn<<" mode_producer_steps="<<ps<<'\n';
 std::cerr<<"cases="<<cases<<" instructions="<<steps<<" max_mode_product_hi="<<mx<<'\n';
 for(auto [k,n]:cnt)std::cerr<<k<<'='<<n<<'\n';
}
