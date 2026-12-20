#include "core58.inc"
#include <iostream>
#include <random>
#include <map>
static unsigned w(const mcs96_device& c,unsigned a){return unsigned(c.mem[a])+256u*c.mem[a+1];}
int main(int argc,char**argv){
 assert(argc==3);mcs96_device base;
 std::ifstream rom(argv[1],std::ios::binary), mask(argv[2],std::ios::binary);
 rom.read((char*)base.mem.data()+0x8000,32768);mask.read((char*)base.mem.data()+0x2000,8192);
 assert(rom.gcount()==32768&&mask.gcount()==8192);
 std::mt19937 g(405);std::map<unsigned,unsigned> hits,descs;
 unsigned n=0,e=0,steps=0,low=0,high=0;
 std::cout<<"id;cd;d2;b6;b7;c5;bb;c7;ram4498;ram4315;ram4303;init;descriptors;tables;raw_returns;expected;found;expected_rad;found_rad;steps\n";
 for(unsigned flags=0;flags<1024;flags++) for(unsigned sample=0;sample<12;sample++){
  auto c=base; c.device_reset();c.PC=0xa2a1;c.PSW=0;c.cycles=0;c.inst_state=c.STATE_FETCH;
  const unsigned b6=flags&7,b7=((flags&8)?8:0)|((flags&16)?16:0),c5=(flags&32)?2:0,bb=(flags&64)?16:0,c7=(flags&128)?4:0,r4498=flags&256;
  const unsigned cd=(sample<4)?std::array<unsigned,4>{c.mem[0xea49],unsigned(uint8_t(c.mem[0xea49]+1)),c.mem[0xea4c],unsigned(uint8_t(c.mem[0xea4c]-1))}[sample]:(g()&255);
  const unsigned d2=(sample<6)?std::array<unsigned,6>{c.mem[0xea4a],unsigned(uint8_t(c.mem[0xea4a]+1)),c.mem[0xea4b],unsigned(uint8_t(c.mem[0xea4b]-1)),0,255}[sample]:(g()&255);
  const unsigned r4315=g()&255,r4303=g()&255,r20=(flags&512)?((g()&511)+0x7f00):0x8000+(g()&255);
  c.reg_w16(0x18,0x5f00);c.reg_w16(0x68,0xea00);c.reg_w16(0x6a,0xeafe);c.reg_w16(0x6c,0xebfa);c.reg_w16(0x6e,0xf8ce);c.reg_w16(0x20,r20);
  c.reg_w8(0xb6,b6);c.reg_w8(0xb7,b7);c.reg_w8(0xc5,c5);c.reg_w8(0xbb,bb);c.reg_w8(0xc7,c7);c.reg_w8(0xcd,cd);c.reg_w8(0xd2,d2);c.reg_w8(0xad,0x5a);c.reg_w8(0xd4,g()&255);
  c.any_w16(0x4498,r4498);c.any_w8(0x4315,r4315);c.any_w8(0x4303,r4303);
  bool common=!(b6&4)&&!(b6&2)&&!(c5&2)&&!(b7&8);
  bool highload=(b6&1)||(d2>=c.mem[0xea4b]);
  std::vector<unsigned> expect;
  if(b6&4) expect={0x824a,0x824c};
  else if(!common){expect={0x824e};if(bb&16)expect.push_back(0x8250);}
  else{
   expect={unsigned(b6&1?0x8252:0x8254)};
   if(highload)expect.push_back(0x8256);
  }
  if(!(b6&5)){
   if(!common)expect.push_back(0x8258);
   else if(cd<=c.mem[0xea49]&&d2<=c.mem[0xea4a])expect.push_back(0x825a);
   if(r4498){expect.push_back(0x825c);expect.push_back(common?0x8260:0x825e);}
  }
  std::vector<unsigned> actual,raw,table;
  std::map<unsigned,unsigned> stage;
  unsigned j=0;
  while(c.PC!=0xa389&&j<2000){
   const unsigned pc=c.PC;
   if(pc==0x363d){const unsigned d=c.reg_r16(0x1a);actual.push_back(d);descs[d]++;table.push_back(w(c,0xf8ce + (w(c,d)&0x1ffe)));}
   if(pc==0xa3dd||pc==0xa314||pc==0xa323)raw.push_back(c.reg_r8(0x49));
   if(pc==0xa32f||pc==0xa35f||pc==0xa36e||pc==0xa383)stage[pc]=c.reg_r16(0x20);
   hits[pc]++;step(c);++j;
  }
  bool ok=c.PC==0xa389&&actual==expect&&raw.size()==actual.size();
  unsigned exp=r20;
  if(ok){
   for(unsigned i=0;i<raw.size();i++){
    if(actual[i]==0x825c){exp=(exp+raw[i]*raw[i+1]/256)&65535;break;}
    exp=(exp+30-raw[i])&65535;
   }
   ok&=exp==stage[0xa32f];
   if(!(b6&4)&&highload&&cd>=c.mem[0xea4c]) exp=(exp+30-c.mem[0xea4d+((r4315>>3)&7)])&65535;
   ok&=exp==stage[0xa35f];
   if(c7&4)exp=(exp+30-r4303)&65535;
   ok&=exp==stage[0xa36e];
   low+=exp<0x8000;high+=exp>0x80ff;
   exp=std::clamp(exp,0x8000u,0x80ffu);
   ok&=exp==stage[0xa383]&&exp==c.reg_r16(0x20)&&c.reg_r8(0xad)==((b7&16)?0x5a:exp&255);
  }
  if(!ok&&e<10){
   std::cerr<<"fail flags="<<flags<<" sample="<<sample<<" status="<<std::hex<<c.PC<<" expect_20="<<exp<<" got="<<c.reg_r16(0x20)<<" maps exp ";
   for(auto x:expect) std::cerr<<x<<' ';std::cerr<<" got ";for(auto x:actual)std::cerr<<x<<' ';std::cerr<<std::dec<<'\n';
  }
  n++;e+=!ok;steps+=j;
  std::cout<<n<<';'<<cd<<';'<<d2<<';'<<b6<<';'<<b7<<';'<<c5<<';'<<bb<<';'<<c7<<';'<<r4498<<';'<<r4315<<';'<<r4303<<';'<<r20<<';';
  for(auto x:actual)std::cout<<std::hex<<x<<',';std::cout<<';';for(auto x:table)std::cout<<std::hex<<x<<',';std::cout<<';';for(auto x:raw)std::cout<<std::dec<<x<<',';
  std::cout<<std::dec<<';'<<exp<<';'<<c.reg_r16(0x20)<<';'<<((b7&16)?0x5a:exp&255)<<';'<<unsigned(c.reg_r8(0xad))<<';'<<j<<'\n';
 }
 std::cerr<<"cases="<<n<<" errors="<<e<<" steps="<<steps<<" clamped_low="<<low<<" clamped_high="<<high<<'\n';
 for(auto [a,count]:descs)std::cerr<<std::hex<<a<<std::dec<<':'<<count<<'\n';
 return e?1:0;
}
