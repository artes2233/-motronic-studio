// Adapted from MAME MCS96, BSD-3-Clause, Olivier Galibert, R. Belmont.
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <algorithm>
#include <stdexcept>
#include <array>
#include <vector>
#include <string>
#include <cassert>
using u8=uint8_t; using u16=uint16_t; using u32=uint32_t; using u64=uint64_t; using s64=int64_t;
#define BIT(x,n) (((x)>>(n))&1)
class mcs96_device { public:
std::array<u8,65536> mem{}; unsigned long long cycles=0; unsigned mirror=0x1fff; int inst_state=0x200; u16 PC=0x2080,PPC=0,PSW=0,OP1=0; u8 OP2=0,OP3=0,OPI=0,pending_irq=0, pending1=0, mask1=0, wsr=0; u32 TMP=0; bool irq_requested=false,m_long_index=false;
enum {STATE_FETCH=0x200,STATE_FETCH_NOIRQ=0x201,F_ST=0x100,F_I=0x200,F_C=0x800,F_VT=0x1000,F_V=0x2000,F_N=0x4000,F_Z=0x8000};
u8 status=0,rx=0,con=0; u16 baud=0; bool high=false,echo=true,busy=false; u8 tx=0; u64 deadline=0; std::vector<u8> output; unsigned collisions=0,overruns=0;
unsigned resets=0;u16 reset_pc=0;unsigned uart_factor=16; bool extra_hsi=false; u8 extra_tags=0;
unsigned delayed_tags=0; unsigned long long bus_accesses=0;
#include "board.inc"
std::array<int,256> input_bus{}; // value + 1, zero for legacy readback
void (*observer)(u64,u16,u16,u8,bool)=nullptr;
 
void receive(u8 v){if(!(con&8))return;if(status&0x40){overruns++;status|=4;}rx=v;status|=0x40;pending1|=2;pending_irq|=64;check_irq();}
u16 t2cap=0; bool cap_level=false; void capture_t2(bool level){if(level&&!cap_level){t2cap=external_t2?t2count:u16((cycles-timer2_base)/t2div);pending1|=8;check_irq();}cap_level=level;} u8 ioc2=0; bool t2down=false; unsigned t2div=16; bool external_t2=true; u16 t2count=0; bool t2clk_level=false; u64 timer2_base=0, adc_deadline=0; u16 adc_result=0; std::array<u16,8> analog{};
struct Cam {u8 cmd; u16 time; u64 at; unsigned slot=0;}; std::vector<Cam> cam; bool holding_valid=false; Cam holding{}; u8 hcmd=0, ios0=0, ios1=0, ios2=0, ioc0=0,ioc1=0, hsi=0, adcmd=0; u64 last_tick=0; unsigned watchdog_writes=0; bool wd_armed=false,wd_first=false; u64 wd_deadline=0,timer1_base=0; unsigned wd_resets=0; u8 pwm=0,hsi_mode=0;
struct Capture {u16 time; u8 tags;}; std::vector<Capture> captures; unsigned capture_drops=0; bool hsi_valid=false; Capture hsi_hold{}; u64 hsi_due=0; bool hsi_threshold=false,hsi_four=false;
void hsi_irq(){bool threshold=captures.size()>=6;if(threshold&&!hsi_threshold){pending1|=64;if(ioc1&128)pending_irq|=4;}bool four=captures.size()>=4;if(four&&!hsi_four)pending1|=4;hsi_four=four;hsi_threshold=threshold;check_irq();}
void hsi_service(){if(!hsi_valid&&!captures.empty()&&cycles>=hsi_due){hsi_hold=captures.front();captures.erase(captures.begin());hsi_valid=true;
if(extra_hsi){captures.push_back({t1,extra_tags});delayed_tags++;extra_hsi=false;extra_tags=0;}if(!(ioc1&128))pending_irq|=4;hsi_irq();check_irq();}} std::array<unsigned,4> hsi_div{};
void capture(unsigned pin,bool state){unsigned mask=2u<<(pin*2);if(state==bool(hsi&mask))return; unsigned mode=(hsi_mode>>(2*pin))&3; if(!(ioc0&(1u<<(2*pin))))return; if(mode==0){if(!state)return; if(++hsi_div[pin]<8)return; hsi_div[pin]=0;} else if((mode==1&&!state)||(mode==2&&state))return; if((seen_pin&(1u<<pin))&&cycles-pin_time[pin]<18){++short_hsi;return;}
seen_pin|=1u<<pin;pin_time[pin]=cycles;u16 t=t1; if(!captures.empty() && captures.back().time==t){captures.back().tags|=1u<<(2*pin);return;} if(captures.size()==7){
if(hsi_valid&&!extra_hsi){extra_hsi=true;extra_tags=u8(1u<<(2*pin));}else capture_drops++;
return;} if(captures.empty()&&!hsi_valid)hsi_due=cycles+16;captures.push_back({t,u8(1u<<(2*pin))});hsi_irq();}
// VM56: 1 state = 2 oscillator clocks. Slot order and simultaneous priorities
// are model choices, not measurements. Compare the coming value, act on increment.
u64 scan_at=2, next_t1=16, reset_due=0, last_edge=0, busy_at=0;
unsigned scan_slot=0, overwritten=0, short_edges=0, short_hsi=0;
bool edge_seen=false,reset_pin=false,tx_wait=false,ti_raised=false;
u8 tx_latch=0;u16 last_hso=0,t1=0,adc_sample=0;
u64 ti_at=0;
std::array<u64,4> pin_time{};
u8 seen_pin=0;
void cold(){
 scan_at=cycles+2;next_t1=cycles+16;scan_slot=0;t1=0;reset_due=busy_at=0;
 edge_seen=false;seen_pin=0;last_hso=0;tx_wait=ti_raised=false;
}
void commit(u16 t){
 last_hso=t;if(holding_valid)overwritten++;
 holding={hcmd,t,0,0};holding_valid=true;
}
void reset_t2(){reset_due=next_t1;}
void start_adc(){
 adc_sample=((analog[adcmd&7]&1023)<<6)|(adcmd&7);
 busy_at=cycles+16;adc_deadline=cycles+((ioc2&16)?182:316);
}
void promote(unsigned slot){
 if(!holding_valid)return;
 holding.slot=slot;cam.push_back(holding);holding_valid=false;
}
void scan(){
 unsigned slot=scan_slot;scan_slot=(slot+1)&7;
 for(auto &e:cam)if(e.slot==slot){
  u16 next=(e.cmd&64)?u16(t2count+(((ioc2&2)&&t2down)?-1:1)):u16(t1+1);
  e.at=(e.time==next);return;
 }
 promote(slot);
}
void fire(bool second,u16 value){
 unsigned set=0,clear=0;
 for(size_t i=0;i<cam.size();){
  auto &e=cam[i];
  if(bool(e.cmd&64)!=second){++i;continue;}
  bool hit=e.at&&e.time==value;e.at=0;
  if(!hit){++i;continue;}
  u8 cmd=e.cmd;unsigned a=cmd&15;
  if((ioc2&64)&&(cmd&128))++i;else cam.erase(cam.begin()+i);
  if(a<8){
   unsigned mask=a<6?1u<<a:a==6?3:12;
   if(cmd&32)set|=mask;else clear|=mask;
  }else if(a<=11)ios1|=1u<<(a&3);
  else if(a==14){ios2|=64;reset_t2();}
  else if(a==15){ios2|=128;start_adc();}
  if(cmd&16)pending_irq|=a>=8?32:8;
 }
 unsigned changed=set^clear;
 ios2|=changed;ios0=(ios0&~changed)|(set&~clear);
}
void t2edge(){
 if(edge_seen&&cycles-last_edge<((ioc2&1)?2u:16u)){++short_edges;return;}
 edge_seen=true;last_edge=cycles;
 u16 old=t2count;t2count+=((ioc2&2)&&t2down)?-1:1;
 if(((old^t2count)&0x8000)&&((ioc2&32)?(old==0x7fff||t2count==0x7fff):(old==0xffff||t2count==0xffff))){
  ios1|=16;pending1|=16;if(ioc1&8)pending_irq|=1;
 }
 fire(true,t2count);check_irq();
}
void t2clk(bool state){if(state!=t2clk_level&&!(ioc0&128))t2edge();t2clk_level=state;}
void t2rst(bool state){if(state&&!reset_pin&&(ioc0&40)==8)reset_t2();reset_pin=state;}
void hsi_pin(unsigned pin,bool state){
 assert(pin<4);hsi_service();capture(pin,state);
 if(pin==1&&(ioc0&128)&&state!=bool(hsi&8))t2edge();
 if(pin==0&&state&&!(hsi&2)){if(ioc1&2)pending_irq|=16;if((ioc0&40)==40)reset_t2();}
 unsigned mask=2u<<(pin*2);hsi=state?hsi|mask:hsi&~mask;check_irq();
}
void hsi0(bool state){hsi_pin(0,state);}
void start_tx(u8 v){
 tx=v;busy=true;ti_raised=false;
 auto bit=u64((baud&32767)+1)*((con&3)?uart_factor:2);
 auto bits=(con&3)==0?8:(con&3)==1?10:11;
 deadline=cycles+bits*bit;ti_at=(con&3)?deadline-bit:deadline;
}
void (*inject)(mcs96_device&,void*)=nullptr;void *context=nullptr;
void events(){
 const auto end=cycles;
 while(scan_at<=end){
  cycles=scan_at;scan_at+=2;
  if(holding_valid||!cam.empty())scan();else scan_slot=(scan_slot+1)&7;
  if(cycles==next_t1){
   next_t1+=16;
   if(++t1==0){ios1|=32;if(ioc1&4)pending_irq|=1;}
   bool reset=reset_due&&cycles>=reset_due;
   fire(false,t1);
   if(reset||reset_due==cycles){if(reset_due==cycles)reset_due=0;t2count=0;timer2_base=cycles;fire(true,0);}
  }
  if(inject)inject(*this,context);
  if(busy_at&&cycles>=busy_at){busy_at=0;adc_result|=8;}
  if(adc_deadline&&cycles>=adc_deadline){adc_deadline=0;adc_result=adc_sample;pending_irq|=2;}
  if(!hsi_valid&&!captures.empty()&&cycles>=hsi_due)hsi_service();
  if(busy&&!ti_raised&&cycles>=ti_at){ti_raised=true;status|=32;pending1|=1;pending_irq|=64;}
  if(busy&&cycles>=deadline){
   busy=false;output.push_back(tx);if(echo&&(con&8))receive(tx);
   if(tx_wait){tx_wait=false;start_tx(tx_latch);}
  }
 }
 cycles=end;last_tick=end;check_irq();
}
void device_reset(){cold();PC=PPC=0x2080;PSW=0;pending_irq=0;wd_armed=wd_first=false;wd_deadline=0;timer1_base=cycles;hsi_mode=255;hsi_div.fill(0);extra_hsi=false;extra_tags=0;captures.clear();hsi_valid=false;hsi_due=0;hsi_threshold=hsi_four=false;pending1=mask1=wsr=0;rx=0;irq_requested=false;inst_state=STATE_FETCH;cam.clear();holding_valid=false;hcmd=0;pwm=0;ioc2=0;t2cap=0;cap_level=false;t2down=false;t2count=0;timer2_base=cycles;ios0=ios1=ios2=0;ioc0=0;ioc1=0x21;adc_result=0x7ff0;adc_deadline=0;con &= 0x17;status &= 0x80;high=false;busy=false;last_tick=cycles;}
void tick(){if(wd_armed && cycles>=wd_deadline){wd_resets++;device_reset();return;}events();}
u8 any_r8(u16 a){
 if(board.enabled && a==15 && wsr==0){
  board.advance(cycles);
  return (mem[a]&~64)|(board.high?64:0);
 }

if(a>=0x6000&&a<0x6100){auto v=input_bus[a-0x6000];u8 value=v?v-1:board.enabled&&a==0x6040?board.in0:board.enabled&&a==0x6041?board.in1:mem[a];bus_accesses++;if(observer)observer(cycles,PPC,a,value,false);return value;}if(a<=1)return 0;if(wsr==15||wsr==14){if(a==12||a==13)return t2cap>>(8*(a&1));}if(wsr==15){switch(a){case 2:return adcmd;case 4:return last_hso;case 5:return last_hso>>8;case 10:return wd_armed?u8((65536-(wd_deadline-cycles)/2)>>8):0;case 14:case 15:return 255;case 3:return hsi_mode;case 6:return hcmd;case 7:return tx;case 11:return ioc2|128;case 0x11:return con;case 0x15:return ioc0|2;case 0x16:return ioc1;case 0x17:return pwm;}}if(a==6){hsi_service();return hsi|(hsi_valid?hsi_hold.tags:0); }if(a==0x17){u8 v=ios2;ios2=0;return v;}if(a==0x15)return (ios0&63)|((cam.size()==8||holding_valid)?64:0)|(holding_valid?128:0);if(a==0x16){hsi_service();u8 v=(ios1&63)|(captures.size()>=6?64:0)|(hsi_valid?128:0);ios1&=0xc0;return v;}if(a==0x14)return wsr;if(a==0x12)return pending1;if(a==0x13)return mask1;if(a==8)return PSW; if(a==9)return pending_irq; if(a==2||a==3)return adc_result>>(8*(a-2)); if(a==4||a==5)return any_r16(4)>>(8*(a&1));if(a==10||a==11)return t1>>(8*(a&1));if(a>=12&&a<=13){u16 t=(cycles-(a>=12?timer2_base:timer1_base))/(a>=12?t2div:16);if(external_t2 && a>=12)t=t2count;return t>>(8*(a&1));}if(a==0x11){u8 v=(status&~8)|(busy?0:8);status&=0x80;return v;}if(a==7)return rx;if(a>=0x4000 && a<0x6000)a=0x4000+((a-0x4000)&mirror);return a==0?0:mem[a];} u16 any_r16(u16 a){a &= 0xfffe; if(a==4){if(wsr==15)return last_hso;hsi_service();if(!hsi_valid)return 0;auto t=hsi_hold.time;hsi_valid=false;hsi_due=cycles+16;return t;} u8 lo=any_r8(a);u8 hi=any_r8(a+1);return lo|(hi<<8);} void any_w8(u16 a,u8 v){
if(a>=0x6000&&a<0x6100){if(board.enabled)board.write(cycles,a,v);bus_accesses++;if(observer)observer(cycles,PPC,a,v,true);}if(a<=1)return;if((wsr==15||wsr==14)&&(a==12||a==13)){unsigned shift=8*(a&1);t2cap=(t2cap&~(255u<<shift))|(unsigned(v)<<shift);return;}if(wsr==15){switch(a){
 case 2:adc_result=(adc_result&0xff00)|v;return;
 case 3:adc_result=(adc_result&255)|(v<<8);return;
 case 4:case 5:{unsigned k=(a&1)*8;hsi_hold.time=(hsi_hold.time&~(255u<<k))|(unsigned(v)<<k);hsi_valid=true;return;}
 case 6:hsi_hold.tags=v&85;return;
 case 7:rx=v;return;
 case 10:case 11:{unsigned k=(a&1)*8;t1=(t1&~(255u<<k))|(unsigned(v)<<k);return;}
 case 14:case 15:return;
 case 17:status=v;return;
 case 21:ios0=v&63;return;
 case 22:ios1=v&63;return;
 case 23:ios2=v;ios0=(ios0&0xc0)|(v&63);return;}}
 if(a==12||a==13){unsigned k=(a&1)*8;t2count=(t2count&~(255u<<k))|(unsigned(v)<<k);return;}
 if(a==11){ioc2=v&127;if(v&128){cam.clear();holding_valid=false;}return;}if(a==3){hsi_mode=v;hsi_div.fill(0);return;}if(a==0x17){if(wsr==15)ios2=v;else pwm=v;return;}if(a==6){hcmd=v;return;}if(a==0x15){ioc0=v&0xfd;if(v&2)reset_t2();return;}if(a==0x16){ioc1=v;return;}if(a==10){watchdog_writes++;if(wd_first && v==0xe1){wd_armed=true;wd_deadline=cycles+65536ull*2;}wd_first=(v==0x1e);return;}if(a==0x14){wsr=v;return;}if(a==0x12){pending1=v;check_irq();return;}if(a==0x13){mask1=v;check_irq();return;}if(a==8){PSW=(PSW&0xff00)|v;check_irq();return;}if(a==9){pending_irq=v;check_irq();return;}if(a==2){adcmd=v&15;if(v&8)start_adc();return;}if(a==0x0e){baud=high?((baud&255)|(v<<8)):((baud&0xff00)|v);high=!high;return;}if(a==0x11){u8 old=con&3;con=v&31;if((con&3)!=old)busy=tx_wait=false;return;}if(a==7){if(!busy)start_tx(v);else{if(tx_wait)collisions++;tx_wait=true;tx_latch=v;}return;}if(a>=0x4000 && a<0x6000)a=0x4000+((a-0x4000)&mirror);if(a && (a<0x2000 || (a>=0x4000 && a<0x8000))) mem[a]=v;} void any_w16(u16 a,u16 v){a &= 0xfffe;if(a==4&&wsr!=15){commit(v);return;}any_w8(a,v);any_w8(a+1,v>>8);} u8 reg_r8(u8 a){return any_r8(a);} u16 reg_r16(u8 a){return any_r16(a);} void reg_w8(u8 a,u8 v){any_w8(a,v);} void reg_w16(u8 a,u16 v){any_w16(a,v);} u8 read_pc(){return mem[PC++];} void next(int c){cycles+=c*2;inst_state=STATE_FETCH;} void next_noirq(int c){cycles+=c*2;inst_state=STATE_FETCH_NOIRQ;} void check_irq(){irq_requested=(pending1&128)||((PSW & F_I)&&((PSW & pending_irq)||(pending1&mask1&127)));} void standard_irq_callback(int,u16){} bool debugger_enabled(){return false;} void debugger_instruction_hook(u16){}
enum class shift_type {LOGICAL_RIGHT,LEFT,ARITHMETIC_RIGHT};
uint8_t do_addb(uint8_t v1, uint8_t v2);
uint16_t do_add(uint16_t v1, uint16_t v2);
uint8_t do_subb(uint8_t v1, uint8_t v2);
uint16_t do_sub(uint16_t v1, uint16_t v2);
uint8_t do_addcb(uint8_t v1, uint8_t v2);
uint16_t do_addc(uint16_t v1, uint16_t v2);
uint8_t do_subcb(uint8_t v1, uint8_t v2);
uint16_t do_subc(uint16_t v1, uint16_t v2);
void set_nz8(uint8_t v);
void set_nz16(uint16_t v);
u32 shift(u32 value, unsigned width, unsigned count, shift_type kind);
void skip_immed_1b_full();
void clr_direct_1w_full();
void not_direct_1w_full();
void neg_direct_1w_full();
void xch_direct_2w_full();
void dec_direct_1w_full();
void ext_direct_1w_full();
void inc_direct_1w_full();
void shr_immed_or_reg_2w_full();
void shl_immed_or_reg_2w_full();
void shra_immed_or_reg_2w_full();
void shrl_immed_or_reg_2w_full();
void shll_immed_or_reg_2w_full();
void shral_immed_or_reg_2w_full();
void norml_direct_2e_full();
void clrb_direct_1b_full();
void notb_direct_1b_full();
void negb_direct_1b_full();
void xchb_direct_2b_full();
void decb_direct_1b_full();
void extb_direct_1b_full();
void incb_direct_1b_full();
void shrb_immed_or_reg_2b_full();
void shlb_immed_or_reg_2b_full();
void shrab_immed_or_reg_2b_full();
void sjmp_rel11_full();
void scall_rel11_full();
void jbc_brrel8_full();
void jbs_brrel8_full();
void and_direct_3w_full();
void and_immed_3w_full();
void and_indirect_3w_full();
void and_indexed_3w_full();
void add_direct_3w_full();
void add_immed_3w_full();
void add_indirect_3w_full();
void add_indexed_3w_full();
void sub_direct_3w_full();
void sub_immed_3w_full();
void sub_indirect_3w_full();
void sub_indexed_3w_full();
void mulu_direct_3w_full();
void mulu_immed_3w_full();
void mulu_indirect_3w_full();
void mulu_indexed_3w_full();
void mul_direct_3w_full();
void mul_immed_3w_full();
void mul_indirect_3w_full();
void mul_indexed_3w_full();
void andb_direct_3b_full();
void andb_immed_3b_full();
void andb_indirect_3b_full();
void andb_indexed_3b_full();
void addb_direct_3b_full();
void addb_immed_3b_full();
void addb_indirect_3b_full();
void addb_indexed_3b_full();
void subb_direct_3b_full();
void subb_immed_3b_full();
void subb_indirect_3b_full();
void subb_indexed_3b_full();
void mulub_direct_3e_full();
void mulub_immed_3e_full();
void mulub_indirect_3e_full();
void mulub_indexed_3e_full();
void mulb_direct_3e_full();
void mulb_immed_3e_full();
void mulb_indirect_3e_full();
void mulb_indexed_3e_full();
void and_direct_2w_full();
void and_immed_2w_full();
void and_indirect_2w_full();
void and_indexed_2w_full();
void add_direct_2w_full();
void add_immed_2w_full();
void add_indirect_2w_full();
void add_indexed_2w_full();
void sub_direct_2w_full();
void sub_immed_2w_full();
void sub_indirect_2w_full();
void sub_indexed_2w_full();
void mulu_direct_2w_full();
void mulu_immed_2w_full();
void mulu_indirect_2w_full();
void mulu_indexed_2w_full();
void mul_direct_2w_full();
void mul_immed_2w_full();
void mul_indirect_2w_full();
void mul_indexed_2w_full();
void andb_direct_2b_full();
void andb_immed_2b_full();
void andb_indirect_2b_full();
void andb_indexed_2b_full();
void addb_direct_2b_full();
void addb_immed_2b_full();
void addb_indirect_2b_full();
void addb_indexed_2b_full();
void subb_direct_2b_full();
void subb_immed_2b_full();
void subb_indirect_2b_full();
void subb_indexed_2b_full();
void mulub_direct_2b_full();
void mulub_immed_2b_full();
void mulub_indirect_2b_full();
void mulub_indexed_2b_full();
void mulb_direct_2b_full();
void mulb_immed_2b_full();
void mulb_indirect_2b_full();
void mulb_indexed_2b_full();
void or_direct_2w_full();
void or_immed_2w_full();
void or_indirect_2w_full();
void or_indexed_2w_full();
void xor_direct_2w_full();
void xor_immed_2w_full();
void xor_indirect_2w_full();
void xor_indexed_2w_full();
void cmp_direct_2w_full();
void cmp_immed_2w_full();
void cmp_indirect_2w_full();
void cmp_indexed_2w_full();
void divu_direct_2w_full();
void divu_immed_2w_full();
void divu_indirect_2w_full();
void divu_indexed_2w_full();
void div_direct_2w_full();
void div_immed_2w_full();
void div_indirect_2w_full();
void div_indexed_2w_full();
void orb_direct_2b_full();
void orb_immed_2b_full();
void orb_indirect_2b_full();
void orb_indexed_2b_full();
void xorb_direct_2b_full();
void xorb_immed_2b_full();
void xorb_indirect_2b_full();
void xorb_indexed_2b_full();
void cmpb_direct_2b_full();
void cmpb_immed_2b_full();
void cmpb_indirect_2b_full();
void cmpb_indexed_2b_full();
void divub_direct_2e_full();
void divub_immed_2e_full();
void divub_indirect_2w_full();
void divub_indexed_2w_full();
void divb_direct_2e_full();
void divb_immed_2e_full();
void divb_indirect_2w_full();
void divb_indexed_2w_full();
void ld_direct_2w_full();
void ld_immed_2w_full();
void ld_indirect_2w_full();
void ld_indexed_2w_full();
void addc_direct_2w_full();
void addc_immed_2w_full();
void addc_indirect_2w_full();
void addc_indexed_2w_full();
void subc_direct_2w_full();
void subc_immed_2w_full();
void subc_indirect_2w_full();
void subc_indexed_2w_full();
void ldbze_direct_2e_full();
void ldbze_immed_2e_full();
void ldbze_indirect_2w_full();
void ldbze_indexed_2w_full();
void ldb_direct_2b_full();
void ldb_immed_2b_full();
void ldb_indirect_2b_full();
void ldb_indexed_2b_full();
void addcb_direct_2b_full();
void addcb_immed_2b_full();
void addcb_indirect_2b_full();
void addcb_indexed_2b_full();
void subcb_direct_2b_full();
void subcb_immed_2b_full();
void subcb_indirect_2b_full();
void subcb_indexed_2b_full();
void ldbse_direct_2e_full();
void ldbse_immed_2e_full();
void ldbse_indirect_2w_full();
void ldbse_indexed_2w_full();
void st_direct_2w_full();
void st_indirect_2w_full();
void st_indexed_2w_full();
void stb_direct_2b_full();
void stb_indirect_2b_full();
void stb_indexed_2b_full();
void push_direct_1w_full();
void push_immed_1w_full();
void push_indirect_1w_full();
void push_indexed_1w_full();
void pop_direct_1w_full();
void pop_indirect_1w_full();
void pop_indexed_1w_full();
void jnst_rel8_full();
void jnh_rel8_full();
void jgt_rel8_full();
void jnc_rel8_full();
void jnvt_rel8_full();
void jnv_rel8_full();
void jge_rel8_full();
void jne_rel8_full();
void jst_rel8_full();
void jh_rel8_full();
void jle_rel8_full();
void jc_rel8_full();
void jvt_rel8_full();
void jv_rel8_full();
void jlt_rel8_full();
void je_rel8_full();
void djnz_rrel8_full();
void br_indirect_1n_full();
void ljmp_rel16_full();
void lcall_rel16_full();
void ret_none_full();
void pusha_none_full(); void popa_none_full();
void pushf_none_full();
void popf_none_full();
void trap_none_full();
void clrc_none_full();
void setc_none_full();
void di_none_full();
void ei_none_full();
void clrvt_none_full();
void nop_none_full();
void rst_none_full();
void fetch_full();
void fetch_noirq_full();
void do_exec_full();
};
uint8_t mcs96_device::do_addb(uint8_t v1, uint8_t v2)
{
	uint16_t sum = v1+v2;
	PSW &= ~(F_Z|F_N|F_C|F_V);
	if(!uint8_t(sum))
		PSW |= F_Z;
	else if(int8_t(sum) < 0)
		PSW |= F_N;
	if(~(v1^v2) & (v1^sum) & 0x80) {
		PSW |= F_V|F_VT;
		PSW ^= F_N;
	}
	if(sum & 0xff00)
		PSW |= F_C;
	return sum;
}

