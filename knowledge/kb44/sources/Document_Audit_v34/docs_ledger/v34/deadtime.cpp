#include "core58.inc"
#include <iostream>
static constexpr unsigned OWNER=0x964c;
static unsigned port_seen,port_value,port_pc;
static void record_port(u64,u16 pc,u16 a,u8 v,bool wr){if(a==0x6040&&wr){++port_seen;port_value=v;port_pc=pc;}}
int main(int argc,char**argv){
 assert(argc==3);mcs96_device c;std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);
 rom.read((char*)c.mem.data()+0x8000,32768);mask.read((char*)c.mem.data()+0x2000,8192);
 assert(rom.gcount()==32768&&mask.gcount()==8192);c.device_reset();c.reg_w16(0x18,0x5000);
 c.reg_w16(0x6e,0xf8ce);
 auto b=[&](unsigned a){return int(c.mem[a]);};
 auto w=[&](unsigned a){return b(a)|(b(a+1)<<8);};
 int desc=w(0x81f8),root=w(0xf8ce +(desc&0x1ffe));assert(desc==0x12&&root==0xef6a&&b(root)==0xd5&&b(root+1)==5);
 int axis[5],target[5],tot=0;
 for(int j=4;j>=0;j--){tot+=b(root+2+j);axis[j]=256-tot;target[j]=b(root+7+j);}
 auto oracle=[&](int d5){
  int j=0;while(j<4&&d5>=axis[j+1])j++;
  int v=target[j]<<8;
  return v+(d5>axis[j]&&j<4?((target[j+1]-target[j])*256*(d5-axis[j]))/(axis[j+1]-axis[j]):0);
 };
 unsigned steps=0,err=0,segments=0;
 std::cout<<"d5,expected_q8,actual_q8,expected_ram4649,actual_ram4649,steps,ok\n";
 for(int x=0;x<256;x++){
  c.PC=OWNER;c.PSW=0;c.pending_irq=0;c.inst_state=c.STATE_FETCH;c.reg_w16(0x1a,0x81f8);c.reg_w8(0xd5,x);
  c.any_w8(0x4649,0xa5);unsigned n=0;while(c.PC!=0x964f&&n<512){step(c);n++;}
  unsigned observed=c.reg_r16(0x48);
  if(c.PC==0x964f){step(c);n++;}
  unsigned expected=oracle(x),output=c.any_r8(0x4649);
  bool pass=c.PC==0x9654&&expected==observed&&output==(expected>>8);
  err+=!pass;steps+=n;
  segments+=x>axis[0]&&x<axis[4]&&std::find(axis,axis+5,x)==axis+5;
  std::cout<<x<<','<<expected<<','<<observed<<','<<(expected>>8)<<','<<output<<','<<n<<','<<pass<<'\n';
 }
 std::cerr<<"cases=256 steps="<<steps<<" errors="<<err<<" between_knots="<<segments<<" knots";
 for(int j=0;j<5;j++)std::cerr<<' '<<axis[j]<<':'<<target[j];
 std::cerr<<'\n';
 unsigned pcases=0,psteps=0,perr=0;
 c.observer=record_port;
 for(unsigned x=0;x<256;x++)for(bool alt:{false,true})for(bool ready:{false,true}){
  unsigned read=alt?0xe8fd:0x8f0a,write=alt?0xe90a:0x8f17,after=alt?0xe90f:0x8f1c;
  c.PC=read;c.PSW=0;c.pending_irq=0;c.inst_state=c.STATE_FETCH;
  c.mem[0x0f]=ready?64:0;c.any_w8(0x4649,x);c.reg_w8(alt?0x39:0x1d,0xdf);
  port_seen=0;unsigned j=0;while(c.PC!=after&&c.PC!=(alt?0xe92c:0x8f39)&&j<600){step(c);j++;}
  // Alternate timeout enters its ORB error path; normal at 8F39.
  bool good=ready?(c.PC==after&&port_seen==1&&port_value==x&&port_pc==write):(port_seen==0&&c.PC==(alt?0xe92c:0x8f39));
  if(!good&&perr<3)std::cerr<<"port_error="<<x<<','<<alt<<','<<ready<<','<<std::hex<<c.PC<<std::dec<<','<<j<<'\n';
  ++pcases;psteps+=j;perr+=!good;
 }
 std::cerr<<"PORT cases="<<pcases<<" steps="<<psteps<<" errors="<<perr<<'\n';
 return (err||perr)?1:0;
}
