#include "core58.inc"
#include <iostream>
#include <array>
#include <limits>
#include <map>
#include <utility>
#include <vector>
static const std::array<const char*,7> modes{"direct","immediate","indirect","postincrement","short_index_negative","long_index","absolute"};
struct R{uint32_t packed;unsigned psw,wp,cycles,pc,jvt_pc,after;};
int main(int argc,char**argv){
 assert(argc==2);
 const bool is_kb=std::string(argv[1])=="kb";
 mcs96_device c;
 std::map<std::pair<unsigned,unsigned>,std::array<uint64_t,6>> counts;
 unsigned errs=0;
 std::cout<<"width;mode;dividend;divisor;quotient;remainder;initial_psw;observed_psw;vm_packed;manual_v;vm_v;pointer;pc;cycles;jvt_pc;psw_after_jvt\n";
 auto test=[&](bool byte,unsigned mode,int32_t n,int d,unsigned flags,bool record){
  c.device_reset();c.PC=0x9000;c.PSW=flags;c.cycles=0;c.inst_state=c.STATE_FETCH;
  unsigned t=0x9000,w=byte?1:2;
  auto emit=[&](unsigned x){c.mem[t++]=x;};
  emit(0xfe);
  if(mode==0){emit(byte?0x9c:0x8c);emit(0x24);if(byte)c.reg_w8(0x24,d);else c.reg_w16(0x24,d);}
  if(mode==1){emit(byte?0x9d:0x8d);emit(d);if(!byte)emit(unsigned(d)>>8);}
  unsigned pt=0x4600,a=pt;
  if(mode==2||mode==3){emit(byte?0x9e:0x8e);emit(mode==2?0x28:0x29);}
  if(mode>=4){
   emit(byte?0x9f:0x8f);
   if(mode==4){emit(0x28);emit(0xe0);a=pt-32;}
   if(mode==5){emit(0x29);emit(0x20);emit(1);a=pt+288;}
   if(mode==6){emit(1);emit(pt);emit(pt>>8);}
  }
  c.reg_w16(0x28,pt);if(byte)c.any_w8(a,d);else c.any_w16(a,d);
  emit(0x30);
  const unsigned fall=t;
  emit(0xdc);emit(2); // JVT target fall+4, fall-through fall+2
  c.reg_w16(0x30,n);
  c.reg_w16(0x32,uint32_t(n)>>16);
  step(c);
  auto packed=uint32_t(c.reg_r16(0x30));
  if(!byte)packed|=uint32_t(c.reg_r16(0x32))<<16;
  R r{packed,c.PSW,c.reg_r16(0x28),unsigned(c.cycles),c.PC,0,0};
  step(c);r.jvt_pc=c.PC;r.after=c.PSW;
  const int lim=byte?127:32767;
  const int64_t q=d?int64_t(n)/d:0,rem=d?int64_t(n)%d:0;
  const bool kb_v=!d||q>lim||q<-lim;
  const bool vm_v=!d||q>lim||q<-(lim+!is_kb);
  unsigned eflags=(flags&~c.F_V)|(vm_v?(c.F_V|c.F_VT):0);
  uint32_t exp=byte?uint16_t(n):uint32_t(n);
  if(d){const unsigned mask=byte?255:65535;exp=(unsigned(q)&mask)|((unsigned(rem)&mask)<<(8*w));}
  const unsigned efpc=fall+((eflags&c.F_VT)?4:2);
  bool ok=r.psw==eflags&&r.packed==exp&&r.wp==pt+(mode==3?w:0)&&r.pc==fall&&r.jvt_pc==efpc&&r.after==(eflags&~c.F_VT);
  auto& k=counts[{w*8,mode}];k[0]++;k[1]+=!ok;k[2]+=kb_v!=vm_v;k[3]+=!d;k[4]+=!ok&&r.psw!=eflags;k[5]+=q==-lim-1;
  if(!ok&&errs<10)std::cerr<<"ERROR "<<w<<' '<<modes[mode]<<' '<<n<<' '<<d<<' '<<flags<<" got="<<r.packed<<','<<r.psw<<','<<r.wp<<','<<r.pc<<','<<r.jvt_pc<<','<<r.after<<" expected="<<exp<<','<<eflags<<','<<fall<<','<<efpc<<'\n';
  errs+=!ok;
  if(record)std::cout<<8*w<<';'<<modes[mode]<<';'<<n<<';'<<d<<';'<<q<<';'<<rem<<';'<<flags<<';'<<r.psw<<';'<<r.packed<<';'<<kb_v<<';'<<bool(r.psw&c.F_V)<<';'<<std::hex<<r.wp<<';'<<r.pc<<std::dec<<';'<<r.cycles<<';'<<std::hex<<r.jvt_pc<<std::dec<<';'<<r.after<<'\n';
 };
 for(bool byte:{false,true})for(unsigned m=0;m<modes.size();m++){
  const int lim=byte?127:32767;
  const int dlim=lim+1;
  for(int d=-dlim;d<dlim;d++)if(d)test(byte,m,-dlim*d,d,0,d==-1||d==1||d==-dlim||d==lim);
  for(int q:{-lim-2,-lim-1,-lim,-lim+1,-2,-1,0,1,2,lim-1,lim,lim+1,lim+2}){
   for(int d:{-dlim,-7,-2,-1,1,2,7,lim}){
    const int64_t n=int64_t(q)*d;
    const int64_t lo=byte?-32768:INT32_MIN,hi=byte?32767:INT32_MAX;
    if(n<lo||n>hi)continue;
    for(unsigned s=0;s<64;s++){
     unsigned f=((s&1)?c.F_Z:0)|((s&2)?c.F_N:0)|((s&4)?c.F_C:0)|((s&8)?c.F_V:0)|((s&16)?c.F_VT:0)|((s&32)?c.F_ST:0);
     test(byte,m,n,d,f,s==0||s==63);
    }
    if(abs(d)>1&&n>lo&&n<hi)test(byte,m,n+(n<0?-1:1),d,0,true);
   }
  }
  for(int n:{0,-1,1,byte?-32768:INT32_MIN,byte?32767:INT32_MAX}){
   test(byte,m,n,0,0,true);
   test(byte,m,n,-1,c.F_Z|c.F_N|c.F_C|c.F_V|c.F_VT|c.F_ST,true);
  }
 }
 std::cerr<<"width;mode;cases;errors;manual_vs_vm_v;zero_divisor;psw_errors;exact_negative_min\n";
 for(auto [k,v]:counts){
  std::cerr<<k.first<<';'<<modes[k.second];for(auto n:v)std::cerr<<';'<<n;
  std::cerr<<'\n';
 }
 return errs?1:0;
}
