#pragma once
#include "m173_661_pcb.hpp"
#include "m173_661_sram_pin_cycle.hpp"
#include <array>
#include <optional>
#include <vector>

namespace motronic::m43::board661 {
// Bounded diagnostic only. An attempted write is not evidence of a selected IC.
// No way to provide a return value to MOVX, even for a prior output address.
class BusTrace {
public:
    using Cycle=::m173_661::SramPinCycle;
    using Pins=Cycle::Pins;
    using State=Cycle::State;
    enum class Mode { ObserveWrites, CheckPins };
    struct Event {
        std::uint64_t cycle;
        std::uint16_t pc,address;
        std::optional<std::uint8_t> data;
        bool lowAperture;
    };
    struct Capture {
        std::uint64_t cycle; // CPU instruction start, distinct from pin ticks
        std::array<Pins,6> samples; // ALE high/falling, WE high/low/high/hold
    };
private:
    Board board_;
    Mode mode_;
    Cycle sram_;
    std::vector<Capture> samples_;
    std::vector<Event> events_;
    unsigned matched_=0, unequal_=0, lowWrites_=0, committed_=0;
    std::optional<std::uint64_t> lastTick_;
    std::optional<State> lastState_;
    bool ended_=false;
    bool commit(const Event& e) {
        if(board_!=Board::M173_661 || committed_>=samples_.size()) return false;
        const auto& sample=samples_[committed_];
        if(sample.cycle!=e.cycle) return false;
        const auto& p=sample.samples;
        ::m173_661::S702AddressLatch latch;
        // Do not alias two CPU addresses sharing 13 physical SRAM lines.
        for(unsigned i=0;i<6;++i) {
            const auto& x=p[i];
            if((lastTick_ && x.tick<=*lastTick_) || x.ale!=(i==0) ||
               x.high!=uint8_t(e.address>>8) || x.main5v!=true || x.retention5v!=true ||
               x.otherDriver!=false || x.oeHigh!=true || x.weHigh!=(i!=3))return false;
            if(i<2) {
                if(x.ad!=uint8_t(e.address) || x.cpuWriteData)return false;
            } else if(x.cpuWriteData!=e.data || x.ad!=e.data)return false;
            if(i>=2 && (x.ce1High!=false || x.ce2High!=true))return false;
            lastTick_=x.tick;
            latch.observe(x.ale,x.ad);
            if(i && latch.address13(x.high)!=(e.address&0x1fff))return false;
        }
        for(const auto& x:p) lastState_=sram_.observe(x).state;
        if(*lastState_!=State::Written)return false;
        ++committed_;
        return true;
    }
public:
    explicit BusTrace(Board board,Mode mode=Mode::ObserveWrites,
                      std::optional<Cycle::Timing> timing={},std::vector<Capture> captures={})
        :board_(board),mode_(mode),sram_(timing),samples_(std::move(captures)) {
        if(board!=Board::M173_660 && board!=Board::M173_661)
            throw std::invalid_argument("unknown board");
        if(mode==Mode::CheckPins && board!=Board::M173_661)
            throw std::invalid_argument("no pin qualification for 660");
        if(mode==Mode::ObserveWrites && (timing || !samples_.empty()))
            throw std::invalid_argument("capture without pin validation");
    }
    bool record(Event e) {
        if(ended_)return false;
        ended_=true;
        if(events_.size()>=32 || (!events_.empty() && events_.back().cycle>=e.cycle) ||
            e.lowAperture!=(e.address<0x400))return false;
        events_.push_back(e);
        if(!e.data)return false; // Every external read is terminal.
        if(matched_<measuredEarlyInit.size()) {
            const auto& ref=measuredEarlyInit[matched_];
            if(ref.addr!=e.address)return false;
            unequal_+=*e.data!=ref.data;
            ++matched_;
        } else if(e.lowAperture) {
            ++lowWrites_;
            if(mode_==Mode::CheckPins && !commit(e))return false;
        } else if(e.address<0xa000 || e.address>0xa0ff)return false;
        ended_=false;
        return true;
    }
    Board board()const{return board_;}
    unsigned matchingAddresses()const{return matched_;}
    unsigned differentData()const{return unequal_;}
    unsigned lowWrites()const{return lowWrites_;}
    unsigned committed()const{return committed_;}
    bool completeCapture()const{return mode_==Mode::CheckPins && !samples_.empty() &&
        ended_ && committed_==samples_.size() && lowWrites_==committed_ &&
        !events_.empty() && !events_.back().data;}
    const auto& events()const{return events_;}
};
}
