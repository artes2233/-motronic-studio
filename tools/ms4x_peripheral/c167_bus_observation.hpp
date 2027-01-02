// Infineon C167CR UM V3.1 §§9.2,9.5; CPU-side intent only.
// No external device selected by inference; no data returned or pin driven.
#pragma once
#include "c167_intent.hpp"
#include <cstdint>
#include <optional>
namespace ms4x {
enum class LogicalLanes { Lower, Upper, Both };
struct WriteShape {
    unsigned bus_bits, cycle_count, access_bytes;
    std::uint16_t raw_reserved_buscon_bits;
    LogicalLanes lanes;
    bool multiplexed, ale_lengthened, byte_enable_pin, separate_write_strobes, cs_unlatched;
    unsigned rw_delay_tcl, tristate_wait_states;
    std::optional<unsigned> memory_wait_states;
    bool operator==(const WriteShape&) const=default;
};
inline constexpr std::optional<WriteShape> describe_write(std::uint16_t addrsel,
    std::uint16_t buscon,std::uint16_t syscon,std::uint32_t address,unsigned bytes) {
    const auto win=decode_window(addrsel,buscon);
    if(!win || bytes<1 || bytes>2 || (bytes==2 && (address&1)) ||
        !win->contains(address) || !win->contains(address+bytes-1) ||
        !win->selects_cycle(true)) return std::nullopt;
    // Logical data lanes, not measured physical strobes or board pin state.
    const auto lanes=win->data_bits==8 ? LogicalLanes::Lower :
        bytes==2 ? LogicalLanes::Both : (address&1 ? LogicalLanes::Upper : LogicalLanes::Lower);
    return WriteShape{win->data_bits,win->data_bits==8?bytes:1u,bytes,std::uint16_t(buscon&0x2900u),lanes,
        win->multiplexed,(buscon&0x0200u)!=0,(syscon&0x0200u)==0,
        (syscon&0x0080u)!=0,(syscon&0x0040u)!=0,(buscon&0x0010u)?0u:1u,
        (buscon&0x0020u)?0u:1u,win->memory_wait_states};
}
inline constexpr const char* lane_name(LogicalLanes l) {
    return l==LogicalLanes::Both?"LOW_HIGH":l==LogicalLanes::Upper?"HIGH":"LOW";
}
}
