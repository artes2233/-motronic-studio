#include "core58.inc"
int main(){std::array<u8,32768>b{};std::ifstream f("7951.bin",std::ios::binary);f.read((char*)b.data(),b.size());assert(f.gcount()==b.size());
 unsigned hi=b[0x6bb4]|(b[0x6bb5]<<8); for(unsigned raw:{19u,hi+1,576u}){
 mcs96_device c;std::copy(b.begin(),b.end(),c.mem.begin()+0x8000);c.PC=0xc35b;c.reg_w16(0x6a,0xeafe);c.reg_w16(0x68,0xea00);c.reg_w16(0x18,0x47f0);c.reg_w8(0x27,1);c.reg_w8(0xb6,0);c.reg_w8(0xcd,70);c.reg_w8(0xcb,90);c.any_w16(0x4102,0x4012);c.any_w16(0x4472,3200);c.any_w16(0x457c,raw);c.any_w8(0x46c6,200);
 run(c,0xc433,500);printf("fault raw=%u flags=%02x end=%04x record=",raw,c.any_r8(0x4006),c.any_r16(0x4102));for(unsigned i=0;i<6;i++)printf(" %02x",c.mem[0x4012+i]);puts("");
 assert(c.any_r8(0x4006)==5&&c.any_r16(0x4102)==0x4018&&c.mem[0x4012]==0x29&&c.mem[0x4013]==(raw==19?0x52:0x51)&&c.mem[0x4014]==70&&c.mem[0x4015]==90);
 c.PC=0xc35b;c.any_w16(0x457c,20);run(c,0xc433,500);
 printf("recover raw=20 flags=%02x end=%04x record=",c.any_r8(0x4006),c.any_r16(0x4102));for(unsigned i=0;i<6;i++)printf(" %02x",c.mem[0x4012+i]);puts("");
 assert(c.any_r8(0x4006)==1&&c.any_r8(0x46c6)==0&&c.mem[0x4016]==0&&c.any_r16(0x4102)==0x4018);
 }
 puts("3 integrated fault/recovery cases PASS; storage slot remains, count cleared");
}
