#include "core58.inc"
int main(){for(unsigned offset=0;offset<=30;offset+=2){mcs96_device c;c.device_reset();c.PC=0x8000;c.reg_w16(0x18,0x5000);c.PSW=c.F_I|2;c.mem[0x8000]=0xf0; // RET: 12 states in current model
c.any_w16(0x5000,0x8100);c.mem[0x8100]=0xfd;c.mem[0x8101]=0xfd;c.mem[0x2002]=0;c.mem[0x2003]=0x90;c.mem[0x9000]=0xfd;
c.cycles=100;c.events();c.adc_deadline=100+offset;c.check_irq();step(c);auto first=c.PPC;auto end=c.cycles;auto pending=c.pending_irq;step(c);printf("offset=%2u first=%04X end=%llu pending=%02X next=%04X\n",offset,first,(unsigned long long)end,pending,c.PPC);assert(c.PPC==(offset<=24?0x9000:0x8100));}}
