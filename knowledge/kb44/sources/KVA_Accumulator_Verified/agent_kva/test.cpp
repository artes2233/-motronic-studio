#include "core58.inc"
#include <iostream>
#include <iomanip>
#include <map>
#include <random>
static unsigned get8(mcs96_device& c,unsigned a){return c.any_r8(a);}
static uint32_t wl(mcs96_device& c){return c.any_r16(0x44da)|(uint32_t(c.any_r16(0x44dc))<<16);}
static int port_writes=0;static unsigned port_value=0;
static void ob(u64,u16,u16 a,u8 v,bool wr){if(a==0x6009&&wr){++port_writes;port_value=v;}}
int main(int argc,char**argv){
 if(argc!=3)return 2;
 mcs96_device c; std::ifstream a(argv[1],std::ios::binary),m(argv[2],std::ios::binary);
 a.read((char*)&c.mem[0x8000],32768);m.read((char*)&c.mem[0x2000],8192);
 assert(a.gcount()==32768&&m.gcount()==8192);c.device_reset(); c.observer=ob;
 std::map<unsigned,uint64_t> cov;
 uint64_t n=0,ins=0,wraps=0,sats=0,negative=0,queued=0,div_sat=0,nonzero=0;
 std::cout<<"b6,emit,pin,cut,r42,r44d8,rpm,acc_before,term,acc_after,portion\n";
 auto one=[&](unsigned b6,unsigned emit,unsigned pin,unsigned cut,unsigned slot,uint16_t r42,uint16_t rpm,uint32_t acc,bool sample){
  c.PC=0xe513;c.PSW=0;c.inst_state=c.STATE_FETCH;c.reg_w8(0xb6,b6);
  c.reg_w8(0x8e,slot);c.reg_w8(0xda,cut?c.mem[0x8176+slot]:0);c.reg_w8(0x9c,0xa4|emit);
  c.reg_w16(0x42,r42);
  c.any_w16(0x44d8,~r42);c.any_w16(0x44da,acc&65535);c.any_w16(0x44dc,acc>>16);
  c.any_w16(0x4472,rpm);
  c.any_w8(0x4004,pin?64:0);c.any_w8(0x4648,0x5a);
  int64_t term=0;
  if(!(b6&8)){
    if(b6&4)term=6*int32_t(int16_t(r42));
    else if(pin||!cut){auto q=rpm?240000000u/rpm:0x10000u;div_sat+=q>=65536;term=std::min<unsigned>(r42,std::min<unsigned>(65535,q));}
  }
  int64_t sum=int64_t(acc)+term; uint32_t out=uint32_t(sum); unsigned q=0;
  if(!(b6&8)&&emit){q=std::min<uint32_t>(255,out>>8);sats+=out>>8>255;out-=q*256;}
  int k=0;while(c.PC!=0xe594&&k<35){cov[c.PC]++;step(c);k++;}ins+=k;++n;
  unsigned actual=get8(c,0x4648);
  if(c.PC!=0xe594||wl(c)!=out||actual!=q||c.reg_r8(0x9c)!=0xa4){
    std::cerr<<std::hex<<"FAIL "<<n<<" pc="<<c.PC<<" b6="<<b6<<" emit="<<emit<<" pin="<<pin<<" cut="<<cut<<" slot="<<slot<<" r42="<<r42<<" rpm="<<rpm<<" acc="<<acc<<" term="<<term<<" got="<<wl(c)<<"/"<<actual<<" want="<<out<<"/"<<q<<" flags="<<c.PSW<<" r9c="<<unsigned(c.reg_r8(0x9c))<<"\n";exit(1);
  }
  wraps+=sum<0||sum>0xffffffffll; negative+=term<0;queued+=emit&&!(b6&8);nonzero+=q>0;
  if(sample)std::cout<<b6<<','<<emit<<','<<pin<<','<<cut<<','<<r42<<','<<unsigned(uint16_t(~r42))<<','<<rpm<<','<<acc<<','<<term<<','<<out<<','<<q<<'\n';
 };
 for(unsigned b6:{0u,4u,8u,12u})for(unsigned emit:{0u,1u})for(unsigned pin:{0u,1u})for(unsigned cut:{0u,1u})for(unsigned slot=0;slot<6;slot++)for(unsigned rpm:{0u,1u,3662u,3663u,4096u,32768u,65535u})for(unsigned r42:{0u,1u,255u,256u,32767u,32768u,65534u,65535u})for(uint32_t acc:{0u,1u,255u,256u,65279u,65280u,65535u,65536u,0x7fffffffu,0x80000000u,0xffff0000u,0xffffffffu})one(b6,emit,pin,cut,slot,r42,rpm,acc,slot==0&&rpm==4096&&(r42==1||r42==32768)&&emit);
 std::mt19937 rng(0x405);
 for(unsigned i=0;i<32768;i++){unsigned b6=(rng()%4)*4,emit=rng()%2,pin=rng()%2,cut=rng()%2,slot=rng()%6,r42=rng()%65536,rpm=rng()%65536;uint32_t acc=rng();one(b6,emit,pin,cut,slot,r42,rpm,acc,i<50);}
 for(unsigned q=0;q<256;q++){
  port_writes=0;port_value=999;c.PC=0xdf40;c.PSW=0;c.inst_state=c.STATE_FETCH;c.any_w8(0x4648,q);
  unsigned k=0;for(;c.PC!=0xdf4f&&k<10;++k)step(c);
  assert(c.PC==0xdf4f&&port_writes==int(q!=0)&&port_value==(q?q-1:999)&&get8(c,0x4648)==q);
  ins+=k;
 }
 std::cerr<<"PASS cases="<<n<<" instructions="<<ins<<" wraps="<<wraps<<" saturated="<<sats<<" negative="<<negative<<" emit="<<queued<<" div_sat="<<div_sat<<" nonzero="<<nonzero<<" port_vectors=256\n";
 for(auto [pc,count]:cov)std::cerr<<std::hex<<pc<<std::dec<<' '<<count<<'\n';
}
