#include "core58.inc"
int main(){std::array<u8,32768>b{};std::ifstream f("7951.bin",std::ios::binary);f.read((char*)b.data(),b.size());assert(f.gcount()==b.size());unsigned n=0;
 for(unsigned base:{0,1,255,32767,32768,65280,65534,65535})for(unsigned v=0;v<65536;v++)for(unsigned bypass:{0,1}){
 mcs96_device c;std::copy(b.begin(),b.end(),c.mem.begin()+0x8000);c.device_reset();c.PC=0xe49c;c.reg_w16(0x42,base);c.reg_w8(0xb6,bypass?4:0);c.any_w16(0x411a,v);int expected=base;
 if(!bypass){expected+=(v&32768)?-int(v&32767):int(v&32767);expected=std::max(0,std::min(65535,expected));}
 for(unsigned i=0;i<16 && c.PC!=0xe4b0&&c.PC!=0xe4bc&&c.PC!=0xe4c9;i++)step(c);
 if(c.reg_r16(0x42)!=expected||(bypass?c.PC!=0xe4c9:(c.PC!=0xe4b0&&c.PC!=0xe4bc))){printf("FAIL base=%u v=%04x bypass=%u got=%u/%04x expected=%u\n",base,v,bypass,c.reg_r16(0x42),c.PC,expected);return 1;}n++;
 }
 printf("E49C..E4BC 411A sign magnitude add/sub, u16 saturation and B6.2 bypass: %u PASS. Separate downstream 455A/min clamp not tested.\n",n);
}
