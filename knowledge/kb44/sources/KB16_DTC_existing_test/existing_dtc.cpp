#include "core58.inc"
int main(int argc,char**argv){if(argc!=2)return 2;std::array<u8,32768>b{};std::ifstream f(argv[1],std::ios::binary);f.read((char*)b.data(),b.size());assert(f.gcount()==b.size());unsigned n=0,zero=0,active=0,reopen=0,wrap=0;for(unsigned flag=0;flag<256;flag++)for(unsigned count=0;count<256;count++){
 mcs96_device c;std::copy(b.begin(),b.end(),c.mem.begin()+0x8000);c.device_reset();c.PC=0xa593;c.reg_w16(0x6a,0xeafe);c.reg_w16(0x18,0x3f0);c.reg_w8(0xd0,0x37);c.reg_w8(0xd5,0x91);c.mem[0x4102]=0x18;c.mem[0x4103]=0x40;
 std::array<u8,6> expected={b[0x6b04],u8(flag),0xa1,0xb2,u8(count),0xc3};std::copy(expected.begin(),expected.end(),c.mem.begin()+0x4012);c.mem[0x4018]=0xee;
 if(count==0){expected={b[0x6b04],u8(0x48|(b[0x6b05]&0x10)),0x37,0x91,0x32,0x32};zero++;}
 else if(flag&0x40){active++;}
 else {expected[1]|=0x40;expected[4]=count<0x32?0x32:std::min(0x3cu,(count+1)&255u);reopen++;if(count==255)wrap++;}
 run(c,0xa5a6,150);for(unsigned i=0;i<6;i++)if(c.mem[0x4012+i]!=expected[i]){printf("FAIL flag=%02X count=%02X idx=%u actual=%02X expected=%02X\n",flag,count,i,c.mem[0x4012+i],expected[i]);return 1;}
 assert(c.mem[0x4102]==0x18&&c.mem[0x4103]==0x40&&c.mem[0x4018]==0xee&&c.reg_r16(0x18)==0x3f0);n++;
 }printf("%s: %u PASS; zero overwrite=%u active unchanged=%u reopen=%u count FF wrap=%u\n",argv[1],n,zero,active,reopen,wrap);}
