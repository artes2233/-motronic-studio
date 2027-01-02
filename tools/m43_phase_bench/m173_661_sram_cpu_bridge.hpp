#pragma once
#include "m173_661_sram_pin_cycle.hpp"
#include <functional>
#include <limits>
#include <utility>
#include <vector>

namespace m173_661 {
// 12 MHz logical CPU transaction adapter, NOT an S702 chip-select decoder.
// Every pin level and timing sample comes from an independent observed
// source. The CPU's own request supplies only the comparison constraint.
class SramCpuBridge {
public:
    using PinCycle=SramPinCycle;
    using State=PinCycle::State;
    struct Request {
        std::uint16_t address;
        std::optional<std::uint8_t> writeData; // present => write
        std::uint64_t firstTick, endTick; // oscillator ticks, [first,end)
    };
    using Samples=std::vector<PinCycle::Pins>;
    using Source=std::function<std::optional<Samples>(const Request&)>;
    struct Counts {std::uint64_t reads=0,writes=0;};
private:
    PinCycle chip_;
    Source source_;
    Counts counts_{};
    bool failed_=false;

    static bool validPhase(const Request& r, const PinCycle::Pins& p,
                           std::size_t i) {
        // High address must match all 8 CPU bits: no silent alias based on
        // the 13 physical SRAM address pins. ALE has exactly one falling edge.
        if (p.high!=static_cast<std::uint8_t>(r.address>>8) ||
            !p.ale || *p.ale!=(i==0) ||
            (i<2&&(p.ad!=static_cast<std::uint8_t>(r.address)||p.cpuWriteData)) ||
            p.main5v!=true || p.retention5v!=true ||
            !p.ce1High || !p.ce2High || !p.oeHigh || !p.weHigh ||
            p.otherDriver!=false)
            return false;
        if (r.writeData) {
            // An ordinary WE-controlled write with no competing driver.
            // Require the four data phases to be qualified by PinCycle.
            if (p.oeHigh!=true || (i>=2&&(p.cpuWriteData!=r.writeData||p.ad!=r.writeData)))
                return false;
        } else if (p.weHigh!=true || p.cpuWriteData) {
            return false;
        }
        return true;
    }
public:
    SramCpuBridge(PinCycle::Timing timing,Source source)
        :chip_(timing),source_(std::move(source)){}
    Counts counts()const{return counts_;}
    // Existing low aperture is the only domain accepted here. It is
    // conditional on observed selections, not a claim of exact 661 decode.
    // Do not route ASIC I/O or high aliases through this adapter.
    PinCycle::Result transfer(std::uint16_t address,
                              std::optional<std::uint8_t> writeData,
                              std::uint64_t machineCycle) {
        auto unavailable=[&](){failed_=true;return PinCycle::Result{State::Unavailable,{}};};
        if (failed_ || address>=0x400 || !source_ ||
            machineCycle>(std::numeric_limits<std::uint64_t>::max()/12)-2)
            return unavailable();
        const Request r{address,writeData,machineCycle*12,(machineCycle+2)*12};
        auto observations=source_(r);
        // Strict bound prevents pathological source input; each sample
        // occupies a distinct oscillator tick in the two-cycle MOVX window.
        if (!observations || observations->size()<4 || observations->size()>24)
            return unavailable();
        auto prospective=chip_;
        prospective.beginTransaction();
        std::optional<std::uint64_t> last;
        PinCycle::Result result{State::Unavailable,{}};
        for (std::size_t i=0;i<observations->size();++i) {
            const auto& p=(*observations)[i];
            if (p.tick<r.firstTick || p.tick>=r.endTick ||
                (last&&p.tick<=*last) || !validPhase(r,p,i))
                return unavailable();
            last=p.tick;
            result=prospective.observe(p);
            if (result.state==State::Conflict ||
                (result.state==State::Written && (!writeData||i+1!=observations->size())))
                return unavailable();
        }
        // Do not commit a speculative or partial write. No result byte is
        // supplied by the source; it comes only from the modeled SRAM.
        if (writeData) {
            if (result.state!=State::Written) return unavailable();
            ++counts_.writes;
        } else {
            if (result.state!=State::Driven || !result.value) return unavailable();
            // Optional physically observed AD in the final settled read
            // is corroboration, never a source of a return byte.
            const auto& ad=observations->back().ad;
            if(ad&&ad!=result.value)return unavailable();
            ++counts_.reads;
        }
        chip_=std::move(prospective);
        return result;
    }
};
} // namespace m173_661
