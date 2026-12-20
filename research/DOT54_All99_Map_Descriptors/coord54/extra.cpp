#include "core58.inc"
#include <iostream>
int oracle(const u8* p,int x){int n=p[1],v=256;for(int i=0;i<n;i++)v-=p[2+i];auto*b=p+2+n;if(x<=v)return b[0]*256;for(int i=0;i<n-1;i++){if(x<v+p[2+i])return b[i]*256+(int(b[i+1])-int(b[i]))*256*(x-v)/p[2+i];v+=p[2+i];}return b[n-1]*256;}
int main(int argc,char**argv){assert(argc==3);mcs96_device b;std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);rom.read((char*)b.mem.data()+0x8000,32768);mask.read((char*)b.mem.data()+0x2000,8192);
unsigned err=0,cases=0,steps=0;
std::cout<<"table,descriptor,axis_raw,oracle_q8,actual_q8,output_register,steps,errors\n";
for(unsigned i=0;i<2;i++){unsigned desc=i?0x82ca:0x8268,table=b.any_r16(0xf8ce + (b.any_r16(desc)&0x1ffe)),start=i?0x9357:0xa4c1,end=i?0x9361:0xa4cd;assert(table==(i?0xf8c4:0xf8b8));
auto*p=b.mem.data()+table;assert(p[0]==(i?0xc9:0xd4)&&p[1]==(i?4:5));
for(int x=0;x<256;x++){auto c=b;c.device_reset();c.cycles=0;c.PSW=0;c.PC=start;c.inst_state=c.STATE_FETCH;c.reg_w16(0x18,0x5f00);c.reg_w16(0x68,0xea00);c.reg_w16(0x6a,0xeafe);c.reg_w16(0x6c,0xebfa);c.reg_w16(0x6e,0xf8ce);c.reg_w8(p[0],x);c.any_w8(0x4622,0xaa);c.reg_w16(0x54,0xbeef);
unsigned n=0;while(c.PC!=end&&n<300){step(c);n++;}
int exp=oracle(p,x),actual=c.reg_r16(0x48),target=i?c.reg_r16(0x54):c.any_r8(0x4622);bool ok=c.PC==end&&actual==exp&&target==(i?exp:exp>>8);err+=!ok;steps+=n;cases++;std::cout<<std::hex<<table<<","<<desc<<std::dec<<","<<x<<","<<exp<<","<<actual<<","<<target<<","<<n<<","<<!ok<<"\n";
}}
std::cerr<<"cases="<<cases<<" steps="<<steps<<" errors="<<err<<"\n";return err?1:0;}
