#include "core58.inc"
#include <iostream>
#include <iomanip>
using namespace std;
struct Ev{u64 t;u16 pc,a;u8 v;bool w;}; vector<Ev> ev;
void obs(u64 t,u16 pc,u16 a,u8 v,bool w){ev.push_back({t,pc,a,v,w});}
void load(mcs96_device& c,const string &p,int base,int len){ifstream f(p,ios::binary);f.read((char*)c.mem.data()+base,len);if(f.gcount()!=len || f.peek()!=EOF)throw runtime_error(p);}
void init(mcs96_device&c,const string&r){load(c,"rom_inputs/mask.bin",0x2000,8192);load(c,"rom_inputs/"+r+".bin",0x8000,32768);c.device_reset();c.board.configure(0);c.observer=obs;ev.clear();}
struct Site{u16 start,write;u8 type;};
Site sites[]={{0x2773,0x2779,0},{0x3437,0x343a,1},{0x3833,0x3836,1},{0x8652,0x8652,3},{0x9015,0x9018,1},{0xa64d,0xa650,1},{0xa668,0xa66b,1},{0xac91,0xac94,1},{0xad14,0xad17,1},{0xb3cf,0xb3d5,2},{0xb4b9,0xb4bf,2},{0xb522,0xb528,2},{0xb569,0xb56f,2}};
int main(){unsigned wc=0,hc=0,steps=0,disagree=0;ofstream w("port_writes.csv"),h("handshake.csv"),log("bus.csv");w<<"rom,start_pc,write_pc,input,output,expected,steps,result\n";h<<"rom,entry,gate_model,main_latch,peer_mode,tx_count,final_read,steps,clocks,result\n";log<<"rom,entry,gate_model,main_latch,peer_mode,clock,pc,op,addr,byte\n";
 for(string r:{"B20","B25","CFAF"}){
  for(auto s:sites)for(unsigned v=0;v<256;v++){mcs96_device c;init(c,r);c.PC=s.start;c.mem[0x21]=v;c.mem[0xa4]=v;c.mem[0xf]=0;unsigned k=0;for(;k<10;){auto pc=c.PC;step(c);k++;if(pc==s.write)break;}unsigned want=s.type==3?0xfe:(v|0xf0);if(k>=10||c.mem[0xf]!=want||c.wsr!=0||!(c.mem[0xf]&64))throw runtime_error("write case");w<<r<<','<<hex<<s.start<<','<<s.write<<','<<v<<','<<unsigned(c.mem[0xf])<<','<<want<<dec<<','<<k<<",PASS\n";wc++;steps+=k;}
  for(bool nine:{false,true})for(bool gate:{false,true})for(bool latch:{false,true})for(unsigned peer=0;peer<3;peer++){
   mcs96_device c;init(c,r);c.PC=nine?0x8eef:0x3208;c.mem[0xf]=latch?0xff:0xbf;c.mem[0x1c]=nine?0x55:0x88;c.mem[0x1e]=0x53;c.mem[0x4649]=0x29;c.mem[0x4a]=0x65;c.mem[0x4b]=0x43;c.reg_w16(0x68,0x4400);c.mem[0x44bd]=0x12;c.mem[0x44be]=0x34;c.input_bus[0x80]=0xa8;
   unsigned k=0;bool done=false;for(;k<10000;){auto pc=c.PC;if(pc==0x3273||pc==0x8f39||pc==0x8f91){done=true;break;}unsigned nw=0;for(auto e:ev)if(e.w&&e.a==0x6040)nw++;bool release=peer==0?nw%2==0:peer==1; c.board.high=release&&(!gate||bool(c.mem[0xf]&64));step(c);k++;}
   vector<unsigned> tx;unsigned nr=0;for(auto e:ev){if(e.w&&e.a==0x6040)tx.push_back(e.v);if(!e.w&&e.a==0x6080)nr++;log<<r<<','<<hex<<(nine?0x8eef:0x3208)<<dec<<','<<gate<<','<<latch<<','<<peer<<','<<e.t<<','<<hex<<e.pc<<','<<(e.w?'W':'R')<<','<<e.a<<','<<unsigned(e.v)<<dec<<'\n';}
   bool initial=(peer!=2)&&(!gate||latch);bool success=initial&&peer==0;unsigned count=success?(nine?9:6):initial?1:0;
   if(!done||tx.size()!=count||nr!=unsigned(success)||c.wsr!=0||c.resets||c.wd_resets)throw runtime_error("handshake case");
   vector<unsigned> full=nine?vector<unsigned>{0x55,0xaa,0x29,0x0a,0x06,0x12,0x65,0x43,0x34}:vector<unsigned>{0x88,0x77,0x53,0xff,0x14,0x02};if(!equal(tx.begin(),tx.end(),full.begin()))throw runtime_error("TX bytes");
   h<<r<<','<<hex<<(nine?0x8eef:0x3208)<<dec<<','<<gate<<','<<latch<<','<<peer<<','<<tx.size()<<','<<nr<<','<<k<<','<<c.cycles<<",PASS\n";hc++;steps+=k;if(!gate&&!latch&&success)disagree++;
  }
 }
 cout<<"port_cases="<<wc<<" handshake_cases="<<hc<<" total_steps="<<steps<<" legacy_false_success="<<disagree<<"\n";
}
