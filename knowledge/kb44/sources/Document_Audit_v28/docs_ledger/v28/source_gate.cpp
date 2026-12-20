#include "core58.inc"
#include <cassert>
#include <iostream>
static void load(mcs96_device&c,const char*p,unsigned a,unsigned n){std::ifstream f(p,std::ios::binary);f.read((char*)c.mem.data()+a,n);assert(f.gcount()==n);}
int main(int argc,char**argv){
 assert(argc==3);mcs96_device base;load(base,argv[1],0x8000,32768);load(base,argv[2],0x2000,8192);
 unsigned errors=0,count=0;unsigned long long total=0;unsigned threshold=base.mem[0xebd5],sub=base.mem[0xebba];
 std::cout<<"r27,cd,cb,stop_pc,r49,ram4663,ram44cc,r49_sub_expected,steps\n";
 for(unsigned r27:{0u,1u,4u,5u})for(unsigned cd=0;cd<256;cd++)for(unsigned cb:{0u,160u}){
  mcs96_device c=base;c.device_reset();c.cycles=0;c.PSW=0;c.PC=0xc30f;c.inst_state=c.STATE_FETCH;c.reg_w16(0x18,0x5f00);c.reg_w16(0x68,0xea00);c.reg_w16(0x6a,0xeafe);c.reg_w16(0x6c,0xebfa);c.reg_w16(0x6e,0xf8ce);c.reg_w8(0xcd,cd);c.reg_w8(0xcb,cb);c.reg_w8(0x27,r27);c.reg_w8(0xd2,143);c.reg_w16(0x8c,0x1234);c.reg_w8(0x49,77);c.any_w8(0x4663,0xee);c.any_w16(0x44cc,0xbeef);
  unsigned n=0;while(c.PC!=0xc33e&&c.PC!=0xc35b&&n++<300)step(c);total+=n;
  unsigned v=c.reg_r8(0x49),store=c.mem[0x4663],ti=c.any_r16(0x44cc);
  unsigned expected=cd<threshold?sub:base.mem[0xebbb];
  bool ok=(r27&1)?((r27&4)?(c.PC==0xc33e&&v==expected&&store==0xee&&ti==0xbeef):(c.PC==0xc35b&&store==143&&ti==0x1234)):(c.PC==0xc33e&&store==v&&ti==0xbeef);
  if(!ok){if(errors++<10)std::cerr<<"mismatch "<<r27<<" "<<cd<<" "<<cb<<" PC "<<std::hex<<c.PC<<std::dec<<" v "<<v<<" expected "<<expected<<" store "<<store<<" ti "<<ti<<"\n";}
  std::cout<<r27<<","<<cd<<","<<cb<<","<<std::hex<<c.PC<<std::dec<<","<<v<<","<<store<<","<<ti<<","<<expected<<","<<n<<"\n";count++;
 }
 std::cerr<<"count="<<count<<" errors="<<errors<<" threshold="<<threshold<<" substitution="<<sub<<" instructions="<<total<<"\n";return errors?1:0;
}
