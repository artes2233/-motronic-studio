#include "core58.inc"
#include <iostream>
#include <set>
#include <map>
static int q8(const u8* p,unsigned x){
 int n=p[1],lo=256;for(int i=0;i<n;i++)lo-=p[2+i];auto v=p+2+n;
 if(int(x)<=lo)return 256*v[0];
 for(int i=0;i<n-1;i++){int d=p[2+i];if(int(x)<lo+d)return 256*v[i]+256*(v[i+1]-v[i])*(int(x)-lo)/d;lo+=d;}
 return 256*v[n-1];
}
int main(int argc,char**argv){
 assert(argc==3);mcs96_device c;std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);
 rom.read((char*)c.mem.data()+0x8000,32768);mask.read((char*)c.mem.data()+0x2000,8192);
 assert(rom.gcount()==32768&&mask.gcount()==8192);
 auto p=c.mem.data()+0xf7dc;assert(p[0]==0xcb&&p[1]==10);
 assert(c.any_r16(0x82b2)==0xaa&&c.any_r16(0xf978)==0xf7dc);
 unsigned limiter=c.mem[0xea8d];
 std::map<std::string,unsigned> counts;
 unsigned long long steps=0,nt=0;
 std::cout<<"cb,tick,old,gate,b7_3,d8,other_axis,lookup,step,target,out,c0_4,c5_1,path,steps\n";
 auto test=[&](unsigned cb,unsigned tick,unsigned old,bool gate,bool b7,unsigned d8,unsigned d3,bool emit){
  c.cycles=0;c.device_reset();c.PC=0x9d5e;c.reg_w16(0x18,0x5f00);c.reg_w16(0x68,0xea00);c.reg_w16(0x6a,0xeafe);c.reg_w16(0x6e,0xf8ce);
  c.reg_w8(0xcb,cb);c.reg_w8(0xd3,d3);c.reg_w8(0xd8,d8);c.reg_w8(0xc0,0xb5);c.reg_w8(0xc5,0x80);c.reg_w8(0xb7,b7?8:0);
  c.mem[0x4006]=gate?1:0;c.mem[0x4576]=tick;c.any_w16(0x44fa,old);unsigned n=0,seen=0,look=65536,pct=0;std::string path;
  for(;c.PC!=0x9db5&&n<400;n++){auto pc=c.PC;
   if(pc==0x9d74){look=c.reg_r16(0x48);seen++;}
   if(pc==0x9d86)pct=c.reg_r16(0x1c)+65536u*c.reg_r16(0x1e);
   if(emit && pc>=0x9d5e&&pc<=0x9db0){char b[8];snprintf(b,sizeof(b),"%04x ",pc);path+=b;}
   step(c);
  }
  unsigned raw=q8(p,cb), stepval=8*limiter*tick, target=gate?0:raw;
  bool lim=!gate&&old>target&&old-target>stepval;
  unsigned out=lim?old-stepval:target;
  assert(c.PC==0x9db5&&seen==!gate&&(gate||look==raw));
  assert(c.any_r16(0x44fa)==out&&bool(c.reg_r8(0xc0)&16)==lim);
  assert((c.reg_r8(0xc0)&~16)==(0xb5&~16));
  assert(bool(c.reg_r8(0xc5)&2)==(!lim&&b7&&d8==0));
  if(!gate&&old>target)assert(pct==stepval);
  if(gate)counts["bypass_4006.0"]++;else if(lim)counts["downward_limited"]++;else if(old<target)counts["immediate_rise"]++;else if(old==target)counts["equal"]++;else counts["direct_fall"]++;
  nt++;steps+=n;if(emit)std::cout<<cb<<','<<tick<<','<<old<<','<<gate<<','<<b7<<','<<d8<<','<<d3<<','<<look<<','<<stepval<<','<<target<<','<<out<<','<<lim<<','<<bool(c.reg_r8(0xc5)&2)<<','<<path<<','<<n<<'\n';
 };
 for(unsigned cb=0;cb<256;cb++){
  unsigned raw=q8(p,cb);
  for(unsigned tick:{0u,1u,2u,7u,31u,64u,128u,255u}){
   unsigned s=8*limiter*tick;
   std::set<unsigned> old={0,1,raw,raw+1,32768,65535,raw+s,raw+s+1};
   if(raw>0)old.insert(raw-1);
   if(raw+s>0)old.insert(raw+s-1);
   for(unsigned prev:old)for(bool b7:{false,true})for(unsigned ds:{0u,1u})
    test(cb,tick,prev,false,b7,ds,(cb*127+tick*13)&255,cb<35&&b7&&ds==0&&tick==1);
  }
  for(unsigned prev:{0u,65535u})for(bool b7:{false,true})for(unsigned ds:{0u,1u})
   test(cb,255,prev,true,b7,ds,255-cb,cb<3);
 }
 std::cerr<<"cases="<<nt<<" instructions="<<steps<<" EA8D="<<limiter<<'\n';
 for(auto [k,v]:counts)std::cerr<<k<<'='<<v<<'\n';
}
