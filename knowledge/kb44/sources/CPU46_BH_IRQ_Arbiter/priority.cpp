#include "core58.inc"
#include <iostream>
int main(){mcs96_device c; unsigned long long cases=0,taken=0,blocked=0; for(unsigned sp:{0x100,0x5000})for(unsigned i=0;i<2;i++)for(unsigned m=0;m<256;m++)for(unsigned p=0;p<256;p++){
 c.cycles=0;c.device_reset();c.PC=0x9000;c.PSW=(i?c.F_I:0)|m;c.pending_irq=p;c.reg_w16(0x18,sp);c.mem[0x9000]=0xfd;for(unsigned k=0;k<8;k++){unsigned a=0x9100+4*k;c.mem[0x2000+2*k]=a&255;c.mem[0x2001+2*k]=a>>8;c.mem[a]=0xfd;}c.check_irq();int best=-1; if(i)for(int k=0;k<8;k++)if((p&m)&(1<<k))best=k;
 auto before=c.PSW;step(c);assert(c.PSW==before);if(best<0){assert(c.PPC==0x9000&&c.PC==0x9001&&c.pending_irq==p&&c.reg_r16(0x18)==sp&&c.cycles==8);blocked++;}else{assert(c.PPC==0x9100+4*best&&c.PC==0x9101+4*best&&c.pending_irq==(p&~(1<<best))&&c.reg_r16(0x18)==sp-2&&c.any_r16(sp-2)==0x9000);assert(c.cycles==8+2*(sp==0x100?16:18));taken++;}cases++;
 }std::cout<<"cases="<<cases<<" taken="<<taken<<" blocked="<<blocked<<" PASS\n";}
