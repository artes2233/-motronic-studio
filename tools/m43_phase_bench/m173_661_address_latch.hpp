#pragma once
#include <cstdint>
#include <optional>

namespace m173_661 {
// Ideal external address demultiplexer, NOT an S702 register/decoder model.
// 661 PCB: S700 P0.0..7 -> S702 44..51; ALE -> 52;
// S702 53..60 -> address bus A0..7. SAB80C535 defines address
// validity around falling ALE. Exact ASIC propagation/reset is unknown.
class S702AddressLatch {
    std::optional<bool> previous_ale_;
    std::optional<uint8_t> low_;
public:
    void invalidate() noexcept {
        previous_ale_.reset();
        low_.reset();
    }
    // Observe the bus at the stated edge. Caller must provide a qualified
    // address sample at falling ALE; an absent sample stays unknown.
    void observe(std::optional<bool> ale, std::optional<uint8_t> ad) noexcept {
        if (!ale) { invalidate(); return; }
        if (*ale) low_.reset(); // no completed address phase yet
        else if (previous_ale_ && *previous_ale_) low_ = ad;
        previous_ale_ = ale;
    }
    std::optional<uint8_t> latchedLowAddress() const noexcept { return low_; }
    // Caller supplies observed upper byte (P2/address bus). Only A8..12
    // physically enter the 8KiB RAM address pins. No chip select implied.
    std::optional<uint16_t> address13(std::optional<uint8_t> high) const noexcept {
        if (!high || !low_) return std::nullopt;
        return static_cast<uint16_t>(((*high & 0x1fu) << 8u) | *low_);
    }
};
} // namespace m173_661