uint16_t mcs96_device::do_add(uint16_t v1, uint16_t v2)
{
	uint32_t sum = v1+v2;
	PSW &= ~(F_Z|F_N|F_C|F_V);
	if(!uint16_t(sum))
		PSW |= F_Z;
	else if(int16_t(sum) < 0)
		PSW |= F_N;
	if(~(v1^v2) & (v1^sum) & 0x8000) {
		PSW |= F_V|F_VT;
		PSW ^= F_N;
	}
	if(sum & 0xffff0000)
		PSW |= F_C;
	return sum;
}

uint8_t mcs96_device::do_subb(uint8_t v1, uint8_t v2)
{
	uint16_t diff = v1 - v2;
	PSW &= ~(F_N|F_V|F_Z|F_C);
	if(!uint8_t(diff))
		PSW |= F_Z;
	else if(int8_t(diff) < 0)
		PSW |= F_N;
	if((v1^v2) & (v1^diff) & 0x80) {
		PSW |= F_V|F_VT;
		PSW ^= F_N;
	}
	if(!(diff & 0xff00))
		PSW |= F_C;
	return diff;
}

uint16_t mcs96_device::do_sub(uint16_t v1, uint16_t v2)
{
	uint32_t diff = v1 - v2;
	PSW &= ~(F_N|F_V|F_Z|F_C);
	if(!uint16_t(diff))
		PSW |= F_Z;
	else if(int16_t(diff) < 0)
		PSW |= F_N;
	if((v1^v2) & (v1^diff) & 0x8000) {
		PSW |= F_V|F_VT;
		PSW ^= F_N;
	}
	if(!(diff & 0xffff0000))
		PSW |= F_C;
	return diff;
}

uint8_t mcs96_device::do_addcb(uint8_t v1, uint8_t v2)
{
	uint16_t sum = v1+v2+(PSW & F_C ? 1 : 0);
	PSW &= ~(F_Z|F_N|F_C|F_V);
	if(!uint8_t(sum))
		PSW |= F_Z;
	else if(int8_t(sum) < 0)
		PSW |= F_N;
	if(~(v1^v2) & (v1^sum) & 0x80) {
		PSW |= F_V|F_VT;
		PSW ^= F_N;
	}
	if(sum & 0xff00)
		PSW |= F_C;
	return sum;
}

uint16_t mcs96_device::do_addc(uint16_t v1, uint16_t v2)
{
	uint32_t sum = v1+v2+(PSW & F_C ? 1 : 0);
	PSW &= ~(F_Z|F_N|F_C|F_V);
	if(!uint16_t(sum))
		PSW |= F_Z;
	else if(int16_t(sum) < 0)
		PSW |= F_N;
	if(~(v1^v2) & (v1^sum) & 0x8000) {
		PSW |= F_V|F_VT;
		PSW ^= F_N;
	}
	if(sum & 0xffff0000)
		PSW |= F_C;
	return sum;
}

uint8_t mcs96_device::do_subcb(uint8_t v1, uint8_t v2)
{
	uint16_t diff = v1 - v2 - (PSW & F_C ? 0 : 1);
	PSW &= ~(F_N|F_V|F_Z|F_C);
	if(!uint8_t(diff))
		PSW |= F_Z;
	else if(int8_t(diff) < 0)
		PSW |= F_N;
	if((v1^v2) & (v1^diff) & 0x80) {
		PSW |= F_V|F_VT;
		PSW ^= F_N;
	}
	if(!(diff & 0xff00))
		PSW |= F_C;
	return diff;
}

uint16_t mcs96_device::do_subc(uint16_t v1, uint16_t v2)
{
	uint32_t diff = v1 - v2 - (PSW & F_C ? 0 : 1);
	PSW &= ~(F_N|F_V|F_Z|F_C);
	if(!uint16_t(diff))
		PSW |= F_Z;
	else if(int16_t(diff) < 0)
		PSW |= F_N;
	if((v1^v2) & (v1^diff) & 0x8000) {
		PSW |= F_V|F_VT;
		PSW ^= F_N;
	}
	if(!(diff & 0xffff0000))
		PSW |= F_C;
	return diff;
}

void mcs96_device::set_nz8(uint8_t v)
{
	PSW &= ~(F_N|F_V|F_Z|F_C);
	if(!v)
		PSW |= F_Z;
	else if(int8_t(v) < 0)
		PSW |= F_N;
}

void mcs96_device::set_nz16(uint16_t v)
{
	PSW &= ~(F_N|F_V|F_Z|F_C);
	if(!v)
		PSW |= F_Z;
	else if(int16_t(v) < 0)
		PSW |= F_N;
}

// Shift counts come from an immediate nibble or a register's low five bits.
// Avoid host shifts by the word width and retain sticky/overflow behavior.
u32 mcs96_device::shift(u32 value, unsigned width, unsigned count, shift_type kind)
{
	const u32 sign = u32(1) << (width - 1);
	const u32 mask = u32((u64(1) << width) - 1);
	PSW &= ~(F_Z | F_N | F_C | F_V | F_ST);
	if(kind == shift_type::LEFT) {
		if(count && count <= width && BIT(value, width - count))
			PSW |= F_C;
		if(count) {
			const u32 top = count >= width ? value : value >> (width - count - 1);
			const u32 ones = count >= width ? mask : u32((u64(1) << (count + 1)) - 1);
			if(count >= width ? value != 0 : top != 0 && top != ones)
				PSW |= F_V | F_VT;
		}
		value = count >= width ? 0 : (value << count) & mask;
	} else {
		if(count >= 2 && (value & u32((u64(1) << std::min(count - 1, width)) - 1)))
			PSW |= F_ST;
		if(count && count <= width && BIT(value, count - 1))
			PSW |= F_C;
		if(kind == shift_type::ARITHMETIC_RIGHT && (value & sign)) {
			if(count > width)
				PSW |= F_C;
			value = count >= width ? mask : u32((s64(value) - (s64(1) << width)) >> count) & mask;
		} else
			value = count >= width ? 0 : value >> count;
	}
	if(!value)
		PSW |= F_Z;
	else if(value & sign)
		PSW |= F_N;
	return value;
}

void mcs96_device::skip_immed_1b_full()
{
	OP1 = read_pc();
	next(4);
}

