#include "core58.inc"
#include <iostream>
int main(int argc,char**argv){
 assert(argc==3);mcs96_device base;std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);rom.read((char*)base.mem.data()+0x8000,32768);mask.read((char*)base.mem.data()+0x2000,8192);
 unsigned errors=0,total=0;
 std::cout<<"previous_count,next_count,dtc_entry,r54,r56,r57,steps,errors\n";
 for(unsigned x=0;x<256;x++){auto c=base;c.device_reset();c.PC=0xc85d;c.PSW=0;c.cycles=0;c.inst_state=c.STATE_FETCH;c.reg_w16(0x18,0x5f00);c.reg_w16(0x6a,0xeafe);c.reg_w8(0x23,0);c.reg_w8(0xcd,95);c.any_w8(0x4643,124);c.any_w8(0x4537,x);
 unsigned n=0;while(c.PC!=0xc8c2&&c.PC!=0xa72f&&n++<80)step(c);
 unsigned nx=(x+1)&255;bool dtc=nx>=10;
 bool ok=(c.PC==0xa72f)==dtc;
 if(dtc)ok&=c.reg_r16(0x54)==((base.any_r16(0xeb32)&0x10ff)|0x0800)&&c.reg_r8(0x56)==95&&c.reg_r8(0x57)==124&&c.any_r8(0x4537)==x;
 else ok&=c.PC==0xc8c2&&c.any_r8(0x4537)==nx&&c.any_r8(0x4536)==base.mem[0xebed];
 errors+=!ok;total+=n;
 std::cout<<x<<","<<unsigned(c.any_r8(0x4537))<<","<<(c.PC==0xa72f)<<","<<c.reg_r16(0x54)<<","<<unsigned(c.reg_r8(0x56))<<","<<unsigned(c.reg_r8(0x57))<<","<<n<<","<<!ok<<"\n";
 }
 std::cerr<<"cases=256 errors="<<errors<<" steps="<<total<<"\n";return errors?1:0;
}
