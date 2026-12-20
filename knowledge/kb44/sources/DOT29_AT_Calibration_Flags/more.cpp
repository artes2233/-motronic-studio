#include "core58.inc"
int main(){std::array<u8,32768>b{};std::ifstream f("7951.bin",std::ios::binary);f.read((char*)b.data(),b.size());assert(f.gcount()==b.size());unsigned n=0;
 for(unsigned pc:{0x9cbcu,0x9d26u})for(unsigned raw=0;raw<256;raw++)for(unsigned which:{0,1}){
 mcs96_device c;std::copy(b.begin(),b.end(),c.mem.begin()+0x8000);c.device_reset();c.PC=pc;c.reg_w16(0x68,0xea00);c.reg_w8(0x9e,which?16:0);c.mem[0x44f9]=raw;
 run(c,pc==0x9cbc?0x9cd5:0x9d3f,16);unsigned cap=b[0x6a8e + which],expected=std::min(raw,cap);
 if(c.mem[0x44f9]!=expected){printf("FAIL %04x %u %u %u/%u\n",pc,raw,which,c.mem[0x44f9],expected);return 1;}n++;
 }
 printf("9CBC/9D26..9D3F %u PASS EA8E=%u EA8F=%u, 44F9=min(44F9,selected cap).\n",n,b[0x6a8e],b[0x6a8f]);
 n=0; for(unsigned v=0;v<256;v++)for(unsigned c72:{0,1})for(unsigned offset:{0,1,127,128,129,255}){
 mcs96_device c;std::copy(b.begin(),b.end(),c.mem.begin()+0x8000);c.device_reset();c.PC=0xd3a6;c.reg_w16(0x68,0xea00);c.reg_w8(0x49,v);c.reg_w8(0xc7,c72?4:0);c.mem[0x4306]=offset;
 run(c,0xd3d9,32);unsigned clamped=std::max(v,unsigned(b[0x6a93]));int expected=std::min(255,std::max(0,int(clamped)+(c72?int(offset)-128:0)));
 if(c.reg_r8(0x49)!=clamped||c.reg_r8(0xc8)!=expected){printf("FAIL EA93 v=%u c72=%u offset=%u clamp=%u/%u c8=%u/%u\n",v,c72,offset,c.reg_r8(0x49),clamped,c.reg_r8(0xc8),expected);return 2;}n++;}
 printf("D3A6..D3D9 %u PASS EA93=%u, min clamp before signed 4306 correction.\n",n,b[0x6a93]);
}
