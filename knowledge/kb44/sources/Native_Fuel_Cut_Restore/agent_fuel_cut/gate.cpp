#include "core58.inc"
#include <iostream>
int main(int argc,char**argv){assert(argc==3);mcs96_device c;
 std::ifstream r(argv[1],std::ios::binary),m(argv[2],std::ios::binary);
 r.read((char*)&c.mem[0x8000],32768);m.read((char*)&c.mem[0x2000],8192);assert(r.gcount()==32768&&m.gcount()==8192);c.device_reset();
 auto init=[&](unsigned pc){c.PC=pc;c.PSW=0;c.inst_state=c.STATE_FETCH;c.reg_w16(0x18,0x4f00);c.reg_w16(0x68,0xea00);c.reg_w16(0x6a,0xeafe);c.reg_w16(0x6c,0xebfa);c.reg_w16(0x6e,0xf8ce);};
 uint64_t ins=0,n=0,k=0,on=0,of=0,forced=0,held=0;
 auto trace=[&](unsigned pc){int g=0;while(c.PC!=pc&&g<50){step(c);g++;}assert(c.PC==pc);ins+=g;};
 unsigned lim=c.any_r16(0xea18);
 for(unsigned bc:{0u,1u,2u,3u,128u,255u})for(unsigned c5=0;c5<256;c5++)for(unsigned v:{0u,1u,lim-1,lim,lim+1,lim+2,65535u}){
  init(0xe07f);c.reg_w16(0x40,v);c.reg_w8(0xbc,bc);c.reg_w8(0xc5,c5);c.any_w16(0x4472,~v);
  bool expected=(bc&2)||v>lim;
  trace(0xe08e);
  if(c.reg_r8(0xc5)!=((c5&0x9f)|(expected?64:0))){std::cerr<<"C5 mismatch lim="<<lim<<" bc="<<bc<<" c5="<<c5<<" v="<<v<<" expect="<<expected<<" result="<<unsigned(c.reg_r8(0xc5))<<" PSW="<<c.PSW<<std::endl;return 1;}
  assert(c.any_r16(0x4472)==uint16_t(~v));++n;on+=expected;
 }
 for(unsigned c5=0;c5<256;c5++)for(unsigned b6:{0u,1u,2u,4u,7u,8u,9u,12u,15u,255u})for(unsigned i=0;i<6;i++)for(unsigned r42:{0u,1u,499u,500u,501u,32768u,65535u}){
  init(0xe398);c.reg_w8(0xc5,c5);c.reg_w8(0xb6,b6);c.reg_w16(0x8e,i);c.reg_w16(0x42,r42);
  bool cut=(c5&0x47)!=0;unsigned cmd=(c5&0xb8)|i|(cut?0x40:0);
  bool rising=cut&&!(b6&8);
  trace(0xe3b6);
  assert(c.reg_r8(0x38)==cmd);
  assert(c.reg_r8(0x39)==(c5&0x47));
  assert(c.reg_r8(0xb6)==((b6&~8)|(cut?8:0)));
  assert(c.reg_r16(0x42)==(rising?0:r42));
  assert(c.reg_r8(0xc5)==c5);
  ++k;of+=!cut&&(b6&8);forced+=rising;held+=cut&&(b6&8);
 }
 std::cout<<"PASS threshold_EA18="<<lim<<" threshold_cases="<<n<<" sets_C5_6="<<on<<" command_cases="<<k<<" cuts_rising="<<forced<<" already_cut="<<held<<" restores="<<of<<" instr="<<ins<<'\n';
}
