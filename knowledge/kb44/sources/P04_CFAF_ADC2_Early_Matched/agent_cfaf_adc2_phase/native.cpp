#include "core58.inc"
#include <filesystem>
#include <sstream>
#include <iostream>
#include <iomanip>
#include <functional>
using namespace std; namespace fs=std::filesystem;
static vector<u8> readfile(fs::path p){
 ifstream in(p,ios::binary|ios::ate);if(!in||in.tellg()>65536)throw runtime_error("file missing or too large");
 vector<u8> v((size_t)in.tellg());in.seekg(0);in.read((char*)v.data(),v.size());
 if(!in)throw runtime_error("read failed");return v;
}
static unsigned number(string s,unsigned maxval){
 size_t used=0;auto n=stoull(s,&used,s.rfind("0x",0)==0?16:10);
 if(used!=s.size()||n>maxval)throw runtime_error("bad number: "+s);return unsigned(n);
}
struct Change{u64 t;string kind;unsigned id,v;};
static vector<Change> scenario(fs::path p){
 vector<Change> r;if(p=="-")return r;
 ifstream f(p);if(!f)throw runtime_error("scenario missing");string s;
 while(getline(f,s)){
  if(s.substr(0,3)=="\xef\xbb\xbf")s.erase(0,3);
  s=s.substr(0,s.find('#'));replace(s.begin(),s.end(),';',' ');istringstream ss(s);string a,b,c,d,e;
  if(!(ss>>a))continue;
  if(!(ss>>b>>c>>d)||ss>>e)throw runtime_error("expected cycle;kind;index;value");
  unsigned t=number(a,4000000000U),id=number(c,65535),v=number(d,65535);
  if(!r.empty()&&t<r.back().t)throw runtime_error("unordered scenario");
  if(!(((b=="P06"||b=="P23")&&!id&&v<=1)||(b=="RAM"&&!id&&(v==4||v==8))||(b=="BOARD"&&!id&&v<=60000)||(b=="PIN"&&id<2&&v<256)||((b=="ADC"||b=="MUX")&&id<8&&v<1024)||(b=="HSI"&&id<4&&v<=1)||(b=="BUS"&&id>=0x6000&&id<0x6100&&v<=256)||(b=="RX"&&!id&&v<256)||(b=="T2"&&!id&&v<=1)||((b=="RST2"||b=="DOWN")&&!id&&v<=1)||(b=="CAP"&&!id&&v<=1)||(b=="ECHO"&&!id&&v<=1)))throw runtime_error("invalid event: "+s);
  r.push_back({t,b,id,v});
 }return r;
}
static void apply_event(mcs96_device& c,const Change& e){
 if(e.kind=="P23")c.external_p23=e.v;
 if(e.kind=="BOARD"){if(e.t||c.board.enabled)throw runtime_error("BOARD once at zero");c.board.configure(e.v);}
 if(e.kind=="P06"){
  if(!c.board.enabled||c.board.latency)throw runtime_error("P06 needs BOARD 0 before it");
  c.board.high=e.v;
 }
 if(e.kind=="RAM"){if(e.t)throw runtime_error("RAM only at cycle 0");c.mirror=e.v*1024-1;}
 if(e.kind=="PIN"&&!c.board.enabled)throw runtime_error("PIN needs BOARD");
 if(e.kind=="PIN")(e.id?c.board.in1:c.board.in0)=e.v;
 if(e.kind=="ADC")c.analog[e.id]=e.v;
 if(e.kind=="MUX")c.mux_analog[e.id]=e.v;
 if(e.kind=="HSI")c.hsi_pin(e.id,e.v);
 if(e.kind=="T2")c.t2clk(e.v);
 if(e.kind=="RST2")c.t2rst(e.v);if(e.kind=="DOWN")c.t2down=e.v;
 if(e.kind=="CAP")c.capture_t2(e.v);
 if(e.kind=="BUS")c.input_bus[e.id-0x6000]=e.v==256?0:e.v+1;
 if(e.kind=="RX")c.receive(e.v);
 if(e.kind=="ECHO")c.echo=e.v;
}

