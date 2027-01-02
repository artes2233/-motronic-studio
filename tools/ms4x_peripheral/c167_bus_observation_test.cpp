#include "c167_bus_observation.hpp"
#include <cassert>
#include <iostream>
using namespace ms4x;
int main(){
    // Literal documented configurations from actual conditional prefixes.
    auto a=describe_write(0x0100,0x84af,0,0x10000,2);
    auto b=describe_write(0x0800,0x85ae,0,0x80000,2);
    assert(a&&b);
    assert(a->bus_bits==16&&a->cycle_count==1&&a->access_bytes==2&&a->lanes==LogicalLanes::Both);
    assert(!a->multiplexed&&!a->ale_lengthened&&a->byte_enable_pin&&!a->separate_write_strobes&&!a->cs_unlatched);
    assert(a->rw_delay_tcl==1&&a->tristate_wait_states==0&&a->memory_wait_states==0);
    assert(a->raw_reserved_buscon_bits==0 && b->raw_reserved_buscon_bits==0x0100);
    assert(b->rw_delay_tcl==1&&b->tristate_wait_states==0&&b->memory_wait_states==1);
    // All bus widths and mux choices, both byte address parities, aligned words,
    // both BHE/WR configurations, with/without delay/extended ALE/tri-state.
    unsigned tested=0;
    for(unsigned type=0;type<4;++type)for(unsigned cfg=0;cfg<8;++cfg)
    for(unsigned time=0;time<8;++time)for(unsigned bytes=1;bytes<=2;++bytes)
    for(unsigned odd=0;odd<2;++odd){
        const std::uint16_t buscon=0x840f|(type<<6)|((time&1)?0x10:0)|((time&2)?0x20:0)|((time&4)?0x200:0);
        const std::uint16_t syscon=((cfg&1)?0x80:0)|((cfg&2)?0x200:0)|((cfg&4)?0x40:0);
        auto w=describe_write(0x0100,buscon,syscon,0x10000+odd,bytes);
        if(bytes==2&&odd){assert(!w);continue;}
        assert(w&&w->bus_bits==(type>=2?16:8)&&w->cycle_count==(type>=2?1:bytes));
        assert(w->lanes==(type<2?LogicalLanes::Lower:bytes==2?LogicalLanes::Both:odd?LogicalLanes::Upper:LogicalLanes::Lower));
        assert(w->multiplexed==bool(type&1)&&w->ale_lengthened==bool(time&4));
        assert(w->byte_enable_pin==!bool(cfg&2)&&w->separate_write_strobes==bool(cfg&1)&&w->cs_unlatched==bool(cfg&4));
        assert(w->rw_delay_tcl==((time&1)?0:1)&&w->tristate_wait_states==((time&2)?0:1));
        assert(w->memory_wait_states==0 && w->raw_reserved_buscon_bits==0);
        ++tested;
    }
    assert(tested==768);
    assert(!describe_write(0x0100,0x04af,0,0x11000,1));
    assert(!describe_write(0x0100,0x44af,0,0x10000,1)); // read-only CS
    assert(!describe_write(0x0100,0x80af,0,0x10000,1)); // inactive
    assert(!describe_write(0x010f,0x84af,0,0x10000,1)); // reserved range
    assert(!describe_write(0x0100,0x84af,0,0x10000,4));
    assert(!describe_write(0x0100,0x84af,0,0x10000,0));
    assert(!describe_write(0x0100,0x84af,0,0x10fff,2));
    assert(!describe_write(0x0100,0x94af,0,0x10000,1)->memory_wait_states); // READY cannot infer timing
    std::cout<<"PASS "<<tested<<" documented write shape cases, negative addresses/widths/window/modes/READY; BOARD_UNVERIFIED\n";
}
