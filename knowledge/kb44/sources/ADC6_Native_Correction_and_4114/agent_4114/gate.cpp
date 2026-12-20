#include "core58.inc"
#include <iostream>
int main(int argc,char**argv){assert(argc==3);mcs96_device c;
 std::ifstream a(argv[1],std::ios::binary),m(argv[2],std::ios::binary);
 a.read((char*)&c.mem[0x8000],32768);m.read((char*)&c.mem[0x2000],8192);
 assert(a.gcount()==32768&&m.gcount()==8192);c.device_reset();
 unsigned n=0,match=0,changes=0,ins=0;
 unsigned warm=c.mem[0xead2],other=c.mem[0xead3],d2verylow=c.mem[0xeacd];
 uint16_t r8c=c.any_r16(0xea28);
 for(unsigned inh:{0u,128u})for(unsigned b7:{0u,64u})for(unsigned d4:{warm-1,warm,warm+1})for(unsigned d0:{other-1,other,other+1})for(unsigned d2:{d2verylow-1,d2verylow,d2verylow+1,100u})for(unsigned bm:{0u,1u})for(unsigned ia:{0u,1u,32766u,32767u,32768u,32769u})for(int diff:{-1024,-256,0,256,1024}){
  c.PC=0xcb81;c.PSW=0;c.inst_state=c.STATE_FETCH;
  c.reg_w16(0x18,0x4f00);c.reg_w8(0xb7,b7);c.reg_w8(0xc2,inh);c.reg_w8(0xd4,d4);c.reg_w8(0xd0,d0);c.reg_w8(0xd2,d2);c.reg_w8(0xbd,bm);
  c.reg_w8(0xcd,66);c.reg_w16(0x68,0xea00);c.reg_w16(0x8c,r8c);
  c.any_w8(0x4651,255);
  c.any_w16(0x4114,0x1234);c.any_w16(0x4112,ia);c.any_w16(0x44de,c.any_r16(0xea1c)+diff);
  c.any_w16(0x410e,0);c.any_w16(0x4110,0);c.any_w8(0x4302,42);
  unsigned k=0;
  bool hit=false;while(c.PC!=0xcca3&&k<65){hit|=c.PC==0xcc33;step(c);k++;}
  bool expect=!inh&&b7&&d4>warm&&d0<=other&&d2>=d2verylow&&!bm;
  if(hit!=expect||c.PC!=0xcca3){std::cerr<<"FAIL "<<inh<<','<<b7<<','<<d4<<','<<d0<<','<<d2<<','<<bm<<','<<ia<<','<<diff<<" hit="<<hit<<" expect="<<expect<<" pc="<<std::hex<<c.PC<<" C2="<<unsigned(c.reg_r8(0xc2))<<"\n";return 1;}
  int next=0x1234, integr=int16_t(ia);
  if(expect){
   int scale=c.mem[0xeacb]>>1;
   integr+=int8_t(uint16_t(diff)>>8)*scale;
   if(integr>32767){if(next<int16_t(c.any_r16(0xea22)))next+=256;integr=0;}
   else if(integr<-32768){if(next>int16_t(c.any_r16(0xea24)))next-=256;integr=0;}
  }
  assert(c.any_r16(0x4114)==uint16_t(next));
  assert(c.any_r16(0x4112)==uint16_t(integr));
  assert(c.any_r16(0x44de)==uint16_t(c.any_r16(0xea1c)+diff+0x1234-next));
  n++;match+=hit;changes+=c.any_r16(0x4114)!=0x1234;ins+=k;
 }
 std::cout<<"PASS n="<<n<<" writer="<<match<<" data_changes="<<changes<<" instructions="<<ins<<"\n";
}