void mcs96_device::clr_direct_1w_full()
{
	OP1 = read_pc();
	set_nz16(0);
	reg_w16(OP1, 0x0000);
	next(4);
}

void mcs96_device::not_direct_1w_full()
{
	OP1 = read_pc();
	TMP = ~reg_r16(OP1);
	set_nz16(TMP);
	reg_w16(OP1, TMP);
	next(4);
}

void mcs96_device::neg_direct_1w_full()
{
	OP1 = read_pc();
	TMP = reg_r16(OP1);
	reg_w16(OP1, do_sub(0, TMP));
	next(4);
}

void mcs96_device::xch_direct_2w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
 auto a=reg_r16(OP1), b=reg_r16(OP2); reg_w16(OP1,b); reg_w16(OP2,a); next(5);
}

void mcs96_device::dec_direct_1w_full()
{
	OP1 = read_pc();
	TMP = reg_r16(OP1);
	reg_w16(OP1, do_sub(TMP, 1));
	next(4);
}

void mcs96_device::ext_direct_1w_full()
{
	OP1 = read_pc();
	OP1 &= 0xfc;
	TMP = int16_t(reg_r16(OP1));
	set_nz16(TMP);
	reg_w16(OP1+2, TMP >> 16);
	next(4);
}

void mcs96_device::inc_direct_1w_full()
{
	OP1 = read_pc();
	TMP = reg_r16(OP1);
	reg_w16(OP1, do_add(TMP, 1));
	next(4);
}

void mcs96_device::shr_immed_or_reg_2w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	if(OP1 >= 0x10) {
		OP1 = reg_r8(OP1) & 0x1f;
	}
	TMP = reg_r16(OP2);
	TMP = shift(TMP, 16, OP1, shift_type::LOGICAL_RIGHT);
	reg_w16(OP2, TMP);
	next(OP1 ? 7+OP1 : 8);
}

void mcs96_device::shl_immed_or_reg_2w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	if(OP1 >= 0x10) {
		OP1 = reg_r8(OP1) & 0x1f;
	}
	TMP = reg_r16(OP2);
	TMP = shift(TMP, 16, OP1, shift_type::LEFT);
	reg_w16(OP2, TMP);
	next(OP1 ? 7+OP1 : 8);
}

void mcs96_device::shra_immed_or_reg_2w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	if(OP1 >= 0x10) {
		OP1 = reg_r8(OP1) & 0x1f;
	}
	TMP = reg_r16(OP2);
	TMP = shift(TMP, 16, OP1, shift_type::ARITHMETIC_RIGHT);
	reg_w16(OP2, TMP);
	next(OP1 ? 7+OP1 : 8);
}

void mcs96_device::shrl_immed_or_reg_2w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	if(OP1 >= 0x10) {
		OP1 = reg_r8(OP1) & 0x1f;
	}
	OP2 &= 0xfc;
	TMP = reg_r16(OP2);
	TMP |= uint32_t(reg_r16(OP2+2)) << 16;
	TMP = shift(TMP, 32, OP1, shift_type::LOGICAL_RIGHT);
	reg_w16(OP2, TMP);
	reg_w16(OP2+2, TMP >> 16);
	next(OP1 ? 7+OP1 : 8);
}

void mcs96_device::shll_immed_or_reg_2w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	if(OP1 >= 0x10) {
		OP1 = reg_r8(OP1) & 0x1f;
	}
	OP2 &= 0xfc;
	TMP = reg_r16(OP2);
	TMP |= uint32_t(reg_r16(OP2+2)) << 16;
	TMP = shift(TMP, 32, OP1, shift_type::LEFT);
	reg_w16(OP2, TMP);
	reg_w16(OP2+2, TMP >> 16);
	next(OP1 ? 7+OP1 : 8);
}

void mcs96_device::shral_immed_or_reg_2w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	if(OP1 >= 0x10) {
		OP1 = reg_r8(OP1) & 0x1f;
	}
	OP2 &= 0xfc;
	TMP = reg_r16(OP2);
	TMP |= uint32_t(reg_r16(OP2+2)) << 16;
	TMP = shift(TMP, 32, OP1, shift_type::ARITHMETIC_RIGHT);
	reg_w16(OP2, TMP);
	reg_w16(OP2+2, TMP >> 16);
	next(OP1 ? 7+OP1 : 8);
}

void mcs96_device::norml_direct_2e_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	OP2 &= 0xfc;
	TMP = reg_r16(OP2);
	TMP |= uint32_t(reg_r16(OP2+2)) << 16;
	for(OP3 = 0; OP3 < 31 && int32_t(TMP) >= 0; OP3++)
		TMP <<= 1;
	PSW &= ~(F_Z|F_N|F_C);
	if(!TMP)
		PSW |= F_Z;
	reg_w8(OP1, OP3);
	reg_w16(OP2, TMP);
	reg_w16(OP2+2, TMP >> 16);
	next(11+OP3);
}

void mcs96_device::clrb_direct_1b_full()
{
	OP1 = read_pc();
	set_nz8(0);
	reg_w8(OP1, 0x00);
	next(4);
}

void mcs96_device::notb_direct_1b_full()
{
	OP1 = read_pc();
	TMP = ~reg_r8(OP1);
	set_nz8(TMP);
	reg_w8(OP1, TMP);
	next(4);
}

void mcs96_device::negb_direct_1b_full()
{
	OP1 = read_pc();
	TMP = reg_r8(OP1);
	reg_w8(OP1, do_subb(0, TMP));
	next(4);
}

void mcs96_device::xchb_direct_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
 auto a=reg_r8(OP1), b=reg_r8(OP2); reg_w8(OP1,b); reg_w8(OP2,a); next(5);
}

void mcs96_device::decb_direct_1b_full()
{
	OP1 = read_pc();
	TMP = reg_r8(OP1);
	reg_w8(OP1, do_subb(TMP, 1));
	next(4);
}

void mcs96_device::extb_direct_1b_full()
{
	OP1 = read_pc();
	OP1 &= 0xfe;
	TMP = int8_t(reg_r8(OP1));
	set_nz8(TMP);
	reg_w16(OP1, TMP);
	next(4);
}

void mcs96_device::incb_direct_1b_full()
{
	OP1 = read_pc();
	TMP = reg_r8(OP1);
	reg_w8(OP1, do_addb(TMP, 1));
	next(4);
}

void mcs96_device::shrb_immed_or_reg_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	if(OP1 >= 0x10) {
		OP1 = reg_r8(OP1) & 0x1f;
	}
	TMP = reg_r8(OP2);
	TMP = shift(TMP, 8, OP1, shift_type::LOGICAL_RIGHT);
	reg_w8(OP2, TMP);
	next(OP1 ? 7+OP1 : 8);
}

void mcs96_device::shlb_immed_or_reg_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	if(OP1 >= 0x10) {
		OP1 = reg_r8(OP1) & 0x1f;
	}
	TMP = reg_r8(OP2);
	TMP = shift(TMP, 8, OP1, shift_type::LEFT);
	reg_w8(OP2, TMP);
	next(OP1 ? 7+OP1 : 8);
}

void mcs96_device::shrab_immed_or_reg_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	if(OP1 >= 0x10) {
		OP1 = reg_r8(OP1) & 0x1f;
	}
	TMP = reg_r8(OP2);
	TMP = shift(TMP, 8, OP1, shift_type::ARITHMETIC_RIGHT);
	reg_w8(OP2, TMP);
	next(OP1 ? 7+OP1 : 8);
}

void mcs96_device::sjmp_rel11_full()
{
	OP1 = read_pc();
	OP1 = OP1 | ((inst_state & 7) << 8);
	if(OP1 & 0x400)
		OP1 |= 0xfc00;
	PC += OP1;
	next(8);
}

void mcs96_device::scall_rel11_full()
{
	OP1 = read_pc();
	OP1 = OP1 | ((inst_state & 7) << 8);
	if(OP1 & 0x400)
		OP1 |= 0xfc00;
	TMP = reg_r16(0x18);
	TMP -= 2;
	reg_w16(0x18, TMP);
	any_w16(TMP, PC);
	PC += OP1;
	next(13); // real is 13/16 depending on sp's position
}

void mcs96_device::jbc_brrel8_full()
{
	OP2 = read_pc();
	OP1 = int8_t(read_pc());
	TMP = reg_r8(OP2);
	if(!((TMP >> (inst_state & 7)) & 1)) {
		PC += OP1;
		next(9);
	} else {
		next(5);
	}
}

void mcs96_device::jbs_brrel8_full()
{
	OP2 = read_pc();
	OP1 = int8_t(read_pc());
	TMP = reg_r8(OP2);
	if((TMP >> (inst_state & 7)) & 1) {
		PC += OP1;
		next(9);
	} else {
		next(5);
	}
}

void mcs96_device::and_direct_3w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = reg_r16(OP1);
	TMP &= reg_r16(OP2);
	set_nz16(TMP);
	reg_w16(OP3, TMP);
	next(5);
}

void mcs96_device::and_immed_3w_full()
{
	OP1 = read_pc();
	OP1 |= read_pc() << 8;
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = OP1 & reg_r16(OP2);
	set_nz16(TMP);
	reg_w16(OP3, TMP);
	next(6);
}

void mcs96_device::and_indirect_3w_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = any_r16(OP1);
	TMP &= reg_r16(OP2);
	set_nz16(TMP);
	reg_w16(OP3, TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 2);
		next(8); // +4 when external
	} else {
		next(7); // +4 when external
	}
}

void mcs96_device::and_indexed_3w_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = any_r16(OP1);
	TMP &= reg_r16(OP2);
	set_nz16(TMP);
	reg_w16(OP3, TMP);
	next(m_long_index ? 8 : 7);
}

void mcs96_device::add_direct_3w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = reg_r16(OP1);
	TMP = do_add(reg_r16(OP2), TMP);
	reg_w16(OP3, TMP);
	next(5);
}

void mcs96_device::add_immed_3w_full()
{
	OP1 = read_pc();
	OP1 |= read_pc() << 8;
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = do_add(reg_r16(OP2), OP1);
	reg_w16(OP3, TMP);
	next(6);
}

void mcs96_device::add_indirect_3w_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = any_r16(OP1);
	TMP = do_add(reg_r16(OP2), TMP);
	reg_w16(OP3, TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 2);
		next(8); // +4 when external
	} else {
		next(7); // +4 when external
	}
}

void mcs96_device::add_indexed_3w_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = any_r16(OP1);
	TMP = do_add(reg_r16(OP2), TMP);
	reg_w16(OP3, TMP);
	next(m_long_index ? 8 : 7);
}

void mcs96_device::sub_direct_3w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = reg_r16(OP1);
	TMP = do_sub(reg_r16(OP2), TMP);
	reg_w16(OP3, TMP);
	next(5);
}

void mcs96_device::sub_immed_3w_full()
{
	OP1 = read_pc();
	OP1 |= read_pc() << 8;
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = do_sub(reg_r16(OP2), OP1);
	reg_w16(OP3, TMP);
	next(6);
}

void mcs96_device::sub_indirect_3w_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = any_r16(OP1);
	TMP = do_sub(reg_r16(OP2), TMP);
	reg_w16(OP3, TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 2);
		next(8); // +4 when external
	} else {
		next(7); // +4 when external
	}
}

void mcs96_device::sub_indexed_3w_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = any_r16(OP1);
	TMP = do_sub(reg_r16(OP2), TMP);
	reg_w16(OP3, TMP);
	next(m_long_index ? 8 : 7);
}

void mcs96_device::mulu_direct_3w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = reg_r16(OP1);
	TMP *= reg_r16(OP2);
	OP3 &= 0xfc;
	reg_w16(OP3, TMP);
	reg_w16(OP3+2, TMP >> 16);
	next(26);
}

void mcs96_device::mulu_immed_3w_full()
{
	OP1 = read_pc();
	OP1 |= read_pc() << 8;
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = OP1 * reg_r16(OP2);
	OP3 &= 0xfc;
	reg_w16(OP3, TMP);
	reg_w16(OP3+2, TMP >> 16);
	next(27);
}

void mcs96_device::mulu_indirect_3w_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = any_r16(OP1);
	TMP *= reg_r16(OP2);
	OP3 &= 0xfc;
	reg_w16(OP3, TMP);
	reg_w16(OP3+2, TMP >> 16);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 2);
		next(29); // +4 when external
	} else {
		next(28); // +4 when external
	}
}

void mcs96_device::mulu_indexed_3w_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = any_r16(OP1);
	TMP *= reg_r16(OP2);
	OP3 &= 0xfc;
	reg_w16(OP3, TMP);
	reg_w16(OP3+2, TMP >> 16);
	next(m_long_index ? 29 : 28);
}

void mcs96_device::mul_direct_3w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = reg_r16(OP1);
	TMP = int16_t(reg_r16(OP2)) * int16_t(TMP);
	OP3 &= 0xfc;
	reg_w16(OP3, TMP);
	reg_w16(OP3+2, TMP >> 16);
	next(30);
}

void mcs96_device::mul_immed_3w_full()
{
	OP1 = read_pc();
	OP1 |= read_pc() << 8;
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = int16_t(OP1) * int16_t(reg_r16(OP2));
	OP3 &= 0xfc;
	reg_w16(OP3, TMP);
	reg_w16(OP3+2, TMP >> 16);
	next(31);
}

void mcs96_device::mul_indirect_3w_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = any_r16(OP1);
	TMP = int16_t(reg_r16(OP2)) * int16_t(TMP);
	OP3 &= 0xfc;
	reg_w16(OP3, TMP);
	reg_w16(OP3+2, TMP >> 16);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 2);
		next(33); // +4 when external
	} else {
		next(32); // +4 when external
	}
}

void mcs96_device::mul_indexed_3w_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = any_r16(OP1);
	TMP = int16_t(reg_r16(OP2)) * int16_t(TMP);
	OP3 &= 0xfc;
	reg_w16(OP3, TMP);
	reg_w16(OP3+2, TMP >> 16);
	next(m_long_index ? 33 : 32);
}

void mcs96_device::andb_direct_3b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = reg_r8(OP1);
	TMP &= reg_r8(OP2);
	set_nz8(TMP);
	reg_w8(OP3, TMP);
	next(5);
}

void mcs96_device::andb_immed_3b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = OP1 & reg_r8(OP2);
	set_nz8(TMP);
	reg_w8(OP3, TMP);
	next(5);
}

void mcs96_device::andb_indirect_3b_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = any_r8(OP1);
	TMP &= reg_r8(OP2);
	set_nz8(TMP);
	reg_w8(OP3, TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 1);
		next(8); // +4 when external
	} else {
		next(7); // +4 when external
	}
}

void mcs96_device::andb_indexed_3b_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = any_r8(OP1);
	TMP &= reg_r8(OP2);
	set_nz8(TMP);
	reg_w8(OP3, TMP);
	next(m_long_index ? 8 : 7);
}

void mcs96_device::addb_direct_3b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = reg_r8(OP1);
	TMP = do_addb(reg_r8(OP2), TMP);
	reg_w8(OP3, TMP);
	next(5);
}

void mcs96_device::addb_immed_3b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = do_addb(reg_r8(OP2), OP1);
	reg_w8(OP3, TMP);
	next(5);
}

void mcs96_device::addb_indirect_3b_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = any_r8(OP1);
	TMP = do_addb(reg_r8(OP2), TMP);
	reg_w8(OP3, TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 1);
		next(8); // +4 when external
	} else {
		next(7); // +4 when external
	}
}

void mcs96_device::addb_indexed_3b_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = any_r8(OP1);
	TMP = do_addb(reg_r8(OP2), TMP);
	reg_w8(OP3, TMP);
	next(m_long_index ? 8 : 7);
}

void mcs96_device::subb_direct_3b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = reg_r8(OP1);
	TMP = do_subb(reg_r8(OP2), TMP);
	reg_w8(OP3, TMP);
	next(5);
}

void mcs96_device::subb_immed_3b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = do_subb(reg_r8(OP2), OP1);
	reg_w8(OP3, TMP);
	next(5);
}

void mcs96_device::subb_indirect_3b_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = any_r8(OP1);
	TMP = do_subb(reg_r8(OP2), TMP);
	reg_w8(OP3, TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 1);
		next(8); // +4 when external
	} else {
		next(7); // +4 when external
	}
}

void mcs96_device::subb_indexed_3b_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = any_r8(OP1);
	TMP = do_subb(reg_r8(OP2), TMP);
	reg_w8(OP3, TMP);
	next(m_long_index ? 8 : 7);
}

