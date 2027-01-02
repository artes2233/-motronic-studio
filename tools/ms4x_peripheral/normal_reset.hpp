// Infineon C167CR UM §§19.7, 19.17: external normal reset only.
// Inputs are explicit conditional strap values, not measurements or PCB identification.
#pragma once
#include <cstdint>
#include <optional>
namespace ms4x {
struct NormalReset {
    std::uint16_t buscon0, syscon, rp0h;
};
inline constexpr std::optional<NormalReset> external_reset(unsigned btyp,std::uint8_t rp0h) {
    if(btyp>3) return std::nullopt;
    // EA=0: BUSACT0, ALECTL0 set; ROMEN cleared. All other BUSCON0 fields zero.
    // WRCFG is inverse of RP0H.WRC; BYTDIS set if bus width 8-bit.
    return NormalReset{std::uint16_t(0x0600u|(btyp<<6)),
        std::uint16_t((btyp<2?0x0200u:0u)|((rp0h&1u)?0u:0x0080u)),rp0h};
}
}
