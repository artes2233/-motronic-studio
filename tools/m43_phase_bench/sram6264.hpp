#pragma once
#include <array>
#include <bitset>
#include <cstdint>
#include <optional>
#include <stdexcept>

namespace motronic::m43 {
// Asynchronous 8K x 8 SRAM functional model. B57826 on photographed 661
// is identified provisionally as an HM6264B-compatible part. Address here
// is the chip's physical 13-bit address; it is NOT a CPU bus address.
// Data starts unknown; nothing is loaded from a credential or saved ECU.
class Sram6264 {
public:
    static constexpr unsigned capacity=8192;
    enum class ReadState { Floating, Unknown, Driven };
    struct Read { ReadState state; std::optional<std::uint8_t> value; };
private:
    std::array<std::uint8_t,capacity> data_{};
    std::bitset<capacity> known_{};
    bool powered_=false,standby_=false;
public:
    void rails(bool main5v,bool retention5v) {
        powered_=main5v; standby_=retention5v;
        if(!powered_&&!standby_)known_.reset();
    }
    Read read(unsigned a,bool cs1High,bool cs2High,bool oeHigh,bool weHigh)const {
        if(a>=capacity)throw std::out_of_range("physical SRAM address");
        if(!powered_||cs1High||!cs2High||oeHigh||!weHigh)return {ReadState::Floating,{}};
        if(!known_[a])return {ReadState::Unknown,{}};
        return {ReadState::Driven,data_[a]};
    }
    bool write(unsigned a,bool cs1High,bool cs2High,bool weHigh,std::uint8_t value) {
        if(a>=capacity)throw std::out_of_range("physical SRAM address");
        if(!powered_||cs1High||!cs2High||weHigh)return false;
        data_[a]=value;known_.set(a);return true;
    }
};
}
