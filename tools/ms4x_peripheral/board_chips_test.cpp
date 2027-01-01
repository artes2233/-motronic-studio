#include "board_chips.hpp"
#include "c167_intent.hpp"
#include <cassert>
#include <iostream>
using namespace ms4x;
int main(){
    U62H64SA ram;
    const BusByte unknown{BusState::Unknown,std::nullopt};
    const BusByte d{BusState::Driven,std::uint8_t{0xA5}};
    assert(ram.output(0,0,1,1,0)==unknown);
    for(unsigned p=0;p<16;p++){
        bool e1=p&8,e2=p&4,w=p&2,g=p&1;
        bool selected=!e1&&e2;
        assert(ram.complete_write(0,e1,e2,w,0xA5)==(selected&&!w));
        assert(ram.output(0,e1,e2,w,g)==(selected&&w&&!g?d:high_z));
    }
    // All 8192 addresses exercise the component, including upper address lines.
    for(unsigned a=0;a<8192;a++) assert(ram.complete_write(a,0,1,0,((a>>8)^a)&0xff));
    for(unsigned a=0;a<8192;a++) assert(ram.output(a,0,1,1,0).value==(((a>>8)^a)&0xff));
    assert(ram.complete_write(8191,0,1,0,std::nullopt));
    assert(ram.output(8191,0,1,1,0)==unknown);
    bool rejected=false;try{ram.output(8192,0,1,1,0);}catch(const std::out_of_range&){rejected=true;}assert(rejected);
    ram.power_loss();assert(ram.output(0,0,1,1,0)==unknown);
    Register574 reg;
    assert(reg.observe(true,false,0xA5)==unknown); // no initial fabricated edge
    assert(reg.observe(false,true,0xA5)==high_z);
    assert(reg.observe(true,true,0xA5)==high_z); // captures even if outputs disabled
    assert(reg.observe(true,false,0x55)==d);     // not transparent, OE not clock
    assert(reg.observe(false,false,0x55)==d);
    assert(reg.observe(true,false,0x55).value==0x55);
    reg.power_loss();assert(reg.observe(true,false,0x55)==unknown);
    std::cout<<"PASS U62H64SA 16 pin modes, 8192 cells, invalid address, unknown/reset; 74HCT574 edge and OE; BOARD_MAPPING=UNVERIFIED\n";
    auto ms42=decode_window(0x0100,0x84af),ms43=decode_window(0x0800,0x85ae);
    assert(ms42&&ms43);
    assert(ms42->base==0x10000&&ms42->size==4096&&ms42->memory_wait_states==0);
    assert(ms43->base==0x80000&&ms43->size==4096&&ms43->memory_wait_states==1);
    for(auto w:{*ms42,*ms43}) {
        assert(w.active&&w.data_bits==16&&!w.multiplexed&&!w.ready);
        assert(w.mode==CsMode::Write&&w.selects_cycle(true)&&!w.selects_cycle(false));
        assert(w.contains(w.base)&&w.contains(w.base+4095)&&!w.contains(w.base+4096));
    }
    assert(!decode_window(0x000c,0x400));
    assert(decode_window(0x01f2,0x400)->base==0x1c000);
    assert(!decode_window(0x0100,0x0000)->contains(0x10000));
    assert(!decode_window(0x0100,0x1400)->memory_wait_states);
    for(unsigned cs=0;cs<5;++cs){
        assert(!cs_pin_enabled(cs,std::nullopt));
        assert(cs_pin_enabled(cs,0)==(cs<3));
        assert(cs_pin_enabled(cs,2)==(cs<2));
        assert(cs_pin_enabled(cs,4)==false);
        assert(cs_pin_enabled(cs,6)==true);
    }
    for(unsigned mode=0;mode<4;mode++){
        auto w=decode_window(0,0x400|(mode<<14));
        assert(w->selects_cycle(false)==(mode!=2));
        assert(w->selects_cycle(true)==(mode!=1));
    }
    std::cout<<"PASS C167 EBC window alignment, reserved size, BUSACT, CS direction, RP0H straps, READY no fabricated timing\n";
}
