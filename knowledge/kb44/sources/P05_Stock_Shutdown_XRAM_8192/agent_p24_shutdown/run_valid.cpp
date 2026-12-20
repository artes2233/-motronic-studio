
#include "core58_p24.inc"
#include <cstdlib>
#include <sstream>
void out_ram(u64 t,u16 p,u16 a,u8 v,bool wr){
 if((p>=0x3b42 && p<=0x3e8c)||(p>=0x8d4f && p<=0x8d6d))
   printf("RAM;%llu;%04x;%c;%04x;%02x\n",(unsigned long long)t,p,wr?'W':'R',a,v);
}
int main(int argc,char**argv){
 if(argc<4||argc>5)return 2;
 auto fall=std::stoull(argv[3]),rise=argc==5?std::stoull(argv[4]):0ull;
 mcs96_device c;
 std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);
 rom.read((char*)c.mem.data()+0x8000,32768);
 mask.read((char*)c.mem.data()+0x2000,8192);
 if(rom.gcount()!=32768||mask.gcount()!=8192||rom.peek()!=EOF||mask.peek()!=EOF)return 3;
 c.device_reset();
 c.board.configure(32); c.external_p23=1; c.external_p24=1;
 c.analog={111,222,333,444,555,666,777,888}; c.echo=false;
 c.ram_observer=out_ram; c.mirror=0x1fff;
 auto word=[&](unsigned a){return c.mem[a]+256*c.mem[a+1];};
 std::array<unsigned,65536> hits{};
 const auto end=fall?fall+12000000:12000000;
 struct Ev{u64 t;std::string k; int i,v;};std::vector<Ev> ev;std::ifstream si("coord51/scenario_final.csv");std::string l;
 while(std::getline(si,l)){std::replace(l.begin(),l.end(),';',' ');std::istringstream ss(l);Ev e;if(ss>>e.t>>e.k>>e.i>>e.v)ev.push_back(e);}
 size_t ei=0; bool stop_hsi=false;
 for(unsigned j=0;j<3500000&&c.cycles<end;++j){
  int next=fall&&c.cycles>=fall&&(!rise||c.cycles<rise)?0:1;
  if(next!=c.external_p24){c.external_p24=next;printf("PIN;%llu;%d\n",c.cycles,next);}
  while(ei<ev.size() && ev[ei].t<=c.cycles){auto e=ev[ei++];if(e.k=="P23")c.external_p23=e.v;
 if(e.k=="HSI"&&!stop_hsi)c.hsi_pin(e.i,e.v);if(e.k=="ADC")c.analog[e.i]=e.v;}
  auto p=c.PC;
  if(p==0xb3f1 && c.external_p24==0)stop_hsi=true;
  if(p==0xB472){printf("COMPLETE;%llu;%04x;%04x;%04x;%02x\n",c.cycles,p,word(0x6c),word(0x6e),c.mem[0x4004]);break;}
  if(p==0x86f1||p==0xB3C6||p==0xB3F1||p==0xB448||p==0xB459||p==0xB45D||p==0xB46F||p==0x3B42||p==0x3E88||p==0x3E89||p==0xB45C)
    printf("STATE;%llu;%04x;%04x;%04x;%04x;%04x;%02x;%02x;%02x\n",c.cycles,p,word(0x18),word(0x7c),word(0x6c),word(0x6e),c.mem[0xc7],c.pending_irq,c.external_p24);
  auto r=c.resets,w=c.wd_resets;
  step(c);
  ++hits[c.PPC];
  if(c.resets!=r||c.wd_resets!=w){printf("RESET;%llu;%04x;%u;%u\n",c.cycles,c.reset_pc,c.resets,c.wd_resets);break;}
 }
 for(unsigned p=0;p<65536;++p)if(hits[p])printf("PC;%04x;%u\n",p,hits[p]);
 printf("END;%llu;%04x;%u;%u\n",c.cycles,c.PC,c.resets,c.wd_resets);
}

