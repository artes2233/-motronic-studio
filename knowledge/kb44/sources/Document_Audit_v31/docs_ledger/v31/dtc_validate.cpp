#include "core58.inc"
#include <iostream>
int main(int argc,char**argv){
 assert(argc==3);mcs96_device base;std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);rom.read((char*)base.mem.data()+0x8000,32768);mask.read((char*)base.mem.data()+0x2000,8192);
 unsigned errors=0,cases=0,steps=0,accepted=0;
 std::cout<<"key,flag10,expected_match,match,stop_pc,steps,errors\n";
 for(unsigned key=0;key<256;key++)for(unsigned flag:{0u,16u}) {
  auto c=base;c.device_reset();c.PC=0xa5e0;c.PSW=0;c.cycles=0;c.inst_state=c.STATE_FETCH;c.reg_w16(0x6a,0xeafe);c.reg_w16(0x1e,key|(flag<<8));
  bool expected=false;
  for(unsigned j=0;j<38;j++) if(base.mem[0xeb00+j*2]==key&&(base.mem[0xeb01+j*2]&16)==flag)expected=true;
  unsigned n=0;while(c.PC!=0xa600&&c.PC!=0xa589&&n<300){step(c);++n;}
  bool match=c.PC==0xa600;bool ok=(match==expected)&&(match||c.PC==0xa589);
  if(match)ok&=c.reg_r16(0x20)>=0xeb02&&c.reg_r16(0x20)<=0xeb4e&&c.mem[c.reg_r16(0x20)-2]==key;
  errors+=!ok;cases++;steps+=n;accepted+=match;
  std::cout<<key<<","<<flag<<","<<expected<<","<<match<<","<<std::hex<<c.PC<<std::dec<<","<<n<<","<<!ok<<"\n";
 }
 std::cerr<<"cases="<<cases<<" accepted="<<accepted<<" errors="<<errors<<" steps="<<steps<<"\n";return errors?1:0;
}
