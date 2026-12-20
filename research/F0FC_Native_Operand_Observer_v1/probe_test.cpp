#include "core58.inc"
#include "f0fc_probe.hpp"
#include <functional>
#include <iostream>
#include <sstream>
#include <tuple>
namespace f0=motronic405_f0fc;
struct E {u64 t; std::string name; unsigned i,v;};
static void need(bool x,const char* why){if(!x)throw std::runtime_error(why);}
static std::vector<u8> exact(const char* path,unsigned size){
 std::ifstream x(path,std::ios::binary|std::ios::ate);need(x&&x.tellg()==size,"LENGTH");
 std::vector<u8> b(size);x.seekg(0);x.read(reinterpret_cast<char*>(b.data()),b.size());need(bool(x),"READ");return b;
}
static std::vector<E> fixture(){
 std::ifstream f("input_tape.csv");need(bool(f),"SOURCE_FIXTURE");std::string s;std::vector<E> a;
 while(std::getline(f,s)){
  std::replace(s.begin(),s.end(),';',' ');std::istringstream is(s);E v{};std::string extra;
  need(bool(is>>v.t>>v.name>>v.i>>v.v)&&!(is>>extra)&&v.t<18470019u&&a.size()<6014&&
       (a.empty()||a.back().t<=v.t),"FIXTURE_ROW");
  need((v.name=="ADC"&&v.i<8&&v.v<1024)||(v.name=="P23"&&!v.i&&v.v<=1)||
       (v.name=="HSI"&&v.i==1&&v.v<=1)||(v.name=="BOARD"&&a.empty()&&!v.t&&!v.i&&v.v==32),
       "ONLY_SENSOR_INPUT");
  a.push_back(v);
 }
 need(a.size()==6014,"FIXTURE_SIZE");return a;
}
static void apply(mcs96_device& c,const E& e){
 if(e.name=="ADC")c.analog[e.i]=e.v;
 else if(e.name=="HSI")c.hsi_pin(1,e.v);
 else if(e.name=="P23")c.external_p23=e.v;
 else if(e.name=="BOARD")c.board.configure(e.v);
}
static void emit(const f0::Call& x){
 std::cout<<"CALL,"<<x.id<<','<<x.begin_step<<','<<x.end_step<<','<<x.begin_tick<<','<<x.end_tick<<','
          <<x.descriptor_tick<<','<<x.pointer_tick<<','<<x.cd_read_tick<<','<<x.d2_read_tick<<','
          <<unsigned(x.cd)<<','<<unsigned(x.d2)<<','<<x.returned_q8<<','<<x.outer_mul_tick<<','
          <<x.outer_num<<','<<x.outer_den<<','<<x.mul_pc<<','<<x.mul_left<<','<<x.outer_product<<','
          <<x.row_q8[0]<<','<<x.row_q8[1]<<','<<unsigned(x.read_count)<<'\n';
 for(unsigned i=0;i<x.read_count;++i){
  const auto& v=x.reads[i];
  std::cout<<"CELL,"<<x.id<<','<<i<<','<<v.step<<','<<v.tick<<','<<v.pc<<','<<v.address<<','
           <<unsigned(v.raw)<<','<<unsigned(v.row)<<','<<unsigned(v.col)<<','<<unsigned(v.pass)<<','
           <<v.geometry_num<<','<<v.geometry_den<<','<<v.native_zero_outer_pass<<'\n';
 }
}
static auto run(bool observe,const std::vector<u8>& rom,const std::vector<u8>& mask,const std::vector<E>& s){
 mcs96_device c;std::copy(rom.begin(),rom.end(),c.mem.begin()+0x8000);
 std::copy(mask.begin(),mask.end(),c.mem.begin()+0x2000);
 f0::VerifiedDigests pinned{f0::rom_sha,f0::mask_sha,f0::core_sha,f0::board_sha};
 // This test intentionally receives only the independent Python launcher's pinned fixture files.
 // A production launcher supplies independently computed digests, never literals as trust.
 f0::Probe observer(c,pinned);
 need(observer.armed(),"RIGHT_PROFILE");
 f0::Probe badmask(c,{pinned.rom,"other",pinned.core,pinned.board});
 f0::Probe badrom(c,{"other",pinned.mask,pinned.core,pinned.board});
 need(!badmask.armed()&&!badrom.armed(),"REJECT_WRONG_FULL_PROFILE");
 c.device_reset();c.echo=false;c.mux_enabled=false;c.uart_factor=16;
 std::size_t k=0;std::function<void(mcs96_device&)> feed=[&](mcs96_device& d){
  while(k<s.size()&&s[k].t<=d.cycles)apply(d,s[k++]);
 };
 c.inject=[](mcs96_device& d,void* p){(*static_cast<std::function<void(mcs96_device&)>*>(p))(d);};
 c.context=&feed;feed(c);
 u64 n=0,retired=0;
 for(;c.cycles<18470019&&n<1800000;++n){
   f0::Before b=observe?observer.observe_before(c,n):f0::Before{};
   step(c);
   if(observe){
    f0::Call v;
    if(observer.observe_after(b,c,v)){++retired;emit(v);}
   }
   if(c.board.enabled)c.board.advance(c.cycles);
   need(!(c.resets||c.wd_resets||c.capture_drops||c.overwritten||c.overruns||c.collisions),"MODEL_FAULT");
 }
 need(k==s.size() && c.cycles>=18470019 && n<1800000,"TERMINAL");
 need(std::equal(rom.begin(),rom.end(),c.mem.begin()+0x8000) &&
      std::equal(mask.begin(),mask.end(),c.mem.begin()+0x2000),"STOCK_UNCHANGED");
 std::cout<<"END,"<<observe<<','<<c.cycles<<','<<n<<','<<k<<','<<c.PC<<','<<c.PPC<<','<<c.output.size()
          <<','<<retired<<','<<observer.rejected()<<','<<observer.interrupted_steps()<<'\n';
 return std::make_tuple(c.cycles,n,k,c.PC,c.PPC,c.output,c.resets,c.wd_resets,c.capture_drops,
                        c.overwritten,c.overruns,c.collisions);
}
int main() try {
 const auto rom=exact("7951.bin",32768),mask=exact("mask.bin",8192);
 const auto s=fixture();
 const auto a=run(false,rom,mask,s),b=run(true,rom,mask,s);
 need(a==b,"UNCHANGED_MODEL_TERMINAL_AND_OUT");
 return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 4;}
