#include "core58.inc"
#include <iostream>
struct Entry{unsigned cmd,dst,sel;};
static constexpr Entry ring[]={
 {0xe,0x4640,0x100},{0xa,0x463f,0x100},{0xb,0x463e,0x100},{0xf,0x463c,0},{0xf,0x463d,1},
 {0xa,0x463f,0x100},{0xb,0x463e,0x100},{0xd,0x4624,0x100},{0xa,0x463f,0x100},{0xf,0x4644,6}};
static constexpr unsigned cells[]={0x4624,0x463c,0x463d,0x463e,0x463f,0x4640,0x4644};
struct Seen{u64 when;u16 pc;u8 cmd;int sel;u16 raw;};
static std::vector<Seen> seen;static std::vector<unsigned> mux;
static void conv(u64 t,u16 pc,u8 cmd,int sel,u16 raw){seen.push_back({t,pc,cmd,sel,raw});}
static void select(u64,u16 pc,u16 a,u8 v){assert(pc==0xda7a&&v==0);mux.push_back(a);}
int main(int argc,char**argv){
 assert(argc==3);mcs96_device c;std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);
 rom.read((char*)c.mem.data()+0x8000,32768);mask.read((char*)c.mem.data()+0x2000,8192);
 assert(rom.gcount()==32768&&mask.gcount()==8192);c.adc_observer=conv;c.mux_observer=select;
 std::cout<<"ioc2,muxmodel,seed,slot,ptr_before,cmd,sel,raw10,packed_reg,dst,actual_byte,ptr_after,wait_cycles,steps,ok\n";
 unsigned errors=0,steps=0,n=0;
 for(bool fast:{false,true})for(bool ext:{false,true})for(unsigned seed=0;seed<1024;seed++){
  c.cycles=0;c.device_reset();c.ioc2=fast?16:0;c.reg_w16(0x70,0x8196);c.reg_w16(0x6c,0xebfa);c.reg_w16(0x18,0x5000);
  c.mux_sel=-1;c.mux_enabled=ext;c.adc_result=0xa5c7;
  for(auto addr:cells)c.mem[addr]=0xa5;
  for(unsigned k=0;k<20;k++){
   const auto& e=ring[k%10];unsigned ix=k%10, ptr=0x8196+ix*4, next=0x8196+((ix+1)%10)*4;
   for(unsigned i=0;i<8;i++){c.analog[i]=(seed+i*53+k*37)&1023;c.mux_analog[i]=(seed+i*61+k*73+333)&1023;}
   auto before=c.reg_r16(0x70);unsigned expected=(ext&&e.sel!=0x100)?c.mux_analog[e.sel]:c.analog[e.cmd&7];
   unsigned saved[7];for(unsigned i=0;i<7;i++)saved[i]=c.mem[cells[i]];
   seen.clear();mux.clear();c.PC=0xda4e;
   unsigned st=0,packed=0;bool publish=false;
   while(st<512&&c.PC!=0xdae7){auto pc=c.PC;if(pc==0xdae4){packed=c.adc_result;publish=true;}step(c);st++;}
   unsigned delta=seen.size()==2?seen[1].when-seen[0].when:0;
   unsigned sel=c.mux_sel<0?255:c.mux_sel;
   bool selection=e.sel==0x100?mux.empty():mux.size()==1&&mux[0]==0x6080+0x100*e.sel&&sel==e.sel;
   bool ok=c.PC==0xdae7&&publish&&seen.size()==2&&seen[0].pc==0xda4e&&seen[0].cmd==8&&seen[1].pc==0xdabe&&seen[1].cmd==e.cmd&&seen[1].raw==expected&&delta>=unsigned(fast?182:316)&&selection&&before==ptr&&c.reg_r16(0x70)==next&&packed==((expected<<6)|(e.cmd&7));
   for(unsigned i=0;i<7;i++)ok&=c.mem[cells[i]]==(cells[i]==e.dst?(expected>>2):saved[i]);
   errors+=!ok;steps+=st;n++;
   std::cout<<fast<<','<<ext<<','<<seed<<','<<k<<','<<before<<','<<e.cmd<<','<<sel<<','<<expected<<','<<packed<<','<<e.dst<<','<<unsigned(c.mem[e.dst])<<','<<c.reg_r16(0x70)<<','<<delta<<','<<st<<','<<ok<<'\n';
  }
 }
 std::cerr<<"cases="<<n<<" steps="<<steps<<" errors="<<errors<<"\n";return errors!=0;
}
