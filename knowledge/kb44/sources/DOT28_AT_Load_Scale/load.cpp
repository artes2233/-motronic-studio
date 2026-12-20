#include "core58.inc"
int main(){std::array<u8,32768>b{};std::ifstream f("7951.bin",std::ios::binary);f.read((char*)b.data(),b.size());assert(f.gcount()==b.size());unsigned k=b[0x6a16]|b[0x6a17]<<8,n=0;
 for(unsigned raw=0;raw<65536;raw++)for(unsigned div:{0u,1u,3200u,12000u,20000u,65535u})for(unsigned cap:{500u,65535u}){
 mcs96_device c;std::copy(b.begin(),b.end(),c.mem.begin()+0x8000);c.device_reset();c.PC=0xe271;c.reg_w16(0x68,0xea00);c.reg_w16(0x8c,raw);c.any_w16(0x4472,div);c.any_w16(0x44d2,cap);
 uint64_t num=uint64_t(2)*k*raw;unsigned expected=(!div||num>0xffffffffull)?cap:std::min(uint64_t(cap),num/div);
 run(c,0xe294,30);
 if(c.any_r16(0x44d0)!=expected){printf("FAIL raw=%u div=%u cap=%u k=%u actual=%u expected=%u\n",raw,div,cap,k,c.any_r16(0x44d0),expected);return 1;}n++;
 }
 printf("E271..E294: K=%u, %u PASS; clamp on overflow/zero and 44D2. No conversion to mass units.\n",k,n);
}
