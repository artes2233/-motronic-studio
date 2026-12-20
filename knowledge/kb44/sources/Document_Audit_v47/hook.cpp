#include "core58.inc"
#include <iostream>
int main(int argc,char**argv){
 assert(argc==3);mcs96_device c;
 std::ifstream r(argv[1],std::ios::binary),m(argv[2],std::ios::binary);
 r.read((char*)c.mem.data()+0x8000,32768);m.read((char*)c.mem.data()+0x2000,8192);
 assert(r.gcount()==32768&&m.gcount()==8192);
 std::cout<<"start,cmd,oldC7,old46B8,seen8023,seen8026,afterC7,after46B8,afterR26,afterE2,afterSP,steps\n";
 for(unsigned start:{0x25e1u,0x2581u})for(unsigned cmd:{0u,1u,3u,6u,7u,8u,9u})for(unsigned c7:{0u,0x3fu,0x40u,0xffu})for(unsigned pending:{0u,1u,128u,255u}){
  if(start==0x2581&&cmd!=9)continue;
  c.device_reset();c.PC=start;c.PSW=0;c.reg_w16(0x18,0x5000);
  c.reg_w8(0x26,cmd);c.reg_w8(0xe2,0xa5);c.reg_w8(0xc7,c7);c.mem[0x46b8]=pending;
  unsigned seen23=0,seen26=0,dest23=0,dest26=0,n=0,stop=start==0x25e1?0x25f6:0x258b;
  for(;c.PC!=stop&&n<20;n++){seen23+=c.PC==0x8023;seen26+=c.PC==0x8026;dest23+=c.PC==0xb8a2;dest26+=c.PC==0xb8c5;step(c);}
  if(c.PC!=stop){std::cerr<<std::hex<<start<<" "<<cmd<<" "<<c.PC<<"\n";return 1;}
  assert(seen23==dest23&&seen26==dest26);
  std::cout<<start<<','<<cmd<<','<<c7<<','<<pending<<','<<seen23<<','<<seen26<<','<<unsigned(c.reg_r8(0xc7))<<','<<unsigned(c.mem[0x46b8])<<','<<unsigned(c.reg_r8(0x26))<<','<<unsigned(c.reg_r8(0xe2))<<','<<c.reg_r16(0x18)<<','<<n<<'\n';
 }
}
