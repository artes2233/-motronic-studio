#include "core58.inc"
#include <iostream>
#include <set>
#include <random>
static unsigned bound(int x){return std::clamp(x,0,65535);}
int main(int argc,char**argv){
 assert(argc==3);mcs96_device base;
 std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);
 rom.read((char*)base.mem.data()+0x8000,32768);mask.read((char*)base.mem.data()+0x2000,8192);
 assert(rom.gcount()==32768&&mask.gcount()==8192);
 const unsigned rommin=base.mem[0xea1a]+256*base.mem[0xea1b];
 unsigned n=0,err=0,steps=0,skip=0,posSat=0,negSat=0,addSat=0,floor=0;
 std::array<unsigned,65536> hits{};
 std::cout<<"r42;word411a;word455a;b6_2;floor;expect;actual;written;steps;pc_trace\n";
 auto run_case=[&](unsigned x,unsigned f,unsigned a,unsigned bit,unsigned lo){
  auto c=base;
  c.device_reset();c.PC=0xe49c;c.PSW=0;c.cycles=0;c.inst_state=c.STATE_FETCH;
  c.reg_w16(0x42,x);c.reg_w16(0x68,0xea00);c.reg_w8(0xb6,bit?4:0);
  c.any_w16(0x411a,f);c.any_w16(0x455a,a);c.any_w16(0x44d8,0x5aa5);
  // Synthetic non-ROM floor cases point R68 at RAM; original ROM never changes.
  if(lo!=rommin){c.reg_w16(0x68,0x5000);c.any_w16(0x501a,lo);}
  const int raw=int(x)+((f&0x8000)?-int(f&0x7fff):int(f));
  const unsigned corrected=bit?x:bound(raw), sum=corrected+(bit?0:a);
  const unsigned expect=std::max(lo,std::min(sum,65535u));
  std::string path;unsigned j=0;
  while(c.PC!=0xe4da&&j<30){
    hits[c.PC]++;char pc[8];snprintf(pc,sizeof pc,"%04X,",c.PC);path+=pc;
    step(c);j++;
  }
  const unsigned got=c.reg_r16(0x42), w=c.any_r16(0x44d8);
  bool ok=c.PC==0xe4da&&expect==got&&expect==w&&c.any_r16(0x411a)==f&&c.any_r16(0x455a)==a;
  if(!ok&&err<10)std::cerr<<"mismatch "<<x<<','<<f<<','<<a<<','<<bit<<','<<lo<<','<<expect<<','<<got<<','<<w<<','<<path<<'\n';
  std::cout<<x<<';'<<f<<';'<<a<<';'<<bit<<';'<<lo<<';'<<expect<<';'<<got<<';'<<w<<';'<<j<<';'<<path<<'\n';
  err+=!ok;n++;steps+=j;skip+=bit;posSat+=!bit&&raw>65535;negSat+=!bit&&raw<0;addSat+=sum>65535;floor+=lo>sum;
 };
 for(unsigned x:{0u,1u,2u,255u,256u,498u,499u,500u,501u,1023u,32766u,32767u,32768u,32769u,65034u,65035u,65036u,65534u,65535u})
 for(unsigned f:{0u,1u,2u,254u,255u,256u,499u,500u,501u,32766u,32767u,32768u,32769u,32770u,33023u,33024u,33267u,33268u,33269u,65534u,65535u})
 for(unsigned a:{0u,1u,2u,254u,255u,256u,499u,500u,501u,32767u,32768u,65534u,65535u})
 for(unsigned bit:{0u,1u})for(unsigned lo:{0u,1u,rommin,32768u,65535u})run_case(x,f,a,bit,lo);
 std::mt19937 g(405);for(unsigned i=0;i<16384;i++){unsigned x=g()&65535,f=g()&65535,a=g()&65535;run_case(x,f,a,i%2,rommin);}
 std::cerr<<"cases="<<n<<" errors="<<err<<" steps="<<steps<<" skip="<<skip<<" correction_pos_sat="<<posSat<<" correction_neg_sat="<<negSat<<" add_sat="<<addSat<<" min_applied="<<floor<<" rommin="<<rommin<<'\n';
 for(unsigned p=0;p<65536;p++)if(hits[p])std::cerr<<std::hex<<p<<std::dec<<':'<<hits[p]<<'\n';
 return err?1:0;
}