int main(int argc,char**argv){assert(argc==6);auto rom=readfile(argv[1]),mask=readfile(argv[2]);auto changes=scenario(argv[3]);unsigned steps=stoul(argv[4]);ofstream trace(argv[5]);assert(trace&&rom.size()==32768&&mask.size()==8192);
 mcs96_device c;copy(rom.begin(),rom.end(),c.mem.begin()+32768);copy(mask.begin(),mask.end(),c.mem.begin()+8192);c.device_reset();c.mux_enabled=true;c.uart_factor=16;c.echo=false;
 size_t ev=0;function<void(mcs96_device&)> feed=[&](mcs96_device&d){while(ev<changes.size()&&changes[ev].t<=d.cycles)apply_event(d,changes[ev++]);};c.inject=[](mcs96_device& d,void*p){(*static_cast<function<void(mcs96_device&)>*>(p))(d);};c.context=&feed;feed(c);
 trace<<"cycle;pc;next;old4006;new4006;oldbd;newbd;oldr27;newr27;adc2;raw463f;cd;d2;d4;b7;c2;4005;400a;400b;400f;old44cc;new44cc;old4663;new4663;old4112;w4112;old4114;w4114;old4116;w4116;w411a;old44de;w44de;w44d8;w4534;4651;old4302;w4302;w410e\n";
 unsigned skipped=0; auto w=[&](int a){return c.mem[a]+256*c.mem[a+1];};array<unsigned,65536> hits{};
 for(unsigned n=0;n<steps;n++){
 unsigned pc=c.PC;auto cy=c.cycles;unsigned f=c.mem[0x4006],bd=c.mem[0xbd],r27=c.mem[0x27],cc=w(0x44cc),r4663=c.mem[0x4663];
 unsigned v12=w(0x4112),v14=w(0x4114),v16=w(0x4116),vde=w(0x44de),v4302=w(0x4302);
 bool p=pc==0xcbb0||pc==0xcc40||pc==0xcc45||pc==0xcc4e||pc==0xcc58||pc==0xcc65||pc==0xc0a8||pc==0xc61b||pc==0xa673||pc==0xce0a||pc==0xcb81||pc==0xcbaa||pc==0xcbf8||pc==0xcc15||pc==0xcc2e||pc==0xcc33||pc==0xcc38||pc==0xcc6d||pc==0xcc7e||pc==0xcce4||pc==0xccee||pc==0xc6a5||pc==0xe40b||pc==0xe49c||pc==0xe4d5||pc==0xc0a3||pc==0xc0c8||pc==0xc121||pc==0xc42e||pc==0xa6a7||pc==0xa6ac||pc==0xcb8a||pc==0xc323||pc==0xc328||pc==0xc319||pc==0xc356||pc==0xcbb3;
 step(c); if(cy>=1540750000ULL&&cy<=1541250000ULL&&(c.mem[0x4006]!=f|| (p&&c.PPC==pc))){trace<<dec<<cy<<';'<<hex<<c.PPC<<';'<<c.PC<<dec<<';'<<f<<';'<<int(c.mem[0x4006])<<';'<<bd<<';'<<int(c.mem[0xbd])<<';'<<r27<<';'<<int(c.mem[0x27])<<';'<<c.analog[2]<<';'<<int(c.mem[0x463f])<<';'<<int(c.mem[0xcd])<<';'<<int(c.mem[0xd2])<<';'<<int(c.mem[0xd4])<<';'<<int(c.mem[0xb7])<<';'<<int(c.mem[0xc2])<<';'<<int(c.mem[0x4005])<<';'<<int(c.mem[0x400a])<<';'<<int(c.mem[0x400b])<<';'<<int(c.mem[0x400f])<<';'<<cc<<';'<<w(0x44cc)<<';'<<r4663<<';'<<int(c.mem[0x4663])<<';'<<v12<<';'<<w(0x4112)<<';'<<v14<<';'<<w(0x4114)<<';'<<v16<<';'<<w(0x4116)<<';'<<w(0x411a)<<';'<<vde<<';'<<w(0x44de)<<';'<<w(0x44d8)<<';'<<w(0x4534)<<';'<<int(c.mem[0x4651])<<';'<<v4302<<';'<<w(0x4302)<<';'<<w(0x410e)<<'\n';}else if(p)skipped++;
 if(c.board.enabled)c.board.advance(c.cycles);hits[c.PPC]++;
 }
 cout<<"steps="<<steps<<" cycles="<<c.cycles<<" PC="<<hex<<c.PC<<" PPC="<<c.PPC<<dec<<" resets="<<c.resets<<" wd="<<c.wd_resets<<" HSI_lost="<<c.capture_drops<<" HSO_overwrite="<<c.overwritten<<" events="<<ev<<"/"<<changes.size()<<" streams="<<c.board.stream<<" ack="<<c.board.acks<<" skipped_pre_irq="<<skipped<<" final4114="<<int16_t(w(0x4114))<<" final411a="<<w(0x411a)<<"\n";
 for(unsigned p:{0x2080,0x8ab2,0xc35b,0xc61b,0xca24,0xcbb3,0xe0b3,0xe271,0xfa74})cout<<hex<<p<<": "<<dec<<hits[p]<<"\n";
 // The same checksum routine as the archived passive harness, separate CPU.
 mcs96_device test;test.mem=c.mem;test.device_reset();test.PC=0xb63e;test.reg_w16(24,0xfc);for(int j=0;j<250000;j++){if(test.PC==0xb732||test.PC==0xb74f||test.PC==0xb755||test.PC==0xb75b)break;step(test);}cout<<"ROM_check="<<(test.PC==0xb732?"PASS":"FAIL")<<" exit="<<hex<<test.PC<<" mask="<<test.reg_r16(34)<<" code="<<test.reg_r16(36)<<" cal="<<test.reg_r16(38)<<dec<<"\n";return test.PC!=0xb732||c.resets||c.wd_resets||c.capture_drops||c.overwritten;
}
