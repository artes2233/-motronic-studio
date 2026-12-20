#include "core58.inc"
#include <iostream>
struct Conv {u8 cmd;int sel;u16 raw;};
static std::vector<Conv> convs;
static std::vector<unsigned> muxes;
static void conv(u64,u16 pc,u8 cmd,int sel,u16 raw){assert(pc==0x2b83);convs.push_back({cmd,sel,raw});}
static void mux(u64,u16 pc,u16 addr,u8 val){assert(pc==0x2b7d&&val==0);muxes.push_back(addr);}
int main(int argc,char**argv){
 assert(argc==3);mcs96_device c;std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);
 rom.read((char*)c.mem.data()+0x8000,32768);mask.read((char*)c.mem.data()+0x2000,8192);
 assert(rom.gcount()==32768&&mask.gcount()==8192);c.adc_observer=conv;c.mux_observer=mux;c.mux_enabled=true;
 std::cout<<"timing,selector,first_raw,perturb,last_raw,conversions,mux_count,last_mux,cmd,buflen,type,high,low,steps\n";
 auto test=[&](bool fast,unsigned s,u16 raw,int perturb){
  c.cycles=0;c.device_reset();c.ioc2=fast?16:0;c.PC=0x2b51;c.reg_w16(0x70,0x8196);
  c.mem[0x4677]=s;c.mem[0x4694]=c.mem[0x4696]=c.mem[0x4697]=c.mem[0x4698]=0xa5;
  c.mux_sel=-1;convs.clear();muxes.clear();
  for(unsigned i=0;i<8;i++){c.analog[i]=(raw+i*37+71)&1023;c.mux_analog[i]=(raw+i*67+113)&1023;}
  bool valid=s<=14;u16 retryraw=raw^0x3ff;
  if(s<=6)c.analog[s]=raw;else if(valid)c.mux_analog[s-7]=raw;
  unsigned n=0,injected=0;
  for(;c.PC!=0x2bc5 && n<1000;n++){
   if(!injected && ((perturb==1&&c.PC==0x2b8c)||(perturb==2&&c.PC==0x2b9d))){
    assert(valid&&convs.size()==1);injected=1;
    if(perturb==1)c.adc_result^=1;
    if(perturb==2)c.reg_w16(0x70,0x819a);
    if(s<=6)c.analog[s]=retryraw;else c.mux_analog[s-7]=retryraw;
   }
   step(c);
  }
  auto data=c.mem[0x4697]*256+c.mem[0x4698];
  assert(c.PC==0x2bc5&&c.reg_r16(0x7a)==0x4699&&c.mem[0x4694]==5&&c.mem[0x4696]==0xfb);
  assert(bool(injected)==bool(perturb));
  if(valid){
   unsigned expected=perturb?retryraw:raw; assert(data==expected&&convs.size()==1+injected&&convs.front().raw==raw&&convs.back().raw==expected);
   for(const auto& cv:convs)assert(cv.cmd==8+(s>6?7:s));
   assert(muxes.size()==(s>6?1+injected:0));
   for(auto m:muxes)assert(m==0x6080+256*(s-7));
  }else assert(!data&&convs.empty()&&muxes.empty());
  std::cout<<fast<<','<<s<<','<<raw<<','<<perturb<<','<<(convs.empty()?0:convs.back().raw)<<','<<convs.size()<<','<<muxes.size()<<','<<(muxes.empty()?0:muxes.back())<<','<<(convs.empty()?0:unsigned(convs.back().cmd))<<','<<unsigned(c.mem[0x4694])<<','<<unsigned(c.mem[0x4696])<<','<<unsigned(c.mem[0x4697])<<','<<unsigned(c.mem[0x4698])<<','<<n<<'\n';
 };
 for(bool fast:{false,true}){
  for(unsigned s=0;s<15;s++)for(unsigned raw=0;raw<1024;raw++)test(fast,s,raw,0);
  for(unsigned s=15;s<256;s++)test(fast,s,1023,0);
  for(unsigned s=0;s<15;s++)for(unsigned raw:{0u,3u,4u,255u,256u,511u,512u,1023u})for(int p:{1,2})test(fast,s,raw,p);
 }
}