void mcs96_device::mulub_direct_3e_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = reg_r8(OP1);
	TMP *= reg_r8(OP2);
	reg_w16(OP3, TMP);
	next(18);
}

void mcs96_device::mulub_immed_3e_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = OP1 * reg_r8(OP2);
	reg_w16(OP3, TMP);
	next(18);
}

void mcs96_device::mulub_indirect_3e_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = any_r8(OP1);
	TMP *= reg_r8(OP2);
	reg_w16(OP3, TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 1);
		next(21); // +4 when external
	} else {
		next(20); // +4 when external
	}
}

void mcs96_device::mulub_indexed_3e_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = any_r8(OP1);
	TMP *= reg_r8(OP2);
	reg_w16(OP3, TMP);
	next(m_long_index ? 21 : 20);
}

void mcs96_device::mulb_direct_3e_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = reg_r8(OP1);
	TMP = int8_t(reg_r8(OP2)) * int8_t(TMP);
	reg_w16(OP3, TMP);
	next(22);
}

void mcs96_device::mulb_immed_3e_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = int8_t(OP1) * int8_t(reg_r8(OP2));
	reg_w16(OP3, TMP);
	next(22);
}

void mcs96_device::mulb_indirect_3e_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = any_r8(OP1);
	TMP = int8_t(reg_r8(OP2)) * int8_t(TMP);
	reg_w16(OP3, TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 1);
		next(25); // +4 when external
	} else {
		next(24); // +4 when external
	}
}

void mcs96_device::mulb_indexed_3e_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	OP3 = read_pc();
	TMP = any_r8(OP1);
	TMP = int8_t(reg_r8(OP2)) * int8_t(TMP);
	reg_w16(OP3, TMP);
	next(m_long_index ? 25 : 24);
}

void mcs96_device::and_direct_2w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	TMP = reg_r16(OP1);
	TMP &= reg_r16(OP2);
	set_nz16(TMP);
	reg_w16(OP2, TMP);
	next(4);
}

void mcs96_device::and_immed_2w_full()
{
	OP1 = read_pc();
	OP1 |= read_pc() << 8;
	OP2 = read_pc();
	TMP = OP1 & reg_r16(OP2);
	set_nz16(TMP);
	reg_w16(OP2, TMP);
	next(5);
}

void mcs96_device::and_indirect_2w_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	TMP = any_r16(OP1);
	TMP &= reg_r16(OP2);
	set_nz16(TMP);
	reg_w16(OP2, TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 2);
		next(7); // +4 when external
	} else {
		next(6); // +4 when external
	}
}

void mcs96_device::and_indexed_2w_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	TMP = any_r16(OP1);
	TMP &= reg_r16(OP2);
	set_nz16(TMP);
	reg_w16(OP2, TMP);
	next(m_long_index ? 7 : 6);
}

void mcs96_device::add_direct_2w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	TMP = reg_r16(OP1);
	TMP = do_add(reg_r16(OP2), TMP);
	reg_w16(OP2, TMP);
	next(4);
}

void mcs96_device::add_immed_2w_full()
{
	OP1 = read_pc();
	OP1 |= read_pc() << 8;
	OP2 = read_pc();
	TMP = do_add(reg_r16(OP2), OP1);
	reg_w16(OP2, TMP);
	next(5);
}

void mcs96_device::add_indirect_2w_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	TMP = any_r16(OP1);
	TMP = do_add(reg_r16(OP2), TMP);
	reg_w16(OP2, TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 2);
		next(7); // +4 when external
	} else {
		next(6); // +4 when external
	}
}

void mcs96_device::add_indexed_2w_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	TMP = any_r16(OP1);
	TMP = do_add(reg_r16(OP2), TMP);
	reg_w16(OP2, TMP);
	next(m_long_index ? 7 : 6);
}

void mcs96_device::sub_direct_2w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	TMP = reg_r16(OP1);
	TMP = do_sub(reg_r16(OP2), TMP);
	reg_w16(OP2, TMP);
	next(4);
}

void mcs96_device::sub_immed_2w_full()
{
	OP1 = read_pc();
	OP1 |= read_pc() << 8;
	OP2 = read_pc();
	TMP = do_sub(reg_r16(OP2), OP1);
	reg_w16(OP2, TMP);
	next(5);
}

void mcs96_device::sub_indirect_2w_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	TMP = any_r16(OP1);
	TMP = do_sub(reg_r16(OP2), TMP);
	reg_w16(OP2, TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 2);
		next(7); // +4 when external
	} else {
		next(6); // +4 when external
	}
}

void mcs96_device::sub_indexed_2w_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	TMP = any_r16(OP1);
	TMP = do_sub(reg_r16(OP2), TMP);
	reg_w16(OP2, TMP);
	next(m_long_index ? 7 : 6);
}

void mcs96_device::mulu_direct_2w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	OP2 &= 0xfc;
	TMP = reg_r16(OP1);
	TMP *= reg_r16(OP2);
	reg_w16(OP2, TMP);
	reg_w16(OP2+2, TMP >> 16);
	next(25);
}

void mcs96_device::mulu_immed_2w_full()
{
	OP1 = read_pc();
	OP1 |= read_pc() << 8;
	OP2 = read_pc();
	OP2 &= 0xfc;
	TMP = OP1 * reg_r16(OP2);
	reg_w16(OP2, TMP);
	reg_w16(OP2+2, TMP >> 16);
	next(26);
}

void mcs96_device::mulu_indirect_2w_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	OP2 &= 0xfc;
	TMP = any_r16(OP1);
	TMP *= reg_r16(OP2);
	reg_w16(OP2, TMP);
	reg_w16(OP2+2, TMP >> 16);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 2);
		next(28); // +4 when external
	} else {
		next(27); // +4 when external
	}
}

void mcs96_device::mulu_indexed_2w_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	OP2 &= 0xfc;
	TMP = any_r16(OP1);
	TMP *= reg_r16(OP2);
	reg_w16(OP2, TMP);
	reg_w16(OP2+2, TMP >> 16);
	next(m_long_index ? 28 : 27);
}

void mcs96_device::mul_direct_2w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	OP2 &= 0xfc;
	TMP = reg_r16(OP1);
	TMP = int16_t(reg_r16(OP2)) * int16_t(TMP);
	reg_w16(OP2, TMP);
	reg_w16(OP2+2, TMP >> 16);
	next(29);
}

void mcs96_device::mul_immed_2w_full()
{
	OP1 = read_pc();
	OP1 |= read_pc() << 8;
	OP2 = read_pc();
	OP2 &= 0xfc;
	TMP = int16_t(OP1) * int16_t(reg_r16(OP2));
	reg_w16(OP2, TMP);
	reg_w16(OP2+2, TMP >> 16);
	next(30);
}

void mcs96_device::mul_indirect_2w_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	OP2 &= 0xfc;
	TMP = any_r16(OP1);
	TMP = int16_t(reg_r16(OP2)) * int16_t(TMP);
	reg_w16(OP2, TMP);
	reg_w16(OP2+2, TMP >> 16);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 2);
		next(32); // +4 when external
	} else {
		next(31); // +4 when external
	}
}

void mcs96_device::mul_indexed_2w_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	OP2 &= 0xfc;
	TMP = any_r16(OP1);
	TMP = int16_t(reg_r16(OP2)) * int16_t(TMP);
	reg_w16(OP2, TMP);
	reg_w16(OP2+2, TMP >> 16);
	next(m_long_index ? 32 : 31);
}

void mcs96_device::andb_direct_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	TMP = reg_r8(OP1);
	TMP &= reg_r8(OP2);
	set_nz8(TMP);
	reg_w8(OP2, TMP);
	next(4);
}

void mcs96_device::andb_immed_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	TMP = OP1 & reg_r8(OP2);
	set_nz8(TMP);
	reg_w8(OP2, TMP);
	next(4);
}

void mcs96_device::andb_indirect_2b_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	TMP = any_r8(OP1);
	TMP &= reg_r8(OP2);
	set_nz8(TMP);
	reg_w8(OP2, TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 1);
		next(7); // +4 when external
	} else {
		next(6); // +4 when external
	}
}

void mcs96_device::andb_indexed_2b_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	TMP = any_r8(OP1);
	TMP &= reg_r8(OP2);
	set_nz8(TMP);
	reg_w8(OP2, TMP);
	next(m_long_index ? 7 : 6);
}

void mcs96_device::addb_direct_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	TMP = reg_r8(OP1);
	TMP = do_addb(reg_r8(OP2), TMP);
	reg_w8(OP2, TMP);
	next(4);
}

void mcs96_device::addb_immed_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	TMP = do_addb(reg_r8(OP2), OP1);
	reg_w8(OP2, TMP);
	next(4);
}

void mcs96_device::addb_indirect_2b_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	TMP = any_r8(OP1);
	TMP = do_addb(reg_r8(OP2), TMP);
	reg_w8(OP2, TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 1);
		next(7); // +4 when external
	} else {
		next(6); // +4 when external
	}
}

void mcs96_device::addb_indexed_2b_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	TMP = any_r8(OP1);
	TMP = do_addb(reg_r8(OP2), TMP);
	reg_w8(OP2, TMP);
	next(m_long_index ? 7 : 6);
}

void mcs96_device::subb_direct_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	TMP = reg_r8(OP1);
	TMP = do_subb(reg_r8(OP2), TMP);
	reg_w8(OP2, TMP);
	next(4);
}

void mcs96_device::subb_immed_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	TMP = do_subb(reg_r8(OP2), OP1);
	reg_w8(OP2, TMP);
	next(4);
}

void mcs96_device::subb_indirect_2b_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	TMP = any_r8(OP1);
	TMP = do_subb(reg_r8(OP2), TMP);
	reg_w8(OP2, TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 1);
		next(7); // +4 when external
	} else {
		next(6); // +4 when external
	}
}

void mcs96_device::subb_indexed_2b_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	TMP = any_r8(OP1);
	TMP = do_subb(reg_r8(OP2), TMP);
	reg_w8(OP2, TMP);
	next(m_long_index ? 7 : 6);
}

void mcs96_device::mulub_direct_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	OP2 &= 0xfe;
	TMP = reg_r8(OP1);
	TMP *= reg_r8(OP2);
	reg_w16(OP2, TMP);
	next(17);
}

void mcs96_device::mulub_immed_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	OP2 &= 0xfe;
	TMP = OP1 * reg_r8(OP2);
	reg_w16(OP2, TMP);
	next(17);
}

void mcs96_device::mulub_indirect_2b_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	OP2 &= 0xfe;
	TMP = any_r8(OP1);
	TMP *= reg_r8(OP2);
	reg_w16(OP2, TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 1);
		next(20); // +4 when external
	} else {
		next(19); // +4 when external
	}
}

void mcs96_device::mulub_indexed_2b_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	OP2 &= 0xfe;
	TMP = any_r8(OP1);
	TMP *= reg_r8(OP2);
	reg_w16(OP2, TMP);
	next(m_long_index ? 20 : 19);
}

void mcs96_device::mulb_direct_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	OP2 &= 0xfe;
	TMP = reg_r8(OP1);
	TMP = int8_t(reg_r16(OP2)) * int8_t(TMP);
	reg_w16(OP2, TMP);
	next(21);
}

void mcs96_device::mulb_immed_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	OP2 &= 0xfe;
	TMP = int8_t(OP1) * int8_t(reg_r8(OP2));
	reg_w16(OP2, TMP);
	next(21);
}

void mcs96_device::mulb_indirect_2b_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	OP2 &= 0xfe;
	TMP = any_r8(OP1);
	TMP = int8_t(reg_r8(OP2)) * int8_t(TMP);
	reg_w16(OP2, TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 1);
		next(24); // +4 when external
	} else {
		next(23); // +4 when external
	}
}

void mcs96_device::mulb_indexed_2b_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	OP2 &= 0xfe;
	TMP = any_r8(OP1);
	TMP = int8_t(reg_r8(OP2)) * int8_t(TMP);
	reg_w16(OP2, TMP);
	next(m_long_index ? 24 : 23);
}

void mcs96_device::or_direct_2w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	TMP = reg_r16(OP1);
	TMP |= reg_r16(OP2);
	set_nz16(TMP);
	reg_w16(OP2, TMP);
	next(4);
}

void mcs96_device::or_immed_2w_full()
{
	OP1 = read_pc();
	OP1 |= read_pc() << 8;
	OP2 = read_pc();
	TMP = OP1 | reg_r16(OP2);
	set_nz16(TMP);
	reg_w16(OP2, TMP);
	next(5);
}

void mcs96_device::or_indirect_2w_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	TMP = any_r16(OP1);
	TMP |= reg_r16(OP2);
	set_nz16(TMP);
	reg_w16(OP2, TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 2);
		next(7); // +4 when external
	} else {
		next(6); // +4 when external
	}
}

void mcs96_device::or_indexed_2w_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	TMP = any_r16(OP1);
	TMP |= reg_r16(OP2);
	set_nz16(TMP);
	reg_w16(OP2, TMP);
	next(m_long_index ? 7 : 6);
}

void mcs96_device::xor_direct_2w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	TMP = reg_r16(OP1);
	TMP ^= reg_r16(OP2);
	set_nz16(TMP);
	reg_w16(OP2, TMP);
	next(4);
}

void mcs96_device::xor_immed_2w_full()
{
	OP1 = read_pc();
	OP1 |= read_pc() << 8;
	OP2 = read_pc();
	TMP = OP1 ^ reg_r16(OP2);
	set_nz16(TMP);
	reg_w16(OP2, TMP);
	next(5);
}

void mcs96_device::xor_indirect_2w_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	TMP = any_r16(OP1);
	TMP ^= reg_r16(OP2);
	set_nz16(TMP);
	reg_w16(OP2, TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 2);
		next(7); // +4 when external
	} else {
		next(6); // +4 when external
	}
}

void mcs96_device::xor_indexed_2w_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	TMP = any_r16(OP1);
	TMP ^= reg_r16(OP2);
	set_nz16(TMP);
	reg_w16(OP2, TMP);
	next(m_long_index ? 7 : 6);
}

void mcs96_device::cmp_direct_2w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	TMP = reg_r16(OP1);
	do_sub(reg_r16(OP2), TMP);
	next(4);
}

void mcs96_device::cmp_immed_2w_full()
{
	OP1 = read_pc();
	OP1 |= read_pc() << 8;
	OP2 = read_pc();
	do_sub(reg_r16(OP2), OP1);
	next(5);
}

void mcs96_device::cmp_indirect_2w_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	TMP = any_r16(OP1);
	do_sub(reg_r16(OP2), TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 2);
		next(7); // +4 when external
	} else {
		next(6); // +4 when external
	}
}

void mcs96_device::cmp_indexed_2w_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	TMP = any_r16(OP1);
	do_sub(reg_r16(OP2), TMP);
	next(m_long_index ? 7 : 6);
}

void mcs96_device::divu_direct_2w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	OP2 &= 0xfc;
	PSW &= ~F_V;
	OP1 = reg_r16(OP1);
	if(OP1) {
		TMP = reg_r16(OP2);
		TMP |= uint32_t(reg_r16(OP2+2)) << 16;
		uint32_t TMP2 = TMP / OP1;
		if(TMP2 > 65535)
			PSW |= F_V|F_VT;
		TMP = TMP % OP1;
		TMP = (TMP2 & 0xffff) | ((TMP & 0xffff) << 16);
		reg_w16(OP2, TMP);
		reg_w16(OP2+2, TMP >> 16);
	} else
		PSW |= F_V|F_VT;
	next(25);
}

void mcs96_device::divu_immed_2w_full()
{
	OP1 = read_pc();
	OP1 |= read_pc() << 8;
	OP2 = read_pc();
	OP2 &= 0xfc;
	PSW &= ~F_V;
	if(OP1) {
		TMP = reg_r16(OP2);
		TMP |= uint32_t(reg_r16(OP2+2)) << 16;
		uint32_t TMP2 = TMP / OP1;
		if(TMP2 > 65535)
			PSW |= F_V|F_VT;
		TMP = TMP % OP1;
		TMP = (TMP2 & 0xffff) | ((TMP & 0xffff) << 16);
		reg_w16(OP2, TMP);
		reg_w16(OP2+2, TMP >> 16);
	} else
		PSW |= F_V|F_VT;
	next(26);
}

