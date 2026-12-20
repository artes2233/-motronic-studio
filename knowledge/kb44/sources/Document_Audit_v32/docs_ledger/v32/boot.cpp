#include "core58.inc"
#include <iostream>
#include <string>
int main(int argc,char**argv){
 assert(argc==3||argc==4);mcs96_device c;std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);
 rom.read((char*)c.mem.data()+0x8000,32768);mask.read((char*)c.mem.data()+0x2000,8192);
 assert(rom.gcount()==32768&&mask.gcount()==8192);
 unsigned change=argc==4?std::stoul(argv[3],nullptr,16):0;
 if(change){assert(change>=0xFDC5&&change<=0xFDD6);c.mem[change]^=1;}
 c.device_reset();
 auto rd=[&](unsigned a){return unsigned(c.mem[a])|unsigned(c.mem[a+1])<<8;};
 unsigned start=rd(0x80a4),p=start;
 do {assert(p>=0x8020);p-=16;} while(!std::all_of(c.mem.begin()+p-15,c.mem.begin()+p+1,[](unsigned b){return b==255;}));
 unsigned ptr=p+16;
 auto be=[&](unsigned a){return unsigned(c.mem[a])<<8|unsigned(c.mem[a+1]);};
 unsigned vals[]={be(ptr-15),be(ptr-13),be(ptr-11),be(ptr-9)};
 unsigned hit=0,callpc=0,entryStep=0,n=0;
 std::cout<<"step,pc,next,ptr,r68,r6a,r6c,r6e,r1c\n";
 while(n<100000){
  unsigned pc=c.PC;
  if(pc==0x2ef3){hit++;entryStep=n;}
  step(c);
  if(c.PC==0x2ef3)callpc=pc;
  std::cout<<std::dec<<n<<','<<std::hex<<pc<<','<<c.PC<<','<<rd(0x4400)<<','<<c.reg_r16(0x68)<<','<<c.reg_r16(0x6a)<<','<<c.reg_r16(0x6c)<<','<<c.reg_r16(0x6e)<<','<<c.reg_r16(0x1c)<<'\n';
  if(pc==0x2f99&&hit)break;
  n++;
 }
 std::cerr<<std::hex<<"vector="<<start<<" scan_hit="<<p<<" expected_ptr="<<ptr<<" observed_ptr="<<rd(0x4400)<<" caller="<<callpc;
 for(auto v:vals)std::cerr<<' '<<v;
 std::cerr<<std::dec<<" entry_step="<<entryStep<<" steps="<<n+1<<" reset="<<c.wd_resets<<'\n';
 return !(hit==1&&n<100000&&callpc==0x8562&&c.PC==0x8565&&rd(0x4400)==ptr&&c.wd_resets==0&&c.reg_r16(0x68)==vals[0]&&c.reg_r16(0x6a)==vals[1]&&c.reg_r16(0x6c)==vals[2]&&c.reg_r16(0x6e)==vals[3]);
}
