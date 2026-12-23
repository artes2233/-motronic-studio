#include "core58.inc"
#include <iostream>
#include "zero_wire_peer.h"
static void ck(bool b,const char* why){if(!b)throw std::runtime_error(why);}
static void at(mcs96_device& d,u64 t){d.cycles=t;d.events();}
static void feed(mcs96_device& d,void*){wire_tick(d);}
static void init(mcs96_device& d,unsigned mode){
 d.device_reset(); d.echo=false;d.any_w8(14,0);d.any_w8(14,128);d.any_w8(17,8|mode);
 plan=WirePlan{};guest_rx=WireUartRx{};peer_rx=WireUartRx{};guest_tx=WireGuestTx{};guest_completed=guest_errors=0;
}
static void rx(unsigned mode,bool drain,bool bad){
 mcs96_device d;init(d,mode);d.inject=feed;
 const unsigned cells=mode==3?11:10; const u64 first=32,next=first+16*cells,last=first+16*(cells-2)+8,last2=next+16*(cells-2)+8;
 plan.host.push_back({first,bad?0u:0xa5u,bad?32ull:16ull,1,cells});
 if(!bad)plan.host.push_back({next,0x3e,16,1,cells});
 at(d,last-2);ck(!(d.any_r8(17)&0x54),"no early RI");
 at(d,last);ck((d.any_r8(17)&0x54)==0x40,"last-data RI"); ck((d.any_r8(17)&0x54)==0,"SPSTAT clears RI");
 if(drain) ck(d.any_r8(7)==(bad?0:0xa5),"first SBUF during stop");
 at(d,last+16);ck((d.any_r8(17)&0x54)==(bad?0x10:0),"FE only at bad stop");
 ck((d.any_r8(17)&0x54)==0,"SPSTAT clears FE");
 if(bad){ck(d.any_r8(7)==0&&guest_completed==1&&guest_errors==1,"bad stop retained SBUF");return;}
 at(d,last2-2);ck(!(d.any_r8(17)&0x54),"no early second RI");
 at(d,last2);ck((d.any_r8(17)&0x54)==(drain?0x40:0x44),"OE iff unread");
 ck(d.any_r8(7)==0x3e&&d.overruns==unsigned(!drain),"newest data and OE counter");
 at(d,next+cells*16);ck(guest_completed==2&&guest_errors==0,"two valid frames");
}
static std::vector<u64> starts;
static void tx_pin(u64 t,u16,u8,u8,u16,u64 bit,u8){ck(bit==16,"XTAL divisor");starts.push_back(t);}
static void tx(unsigned mode){
 mcs96_device d;init(d,mode);starts.clear();d.tx_pin_start=tx_pin;
 const u64 end=mode==3?176:160;
#ifdef MOTRONIC_UART_TI_LAST_DATA_BOUND
 const u64 ti=end-24;
#else
 const u64 ti=end-16;
#endif
 d.any_w8(7,0xa5);d.any_w8(7,0x3e);ck(starts==std::vector<u64>{0}&&d.output.empty(),"first start only");
 at(d,ti-2);ck(!(d.any_r8(17)&0x20),"no early TI");
 at(d,ti);ck((d.any_r8(17)&0x28)==0x20,"TI before completion");ck(!(d.any_r8(17)&0x20),"TI read clears");
 at(d,end-2);ck(starts.size()==1&&d.output.empty(),"no early completion or next start");
 at(d,end);ck(starts==std::vector<u64>{0,end}&&d.output==std::vector<u8>{0xa5},"queued start at stop end");
 at(d,2*end);ck(d.output==std::vector<u8>{0xa5,0x3e}&&(d.any_r8(17)&0x08)&&d.collisions==0,"ordered outputs + TXE");
}
int main(){for(unsigned mode:{1u,3u}){rx(mode,false,false);rx(mode,true,false);rx(mode,true,true);tx(mode);std::cout<<"mode "<<mode<<" RI/FE/OE/queued-TX PASS\n";}}