void mcs96_device::divu_indirect_2w_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	OP2 &= 0xfc;
	PSW &= ~F_V;
	uint32_t d = any_r16(OP1);
	if(d) {
		TMP = reg_r16(OP2);
		TMP |= uint32_t(reg_r16(OP2+2)) << 16;
		uint32_t TMP2 = TMP / d;
		if(TMP2 > 65535)
			PSW |= F_V|F_VT;
		TMP = TMP % d;
		TMP = (TMP2 & 0xffff) | ((TMP & 0xffff) << 16);
		reg_w16(OP2, TMP);
		reg_w16(OP2+2, TMP >> 16);
	} else
		PSW |= F_V|F_VT;
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 2);
		next(29); // +4 when external
	} else {
		next(28); // +4 when external
	}
}

void mcs96_device::divu_indexed_2w_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	OP2 &= 0xfc;
	PSW &= ~F_V;
	uint32_t d = any_r16(OP1);
	if(d) {
		TMP = reg_r16(OP2);
		TMP |= uint32_t(reg_r16(OP2+2)) << 16;
		uint32_t TMP2 = TMP / d;
		if(TMP2 > 65535)
			PSW |= F_V|F_VT;
		TMP = TMP % d;
		TMP = (TMP2 & 0xffff) | ((TMP & 0xffff) << 16);
		reg_w16(OP2, TMP);
		reg_w16(OP2+2, TMP >> 16);
	} else
		PSW |= F_V|F_VT;
	next(m_long_index ? 29 : 28);
}

void mcs96_device::div_direct_2w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	OP2 &= 0xfc;
	PSW &= ~F_V;
	OP1 = reg_r16(OP1);
	if(OP1) {
		TMP = reg_r16(OP2);
		TMP |= uint32_t(reg_r16(OP2+2)) << 16;
		int64_t TMP2 = int64_t(int32_t(TMP)) / int16_t(OP1);
		if(TMP2 > 32767 || TMP2 < -32768)
			PSW |= F_V|F_VT;
		TMP = int64_t(int32_t(TMP)) % int16_t(OP1);
		TMP = (TMP2 & 0xffff) | ((TMP & 0xffff) << 16);
		reg_w16(OP2, TMP);
		reg_w16(OP2+2, TMP >> 16);
	} else
		PSW |= F_V|F_VT;
	next(30);
}

void mcs96_device::div_immed_2w_full()
{
	OP1 = read_pc();
	OP1 |= read_pc() << 8;
	OP2 = read_pc();
	OP2 &= 0xfc;
	PSW &= ~F_V;
	if(OP1) {
		TMP = reg_r16(OP2);
		TMP |= uint32_t(reg_r16(OP2+2)) << 16;
		int64_t TMP2 = int64_t(int32_t(TMP)) / int16_t(OP1);
		if(TMP2 > 32767 || TMP2 < -32768)
			PSW |= F_V|F_VT;
		TMP = int64_t(int32_t(TMP)) % int16_t(OP1);
		TMP = (TMP2 & 0xffff) | ((TMP & 0xffff) << 16);
		reg_w16(OP2, TMP);
		reg_w16(OP2+2, TMP >> 16);
	} else
		PSW |= F_V|F_VT;
	next(30);
}

void mcs96_device::div_indirect_2w_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	OP2 &= 0xfc;
	PSW &= ~F_V;
	int32_t d = int16_t(any_r16(OP1));
	if(d) {
		TMP = reg_r16(OP2);
		TMP |= uint32_t(reg_r16(OP2+2)) << 16;
		int64_t TMP2 = int64_t(int32_t(TMP)) / d;
		if(TMP2 > 32767 || TMP2 < -32768)
			PSW |= F_V|F_VT;
		TMP = int64_t(int32_t(TMP)) % d;
		TMP = (TMP2 & 0xffff) | ((TMP & 0xffff) << 16);
		reg_w16(OP2, TMP);
		reg_w16(OP2+2, TMP >> 16);
	} else
		PSW |= F_V|F_VT;
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 2);
		next(33); // +4 when external
	} else {
		next(32); // +4 when external
	}
}

void mcs96_device::div_indexed_2w_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	OP2 &= 0xfc;
	PSW &= ~F_V;
	int32_t d = int16_t(any_r16(OP1));
	if(d) {
		TMP = reg_r16(OP2);
		TMP |= uint32_t(reg_r16(OP2+2)) << 16;
		int64_t TMP2 = int64_t(int32_t(TMP)) / d;
		if(TMP2 > 32767 || TMP2 < -32768)
			PSW |= F_V|F_VT;
		TMP = int64_t(int32_t(TMP)) % d;
		TMP = (TMP2 & 0xffff) | ((TMP & 0xffff) << 16);
		reg_w16(OP2, TMP);
		reg_w16(OP2+2, TMP >> 16);
	} else
		PSW |= F_V|F_VT;
	next(m_long_index ? 33 : 32);
}

void mcs96_device::orb_direct_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	TMP = reg_r8(OP1);
	TMP |= reg_r8(OP2);
	set_nz8(TMP);
	reg_w8(OP2, TMP);
	next(4);
}

void mcs96_device::orb_immed_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	TMP = OP1 | reg_r8(OP2);
	set_nz8(TMP);
	reg_w8(OP2, TMP);
	next(4);
}

void mcs96_device::orb_indirect_2b_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	TMP = any_r8(OP1);
	TMP |= reg_r8(OP2);
	set_nz8(TMP);
	reg_w8(OP2, TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 1);
		next(7); // +4 when external
	} else {
		next(6); // +4 when external
	}
}

void mcs96_device::orb_indexed_2b_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	TMP = any_r8(OP1);
	TMP |= reg_r8(OP2);
	set_nz8(TMP);
	reg_w8(OP2, TMP);
	next(m_long_index ? 7 : 6);
}

void mcs96_device::xorb_direct_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	TMP = reg_r8(OP1);
	TMP ^= reg_r8(OP2);
	set_nz8(TMP);
	reg_w8(OP2, TMP);
	next(4);
}

void mcs96_device::xorb_immed_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	TMP = OP1 ^ reg_r8(OP2);
	set_nz8(TMP);
	reg_w8(OP2, TMP);
	next(4);
}

void mcs96_device::xorb_indirect_2b_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	TMP = any_r8(OP1);
	TMP ^= reg_r8(OP2);
	set_nz8(TMP);
	reg_w8(OP2, TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 1);
		next(7); // +4 when external
	} else {
		next(6); // +4 when external
	}
}

void mcs96_device::xorb_indexed_2b_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	TMP = any_r8(OP1);
	TMP ^= reg_r8(OP2);
	set_nz8(TMP);
	reg_w8(OP2, TMP);
	next(m_long_index ? 7 : 6);
}

void mcs96_device::cmpb_direct_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	TMP = reg_r8(OP1);
	do_subb(reg_r8(OP2), TMP);
	next(4);
}

void mcs96_device::cmpb_immed_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	do_subb(reg_r8(OP2), OP1);
	next(4);
}

void mcs96_device::cmpb_indirect_2b_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	TMP = any_r8(OP1);
	do_subb(reg_r8(OP2), TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 1);
		next(7); // +4 when external
	} else {
		next(6); // +4 when external
	}
}

void mcs96_device::cmpb_indexed_2b_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	TMP = any_r8(OP1);
	do_subb(reg_r8(OP2), TMP);
	next(m_long_index ? 7 : 6);
}

void mcs96_device::divub_direct_2e_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	PSW &= ~F_V;
	OP1 = reg_r8(OP1);
	if(OP1) {
		TMP = reg_r16(OP2);
		uint32_t TMP2 = TMP / OP1;
		if(TMP2 > 255)
			PSW |= F_V|F_VT;
		TMP = TMP % OP1;
		TMP = (TMP2 & 0xff) | ((TMP & 0xff) << 8);
		reg_w16(OP2, TMP);
	} else
		PSW |= F_V|F_VT;
	next(17);
}

void mcs96_device::divub_immed_2e_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	PSW &= ~F_V;
	if(OP1) {
		TMP = reg_r16(OP2);
		uint32_t TMP2 = TMP / OP1;
		if(TMP2 > 255)
			PSW |= F_V|F_VT;
		TMP = TMP % OP1;
		TMP = (TMP2 & 0xff) | ((TMP & 0xff) << 8);
		reg_w16(OP2, TMP);
	} else
		PSW |= F_V|F_VT;
	next(17);
}

void mcs96_device::divub_indirect_2w_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	PSW &= ~F_V;
	uint32_t d = any_r8(OP1);
	if(d) {
		TMP = reg_r16(OP2);
		uint32_t TMP2 = TMP / d;
		if(TMP2 > 255)
			PSW |= F_V|F_VT;
		TMP = TMP % d;
		TMP = (TMP2 & 0xff) | ((TMP & 0xff) << 8);
		reg_w16(OP2, TMP);
	} else
		PSW |= F_V|F_VT;
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 1);
		next(21); // +4 when external
	} else {
		next(20); // +4 when external
	}
}

void mcs96_device::divub_indexed_2w_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	PSW &= ~F_V;
	uint32_t d = any_r8(OP1);
	if(d) {
		TMP = reg_r16(OP2);
		uint32_t TMP2 = TMP / d;
		if(TMP2 > 255)
			PSW |= F_V|F_VT;
		TMP = TMP % d;
		TMP = (TMP2 & 0xff) | ((TMP & 0xff) << 8);
		reg_w16(OP2, TMP);
	} else
		PSW |= F_V|F_VT;
	next(m_long_index ? 21 : 20);
}

void mcs96_device::divb_direct_2e_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	PSW &= ~F_V;
	OP1 = reg_r8(OP1);
	if(OP1) {
		TMP = reg_r16(OP2);
		uint32_t TMP2 = int16_t(TMP) / int8_t(OP1);
		if(int16_t(TMP2) > 127 || int16_t(TMP2) < -128)
			PSW |= F_V|F_VT;
		TMP = int16_t(TMP) % int8_t(OP1);
		TMP = (TMP2 & 0xff) | ((TMP & 0xff) << 8);
		reg_w16(OP2, TMP);
	} else
		PSW |= F_V|F_VT;
	next(21);
}

void mcs96_device::divb_immed_2e_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	PSW &= ~F_V;
	if(OP1) {
		TMP = reg_r16(OP2);
		uint32_t TMP2 = int16_t(TMP) / int8_t(OP1);
		if(int16_t(TMP2) > 127 || int16_t(TMP2) < -128)
			PSW |= F_V|F_VT;
		TMP = int16_t(TMP) % int8_t(OP1);
		TMP = (TMP2 & 0xff) | ((TMP & 0xff) << 8);
		reg_w16(OP2, TMP);
	} else
		PSW |= F_V|F_VT;
	next(21);
}

void mcs96_device::divb_indirect_2w_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	PSW &= ~F_V;
	int32_t d = int8_t(any_r8(OP1));
	if(d) {
		TMP = reg_r16(OP2);
		uint32_t TMP2 = int16_t(TMP) / d;
		if(int16_t(TMP2) > 127 || int16_t(TMP2) < -128)
			PSW |= F_V|F_VT;
		TMP = int16_t(TMP) % d;
		TMP = (TMP2 & 0xff) | ((TMP & 0xff) << 8);
		reg_w16(OP2, TMP);
	} else
		PSW |= F_V|F_VT;
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 1);
		next(25); // +4 when external
	} else {
		next(24); // +4 when external
	}
}

void mcs96_device::divb_indexed_2w_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	PSW &= ~F_V;
	int32_t d = int8_t(any_r8(OP1));
	if(d) {
		TMP = reg_r16(OP2);
		uint32_t TMP2 = int16_t(TMP) / d;
		if(int16_t(TMP2) > 127 || int16_t(TMP2) < -128)
			PSW |= F_V|F_VT;
		TMP = int16_t(TMP) % d;
		TMP = (TMP2 & 0xff) | ((TMP & 0xff) << 8);
		reg_w16(OP2, TMP);
	} else
		PSW |= F_V|F_VT;
	next(m_long_index ? 25 : 24);
}

void mcs96_device::ld_direct_2w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	reg_w16(OP2, reg_r16(OP1));
	next(4);
}

void mcs96_device::ld_immed_2w_full()
{
	OP1 = read_pc();
	OP1 |= read_pc() << 8;
	OP2 = read_pc();
	reg_w16(OP2, OP1);
	next(5);
}

void mcs96_device::ld_indirect_2w_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	reg_w16(OP2, any_r16(OP1));
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 2);
		next(7); // +4 when external
	} else {
		next(6); // +4 when external
	}
}

void mcs96_device::ld_indexed_2w_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	reg_w16(OP2, any_r16(OP1));
	next(m_long_index ? 7 : 6);
}

void mcs96_device::addc_direct_2w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	TMP = reg_r16(OP1);
	TMP = do_addc(reg_r16(OP2), TMP);
	reg_w16(OP2, TMP);
	next(4);
}

void mcs96_device::addc_immed_2w_full()
{
	OP1 = read_pc();
	OP1 |= read_pc() << 8;
	OP2 = read_pc();
	TMP = do_addc(reg_r16(OP2), OP1);
	reg_w16(OP2, TMP);
	next(5);
}

void mcs96_device::addc_indirect_2w_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	TMP = any_r16(OP1);
	TMP = do_addc(reg_r16(OP2), TMP);
	reg_w16(OP2, TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 2);
		next(7); // +4 when external
	} else {
		next(6); // +4 when external
	}
}

void mcs96_device::addc_indexed_2w_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	TMP = any_r16(OP1);
	TMP = do_addc(reg_r16(OP2), TMP);
	reg_w16(OP2, TMP);
	next(m_long_index ? 7 : 6);
}

void mcs96_device::subc_direct_2w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	TMP = reg_r16(OP1);
	TMP = do_subc(reg_r16(OP2), TMP);
	reg_w16(OP2, TMP);
	next(4);
}

void mcs96_device::subc_immed_2w_full()
{
	OP1 = read_pc();
	OP1 |= read_pc() << 8;
	OP2 = read_pc();
	TMP = do_subc(reg_r16(OP2), OP1);
	reg_w16(OP2, TMP);
	next(5);
}

void mcs96_device::subc_indirect_2w_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	TMP = any_r16(OP1);
	TMP = do_subc(reg_r16(OP2), TMP);
	reg_w16(OP2, TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 2);
		next(7); // +4 when external
	} else {
		next(6); // +4 when external
	}
}

void mcs96_device::subc_indexed_2w_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	TMP = any_r16(OP1);
	TMP = do_subc(reg_r16(OP2), TMP);
	reg_w16(OP2, TMP);
	next(m_long_index ? 7 : 6);
}

void mcs96_device::ldbze_direct_2e_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	reg_w16(OP2, uint8_t(reg_r8(OP1)));
	next(4);
}

void mcs96_device::ldbze_immed_2e_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	reg_w16(OP2, uint8_t(OP1));
	next(4);
}

void mcs96_device::ldbze_indirect_2w_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	reg_w16(OP2, uint8_t(any_r8(OP1)));
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 1);
		next(7); // +4 when external
	} else {
		next(6); // +4 when external
	}
}

void mcs96_device::ldbze_indexed_2w_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	reg_w16(OP2, uint8_t(any_r8(OP1)));
	next(m_long_index ? 7 : 6);
}

void mcs96_device::ldb_direct_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	reg_w8(OP2, reg_r8(OP1));
	next(4);
}

void mcs96_device::ldb_immed_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	reg_w8(OP2, OP1);
	next(4);
}

void mcs96_device::ldb_indirect_2b_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	reg_w8(OP2, any_r8(OP1));
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 1);
		next(7); // +4 when external
	} else {
		next(6); // +4 when external
	}
}

void mcs96_device::ldb_indexed_2b_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	reg_w8(OP2, any_r8(OP1));
	next(m_long_index ? 7 : 6);
}

void mcs96_device::addcb_direct_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	TMP = reg_r8(OP1);
	TMP = do_addcb(reg_r8(OP2), TMP);
	reg_w8(OP2, TMP);
	next(4);
}

void mcs96_device::addcb_immed_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	TMP = do_addcb(reg_r8(OP2), OP1);
	reg_w8(OP2, TMP);
	next(4);
}

void mcs96_device::addcb_indirect_2b_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	TMP = any_r8(OP1);
	TMP = do_addcb(reg_r8(OP2), TMP);
	reg_w8(OP2, TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 1);
		next(7); // +4 when external
	} else {
		next(6); // +4 when external
	}
}

void mcs96_device::addcb_indexed_2b_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	TMP = any_r8(OP1);
	TMP = do_addcb(reg_r8(OP2), TMP);
	reg_w8(OP2, TMP);
	next(m_long_index ? 7 : 6);
}

