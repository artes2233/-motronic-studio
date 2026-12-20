#include "core58.inc"
#include <iostream>
#include <fstream>
#include <iomanip>
#include <string>
static unsigned trial;
static void writes(u64,u16 pc,u16 a,u8 v,bool wr){
 if(wr && a>=0x4000)std::cout<<"W;"<<trial<<';'<<std::hex<<pc<<';'<<a<<';'<<unsigned(v)<<'\n';
}
static u16 word(const mcs96_device& c,u16 a){return c.mem[a]+256*c.mem[a+1];}
int main(int argc,char**argv){
 if(argc!=3)return 2;
 std::array<u8,65536> baseline{};
 {std::ifstream r(argv[1],std::ios::binary),s(argv[2],std::ios::binary);
 r.read((char*)baseline.data()+0x8000,32768);s.read((char*)baseline.data()+0x2000,8192);
 if(r.gcount()!=32768||s.gcount()!=8192)return 3;}
 for(u8 cmd:{2,4,5,12})for(int rpm:{0,500})for(int c7:{0,1})for(int scenario=0;scenario<(cmd==2?7:1);++scenario){
  ++trial; mcs96_device c;c.mem=baseline;c.device_reset();c.PC=0x25f6;
  c.reg_w16(0x18,0x1ff0);
  c.mem[0x26]=cmd;c.mem[0xc7]=c7;c.mem[0xc6]=(scenario==4);
  c.mem[0x4472]=rpm&255;c.mem[0x4473]=rpm>>8;
  c.mem[0x4012]=0x42;c.mem[0x4102]=0x18;c.mem[0x4103]=0x40;
  c.mem[0x5ffe]=0xa5;c.mem[0x5ffd]=0x5a;
  std::vector<u8> frame;
  switch(cmd){
   case 2:
    if(scenario==1)frame={8,2,cmd,0x53,1,0x21,0xfe,0x96,3};
    else if(scenario==2)frame={8,2,cmd,0x52,1,0x21,0xfe,0x96,3};
    else if(scenario==3)frame={9,2,cmd,0x53,2,0x21,0xfd,0x96,0x69,3};
    else if(scenario==4)frame={8,2,cmd,0x53,1,0x21,0xfe,0x96,3};
    else if(scenario==5)frame={8,2,cmd,0x53,1,0x5f,0xfe,0x96,3};
    else if(scenario==6)frame={8,2,cmd,0x53,1,0x21,0xff,0x96,3};
    else frame={3,2,cmd,3};
    break;
   case 4:frame={4,2,cmd,1,3};break;
   default:frame={3,2,cmd,3};break;
  }
  std::copy(frame.begin(),frame.end(),c.mem.begin()+0x4674);
  c.ram_observer=writes;
  std::cout<<"C;"<<std::dec<<trial<<';'<<unsigned(cmd)<<';'<<rpm<<';'<<c7<<';'<<scenario<<'\n';
  for(int i=0;i<1500;++i){
   auto pc=c.PC;
   std::cout<<"I;"<<std::dec<<trial<<';'<<std::hex<<pc<<';'<<unsigned(c.mem[0xe2])<<';'<<unsigned(c.mem[0xc7])<<';'<<unsigned(c.mem[0xc6])<<';'<<word(c,0x1c)<<';'<<word(c,0x1e)<<';'<<word(c,0x20)<<';'<<c.PSW<<'\n';
   if(pc==0x23cd||pc==0x2452||pc==0x2525||pc==0x2ec8||pc==0x2d70||pc<0x2000)break;
   step(c);
   // Stop once acknowledgement has been prepared, before reply transport or unrelated VM boot.
   if(c.PC==0x23cd&&cmd==0x0c&&c.mem[0xe2]==0xa&&false){std::cout<<"DONE_ACK_PREP;"<<std::dec<<trial<<'\n';break;}
  }
  std::cout<<"R;"<<std::dec<<trial<<';'<<std::hex<<c.PC<<';'<<unsigned(c.mem[0xe2])<<';'<<word(c,0x4102)<<';'<<word(c,0x46b8)<<';'<<unsigned(c.mem[0x5ffd])<<';'<<unsigned(c.mem[0x5ffe])<<';'<<unsigned(c.mem[0x4696])<<';'<<unsigned(c.mem[0x4012])<<'\n';
 }
}
