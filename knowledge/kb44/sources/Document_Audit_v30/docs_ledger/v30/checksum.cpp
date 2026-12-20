#include "core58.inc"
#include <iostream>
int main(int argc,char**argv){
 assert(argc==3);mcs96_device base;std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);rom.read((char*)base.mem.data()+0x8000,32768);mask.read((char*)base.mem.data()+0x2000,8192);
 std::cout<<"changed_cpu,expected_pc,actual_pc,mask_sum,code_sum,cal_sum,cal_end,steps,errors\n";
 unsigned errors=0;uint64_t steps=0;
 for(unsigned a:{0u,0x207fu,0x2080u,0x3fffu,0x8000u,0xe9ffu,0xea00u,0xf99bu,0xf99cu,0xf99du,0xf99eu,0xfffau,0xfffcu}){
  auto c=base;c.device_reset();c.PC=0xb63e;c.PSW=0;c.cycles=0;c.inst_state=c.STATE_FETCH;c.reg_w16(0x18,0xfc);c.any_w16(0x4400,0xfde5);
  if(a)c.mem[a]^=1;
  unsigned e=0xb732;
  if((a>=0x2080&&a<0x4000)||a==0xfffa)e=0xb74f;
  if((a>=0x8000&&a<0xea00)||a==0xfffc)e=0xb755;
  if(a>=0xea00&&a<=0xf99d)e=0xb75b;
  unsigned n=0;while(c.PC!=0xb732&&c.PC!=0xb74f&&c.PC!=0xb755&&c.PC!=0xb75b&&n++<250000)step(c);
  bool ok=c.PC==e&&c.reg_r16(0x1e)==0xf99c;
  auto compute=[&](unsigned st,unsigned end){unsigned s=0;for(unsigned j=st;j<end;j++)s+=c.mem[j];return s&65535;};
  ok&=c.reg_r16(0x22)==compute(0x2080,0x4000)&&c.reg_r16(0x24)==compute(0x8000,0xea00)&&c.reg_r16(0x26)==compute(0xea00,0xf99c);
  errors+=!ok;steps+=n;
  std::cout<<std::hex<<a<<","<<e<<","<<c.PC<<","<<c.reg_r16(0x22)<<","<<c.reg_r16(0x24)<<","<<c.reg_r16(0x26)<<","<<c.reg_r16(0x1e)<<std::dec<<","<<n<<","<<!ok<<"\n";
 }
 std::cerr<<"cases=13 errors="<<errors<<" steps="<<steps<<"\n";return errors?1:0;
}
