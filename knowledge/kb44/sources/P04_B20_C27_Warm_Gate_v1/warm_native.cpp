#include "core58.inc"
#include <filesystem>
#include <sstream>
#include <iostream>
#include <iomanip>
#include <functional>
#include <map>
#include <tuple>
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

static ofstream bus6040;
static bool watching(u64 t){return t>=1540880000ULL&&t<=1541050000ULL;}
static void raw6040(u64 t,u16 pc,u16 a,u8 val,bool wr){if(wr&&a==0x6040&&watching(t))bus6040<<dec<<t<<';'<<hex<<pc<<';'<<int(val)<<'\n';}
int main(int argc,char**argv){assert(argc==6);auto rom=readfile(argv[1]),mask=readfile(argv[2]);auto changes=scenario(argv[3]);unsigned steps=stoul(argv[4]);ofstream trace(argv[5]);assert(trace&&rom.size()==32768&&mask.size()==8192);
 mcs96_device c;copy(rom.begin(),rom.end(),c.mem.begin()+32768);copy(mask.begin(),mask.end(),c.mem.begin()+8192);c.device_reset();c.mux_enabled=true;c.uart_factor=16;c.echo=false; c.observer=raw6040;
 ofstream chain(string(argv[5])+".chain.csv"), frames(string(argv[5])+".frames.csv");
 bus6040.open(string(argv[5])+".bus6040.csv");bus6040<<"cycle;pc;byte\n";
 frames<<"ack;frame;word44d8\n"; unsigned lastcompleted=0;
 size_t ev=0;function<void(mcs96_device&)> feed=[&](mcs96_device&d){while(ev<changes.size()&&changes[ev].t<=d.cycles)apply_event(d,changes[ev++]);};c.inject=[](mcs96_device& d,void*p){(*static_cast<function<void(mcs96_device&)>*>(p))(d);};c.context=&feed;feed(c);
 trace<<"cycle;pc;next;old4006;new4006;oldbd;newbd;oldr27;newr27;adc2;raw463f;cd;d2;d4;b7;c2;4005;400a;400b;400f;old44cc;new44cc;old4663;new4663;old4112;w4112;old4114;w4114;old4116;w4116;w411a;old44de;w44de;w44d8;w4534;4651\n";
 ofstream gates(string(argv[5])+".gates.csv"), changeslog(string(argv[5])+".changes.csv");
 gates<<"phase;pc;next;4006;bd;c2;cd;d2;r8c;4651;d4;d0;b7;count\n";
 changeslog<<"cycle;pc;next;4006_before;4006_after;bd_before;bd_after;4116_before;4116_after;adc0;adc2;r8c;d2;c2\n";
 map<array<unsigned,13>,unsigned> gcounts;
 ofstream warm(string(argv[5])+".warm.csv");
 warm<<"phase;pc;next;r27;c2;44f1;44ec;d4;b6;b7;count\n";
 map<array<unsigned,10>,unsigned> wcounts;
 unsigned skipped=0; auto w=[&](int a){return c.mem[a]+256*c.mem[a+1];};array<unsigned,65536> hits{};
 static const int aw[]={0x42,0x38,0x3a,0x3c,0x8c,0x1c,0x1e,0x44cc,0x44ce,0x44d0,0x44d4,0x44d8,0x44de,0x44ea,0x44e2,0x4114,0x4116,0x411a,0x455a};
 static const int ab[]={0x464e,0xbd,0xb6,0xb8,0xc5,0x4006,0xcd,0xd2,0x46cf,0x463f,0x4663,0xd4,0xd0};
 auto state=[&](){std::vector<int> r;for(int a:aw)r.push_back(w(a));for(int a:ab)r.push_back(c.mem[a]);return r;};
 chain<<"cycle;pc;next";for(const char* tag:{"pre","post"}){for(int a:aw)chain<<';'<<tag<<'_'<<hex<<a;for(int a:ab)chain<<';'<<tag<<'_'<<hex<<a;}chain<<'\n';
 for(unsigned n=0;n<steps;n++){
 unsigned pc=c.PC;auto cy=c.cycles;unsigned f=c.mem[0x4006],bd=c.mem[0xbd],r27=c.mem[0x27],cc=w(0x44cc),r4663=c.mem[0x4663];
 unsigned v12=w(0x4112),v14=w(0x4114),v16=w(0x4116),vde=w(0x44de);
 bool p=pc==0xc0a8||pc==0xc61b||pc==0xa673||pc==0xce0a||pc==0xcb81||pc==0xcbaa||pc==0xcbf8||pc==0xcc15||pc==0xcc2e||pc==0xcc33||pc==0xcc38||pc==0xcc6d||pc==0xcc7e||pc==0xcce4||pc==0xccee||pc==0xc6a5||pc==0xe40b||pc==0xe49c||pc==0xe4d5||pc==0xc0a3||pc==0xc0c8||pc==0xc121||pc==0xc42e||pc==0xa6a7||pc==0xa6ac||pc==0xcb8a||pc==0xc323||pc==0xc328||pc==0xc319||pc==0xc356||pc==0xcbb3;
 bool observe=watching(cy);std::vector<int> before;if(observe)before=state();
 unsigned pre16=w(0x4116), prec2=c.mem[0xc2],precd=c.mem[0xcd],pred2=c.mem[0xd2],pre8c=w(0x8c),pre4651=c.mem[0x4651],pred4=c.mem[0xd4],pred0=c.mem[0xd0],preb7=c.mem[0xb7];
 unsigned pre27=c.mem[0x27],pref1=c.mem[0x44f1],preec=w(0x44ec),preb6=c.mem[0xb6];
 step(c);
 if(c.PPC==pc&&(pc==0xcdb8||pc==0xcdcd||pc==0xcdfa||pc==0xce00||pc==0xce03||pc==0xce08||pc==0xce0a)){
 unsigned phase=cy<100000000?0:cy<1430000000ULL?1:2;
 ++wcounts[{phase,pc,c.PC,pre27,prec2,pref1,preec,pred4,preb6,preb7}];}
 if(c.PPC==pc && (pc==0xcb8a||pc==0xccf4||pc==0xcd49||pc==0xcbb3||pc==0xcc6d||pc==0xcc8d||pc==0xcc4e||pc==0xcc3d)){
   unsigned phase=cy<100000000?0:cy<1430000000ULL?1:2;
   ++gcounts[{phase,pc,c.PC,f,bd,prec2,precd,pred2,pre8c,pre4651,pred4,pred0,preb7}];
 }
 if((f!=c.mem[0x4006]||bd!=c.mem[0xbd]||pre16!=w(0x4116)) && c.PPC==pc)
 changeslog<<dec<<cy<<';'<<hex<<pc<<';'<<c.PC<<dec<<';'<<f<<';'<<int(c.mem[0x4006])<<';'<<bd<<';'<<int(c.mem[0xbd])<<';'<<pre16<<';'<<w(0x4116)<<';'<<c.analog[0]<<';'<<c.analog[2]<<';'<<pre8c<<';'<<pred2<<';'<<prec2<<'\n';
 if(observe&&c.PPC==pc){auto after=state();
 bool sel=(pc>=0xe40b&&pc<=0xe4d5)||pc==0xe4ff||pc==0xe61d||pc==0xc42e||pc==0xc323||pc==0xc328||pc==0xc5d3||pc==0xc6a5||pc==0xc6c9||pc==0xa6ac||pc==0xcc6d||pc==0xcce4||pc==0xcda2||pc==0xce4c||pc==0xce94||pc==0xcec0||pc==0xced9||pc==0xcf7b||before[12]!=after[12]||before[13]!=after[13]||before[14]!=after[14]||before[20]!=after[20];
 if(sel){chain<<dec<<cy<<';'<<hex<<pc<<';'<<c.PC<<dec;for(int v:before)chain<<';'<<v;for(int v:after)chain<<';'<<v;chain<<'\n';}}
 if(cy>=1540880000ULL&&cy<=1541050000ULL&&(c.mem[0x4006]!=f|| (p&&c.PPC==pc))){trace<<dec<<cy<<';'<<hex<<c.PPC<<';'<<c.PC<<dec<<';'<<f<<';'<<int(c.mem[0x4006])<<';'<<bd<<';'<<int(c.mem[0xbd])<<';'<<r27<<';'<<int(c.mem[0x27])<<';'<<c.analog[2]<<';'<<int(c.mem[0x463f])<<';'<<int(c.mem[0xcd])<<';'<<int(c.mem[0xd2])<<';'<<int(c.mem[0xd4])<<';'<<int(c.mem[0xb7])<<';'<<int(c.mem[0xc2])<<';'<<int(c.mem[0x4005])<<';'<<int(c.mem[0x400a])<<';'<<int(c.mem[0x400b])<<';'<<int(c.mem[0x400f])<<';'<<cc<<';'<<w(0x44cc)<<';'<<r4663<<';'<<int(c.mem[0x4663])<<';'<<v12<<';'<<w(0x4112)<<';'<<v14<<';'<<w(0x4114)<<';'<<v16<<';'<<w(0x4116)<<';'<<w(0x411a)<<';'<<vde<<';'<<w(0x44de)<<';'<<w(0x44d8)<<';'<<w(0x4534)<<';'<<int(c.mem[0x4651])<<'\n';}else if(p)skipped++;
 if(c.board.enabled){auto &b=c.board;b.advance(c.cycles); unsigned n=b.frames+b.stream;if(n!=lastcompleted){lastcompleted=n;if(b.size==5&&watching(b.stamp)){frames<<dec<<b.stamp<<';';for(unsigned i=0;i<b.size;i++)frames<<hex<<setw(2)<<setfill('0')<<int(b.complete[i]);frames<<';'<<dec<<w(0x44d8)<<'\n';}}}hits[c.PPC]++;
 }
 for(auto const& [key,count]:gcounts){
   gates<<dec<<key[0]<<';'<<hex<<key[1]<<';'<<key[2]<<dec;
   for(size_t j=3;j<key.size();++j)gates<<';'<<key[j];
   gates<<';'<<count<<'\n';
 }
 for(auto const& [key,count]:wcounts){
 warm<<dec<<key[0]<<';'<<hex<<key[1]<<';'<<key[2]<<dec;
 for(size_t j=3;j<key.size();++j)warm<<';'<<key[j];
 warm<<';'<<count<<'\n';
 }
 cout<<"steps="<<steps<<" cycles="<<c.cycles<<" PC="<<hex<<c.PC<<" PPC="<<c.PPC<<dec<<" resets="<<c.resets<<" wd="<<c.wd_resets<<" HSI_lost="<<c.capture_drops<<" HSO_overwrite="<<c.overwritten<<" events="<<ev<<"/"<<changes.size()<<" streams="<<c.board.stream<<" ack="<<c.board.acks<<" skipped_pre_irq="<<skipped<<" final4114="<<int16_t(w(0x4114))<<" final411a="<<w(0x411a)<<"\n";
 for(unsigned p:{0x2080,0x8ab2,0xc35b,0xc61b,0xca24,0xcbb3,0xe0b3,0xe271,0xfa74})cout<<hex<<p<<": "<<dec<<hits[p]<<"\n";
 // The same checksum routine as the archived passive harness, separate CPU.
 mcs96_device test;test.mem=c.mem;test.device_reset();test.PC=0xb63e;test.reg_w16(24,0xfc);for(int j=0;j<250000;j++){if(test.PC==0xb732||test.PC==0xb74f||test.PC==0xb755||test.PC==0xb75b)break;step(test);}cout<<"ROM_check="<<(test.PC==0xb732?"PASS":"FAIL")<<" exit="<<hex<<test.PC<<" mask="<<test.reg_r16(34)<<" code="<<test.reg_r16(36)<<" cal="<<test.reg_r16(38)<<dec<<"\n";return test.PC!=0xb732||c.resets||c.wd_resets||c.capture_drops||c.overwritten;
}
