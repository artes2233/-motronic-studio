// Independent interpretation of documented CPU configuration; not a board decoder.
#pragma once
#include <cstdint>
#include <optional>
namespace ms4x {
enum class CsMode { Address=0, Read=1, Write=2, ReadWrite=3 };
struct Window {
    std::uint32_t base,size;
    unsigned data_bits;
    bool multiplexed;
    CsMode mode;
    bool active;
    bool ready;
    std::optional<unsigned> memory_wait_states;
    constexpr bool contains(std::uint32_t address) const {return active && address>=base && address-base<size;}
    constexpr bool selects_cycle(bool write) const {
        return active && (mode==CsMode::Address || mode==CsMode::ReadWrite ||
            (write ? mode==CsMode::Write : mode==CsMode::Read));
    }
};
inline constexpr std::optional<Window> decode_window(std::uint16_t addrsel, std::uint16_t buscon) {
    const unsigned rgsz=addrsel&15u;
    if(rgsz>11) return std::nullopt; // reserved, not 8MB alias
    const std::uint32_t size=1u<<(12+rgsz);
    const std::uint32_t start=(std::uint32_t(addrsel&0xfff0u)<<8)&~(size-1u);
    const bool ready=(buscon&0x1000u)!=0;
    return Window{start,size,(buscon&0x80u)?16u:8u,(buscon&0x40u)!=0,
        CsMode((buscon>>14)&3u),(buscon&0x400u)!=0,ready,
        ready?std::nullopt:std::optional<unsigned>(15u-(buscon&15u))};
}
// RP0H CSSEL controls which P6 pins actually output CS; unknown straps stay unknown.
inline constexpr std::optional<bool> cs_pin_enabled(unsigned cs,std::optional<std::uint16_t> rp0h) {
    if(cs>4 || !rp0h) return std::nullopt;
    constexpr unsigned count[]{3,2,0,5};
    return cs<count[(*rp0h>>1)&3u];
}
}