void mcs96_device::subcb_direct_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	TMP = reg_r8(OP1);
	TMP = do_subcb(reg_r8(OP2), TMP);
	reg_w8(OP2, TMP);
	next(4);
}

void mcs96_device::subcb_immed_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	TMP = do_subcb(reg_r8(OP2), OP1);
	reg_w8(OP2, TMP);
	next(4);
}

void mcs96_device::subcb_indirect_2b_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	TMP = any_r8(OP1);
	TMP = do_subcb(reg_r8(OP2), TMP);
	reg_w8(OP2, TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 1);
		next(7); // +4 when external
	} else {
		next(6); // +4 when external
	}
}

void mcs96_device::subcb_indexed_2b_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	TMP = any_r8(OP1);
	TMP = do_subcb(reg_r8(OP2), TMP);
	reg_w8(OP2, TMP);
	next(m_long_index ? 7 : 6);
}

void mcs96_device::ldbse_direct_2e_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	reg_w16(OP2, int8_t(reg_r8(OP1)));
	next(4);
}

void mcs96_device::ldbse_immed_2e_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	reg_w16(OP2, int8_t(OP1));
	next(4);
}

void mcs96_device::ldbse_indirect_2w_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	reg_w16(OP2, int8_t(any_r8(OP1)));
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 1);
		next(7); // +4 when external
	} else {
		next(6); // +4 when external
	}
}

void mcs96_device::ldbse_indexed_2w_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	reg_w16(OP2, int8_t(any_r8(OP1)));
	next(m_long_index ? 7 : 6);
}

void mcs96_device::st_direct_2w_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	reg_w16(OP1, reg_r16(OP2));
	next(4);
}

void mcs96_device::st_indirect_2w_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	any_w16(OP1, reg_r16(OP2));
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 2);
		next(8); // +4 when external
	} else {
		next(7); // +4 when external
	}
}

void mcs96_device::st_indexed_2w_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	any_w16(OP1, reg_r16(OP2));
	next(m_long_index ? 8 : 7);
}

void mcs96_device::stb_direct_2b_full()
{
	OP1 = read_pc();
	OP2 = read_pc();
	reg_w8(OP1, reg_r8(OP2));
	next(4);
}

void mcs96_device::stb_indirect_2b_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	OP2 = read_pc();
	any_w8(OP1, reg_r8(OP2));
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 1);
		next(8); // +4 when external
	} else {
		next(7); // +4 when external
	}
}

void mcs96_device::stb_indexed_2b_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else if(OP1 & 0x80)
		OP1 |= 0xff00;
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	OP2 = read_pc();
	any_w8(OP1, reg_r8(OP2));
	next(m_long_index ? 8 : 7);
}

void mcs96_device::push_direct_1w_full()
{
	OP1 = read_pc();
	TMP = reg_r16(0x18);
	TMP -= 2;
	reg_w16(0x18, TMP);
	OP1 = reg_r16(OP1);
	any_w16(TMP, OP1);
	next(8); // +4 is external sp
}

void mcs96_device::push_immed_1w_full()
{
	OP1 = read_pc();
	OP1 |= read_pc() << 8;
	TMP = reg_r16(0x18);
	TMP -= 2;
	reg_w16(0x18, TMP);
	any_w16(TMP, OP1);
	next(8); // +4 is external sp
}

void mcs96_device::push_indirect_1w_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	TMP = reg_r16(0x18);
	TMP -= 2;
	reg_w16(0x18, TMP);
	OP1 = any_r16(OP1);
	any_w16(TMP, OP1);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 2);
		next(12); // +4 when external
	} else {
		next(11); // +4 when external
	}
}

void mcs96_device::push_indexed_1w_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else
		OP1 = int8_t(OP1);
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	TMP = reg_r16(0x18);
	TMP -= 2;
	reg_w16(0x18, TMP);
	OP1 = any_r16(OP1);
	any_w16(TMP, OP1);
	next(m_long_index ? 12 : 11);
}

void mcs96_device::pop_direct_1w_full()
{
	OP1 = read_pc();
	TMP = reg_r16(0x18);
	reg_w16(0x18, TMP+2);
	TMP = any_r16(TMP);
	reg_w16(OP1, TMP);
	next(12); // +2 when external sp
}

void mcs96_device::pop_indirect_1w_full()
{
	OPI = read_pc();
	OP1 = reg_r16(OPI);
	TMP = reg_r16(0x18);
	reg_w16(0x18, TMP+2);
	TMP = any_r16(TMP);
	if((OPI & 0xfe) == 0x18)
		OP1 += 2;
	any_w16(OP1, TMP);
	if(OPI & 0x01) {
		reg_w16(OPI, OP1 + 2);
		next(14); // +4 when external
	} else {
		next(14); // +4 when external
	}
}

void mcs96_device::pop_indexed_1w_full()
{
	OPI = read_pc();
	OP1 = read_pc();
	if(OPI & 0x01) {
		m_long_index = true;
		OPI &= 0xfe;
		OP1 |= read_pc() << 8;
	} else
		OP1 = int8_t(OP1);
	if(OPI) {
		OP1 += reg_r16(OPI);
	}
	TMP = reg_r16(0x18);
	reg_w16(0x18, TMP+2);
	TMP = any_r16(TMP);
	any_w16(OP1, TMP);
	next(m_long_index ? 14 : 14);
}

void mcs96_device::jnst_rel8_full()
{
	OP1 = int8_t(read_pc());
	if(!(PSW & F_ST)) {
		PC += OP1;
		next(8);
	} else {
		PSW &= ~F_VT;
		next(4);
	}
}

void mcs96_device::jnh_rel8_full()
{
	OP1 = int8_t(read_pc());
	if((PSW & (F_C|F_Z)) != F_C) {
		PC += OP1;
		next(8);
	} else {
		next(4);
	}
}

void mcs96_device::jgt_rel8_full()
{
	OP1 = int8_t(read_pc());
	if(!(PSW & (F_Z|F_N))) {
		PC += OP1;
		next(8);
	} else {
		next(4);
	}
}

void mcs96_device::jnc_rel8_full()
{
	OP1 = int8_t(read_pc());
	if(!(PSW & F_C)) {
		PC += OP1;
		next(8);
	} else {
		next(4);
	}
}

void mcs96_device::jnvt_rel8_full()
{
	OP1 = int8_t(read_pc());
	if(!(PSW & F_VT)) {
		PC += OP1;
		next(8);
	} else {
		PSW &= ~F_VT;
		next(4);
	}
}

void mcs96_device::jnv_rel8_full()
{
	OP1 = int8_t(read_pc());
	if(!(PSW & F_V)) {
		PC += OP1;
		next(8);
	} else {
		next(4);
	}
}

void mcs96_device::jge_rel8_full()
{
	OP1 = int8_t(read_pc());
	if(!(PSW & F_N)) {
		PC += OP1;
		next(8);
	} else {
		next(4);
	}
}

void mcs96_device::jne_rel8_full()
{
	OP1 = int8_t(read_pc());
	if(!(PSW & F_Z)) {
		PC += OP1;
		next(8);
	} else {
		next(4);
	}
}

void mcs96_device::jst_rel8_full()
{
	OP1 = int8_t(read_pc());
	if(PSW & F_ST) {
		PC += OP1;
		next(8);
	} else {
		PSW &= ~F_VT;
		next(4);
	}
}

void mcs96_device::jh_rel8_full()
{
	OP1 = int8_t(read_pc());
	if((PSW & (F_C|F_Z)) == F_C) {
		PC += OP1;
		next(8);
	} else {
		next(4);
	}
}

void mcs96_device::jle_rel8_full()
{
	OP1 = int8_t(read_pc());
	if(PSW & (F_Z|F_N)) {
		PC += OP1;
		next(8);
	} else {
		next(4);
	}
}

void mcs96_device::jc_rel8_full()
{
	OP1 = int8_t(read_pc());
	if(PSW & F_C) {
		PC += OP1;
		next(8);
	} else {
		next(4);
	}
}

void mcs96_device::jvt_rel8_full()
{
	OP1 = int8_t(read_pc());
	if(PSW & F_VT) {
		PSW &= ~F_VT;
		PC += OP1;
		next(8);
	} else {
		next(4);
	}
}

void mcs96_device::jv_rel8_full()
{
	OP1 = int8_t(read_pc());
	if(PSW & F_V) {
		PC += OP1;
		next(8);
	} else {
		next(4);
	}
}

void mcs96_device::jlt_rel8_full()
{
	OP1 = int8_t(read_pc());
	if(PSW & F_N) {
		PC += OP1;
		next(8);
	} else {
		next(4);
	}
}

void mcs96_device::je_rel8_full()
{
	OP1 = int8_t(read_pc());
	if(PSW & F_Z) {
		PC += OP1;
		next(8);
	} else {
		next(4);
	}
}

void mcs96_device::djnz_rrel8_full()
{
	OP2 = read_pc();
	OP1 = int8_t(read_pc());
	TMP = reg_r8(OP2);
	TMP = uint8_t(TMP-1);
	reg_w8(OP2, TMP);
	if(TMP) {
		PC += OP1;
		next(9);
	} else {
		next(5);
	}
}

void mcs96_device::br_indirect_1n_full()
{
	OPI = read_pc() & 0xfe;
	OP1 = reg_r16(OPI);
	PC = OP1;
	next(8);
}

void mcs96_device::ljmp_rel16_full()
{
	OP1 = read_pc();
	OP1 |= read_pc() << 8;
	PC += OP1;
	next(8);
}

void mcs96_device::lcall_rel16_full()
{
	OP1 = read_pc();
	OP1 |= read_pc() << 8;
	TMP = reg_r16(0x18);
	TMP -= 2;
	reg_w16(0x18, TMP);
	any_w16(TMP, PC);
	PC += OP1;
	next(13); // +3 for external sp
}

void mcs96_device::ret_none_full()
{
	TMP = reg_r16(0x18);
	reg_w16(0x18, TMP+2);
	PC = any_r16(TMP);
	next(12); // +4 for external sp
}

void mcs96_device::pushf_none_full()
{
	TMP = reg_r16(0x18);
	TMP -= 2;
	reg_w16(0x18, TMP);
	any_w16(TMP, PSW);
	PSW = 0x0000;
	check_irq();
	next_noirq(8); // +4 for external sp
}

void mcs96_device::popf_none_full()
{
	TMP = reg_r16(0x18);
	reg_w16(0x18, TMP+2);
	PSW = any_r16(TMP);
	check_irq();
	next_noirq(9); // +4 for external sp
}

void mcs96_device::pusha_none_full(){u16 sp=reg_r16(0x18);any_w16(sp-2,PSW);any_w16(sp-4,u16(mask1)|(u16(wsr)<<8));reg_w16(0x18,sp-4);PSW=0;mask1=0;check_irq();next_noirq(sp<=0x100?12:18);}
void mcs96_device::popa_none_full(){u16 sp=reg_r16(0x18),v=any_r16(sp);mask1=v;wsr=v>>8;PSW=any_r16(sp+2);reg_w16(0x18,sp+4);check_irq();next_noirq(sp<0x100?12:18);}
void mcs96_device::trap_none_full()
{
	TMP = reg_r16(0x18);
	TMP -= 2;
	reg_w16(0x18, TMP);
	any_w16(TMP, PC);
	PC  = any_r16(0x2010);
	next_noirq(21); // +3 for external sp
}

void mcs96_device::clrc_none_full()
{
	PSW &= ~F_C;
	next(4);
}

void mcs96_device::setc_none_full()
{
	PSW |= F_C;
	next(4);
}

void mcs96_device::di_none_full()
{
	PSW &= ~F_I;
	check_irq();
	next_noirq(4);
}

void mcs96_device::ei_none_full()
{
	PSW |= F_I;
	check_irq();
	next_noirq(4);
}

void mcs96_device::clrvt_none_full()
{
	PSW &= ~F_VT;
	next(4);
}

void mcs96_device::nop_none_full()
{
	next(4);
}

void mcs96_device::rst_none_full()
{
 resets++;reset_pc=PPC;
	next(4);
	device_reset();
}

void mcs96_device::fetch_full()
{
	m_long_index = false;
	if(irq_requested) {
		int level;
		unsigned active=(pending1&128)?0x8000:((unsigned(pending1&mask1&127)<<8)|(PSW&pending_irq));
        for(level=15;level>=0&&!(active&(1u<<level));level--);
        assert(level>=0);if(level>=8)pending1 &= ~(1u<<(level-8));else pending_irq &= ~(1u<<level);
		OP1 = level;
		standard_irq_callback(OP1, PC);
		TMP = reg_r16(0x18);
		TMP -= 2;
		reg_w16(0x18, TMP);
		any_w16(TMP, PC);
		cycles+=2*(TMP<0x100?16:18);events();
 PC = any_r16((OP1>=8?0x2030+2*(OP1-8):0x2000+2*OP1));
		check_irq();
	}
	PPC = PC;
	if(debugger_enabled())
		debugger_instruction_hook(PC);
	OP1 = read_pc();
	if(OP1 == 0xfe) {
		OP1 = read_pc();
		inst_state = 0x100 | OP1;
	} else
		inst_state = OP1;
}

void mcs96_device::fetch_noirq_full()
{
	m_long_index = false;
	PPC = PC;
	if(debugger_enabled())
		debugger_instruction_hook(PC);
	OP1 = read_pc();
	if(OP1 == 0xfe) {
		OP1 = read_pc();
		inst_state = 0x100 | OP1;
	} else
		inst_state = OP1;
}

