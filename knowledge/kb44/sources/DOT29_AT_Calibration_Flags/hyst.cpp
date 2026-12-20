#include "core58.inc"
int main(){std::array<u8,32768>b{};std::ifstream f("7951.bin",std::ios::binary);f.read((char*)b.data(),b.size());assert(f.gcount()==b.size());unsigned n=0;
 for(unsigned raw=0;raw<256;raw++)for(unsigned bc:{0,1})for(unsigned c0:{0,1}){
 mcs96_device c;std::copy(b.begin(),b.end(),c.mem.begin()+0x8000);c.device_reset();c.PC=0xbe7b;c.reg_w16(0x68,0xea00);c.reg_w8(0x24,raw);c.reg_w8(0xbc,bc?2:0);c.reg_w8(0xc0,c0?8:0);
 unsigned lim=b[0x6a80],h=b[0x6a81],eff=bc?(lim>=h?lim-h:0):lim;bool expectbc=raw>=eff,expectc0=(raw>=4)||(raw>=2&&c0);run(c,0xbeab,35);
 if(bool(c.reg_r8(0xbc)&2)!=expectbc||bool(c.reg_r8(0xc0)&8)!=expectc0||c.reg_r8(0x1c)!=eff){printf("FAIL raw %u bc %u c0 %u eff %u/%u bc %u/%u c0 %u/%u\n",raw,bc,c0,c.reg_r8(0x1c),eff,!!(c.reg_r8(0xbc)&2),expectbc,!!(c.reg_r8(0xc0)&8),expectc0);return 1;}n++;
 }
 printf("BE7B..BEAB %u PASS EA80=%u EA81=%u, hysteresis RBC.1 and RC0.3.\n",n,b[0x6a80],b[0x6a81]);
}
