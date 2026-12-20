#include "VM58/core58.inc"
int main(){for(unsigned op:{0xe0,0xe1,0xc4,0xc5}){mcs96_device c;c.PC=0x8000;c.mem[0x8000]=op;c.mem[0x8001]=0x20;c.mem[0x8002]=0x24;c.reg_w16(0x20,2);try{step(c);printf("%02X EXEC PC=%04X\n",op,c.PC);}catch(const std::exception&e){printf("%02X ERROR %s\n",op,e.what());}}}
