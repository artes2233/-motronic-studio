#include "core58.inc"
#include <iostream>
int main(int argc,char**argv){
 assert(argc==3);mcs96_device c;std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);
 rom.read((char*)c.mem.data()+0x8000,32768);mask.read((char*)c.mem.data()+0x2000,8192);
 assert(rom.gcount()==32768&&mask.gcount()==8192);
 std::cout<<"kind,address,stop,cd,flip1,flip2,hit_sample,steps\n";
 auto test=[&](const char* kind,unsigned addr,unsigned stop,unsigned cd,int f1,int f2){
   c.cycles=0;c.device_reset();c.any_w16(0x4518,0xffff);c.mem[0x46b5]=c.mem[0x46b6]=c.mem[0xc7]=0;c.mem[0xcd]=cd;c.mem[0x46b4]=0;
   int accepted=-1;unsigned steps=0;
   for(int si=0;si<200&&accepted<0;si++){
    int bit=si/20; unsigned v=bit==0?0:bit==9?stop:(addr>>(bit-1))&1;
    if(si==f1||si==f2)v^=1;
    c.input_bus[0x40]=v+1;c.PC=0x2f9a;c.reg_w16(0x18,0x5000);c.any_w16(0x5000,0x7777);
    unsigned n=0;
    while(c.PC!=0x7777&&c.PC!=0x3048&&n<1000){step(c);++n;}
    assert(n<1000);steps+=n;if(c.PC==0x3048)accepted=si;
   }
   std::cout<<kind<<','<<addr<<','<<stop<<','<<cd<<','<<f1<<','<<f2<<','<<accepted<<','<<steps<<'\n';
 };
 for(unsigned addr=0;addr<256;addr++)for(unsigned stop:{0,1})test("framing",addr,stop,0,-1,-1);
 for(unsigned cd=0;cd<256;cd++)test("gate",16,1,cd,-1,-1);
 for(int i=100;i<120;i++){test("single",16,1,0,i,-1);for(int j=i+1;j<120;j++)test("pair",16,1,0,i,j);}
}
