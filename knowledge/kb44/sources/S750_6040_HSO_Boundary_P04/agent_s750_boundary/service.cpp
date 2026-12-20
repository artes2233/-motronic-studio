#include <iomanip>
#include <iostream>
#include "core58.inc"
using namespace std;
static vector<pair<u16,u8>> bus;
void obs(u64,u16 pc,u16 a,u8 v,bool w){if(a==0x6040&&w)bus.push_back({pc,v});}
int main(int n,char**v){assert(n==3);mcs96_device c;
 ifstream rom(v[1],ios::binary),mask(v[2],ios::binary);
 rom.read((char*)&c.mem[0x8000],32768);mask.read((char*)&c.mem[0x2000],8192);assert(rom.gcount()==32768&&mask.gcount()==8192);
 cout<<"configuration_base;initial_b86;source_word;quotient;packet;steps\n";
 for(unsigned mock:{0u,1u})for(unsigned word:{0u,1u,5u,6u,7u,255u,256u,1535u,1536u,0x1234u,65535u}){
  c.cycles=0;c.device_reset();c.PSW=0;c.inst_state=c.STATE_FETCH;c.reg_w16(0x18,0x4f00);
  c.PC=0x8fa0;c.reg_w16(0x68,mock?0x4800:0xea00);c.mem[0x48f8]=c.mem[0xeaf8]|2;c.reg_w8(0xb8,0);
  unsigned nstep=0;while(c.PC>=0x8fa0&&c.PC<=0x8fad&&nstep++<10)step(c);
  assert(bool(c.mem[0xb8]&64)==bool(mock));
  c.reg_w16(0x68,0xea00);c.reg_w8(0xb7,0);c.any_w16(0x44d8,word);c.any_w8(0x4649,0x77);
  c.PC=0xe8b1;c.PSW=0;c.inst_state=c.STATE_FETCH;
  c.board.configure(0);c.board.high=false;c.observer=obs;bus.clear();
  unsigned s=0;
  while(c.PC>=0xe8b1&&c.PC<0xe997&&s++<10000){if(c.mem[c.PC+1]==0x0f&&(c.mem[c.PC]==0x36||c.mem[c.PC]==0x3e))c.board.high=(c.PC==0xe8e2||c.mem[c.PC]==0x3e);step(c);}
  assert(s<10000);
  cout<<hex<<(mock?0x4800:0xea00)<<dec<<';'<<mock<<';'<<word<<';'<<word/6<<';';
  if(!mock)assert(bus.empty());
  else{
   vector<unsigned> want={0x55,0xaa,0x77,0x0a,0x06,0x2f,(word/6)&255u,word/6>>8,0};
   assert(bus.size()==want.size());
   for(unsigned j=0;j<want.size();j++){assert(bus[j].second==want[j]);cout<<hex<<setfill('0')<<setw(2)<<unsigned(bus[j].second);}
  }
  cout<<dec<<';'<<s<<'\n';
 }
}
