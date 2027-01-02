#pragma once
#include "m173_661_address_latch.hpp"
#include "sram6264.hpp"
#include <array>

namespace m173_661 {
// Logical pin-cycle validation for the 661 topology only. All time units
// are caller-defined ticks; limits must be independently qualified for
// the actual SRAM and board. No assumed S702 register or CE1 decode.
class SramPinCycle {
public:
    struct Pins {
        uint64_t tick;
        std::optional<bool> ale;
        std::optional<uint8_t> ad, high;
        std::optional<bool> main5v, retention5v;
        std::optional<bool> ce1High,ce2High,oeHigh,weHigh;
        std::optional<bool> otherDriver; // for reads: any non-SRAM driver;
                                         // for writes: any competing driver beyond CPU
        std::optional<uint8_t> cpuWriteData;
    };
    struct Timing {
        uint64_t addressSetup, writePulse, dataSetup, writeHold, readSettle;
        bool valid() const {
            return addressSetup && writePulse && dataSetup && writeHold && readSettle;
        }
    };
    enum class State { Unavailable, Floating, UnknownByte, Driven, Written, Conflict, Timing };
    struct Result { State state; std::optional<uint8_t> value; };
private:
    S702AddressLatch latch_;
    motronic::m43::Sram6264 ram_;
    struct Epoch {
        Pins pins;
        std::optional<uint16_t> address;
    };
    // Last four *contiguous observations*, never caller-assembled snapshots.
    std::array<std::optional<Epoch>,4> history_{};
    std::optional<uint64_t> lastTick_;
    std::optional<Timing> timing_;
    bool railValidity_=false;

    static bool known(const Epoch& e) {
        const auto& p=e.pins;
        return e.address && p.main5v && p.retention5v && p.ce1High && p.ce2High &&
            p.oeHigh && p.weHigh && p.otherDriver;
    }
    static bool selected(const Epoch& e) {
        return *e.pins.main5v && *e.pins.retention5v &&
            !*e.pins.ce1High && *e.pins.ce2High;
    }
    static bool sameAddress(const Epoch& a,const Epoch& b) {
        return a.address && b.address && a.address==b.address;
    }
    void clearHistory() { history_={}; }
public:
    explicit SramPinCycle(std::optional<Timing> timing) : timing_(timing) {}
    // Separate CPU transactions cannot borrow an address or timing phase
    // from a preceding request. Preserve the chip and monotonic clock.
    void beginTransaction() { clearHistory();latch_.invalidate(); }
    // Returns a result only from observed complete samples. No automatic
    // CPU bus requests and no write on initial low /WE.
    Result observe(const Pins& p) {
        if(lastTick_ && p.tick<=*lastTick_) {
            clearHistory();latch_.invalidate();return {State::Timing,{}};
        }
        lastTick_=p.tick;
        if(!p.main5v || !p.retention5v) {
            // Unknown retention means data validity cannot be guaranteed.
            ram_.rails(false,false);railValidity_=false;clearHistory();latch_.invalidate();
            return {State::Unavailable,{}};
        }
        ram_.rails(*p.main5v,*p.retention5v);
        if(!*p.main5v || !*p.retention5v) {
            railValidity_=false;clearHistory();latch_.invalidate();return {State::Floating,{}};
        }
        if(!railValidity_) { latch_.invalidate();clearHistory();railValidity_=true; }
        latch_.observe(p.ale,p.ad);
        Epoch current{p,latch_.address13(p.high)};
        if(!known(current)) { clearHistory();return {State::Unavailable,{}}; }
        if(!selected(current)) { clearHistory();return {State::Floating,{}}; }
        if(*p.otherDriver) { clearHistory();return {State::Conflict,{}}; }
        // Conservative write subset: only WE-controlled, OE inactive
        // throughout. Simultaneously asserted OE/WE is rejected, rather
        // than assuming how this exact device releases the data bus.
        if(!*p.oeHigh && (!*p.weHigh || p.cpuWriteData)) {
            clearHistory();return {State::Conflict,{}};
        }
        if(!timing_ || !timing_->valid()) { clearHistory();return {State::Timing,{}}; }
        const auto& t=*timing_;
        history_[0]=history_[1];history_[1]=history_[2];history_[2]=history_[3];history_[3]=current;
        if(!*p.oeHigh && *p.weHigh) {
            if(!history_[2])return {State::Timing,{}};
            const Epoch& before=*history_[2];
            if(!sameAddress(before,current) || *before.pins.oeHigh ||
               !*before.pins.weHigh || before.pins.cpuWriteData ||
               p.tick-before.pins.tick<t.readSettle)return {State::Timing,{}};
            const auto rd=ram_.read(*current.address,*p.ce1High,*p.ce2High,*p.oeHigh,*p.weHigh);
            using R=motronic::m43::Sram6264::ReadState;
            return {rd.state==R::Driven?State::Driven:rd.state==R::Unknown?State::UnknownByte:State::Floating,rd.value};
        }
        if(!history_[0] || !history_[1] || !history_[2])return {State::Unavailable,{}};
        const auto &a=*history_[0],&b=*history_[1],&c=*history_[2],&d=*history_[3];
        if(!(*a.pins.weHigh && !*b.pins.weHigh && *c.pins.weHigh && *d.pins.weHigh))
            return {State::Unavailable,{}};
        if(!*a.pins.oeHigh || !*b.pins.oeHigh || !*c.pins.oeHigh || !*d.pins.oeHigh ||
            !sameAddress(a,b) || !sameAddress(b,c) || !sameAddress(c,d) ||
            !a.pins.cpuWriteData || a.pins.cpuWriteData!=b.pins.cpuWriteData ||
            b.pins.cpuWriteData!=c.pins.cpuWriteData || c.pins.cpuWriteData!=d.pins.cpuWriteData)
            return {State::Unavailable,{}};
        if(b.pins.tick-a.pins.tick<t.addressSetup || c.pins.tick-b.pins.tick<t.writePulse ||
           c.pins.tick-b.pins.tick<t.dataSetup || d.pins.tick-c.pins.tick<t.writeHold)
            return {State::Timing,{}};
        // Commit at the witnessed hold completion, using observed asserted
        // pins. Never derive chip selects from a CPU address.
        const bool ok=ram_.write(*b.address,*b.pins.ce1High,*b.pins.ce2High,*b.pins.weHigh,*b.pins.cpuWriteData);
        clearHistory();
        return {ok?State::Written:State::Unavailable,{}};
    }
};
}