void mcs96_device::do_exec_full()
{
	switch(inst_state) {
	case 0x000: skip_immed_1b_full(); break;
	case 0x001: clr_direct_1w_full(); break;
	case 0x002: not_direct_1w_full(); break;
	case 0x003: neg_direct_1w_full(); break;
	case 0x004: xch_direct_2w_full(); break;
	case 0x005: dec_direct_1w_full(); break;
	case 0x006: ext_direct_1w_full(); break;
	case 0x007: inc_direct_1w_full(); break;
	case 0x008: shr_immed_or_reg_2w_full(); break;
	case 0x009: shl_immed_or_reg_2w_full(); break;
	case 0x00a: shra_immed_or_reg_2w_full(); break;
	case 0x00c: shrl_immed_or_reg_2w_full(); break;
	case 0x00d: shll_immed_or_reg_2w_full(); break;
	case 0x00e: shral_immed_or_reg_2w_full(); break;
	case 0x00f: norml_direct_2e_full(); break;
	case 0x011: clrb_direct_1b_full(); break;
	case 0x012: notb_direct_1b_full(); break;
	case 0x013: negb_direct_1b_full(); break;
	case 0x014: xchb_direct_2b_full(); break;
	case 0x015: decb_direct_1b_full(); break;
	case 0x016: extb_direct_1b_full(); break;
	case 0x017: incb_direct_1b_full(); break;
	case 0x018: shrb_immed_or_reg_2b_full(); break;
	case 0x019: shlb_immed_or_reg_2b_full(); break;
	case 0x01a: shrab_immed_or_reg_2b_full(); break;
	case 0x020: sjmp_rel11_full(); break;
	case 0x021: sjmp_rel11_full(); break;
	case 0x022: sjmp_rel11_full(); break;
	case 0x023: sjmp_rel11_full(); break;
	case 0x024: sjmp_rel11_full(); break;
	case 0x025: sjmp_rel11_full(); break;
	case 0x026: sjmp_rel11_full(); break;
	case 0x027: sjmp_rel11_full(); break;
	case 0x028: scall_rel11_full(); break;
	case 0x029: scall_rel11_full(); break;
	case 0x02a: scall_rel11_full(); break;
	case 0x02b: scall_rel11_full(); break;
	case 0x02c: scall_rel11_full(); break;
	case 0x02d: scall_rel11_full(); break;
	case 0x02e: scall_rel11_full(); break;
	case 0x02f: scall_rel11_full(); break;
	case 0x030: jbc_brrel8_full(); break;
	case 0x031: jbc_brrel8_full(); break;
	case 0x032: jbc_brrel8_full(); break;
	case 0x033: jbc_brrel8_full(); break;
	case 0x034: jbc_brrel8_full(); break;
	case 0x035: jbc_brrel8_full(); break;
	case 0x036: jbc_brrel8_full(); break;
	case 0x037: jbc_brrel8_full(); break;
	case 0x038: jbs_brrel8_full(); break;
	case 0x039: jbs_brrel8_full(); break;
	case 0x03a: jbs_brrel8_full(); break;
	case 0x03b: jbs_brrel8_full(); break;
	case 0x03c: jbs_brrel8_full(); break;
	case 0x03d: jbs_brrel8_full(); break;
	case 0x03e: jbs_brrel8_full(); break;
	case 0x03f: jbs_brrel8_full(); break;
	case 0x040: and_direct_3w_full(); break;
	case 0x041: and_immed_3w_full(); break;
	case 0x042: and_indirect_3w_full(); break;
	case 0x043: and_indexed_3w_full(); break;
	case 0x044: add_direct_3w_full(); break;
	case 0x045: add_immed_3w_full(); break;
	case 0x046: add_indirect_3w_full(); break;
	case 0x047: add_indexed_3w_full(); break;
	case 0x048: sub_direct_3w_full(); break;
	case 0x049: sub_immed_3w_full(); break;
	case 0x04a: sub_indirect_3w_full(); break;
	case 0x04b: sub_indexed_3w_full(); break;
	case 0x04c: mulu_direct_3w_full(); break;
	case 0x04d: mulu_immed_3w_full(); break;
	case 0x04e: mulu_indirect_3w_full(); break;
	case 0x04f: mulu_indexed_3w_full(); break;
	case 0x050: andb_direct_3b_full(); break;
	case 0x051: andb_immed_3b_full(); break;
	case 0x052: andb_indirect_3b_full(); break;
	case 0x053: andb_indexed_3b_full(); break;
	case 0x054: addb_direct_3b_full(); break;
	case 0x055: addb_immed_3b_full(); break;
	case 0x056: addb_indirect_3b_full(); break;
	case 0x057: addb_indexed_3b_full(); break;
	case 0x058: subb_direct_3b_full(); break;
	case 0x059: subb_immed_3b_full(); break;
	case 0x05a: subb_indirect_3b_full(); break;
	case 0x05b: subb_indexed_3b_full(); break;
	case 0x05c: mulub_direct_3e_full(); break;
	case 0x05d: mulub_immed_3e_full(); break;
	case 0x05e: mulub_indirect_3e_full(); break;
	case 0x05f: mulub_indexed_3e_full(); break;
	case 0x060: and_direct_2w_full(); break;
	case 0x061: and_immed_2w_full(); break;
	case 0x062: and_indirect_2w_full(); break;
	case 0x063: and_indexed_2w_full(); break;
	case 0x064: add_direct_2w_full(); break;
	case 0x065: add_immed_2w_full(); break;
	case 0x066: add_indirect_2w_full(); break;
	case 0x067: add_indexed_2w_full(); break;
	case 0x068: sub_direct_2w_full(); break;
	case 0x069: sub_immed_2w_full(); break;
	case 0x06a: sub_indirect_2w_full(); break;
	case 0x06b: sub_indexed_2w_full(); break;
	case 0x06c: mulu_direct_2w_full(); break;
	case 0x06d: mulu_immed_2w_full(); break;
	case 0x06e: mulu_indirect_2w_full(); break;
	case 0x06f: mulu_indexed_2w_full(); break;
	case 0x070: andb_direct_2b_full(); break;
	case 0x071: andb_immed_2b_full(); break;
	case 0x072: andb_indirect_2b_full(); break;
	case 0x073: andb_indexed_2b_full(); break;
	case 0x074: addb_direct_2b_full(); break;
	case 0x075: addb_immed_2b_full(); break;
	case 0x076: addb_indirect_2b_full(); break;
	case 0x077: addb_indexed_2b_full(); break;
	case 0x078: subb_direct_2b_full(); break;
	case 0x079: subb_immed_2b_full(); break;
	case 0x07a: subb_indirect_2b_full(); break;
	case 0x07b: subb_indexed_2b_full(); break;
	case 0x07c: mulub_direct_2b_full(); break;
	case 0x07d: mulub_immed_2b_full(); break;
	case 0x07e: mulub_indirect_2b_full(); break;
	case 0x07f: mulub_indexed_2b_full(); break;
	case 0x080: or_direct_2w_full(); break;
	case 0x081: or_immed_2w_full(); break;
	case 0x082: or_indirect_2w_full(); break;
	case 0x083: or_indexed_2w_full(); break;
	case 0x084: xor_direct_2w_full(); break;
	case 0x085: xor_immed_2w_full(); break;
	case 0x086: xor_indirect_2w_full(); break;
	case 0x087: xor_indexed_2w_full(); break;
	case 0x088: cmp_direct_2w_full(); break;
	case 0x089: cmp_immed_2w_full(); break;
	case 0x08a: cmp_indirect_2w_full(); break;
	case 0x08b: cmp_indexed_2w_full(); break;
	case 0x08c: divu_direct_2w_full(); break;
	case 0x08d: divu_immed_2w_full(); break;
	case 0x08e: divu_indirect_2w_full(); break;
	case 0x08f: divu_indexed_2w_full(); break;
	case 0x090: orb_direct_2b_full(); break;
	case 0x091: orb_immed_2b_full(); break;
	case 0x092: orb_indirect_2b_full(); break;
	case 0x093: orb_indexed_2b_full(); break;
	case 0x094: xorb_direct_2b_full(); break;
	case 0x095: xorb_immed_2b_full(); break;
	case 0x096: xorb_indirect_2b_full(); break;
	case 0x097: xorb_indexed_2b_full(); break;
	case 0x098: cmpb_direct_2b_full(); break;
	case 0x099: cmpb_immed_2b_full(); break;
	case 0x09a: cmpb_indirect_2b_full(); break;
	case 0x09b: cmpb_indexed_2b_full(); break;
	case 0x09c: divub_direct_2e_full(); break;
	case 0x09d: divub_immed_2e_full(); break;
	case 0x09e: divub_indirect_2w_full(); break;
	case 0x09f: divub_indexed_2w_full(); break;
	case 0x0a0: ld_direct_2w_full(); break;
	case 0x0a1: ld_immed_2w_full(); break;
	case 0x0a2: ld_indirect_2w_full(); break;
	case 0x0a3: ld_indexed_2w_full(); break;
	case 0x0a4: addc_direct_2w_full(); break;
	case 0x0a5: addc_immed_2w_full(); break;
	case 0x0a6: addc_indirect_2w_full(); break;
	case 0x0a7: addc_indexed_2w_full(); break;
	case 0x0a8: subc_direct_2w_full(); break;
	case 0x0a9: subc_immed_2w_full(); break;
	case 0x0aa: subc_indirect_2w_full(); break;
	case 0x0ab: subc_indexed_2w_full(); break;
	case 0x0ac: ldbze_direct_2e_full(); break;
	case 0x0ad: ldbze_immed_2e_full(); break;
	case 0x0ae: ldbze_indirect_2w_full(); break;
	case 0x0af: ldbze_indexed_2w_full(); break;
	case 0x0b0: ldb_direct_2b_full(); break;
	case 0x0b1: ldb_immed_2b_full(); break;
	case 0x0b2: ldb_indirect_2b_full(); break;
	case 0x0b3: ldb_indexed_2b_full(); break;
	case 0x0b4: addcb_direct_2b_full(); break;
	case 0x0b5: addcb_immed_2b_full(); break;
	case 0x0b6: addcb_indirect_2b_full(); break;
	case 0x0b7: addcb_indexed_2b_full(); break;
	case 0x0b8: subcb_direct_2b_full(); break;
	case 0x0b9: subcb_immed_2b_full(); break;
	case 0x0ba: subcb_indirect_2b_full(); break;
	case 0x0bb: subcb_indexed_2b_full(); break;
	case 0x0bc: ldbse_direct_2e_full(); break;
	case 0x0bd: ldbse_immed_2e_full(); break;
	case 0x0be: ldbse_indirect_2w_full(); break;
	case 0x0bf: ldbse_indexed_2w_full(); break;
	case 0x0c0: st_direct_2w_full(); break;
	case 0x0c2: st_indirect_2w_full(); break;
	case 0x0c3: st_indexed_2w_full(); break;
	case 0x0c4: stb_direct_2b_full(); break;
 case 0x0c5: {
  const u8 src=read_pc(), dst=read_pc();
  const u32 a=u32(reg_r16(dst)) | (u32(reg_r16(u8(dst+2)))<<16);
  const u32 b=u32(reg_r16(src)) | (u32(reg_r16(u8(src+2)))<<16);
  const u32 d=a-b;
  const bool v=((a^b)&(a^d)&0x80000000u)!=0;
  PSW &= ~(F_N|F_V|F_Z|F_C);
  if(!d) PSW|=F_Z;
  if(bool(d&0x80000000u)!=v) PSW|=F_N;
  if(a>=b) PSW|=F_C;
  if(v) PSW|=F_V|F_VT;
  next(7); break;
 }
	case 0x0c6: stb_indirect_2b_full(); break;
	case 0x0c7: stb_indexed_2b_full(); break;
	case 0x0c8: push_direct_1w_full(); break;
	case 0x0c9: push_immed_1w_full(); break;
	case 0x0ca: push_indirect_1w_full(); break;
	case 0x0cb: push_indexed_1w_full(); break;
	case 0x0cc: pop_direct_1w_full(); break;
	case 0x0ce: pop_indirect_1w_full(); break;
	case 0x0cf: pop_indexed_1w_full(); break;
	case 0x0d0: jnst_rel8_full(); break;
	case 0x0d1: jnh_rel8_full(); break;
	case 0x0d2: jgt_rel8_full(); break;
	case 0x0d3: jnc_rel8_full(); break;
	case 0x0d4: jnvt_rel8_full(); break;
	case 0x0d5: jnv_rel8_full(); break;
	case 0x0d6: jge_rel8_full(); break;
	case 0x0d7: jne_rel8_full(); break;
	case 0x0d8: jst_rel8_full(); break;
	case 0x0d9: jh_rel8_full(); break;
	case 0x0da: jle_rel8_full(); break;
	case 0x0db: jc_rel8_full(); break;
	case 0x0dc: jvt_rel8_full(); break;
	case 0x0dd: jv_rel8_full(); break;
	case 0x0de: jlt_rel8_full(); break;
	case 0x0df: je_rel8_full(); break;
	case 0x0e0: djnz_rrel8_full(); break;
 case 0x0e1: {
  const u8 r=read_pc(); const int disp=int8_t(read_pc());
  const u16 count=u16(reg_r16(r)-1); reg_w16(r,count);
  if(count) PC=u16(PC+disp);
  next(count?9:5); break;
 }
	case 0x0e3: br_indirect_1n_full(); break;
	case 0x0e7: ljmp_rel16_full(); break;
	case 0x0ef: lcall_rel16_full(); break;
	case 0x0f0: ret_none_full(); break;
	case 0x0f2: pushf_none_full(); break;
	case 0x0f3: popf_none_full(); break;
	case 0x0f4: pusha_none_full(); break;
 case 0x0f5: popa_none_full(); break;
 case 0x0f7: trap_none_full(); break;
	case 0x0f8: clrc_none_full(); break;
	case 0x0f9: setc_none_full(); break;
	case 0x0fa: di_none_full(); break;
	case 0x0fb: ei_none_full(); break;
	case 0x0fc: clrvt_none_full(); break;
	case 0x0fd: nop_none_full(); break;
	case 0x0ff: rst_none_full(); break;
	case 0x100: skip_immed_1b_full(); break;
	case 0x101: clr_direct_1w_full(); break;
	case 0x102: not_direct_1w_full(); break;
	case 0x103: neg_direct_1w_full(); break;
	case 0x104: xch_direct_2w_full(); break;
	case 0x105: dec_direct_1w_full(); break;
	case 0x106: ext_direct_1w_full(); break;
	case 0x107: inc_direct_1w_full(); break;
	case 0x108: shr_immed_or_reg_2w_full(); break;
	case 0x109: shl_immed_or_reg_2w_full(); break;
	case 0x10a: shra_immed_or_reg_2w_full(); break;
	case 0x10c: shrl_immed_or_reg_2w_full(); break;
	case 0x10d: shll_immed_or_reg_2w_full(); break;
	case 0x10e: shral_immed_or_reg_2w_full(); break;
	case 0x10f: norml_direct_2e_full(); break;
	case 0x111: clrb_direct_1b_full(); break;
	case 0x112: notb_direct_1b_full(); break;
	case 0x113: negb_direct_1b_full(); break;
	case 0x114: xchb_direct_2b_full(); break;
	case 0x115: decb_direct_1b_full(); break;
	case 0x116: extb_direct_1b_full(); break;
	case 0x117: incb_direct_1b_full(); break;
	case 0x118: shrb_immed_or_reg_2b_full(); break;
	case 0x119: shlb_immed_or_reg_2b_full(); break;
	case 0x11a: shrab_immed_or_reg_2b_full(); break;
	case 0x120: sjmp_rel11_full(); break;
	case 0x121: sjmp_rel11_full(); break;
	case 0x122: sjmp_rel11_full(); break;
	case 0x123: sjmp_rel11_full(); break;
	case 0x124: sjmp_rel11_full(); break;
	case 0x125: sjmp_rel11_full(); break;
	case 0x126: sjmp_rel11_full(); break;
	case 0x127: sjmp_rel11_full(); break;
	case 0x128: scall_rel11_full(); break;
	case 0x129: scall_rel11_full(); break;
	case 0x12a: scall_rel11_full(); break;
	case 0x12b: scall_rel11_full(); break;
	case 0x12c: scall_rel11_full(); break;
	case 0x12d: scall_rel11_full(); break;
	case 0x12e: scall_rel11_full(); break;
	case 0x12f: scall_rel11_full(); break;
	case 0x130: jbc_brrel8_full(); break;
	case 0x131: jbc_brrel8_full(); break;
	case 0x132: jbc_brrel8_full(); break;
	case 0x133: jbc_brrel8_full(); break;
	case 0x134: jbc_brrel8_full(); break;
	case 0x135: jbc_brrel8_full(); break;
	case 0x136: jbc_brrel8_full(); break;
	case 0x137: jbc_brrel8_full(); break;
	case 0x138: jbs_brrel8_full(); break;
	case 0x139: jbs_brrel8_full(); break;
	case 0x13a: jbs_brrel8_full(); break;
	case 0x13b: jbs_brrel8_full(); break;
	case 0x13c: jbs_brrel8_full(); break;
	case 0x13d: jbs_brrel8_full(); break;
	case 0x13e: jbs_brrel8_full(); break;
	case 0x13f: jbs_brrel8_full(); break;
	case 0x140: and_direct_3w_full(); break;
	case 0x141: and_immed_3w_full(); break;
	case 0x142: and_indirect_3w_full(); break;
	case 0x143: and_indexed_3w_full(); break;
	case 0x144: add_direct_3w_full(); break;
	case 0x145: add_immed_3w_full(); break;
	case 0x146: add_indirect_3w_full(); break;
	case 0x147: add_indexed_3w_full(); break;
	case 0x148: sub_direct_3w_full(); break;
	case 0x149: sub_immed_3w_full(); break;
	case 0x14a: sub_indirect_3w_full(); break;
	case 0x14b: sub_indexed_3w_full(); break;
	case 0x14c: mul_direct_3w_full(); break;
	case 0x14d: mul_immed_3w_full(); break;
	case 0x14e: mul_indirect_3w_full(); break;
	case 0x14f: mul_indexed_3w_full(); break;
	case 0x150: andb_direct_3b_full(); break;
	case 0x151: andb_immed_3b_full(); break;
	case 0x152: andb_indirect_3b_full(); break;
	case 0x153: andb_indexed_3b_full(); break;
	case 0x154: addb_direct_3b_full(); break;
	case 0x155: addb_immed_3b_full(); break;
	case 0x156: addb_indirect_3b_full(); break;
	case 0x157: addb_indexed_3b_full(); break;
	case 0x158: subb_direct_3b_full(); break;
	case 0x159: subb_immed_3b_full(); break;
	case 0x15a: subb_indirect_3b_full(); break;
	case 0x15b: subb_indexed_3b_full(); break;
	case 0x15c: mulb_direct_3e_full(); break;
	case 0x15d: mulb_immed_3e_full(); break;
	case 0x15e: mulb_indirect_3e_full(); break;
	case 0x15f: mulb_indexed_3e_full(); break;
	case 0x160: and_direct_2w_full(); break;
	case 0x161: and_immed_2w_full(); break;
	case 0x162: and_indirect_2w_full(); break;
	case 0x163: and_indexed_2w_full(); break;
	case 0x164: add_direct_2w_full(); break;
	case 0x165: add_immed_2w_full(); break;
	case 0x166: add_indirect_2w_full(); break;
	case 0x167: add_indexed_2w_full(); break;
	case 0x168: sub_direct_2w_full(); break;
	case 0x169: sub_immed_2w_full(); break;
	case 0x16a: sub_indirect_2w_full(); break;
	case 0x16b: sub_indexed_2w_full(); break;
	case 0x16c: mul_direct_2w_full(); break;
	case 0x16d: mul_immed_2w_full(); break;
	case 0x16e: mul_indirect_2w_full(); break;
	case 0x16f: mul_indexed_2w_full(); break;
	case 0x170: andb_direct_2b_full(); break;
	case 0x171: andb_immed_2b_full(); break;
	case 0x172: andb_indirect_2b_full(); break;
	case 0x173: andb_indexed_2b_full(); break;
	case 0x174: addb_direct_2b_full(); break;
	case 0x175: addb_immed_2b_full(); break;
	case 0x176: addb_indirect_2b_full(); break;
	case 0x177: addb_indexed_2b_full(); break;
	case 0x178: subb_direct_2b_full(); break;
	case 0x179: subb_immed_2b_full(); break;
	case 0x17a: subb_indirect_2b_full(); break;
	case 0x17b: subb_indexed_2b_full(); break;
	case 0x17c: mulb_direct_2b_full(); break;
	case 0x17d: mulb_immed_2b_full(); break;
	case 0x17e: mulb_indirect_2b_full(); break;
	case 0x17f: mulb_indexed_2b_full(); break;
	case 0x180: or_direct_2w_full(); break;
	case 0x181: or_immed_2w_full(); break;
	case 0x182: or_indirect_2w_full(); break;
	case 0x183: or_indexed_2w_full(); break;
	case 0x184: xor_direct_2w_full(); break;
	case 0x185: xor_immed_2w_full(); break;
	case 0x186: xor_indirect_2w_full(); break;
	case 0x187: xor_indexed_2w_full(); break;
	case 0x188: cmp_direct_2w_full(); break;
	case 0x189: cmp_immed_2w_full(); break;
	case 0x18a: cmp_indirect_2w_full(); break;
	case 0x18b: cmp_indexed_2w_full(); break;
	case 0x18c: div_direct_2w_full(); break;
	case 0x18d: div_immed_2w_full(); break;
	case 0x18e: div_indirect_2w_full(); break;
	case 0x18f: div_indexed_2w_full(); break;
	case 0x190: orb_direct_2b_full(); break;
	case 0x191: orb_immed_2b_full(); break;
	case 0x192: orb_indirect_2b_full(); break;
	case 0x193: orb_indexed_2b_full(); break;
	case 0x194: xorb_direct_2b_full(); break;
	case 0x195: xorb_immed_2b_full(); break;
	case 0x196: xorb_indirect_2b_full(); break;
	case 0x197: xorb_indexed_2b_full(); break;
	case 0x198: cmpb_direct_2b_full(); break;
	case 0x199: cmpb_immed_2b_full(); break;
	case 0x19a: cmpb_indirect_2b_full(); break;
	case 0x19b: cmpb_indexed_2b_full(); break;
	case 0x19c: divb_direct_2e_full(); break;
	case 0x19d: divb_immed_2e_full(); break;
	case 0x19e: divb_indirect_2w_full(); break;
	case 0x19f: divb_indexed_2w_full(); break;
	case 0x1a0: ld_direct_2w_full(); break;
	case 0x1a1: ld_immed_2w_full(); break;
	case 0x1a2: ld_indirect_2w_full(); break;
	case 0x1a3: ld_indexed_2w_full(); break;
	case 0x1a4: addc_direct_2w_full(); break;
	case 0x1a5: addc_immed_2w_full(); break;
	case 0x1a6: addc_indirect_2w_full(); break;
	case 0x1a7: addc_indexed_2w_full(); break;
	case 0x1a8: subc_direct_2w_full(); break;
	case 0x1a9: subc_immed_2w_full(); break;
	case 0x1aa: subc_indirect_2w_full(); break;
	case 0x1ab: subc_indexed_2w_full(); break;
	case 0x1ac: ldbze_direct_2e_full(); break;
	case 0x1ad: ldbze_immed_2e_full(); break;
	case 0x1ae: ldbze_indirect_2w_full(); break;
	case 0x1af: ldbze_indexed_2w_full(); break;
	case 0x1b0: ldb_direct_2b_full(); break;
	case 0x1b1: ldb_immed_2b_full(); break;
	case 0x1b2: ldb_indirect_2b_full(); break;
	case 0x1b3: ldb_indexed_2b_full(); break;
	case 0x1b4: addcb_direct_2b_full(); break;
	case 0x1b5: addcb_immed_2b_full(); break;
	case 0x1b6: addcb_indirect_2b_full(); break;
	case 0x1b7: addcb_indexed_2b_full(); break;
	case 0x1b8: subcb_direct_2b_full(); break;
	case 0x1b9: subcb_immed_2b_full(); break;
	case 0x1ba: subcb_indirect_2b_full(); break;
	case 0x1bb: subcb_indexed_2b_full(); break;
	case 0x1bc: ldbse_direct_2e_full(); break;
	case 0x1bd: ldbse_immed_2e_full(); break;
	case 0x1be: ldbse_indirect_2w_full(); break;
	case 0x1bf: ldbse_indexed_2w_full(); break;
	case 0x1c0: st_direct_2w_full(); break;
	case 0x1c2: st_indirect_2w_full(); break;
	case 0x1c3: st_indexed_2w_full(); break;
	case 0x1c4: stb_direct_2b_full(); break;
	case 0x1c6: stb_indirect_2b_full(); break;
	case 0x1c7: stb_indexed_2b_full(); break;
	case 0x1c8: push_direct_1w_full(); break;
	case 0x1c9: push_immed_1w_full(); break;
	case 0x1ca: push_indirect_1w_full(); break;
	case 0x1cb: push_indexed_1w_full(); break;
	case 0x1cc: pop_direct_1w_full(); break;
	case 0x1ce: pop_indirect_1w_full(); break;
	case 0x1cf: pop_indexed_1w_full(); break;
	case 0x1d0: jnst_rel8_full(); break;
	case 0x1d1: jnh_rel8_full(); break;
	case 0x1d2: jgt_rel8_full(); break;
	case 0x1d3: jnc_rel8_full(); break;
	case 0x1d4: jnvt_rel8_full(); break;
	case 0x1d5: jnv_rel8_full(); break;
	case 0x1d6: jge_rel8_full(); break;
	case 0x1d7: jne_rel8_full(); break;
	case 0x1d8: jst_rel8_full(); break;
	case 0x1d9: jh_rel8_full(); break;
	case 0x1da: jle_rel8_full(); break;
	case 0x1db: jc_rel8_full(); break;
	case 0x1dc: jvt_rel8_full(); break;
	case 0x1dd: jv_rel8_full(); break;
	case 0x1de: jlt_rel8_full(); break;
	case 0x1df: je_rel8_full(); break;
	case 0x1e0: djnz_rrel8_full(); break;
	case 0x1e3: br_indirect_1n_full(); break;
	case 0x1e7: ljmp_rel16_full(); break;
	case 0x1ef: lcall_rel16_full(); break;
	case 0x1f0: ret_none_full(); break;
	case 0x1f2: pushf_none_full(); break;
	case 0x1f3: popf_none_full(); break;
	case 0x1f7: trap_none_full(); break;
	case 0x1f8: clrc_none_full(); break;
	case 0x1f9: setc_none_full(); break;
	case 0x1fa: di_none_full(); break;
	case 0x1fb: ei_none_full(); break;
	case 0x1fc: clrvt_none_full(); break;
	case 0x1fd: nop_none_full(); break;
	case 0x1ff: rst_none_full(); break;
	case 0x200: fetch_full(); break;
	case 0x201: fetch_noirq_full(); break;
 default: throw std::runtime_error("unsupported opcode");
	}
}


