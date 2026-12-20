#include "core58.inc"
#include <iostream>
#include <map>
int main(int argc,char**argv){
 assert(argc==3);mcs96_device c;std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);
 rom.read((char*)c.mem.data()+0x8000,32768);mask.read((char*)c.mem.data()+0x2000,8192);assert(rom.gcount()==32768&&mask.gcount()==8192);
 assert(c.mem[0xfe58]==128&&c.mem[0xebcd+16]==235&&c.mem[0xebde]==132&&c.mem[0xebdf]==37&&c.mem[0xebe0]==206&&c.mem[0xebe1]==139);
 std::cout<<"adc3_byte463e,initial4006,initialc5,corrected_raw,actuald5,actual4006,actualc5,actualbd,branch,steps\n";
 unsigned long long all=0,steps=0;std::map<std::string,unsigned> kindcnt;
 for(unsigned x=0;x<=255;x++)for(unsigned mode=0;mode<256;mode++)for(unsigned c5:{0u,0xffu}){
  c.cycles=0;c.device_reset();c.PC=0x92ae;c.reg_w16(0x18,0x5f00);c.reg_w16(0x68,0xea00);c.reg_w16(0x6a,0xeafe);c.reg_w16(0x6e,0xf8ce);
  c.mem[0x463e]=x;c.mem[0x4006]=0xa5;c.mem[0xcd]=20;c.mem[0xd4]=180;c.mem[0xd5]=0xa5;
  c.reg_w16(0x26,mode<<8);c.reg_w8(0xc5,c5);c.reg_w8(0xbd,0x80);
  unsigned n=0,r=65536;std::string branch;
  for(;c.PC!=0x934d&&n<300;n++){
   auto pc=c.PC;
   if(pc==0x92c1)r=c.reg_r8(0x1d);
   if(pc==0x92f9)branch="fallback206";
   if(pc==0x9310)branch="overrange_flag";
   step(c);
  }
  unsigned exp=x&254; assert(c.PC==0x934d&&r==exp);
  bool oldl=mode&8,newl=oldl;
  unsigned d=exp;std::string k="normal";
  if(exp<37){d=206;newl=true;k="fallback206";}
  else if(exp>235){newl=true;k="overrange_flag";}
  else if(exp>=132)newl=false;
  else {newl=oldl||bool(mode&128);k="mid";}
  bool low=d<=139;
  unsigned f=(mode&~72)|(newl?8:0)|(low?64:0);
  unsigned c5exp=(c5&~16)|(low?16:0);
  bool fault_new=(k=="fallback206"||k=="overrange_flag"||(k=="mid"&&bool(mode&128)));
  if(c.mem[0xd5]!=d||c.mem[0x4006]!=f||c.mem[0xc5]!=c5exp||c.mem[0xbd]!=(0x80|fault_new)){
   std::cerr<<"FAIL x="<<x<<" f="<<mode<<" c5="<<c5<<" expect="<<d<<" "<<f<<" "<<c5exp<<" "<<(0x80|fault_new)<<" got "<<unsigned(c.mem[0xd5])<<" "<<unsigned(c.mem[0x4006])<<" "<<unsigned(c.mem[0xc5])<<" "<<unsigned(c.mem[0xbd])<<'\n';return 3;
  }
  if(!branch.empty())assert(branch==k);
  all++;steps+=n;kindcnt[k]++;
  if((x%16==0||x==37||x==38||x==131||x==132||x==139||x==140||x==235||x==236||x==255)&&(mode==0||mode==8||mode==0x80||mode==0x88))std::cout<<x<<','<<mode<<','<<c5<<','<<r<<','<<d<<','<<f<<','<<c5exp<<','<<unsigned(c.mem[0xbd])<<','<<k<<','<<n<<'\n';
 }
 std::cerr<<"cases="<<all<<" instructions="<<steps<<"\n";for(auto [k,v]:kindcnt)std::cerr<<k<<'='<<v<<'\n';
}
