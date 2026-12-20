#include <iostream>
#include "core58.inc"
using namespace std;
struct W{u64 t;u16 pc;int v;};static vector<W> ww;
void obs(u64 t,u16 pc,u16 a,u8 v,bool write){if(write&&a==0x6040)ww.push_back({t,pc,v});}
int main(int n,char**v){
 assert(n==3);
 mcs96_device c;
 ifstream rom(v[1],ios::binary),mask(v[2],ios::binary);
 rom.read((char*)&c.mem[0x8000],32768);mask.read((char*)&c.mem[0x2000],8192);assert(rom.gcount()==32768&&mask.gcount()==8192);
 cout<<"phase;initial_b87;initial_t1;initial_elapsed;response_delay_clocks;polls;w1_pc;w2_pc;w1;w2;first_strobe_since_start;final_elapsed_ticks;final_b87;steps\n";
 size_t caseN=0;
 for(int high:{0,1})for(unsigned bypass:{0,1})for(unsigned time:{0u,9000u,65520u,65535u})for(unsigned delta:{0u,29u,30u,31u,100u,65535u})for(int delay:{-1,0,256,490,1024,10240})for(unsigned w:{0u,0x1234u,0xffffu,0xf401u}){
  c.cycles=16ull*time;c.device_reset();c.cycles=16ull*time;c.t1=time;c.next_t1=c.cycles+16;c.scan_at=c.cycles+2;
  c.PC=high?0xe600:0xe4e2;c.PSW=0;c.inst_state=c.STATE_FETCH;c.reg_w16(0x18,0x4f00);
  c.reg_w8(0xb8,bypass?128:0);c.any_w16(0x4564,time-delta);c.any_w16(0x44d8,w);
  c.board.configure(0);c.board.high=delay==0?bool(high):!bool(high);c.observer=obs;ww.clear();
  auto start=c.cycles;
  unsigned steps=0,polls=0;bool hit=false,correct_level_seen=false;
  unsigned lastdiff=0;auto lastHso=c.last_hso;
  while(c.PC!=(high?0xe631:0xe513)&&steps<1200){
   if(delay>=0&&c.cycles>=start+u64(delay))c.board.high=high;
   auto pc=c.PC;auto ispoll=pc==(high?0xe612:0xe4f4);
   if(ispoll){if(!polls){assert(lastdiff>30);}++polls;correct_level_seen|=c.board.high==bool(high);}
   step(c);++steps;if(pc==(high?0xe603:0xe4e5))lastdiff=c.reg_r16(high?0x42:0x38);
  }
  bool success=!bypass&&correct_level_seen;
  assert(steps<1200);
  assert(ww.size()==(success?2:0));
  assert(bool(c.mem[0xb8]&128)==!success);
  assert(c.last_hso==lastHso&&!c.holding_valid);
  if(success){assert(ww[0].pc==(high?0xe622:0xe504)&&ww[1].pc==(high?0xe627:0xe509));assert(ww[0].v==int((w>>(8*high))&255)&&ww[1].v==ww[0].v);assert(ww[1].t-ww[0].t==16);}
  if(!bypass&&delay<0)assert(polls==228);
  if(bypass)assert(polls==0);
  cout<<high<<';'<<bypass<<';'<<time<<';'<<delta<<';'<<delay<<';'<<polls<<';';
  if(success)cout<<hex<<ww[0].pc<<';'<<ww[1].pc<<dec<<';'<<ww[0].v<<';'<<ww[1].v<<';'<<ww[0].t-start;
  else cout<<";;;;";
  cout<<';'<<u16(c.t1-u16(time-delta))<<';'<<unsigned(c.mem[0xb8]&128)<<';'<<steps<<'\n';
  ++caseN;
 }
 cerr<<caseN<<" pass\n";
}
