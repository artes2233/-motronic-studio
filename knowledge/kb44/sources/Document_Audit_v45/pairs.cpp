#include "core58.inc"
#include <iostream>
static unsigned exec_block(mcs96_device& c,u16 start,u16 stop){
 c.PC=start;unsigned n=0;
 while(c.PC!=stop&&n<1000){step(c);++n;}
 assert(c.PC==stop);return n;
}
int main(int argc,char**argv){
 assert(argc==3);mcs96_device c;
 std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);
 rom.read((char*)c.mem.data()+0x8000,32768);mask.read((char*)c.mem.data()+0x2000,8192);
 assert(rom.gcount()==32768&&mask.gcount()==8192);
 std::cout<<"raw7,raw8,flags,diag7,diag8,slot463c,slot463d,D0,D4,status,steps\n";
 for(unsigned t=0;t<1024;t++) for(unsigned flags:{0u,0x80u}){
  const unsigned y=(529*t+366)&1023; // bijection
  c.cycles=0;c.device_reset();c.mux_enabled=true;c.mux_sel=-1;
  c.mux_analog[0]=t;c.mux_analog[1]=y;c.analog[7]=1023-t;
  c.reg_w16(0x18,0x5f00);c.reg_w16(0x6c,0xebfa);c.reg_w16(0x70,0x81a2);
  c.mem[0x463c]=0xa5;c.mem[0x463d]=0x5a;
  unsigned n=0;unsigned diag[2];
  for(unsigned j=0;j<2;j++){
   c.mem[0x4677]=7+j;n+=exec_block(c,0x2b51,0x2bc5);
   assert(c.mem[0x4696]==0xfb);
   diag[j]=c.mem[0x4697]*256+c.mem[0x4698];
   assert(c.mem[0x463c]==0xa5&&c.mem[0x463d]==0x5a);
  }
  assert(c.reg_r16(0x70)==0x81a2);
  n+=exec_block(c,0xda4e,0xdae7);assert(c.reg_r16(0x70)==0x81a6&&c.mem[0x463d]==0x5a);
  n+=exec_block(c,0xda4e,0xdae7);assert(c.reg_r16(0x70)==0x81aa);
  c.reg_w16(0x18,0x5f00);c.reg_w16(0x68,0xea00);c.reg_w16(0x6a,0xeafe);
  c.reg_w16(0x6c,0xebfa);c.reg_w16(0x6e,0xf8ce);c.reg_w16(0x1a,0x81e4);
  c.reg_w8(0xb6,0);c.reg_w8(0xb7,0);c.reg_w8(0xbd,0);c.reg_w8(0xcd,20);
  c.reg_w8(0x26,flags);c.mem[0x4005]=0xff;
  n+=exec_block(c,0x90df,0x91b2);
  std::cout<<t<<','<<y<<','<<flags<<','<<diag[0]<<','<<diag[1]<<','<<unsigned(c.mem[0x463c])<<','<<unsigned(c.mem[0x463d])<<','<<unsigned(c.reg_r8(0xd0))<<','<<unsigned(c.reg_r8(0xd4))<<','<<unsigned(c.mem[0x4005])<<','<<n<<'\n';
 }
}
