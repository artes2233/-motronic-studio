#include "core58.inc"
#include <iostream>
#include <random>
int main(int argc,char**argv){
 assert(argc==3);mcs96_device c;std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);
 rom.read((char*)c.mem.data()+0x8000,32768);mask.read((char*)c.mem.data()+0x2000,8192);
 assert(rom.gcount()==32768&&mask.gcount()==8192);
 constexpr unsigned targets[]={0x4472,0x4473,0x008e,0x00d4,0x00d0,0x00ca,0x00d2,0x00b6};
 std::mt19937 r(196);
 std::cout<<"case,steps,path,dest_ptr,descriptor_bytes,data_bytes,guard_left,guard_right,build_uart_bytes,bus_events,tx_steps,tx_payload,rc7_after\n";
 for(unsigned n=0;n<256;n++){
  c.cycles=0;c.device_reset();c.output.clear();c.mem[0xc7]=0;c.PC=0x2352;c.reg_w16(0x18,0x5000);c.any_w16(0x5000,0x7777);c.bus_accesses=0;
  for(unsigned i=0;i<18;i++)c.mem[0x4507+i]=0x9c;
  for(unsigned i:targets)c.mem[i]=r()&255;
  c.mem[0x44cc]=r()&255;c.mem[0x457c]=r()&255;c.mem[0x44ce]=r()&255;c.mem[0x4640]=r()&255;
  auto before=c.mem;std::string path;
  unsigned st=0;
  for(;st<100&&c.PC!=0x7777;st++){char b[12];snprintf(b,sizeof(b),"%04x ",c.PC);path+=b;step(c);}
  assert(c.PC==0x7777&&c.reg_r16(0x1e)==0x4518);
  for(unsigned i=0;i<8;i++)assert(c.any_r16(0x4508+2*i)==targets[i]&&c.mem[targets[i]]==before[targets[i]]);
  assert(c.mem[0x4507]==0x9c&&c.mem[0x4518]==0x9c&&c.output.empty()&&c.bus_accesses==0);
  std::cout<<std::dec<<n<<','<<st<<','<<path<<','<<std::hex<<c.reg_r16(0x1e)<<',';
  for(unsigned i=0;i<16;i++)printf("%02x",c.mem[0x4508+i]);
  std::cout<<',';
  for(unsigned i:targets)printf("%02x",before[i]);
  std::cout<<','<<unsigned(c.mem[0x4507])<<','<<unsigned(c.mem[0x4518])<<','<<c.output.size()<<','<<c.bus_accesses;
  c.reg_w16(0x7a,0x4508);c.mem[0xc7]=0x21;c.con=9;c.baud=0x8013;
  unsigned nt=0;
  for(unsigned i=0;i<8;i++){
    c.PC=0x2ec5;
    for(;c.PC!=0x2ed7&&c.PC!=0x2ed9&&nt<100;nt++) step(c);
    assert(c.PC==0x2ed7 && c.tx==before[targets[i]] && c.reg_r16(0x7a)==0x450a+2*i);
    assert(bool(c.mem[0xc7]&32)==(i<7));
    c.cycles+=10000;c.tick();
    assert(c.output.size()==i+1&&c.output.back()==before[targets[i]]);
  }
  c.PC=0x2ec5;step(c);nt++;assert(c.PC==0x2ed9 && c.output.size()==8);
  std::cout<<','<<std::dec<<nt<<',';
  for(unsigned k:c.output)printf("%02x",k);
  std::cout<<','<<std::hex<<unsigned(c.mem[0xc7])<<'\n';
 }
}