void step(mcs96_device &c){c.tick();c.do_exec_full();c.do_exec_full();if(c.inst_state<0x200)throw std::runtime_error("incomplete instruction");c.tick();if(false)printf("TRACE %04X -> %04X r1c=%02X r1e=%02X r20=%04X psw=%04X\n",c.PPC,c.PC,c.mem[0x1c],c.mem[0x1e],c.reg_r16(0x20),c.PSW);}
void run(mcs96_device &c,u16 stop,int limit){for(int i=0;i<limit;i++){if(c.PC==stop)return;step(c);}throw std::runtime_error("step limit");}
void poll(mcs96_device &c){c.PC=0xfa74;c.inst_state=0x200;c.reg_w16(0x18,0x47f0);run(c,0xbd31,500);if(c.reg_r16(0x18)!=0x47f0)throw std::runtime_error("stack imbalance");}
void send(mcs96_device &c,std::vector<u8> b){for(auto v:b){c.receive(v);poll(c);printf(" RX %02X state=%02X echo=%02X\n",v,c.mem[0x4806],c.mem[0x480b]);}}





int regression(int argc,char**argv){for(unsigned cmd=0;cmd<256;cmd++){mcs96_device c;c.device_reset();c.hcmd=cmd&~64;c.commit(2);c.cycles=32;c.events();unsigned a=cmd&15;unsigned expected=a<6?1u<<a:a==6?3:a==7?12:a==14?64:a==15?128:0;assert(c.any_r8(0x17)==expected);assert(c.any_r8(0x17)==0);c.wsr=15;c.pending_irq=0;c.any_w8(0x17,cmd);assert(c.pending_irq==0);c.wsr=0;assert(c.any_r8(0x17)==cmd);}puts("IOS2 256 cases PASS");{mcs96_device c;c.device_reset();c.holding_valid=true;assert((c.any_r8(0x15)&192)==192);puts("IOS0 holding flag PASS");}for(unsigned lock=0;lock<2;lock++)for(unsigned enable=0;enable<2;enable++)for(unsigned timer=0;timer<2;timer++){mcs96_device c;c.device_reset();c.ioc2=enable?64:0;c.hcmd=8|(lock?128:0)|(timer?64:0);c.commit(timer?1:2);c.cycles=32;c.events();if(timer)c.t2edge();assert(c.ios1&1);assert(c.cam.size()==(lock&&enable?1:0));if(lock&&enable){c.ios1=0;if(timer){c.reset_t2();c.cycles+=48;c.events();c.t2edge();}else{c.cycles+=65536ull*16;c.events();}assert(c.ios1&1);assert(c.cam.size()==1);}}puts("CAM lock 8 cases PASS");{for(unsigned v=0;v<256;v++){mcs96_device c;c.device_reset();for(unsigned n=0;n<9;n++){c.commit(n+100);c.cycles+=16;c.events();}assert(c.cam.size()==8&&c.holding_valid);c.any_w8(11,v);assert(c.cam.size()==((v&128)?0:8));assert(c.holding_valid==!(v&128));assert(c.ioc2==(v&127));}puts("CAM clear 256 cases PASS");}for(unsigned i=0;i<65536;i++){mcs96_device c;c.device_reset();c.t2count=i;c.capture_t2(true);assert(c.pending1&8);c.wsr=15;assert(c.any_r16(12)==i);c.pending1=0;c.t2count=i+1;c.capture_t2(true);assert(!c.pending1&&c.any_r16(12)==i);c.capture_t2(false);assert(!c.pending1);c.capture_t2(true);assert((c.pending1&8)&&c.any_r16(12)==u16(i+1));c.wsr=14;assert(c.any_r16(12)==u16(i+1));c.any_w16(12,i);assert(c.any_r16(12)==i);c.wsr=0;assert(c.any_r16(12)==u16(i+1));}puts("Timer2 capture 65536 cases PASS");unsigned cases=0;for(unsigned mode=0;mode<2;mode++)for(unsigned down=0;down<2;down++)for(unsigned en=0;en<2;en++){mcs96_device c;c.device_reset();c.any_w8(11,2|(mode?32:0));c.t2down=down;c.ioc1=en?8:0;for(unsigned i=0;i<65536;i++){c.t2count=i;c.pending1=c.pending_irq=c.ios1=0;c.cycles+=16;c.events();c.t2edge();unsigned boundary=mode?(down?0x8000:0x7fff):(down?0:0xffff);assert(c.t2count==u16(i+(down?-1:1)));assert(bool(c.pending1&16)==(i==boundary));assert(bool(c.pending_irq&1)==(en&&i==boundary));assert(bool(c.ios1&16)==(i==boundary));cases++;}}printf("Timer2 boundary tests %u PASS\n",cases);{mcs96_device c;c.device_reset();c.any_w8(11,0x22);c.any_w8(3,0x55);c.any_w8(0x15,0x84);c.any_w8(0x14,15);assert(c.any_r8(11)==0xa2&&c.any_r8(3)==0x55&&c.any_r8(0x15)==0x86);puts("WSR15 partial readback PASS");}unsigned tested=0;for(unsigned sp:{0x100,0x5000})for(unsigned w:{0,14,15})for(unsigned m=0;m<256;m++) {mcs96_device c;c.device_reset();c.reg_w16(0x18,sp);c.PSW=0xa255;c.mask1=m;c.wsr=w;c.mem[0x8000]=0xf4;c.mem[0x8001]=0xf5;c.PC=0x8000;step(c);assert(c.reg_r16(0x18)==sp-4&&c.PSW==0&&c.mask1==0&&c.wsr==w);assert(c.any_r16(sp-4)==(m|(w<<8))&&c.any_r16(sp-2)==0xa255);assert(c.cycles==(sp==0x100?24:36));step(c);assert(c.PSW==0xa255&&c.mask1==m&&c.wsr==w&&c.reg_r16(0x18)==sp);assert(c.cycles==(sp==0x100?48:72));tested++;}printf("PUSHA POPA round trips %u PASS\n",tested);for(unsigned mode=0;mode<2;mode++){mcs96_device c;c.device_reset();c.ioc1=mode?128:0;for(unsigned n=1;n<=7;n++){c.captures.push_back({u16(n),1});c.hsi_irq();assert(bool(c.pending1&4)==(n==4));assert(bool(c.pending1&64)==(n==6));assert(bool(c.pending_irq&4)==(mode&&n==6));c.pending1=c.pending_irq=0;}c.captures.resize(3);c.hsi_irq();c.captures.resize(6);c.hsi_irq();assert(c.pending1==68);c.any_w8(0x13,68);c.PSW=c.F_I|4;c.pending_irq=4;c.check_irq();c.reg_w16(0x18,0x100);c.mem[0x203c]=0x00;c.mem[0x203d]=0x90;c.fetch_full();assert(c.PPC==0x9000&&c.pending1==4&&c.pending_irq==4);}puts("HSI threshold and priority tests PASS (2 modes)");for(unsigned en=0;en<2;en++){mcs96_device c;c.device_reset();c.ioc1=en?4:0;c.cycles=16ull*65536-2;c.events();assert(!(c.pending_irq&1));c.cycles+=2;c.events();assert(bool(c.pending_irq&1)==bool(en));assert(c.any_r8(0x16)&32);assert(!(c.any_r8(0x16)&32));}puts("Timer1 overflow tests 2/2 PASS");for(unsigned period:{1200,12000,120000}){mcs96_device c;std::ifstream f(argv[1],std::ios::binary),g(argv[2],std::ios::binary);f.read((char*)c.mem.data()+0x8000,32768);g.read((char*)c.mem.data()+0x2000,8192);assert(f.gcount()==32768&&g.gcount()==8192);c.device_reset();u64 edge=period;bool level=false;bool started=false;unsigned count=0;std::array<unsigned,65536> hits{};for(unsigned j=0;j<4000000;j++){while(c.cycles>=edge){level=!level;c.hsi_pin(1,level);edge+=period;}u16 pc=c.PC;if(pc==0x8ab2)started=true;if(started)hits[pc]++;try{step(c);}catch(std::exception&e){printf("ERROR %04X %s\n",pc,e.what());break;}if(started&&pc>=0x8ab2&&pc<0x8b00&&count++<40)printf("%u %04X -> %04X T2=%u R24=%u PSW=%04X\n",period,pc,c.PC,c.t2count,c.reg_r16(0x24),c.PSW);}printf("SUMMARY %u started=%d PC=%04X wd=%u\n",period,started,c.PC,c.wd_resets);for(unsigned p=0x8ab2;p<0x8c00;p++)if(hits[p])printf("HIT %04X %u\n",p,hits[p]);}return 0;}
