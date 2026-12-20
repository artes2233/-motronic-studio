#include "core58.inc"
#include <iostream>
#include <numeric>
#include <tuple>
using namespace std;
struct Event {u64 t;u16 pc,a;u8 v;bool w;};
static vector<Event> ev;
static void obs(u64 t,u16 pc,u16 a,u8 v,bool w){ev.push_back({t,pc,a,v,w});}
static void load(mcs96_device&c,const char*p,int addr,int len){ifstream f(p,ios::binary);f.read((char*)c.mem.data()+addr,len);if(f.gcount()!=len||f.peek()!=EOF)throw runtime_error("input length");}
static unsigned total=0;static u64 totalsteps=0;
static void test(const char*rom,const char*mask,const char*label,array<unsigned,6> delay,bool start,unsigned arg,unsigned t1start, bool detail){
 mcs96_device c;load(c,rom,0x8000,32768);load(c,mask,0x2000,8192);c.device_reset();c.PC=0x31e1;c.board.configure(0);c.board.high=start;c.mem[0x1e]=arg;c.input_bus[0x80]=0x35+1;c.t1=t1start;c.reg_w16(0x18,0x47ee);c.any_w16(0x47ee,0x7000);c.observer=obs;ev.clear();
 constexpr u16 polls[]={0x3216,0x3223,0x3235,0x3247,0x3259,0x3266};constexpr u16 decs[]={0x3219,0x3226,0x3238,0x324a,0x325c,0x3269};array<unsigned,6> visits{},decrements{};
 unsigned steps=0; bool done=false;for(;steps<10000;){auto pc=c.PC;if(pc==0x7000){done=true;break;}if(pc<0x31e1||pc>0x3273)throw runtime_error("unexpected PC");if(pc==0x3208)c.board.high=start;for(unsigned k=0;k<6;k++){if(pc==polls[k]){bool expected=k%2;c.board.high=visits[k]++>=delay[k]?expected:!expected;}if(pc==decs[k])decrements[k]++;}if(pc==0x326e)c.input_bus[0x80]=0xa7+1;step(c);steps++;}
 if(!done||c.reg_r16(0x18)!=0x47f0||c.wd_resets||c.resets||c.wsr!=0)throw runtime_error("unexpected termination");
 vector<unsigned> writes,reads,wpcs,rpcs;for(auto e:ev){if(e.a==0x6040&&e.w){writes.push_back(e.v);wpcs.push_back(e.pc);}else if(e.a==0x6080&&!e.w){reads.push_back(e.v);rpcs.push_back(e.pc);}else throw runtime_error("unexpected MMIO");}
 unsigned budget=223,n=0;bool success=false;array<unsigned,6> expectdec{};if(start){n=1;for(unsigned k=0;k<6;k++){expectdec[k]=min(delay[k],budget);budget-=expectdec[k];if(!budget)break;if(k<5)n++;else success=true;}}
 vector<unsigned> full={0x88,0x77,arg,0xff,0x14,0x02},fullpc={0x320b,0x321e,0x322b,0x323d,0x324f,0x3261};full.resize(n);fullpc.resize(n);
 vector<unsigned> expectedreads={0x35},expectedrpcs={0x31ea};if(success){expectedreads.push_back(0xa7);expectedrpcs.push_back(0x326e);}
 if(writes!=full||wpcs!=fullpc||reads!=expectedreads||rpcs!=expectedrpcs||decrements!=expectdec||(start&&c.mem[0x1d]!=budget)||(success&&c.mem[0x1c]!=0xa7))throw runtime_error("model/VM discrepancy");
 cout<<label<<','<<total<<','<<start<<','<<arg<<','<<t1start;for(auto d:delay)cout<<','<<d;cout<<','<<n<<','<<success<<','<<unsigned(c.mem[0x1d])<<','<<steps<<','<<c.cycles<<','<<unsigned(c.mem[0x1c])<<",PASS\n";
 if(detail){for(auto e:ev)fprintf(stderr,"%s,%u,%llu,%04X,%c,%04X,%02X\n",label,total,(unsigned long long)e.t,e.pc,e.w?'W':'R',e.a,e.v);}
 total++;totalsteps+=steps;
}
int main(int argc,char**argv){if(argc!=5)return 2;cout<<"rom,case,initial_high,arg,t1start,d0,d1,d2,d3,d4,d5,writes,success,r1d,instructions,vm_clocks,r1c,result\n";fprintf(stderr,"rom,case,vm_clock,pc,op,address,value\n");for(int i=2;i<5;i++){const char*label=i==2?"B20":i==3?"B25":"CFAF";test(argv[i],argv[1],label,{},false,0x53,0,true);test(argv[i],argv[1],label,{},true,0x53,0,true);test(argv[i],argv[1],label,{},true,0xa9,65520,true);for(unsigned k=0;k<6;k++)for(unsigned d=0;d<=224;d++){array<unsigned,6>a{};a[k]=d;test(argv[i],argv[1],label,a,true,0x53,0,d>=221);}for(unsigned first=0;first<6;first++)for(unsigned second=first+1;second<6;second++)for(unsigned a=1;a<223;a+=13)for(unsigned sum:{222u,223u,224u}){array<unsigned,6>d{};d[first]=a;d[second]=sum-a;test(argv[i],argv[1],label,d,true,0x7c,0,a==1);} }fprintf(stderr,"TOTAL cases=%u instructions=%llu\n",total,(unsigned long long)totalsteps);}
