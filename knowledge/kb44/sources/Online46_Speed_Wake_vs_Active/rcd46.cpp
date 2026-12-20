#include "core58.inc"
#include <iostream>
int main(int argc,char**argv){
 if(argc!=3)return 2;
 std::array<u8,65536> rom{};
 std::ifstream bin(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);
 bin.read((char*)rom.data()+0x8000,32768);mask.read((char*)rom.data()+0x2000,8192);
 if(bin.gcount()!=32768||mask.gcount()!=8192)return 3;
 mcs96_device c; c.mem=rom;
 for(int x=0;x<65536;++x){
  c.device_reset();
  c.PC=0xbec7;c.cycles=0;
  c.mem[0x4472]=x&255;c.mem[0x4473]=x>>8;c.mem[0xcd]=0xa5;
  unsigned steps=0;
  for(;c.PC!=0xbeee&&steps<30;++steps)step(c);
  if(c.PC!=0xbeee||c.mem[0xcd]!=std::min(255,x/160)){
   std::cerr<<x<<';'<<std::hex<<c.PC<<';'<<unsigned(c.mem[0xcd])<<'\n';return 4;
  }
  if(x==0||x==7839||x==7840||x==7999||x==8000||x==8001||x==8159||x==8160||x==40799||x==40800||x==65535)
   std::cout<<x<<';'<<unsigned(c.mem[0xcd])<<';'<<steps<<'\n';
 }
 std::cout<<"65536 RCD cases PASS\n";
}
