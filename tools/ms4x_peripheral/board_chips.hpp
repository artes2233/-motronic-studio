// Component-level, functional bus transactions. No ECU address mapping or external pin wiring.
#pragma once
#include <array>
#include <cstdint>
#include <optional>
#include <stdexcept>
namespace ms4x {
enum class BusState { HighZ, Unknown, Driven };
struct BusByte {
    BusState state;
    std::optional<std::uint8_t> value;
    constexpr bool operator==(const BusByte&) const = default;
};
inline BusByte driven(std::optional<std::uint8_t> v) {
    return {v ? BusState::Driven : BusState::Unknown, v};
}
inline constexpr BusByte high_z{BusState::HighZ,std::nullopt};
// ZMD U62H64SA: E1 active low, E2 active high, W/G active low.
// Caller provides a completed stable functional write cycle; no timing simulation.
class U62H64SA {
    std::array<std::optional<std::uint8_t>,8192> cells_{};
public:
    static constexpr bool selected(bool e1, bool e2) { return !e1 && e2; }
    static constexpr bool write_mode(bool e1, bool e2, bool w) { return selected(e1,e2) && !w; }
    BusByte output(unsigned address,bool e1,bool e2,bool w,bool g) const {
        if(address>=cells_.size()) throw std::out_of_range("SRAM pins A0..A12");
        if (!selected(e1,e2) || !w || g) return high_z;
        return driven(cells_[address]);
    }
    bool complete_write(unsigned address,bool e1,bool e2,bool w,std::optional<std::uint8_t> data) {
        if(address>=cells_.size()) throw std::out_of_range("SRAM pins A0..A12");
        if(!write_mode(e1,e2,w)) return false;
        cells_[address]=data; // Unknown DQ input stays unknown, never zero-filled.
        return true;
    }
    void power_loss() { cells_.fill(std::nullopt); } // no backup supply claim
};
// Nexperia/Philips 74HCT574, an edge-triggered register, not a transparent latch.
class Register574 {
    std::optional<bool> last_clock_;
    std::optional<std::uint8_t> state_;
public:
    BusByte observe(bool clock,bool oe,std::optional<std::uint8_t> data) {
        if(last_clock_ && !*last_clock_ && clock) state_=data;
        last_clock_=clock;
        return oe ? high_z : driven(state_);
    }
    void power_loss() { last_clock_.reset();state_.reset(); }
};
}
