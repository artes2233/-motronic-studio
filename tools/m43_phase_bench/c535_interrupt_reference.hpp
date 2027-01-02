#pragma once
#include <array>
#include <cstdint>
#include <optional>
#include <stdexcept>

namespace motronic::m43::c535irq {
// Ordinary on-chip IRQ reference for SAB80(C)515/535. Siemens User's Manual
// 08.95 section 8 (tables 8-1/8-2; figs 8-7..8-9), no ECU/device I/O.
// Input snapshots are caller supplied. This component does not produce pin
// levels, interrupt flags, CPU instructions or external peripheral responses.
using u8 = std::uint8_t;
using u16 = std::uint16_t;
enum class Source : u8 { Int0, Adc, Timer0, Int2, Int1, Int3, Timer1, Int4,
                         Serial, Int5, Timer2, Int6 };
constexpr unsigned index(Source s) { return static_cast<unsigned>(s); }
struct Regs {
    u8 tcon=0, scon=0, ircon=0, ien0=0, ien1=0, ip0=0, ip1=0;
};
struct Line {
    u8 vector, group, flagMask, enableMask;
    enum class Bank : u8 { Tcon, Scon, Ircon } bank;
    bool ien1;
};
constexpr Line::Bank T=Line::Bank::Tcon, S=Line::Bank::Scon, R=Line::Bank::Ircon;
// Table order is priority within an equal hardware level, NOT vector number.
inline constexpr std::array<Line,12> lines{{
    {0x03,0,0x02,0x01,T,false},{0x43,0,0x01,0x01,R,true},
    {0x0b,1,0x20,0x02,T,false},{0x4b,1,0x02,0x02,R,true},
    {0x13,2,0x08,0x04,T,false},{0x53,2,0x04,0x04,R,true},
    {0x1b,3,0x80,0x08,T,false},{0x5b,3,0x08,0x08,R,true},
    {0x23,4,0x03,0x10,S,false},{0x63,4,0x10,0x10,R,true},
    {0x2b,5,0xc0,0x20,R,false},{0x6b,5,0x20,0x20,R,true}
}};
constexpr u8 flags(const Regs& r, Line::Bank b) {
    return b==T ? r.tcon : b==S ? r.scon : r.ircon;
}
constexpr u16 sample(const Regs& r) {
    u16 out=0;
    for(unsigned i=0;i<lines.size();++i)
        if(flags(r,lines[i].bank)&lines[i].flagMask) out|=static_cast<u16>(1u<<i);
    return out;
}
struct Clear { u8 tcon=0, ircon=0; };
struct Decision { Source source; u8 vector, level; Clear clearOnVector; };
constexpr Clear clearFor(Source s, const Regs& r) {
    switch(s) {
    case Source::Int0: return {(r.tcon&1)?u8{2}:u8{0},0};
    case Source::Int1: return {(r.tcon&4)?u8{8}:u8{0},0};
    case Source::Timer0: return {0x20,0};
    case Source::Timer1: return {0x80,0};
    case Source::Int2: return {0,0x02};
    case Source::Int3: return {0,0x04};
    case Source::Int4: return {0,0x08};
    case Source::Int5: return {0,0x10};
    case Source::Int6: return {0,0x20};
    default: return {}; // software-managed IADC, RI/TI and TF2/EXF2 flags
    }
}
// The prior cycle's sampled flags compete against the supplied current
// enable/priority configuration. Only one IRQ may be issued per poll.
constexpr std::optional<Decision> choose(u16 prior, const Regs& now, int activeLevel) {
    if(!(now.ien0&0x80)) return {};
    std::optional<Decision> best; int highest=activeLevel;
    for(unsigned i=0;i<lines.size();++i) {
        const auto& l=lines[i];
        if(!(prior&(1u<<i)) || !((l.ien1?now.ien1:now.ien0)&l.enableMask)) continue;
        const int level=2*((now.ip1>>l.group)&1)+((now.ip0>>l.group)&1);
        if(level<=highest) continue;
        highest=level;
        const auto s=static_cast<Source>(i);
        best=Decision{s,l.vector,static_cast<u8>(level),clearFor(s,now)};
    }
    return best;
}
enum class Phase { InstructionOther, InstructionFinal, ControlWriteFinal, RetiFinal, EntryCycle };
struct CycleResult {
    std::uint64_t cycle=0;
    std::optional<Decision> accepted; // hardware call executes in following two cycles
    std::optional<Decision> vectored; // call now complete; clear masks apply to caller's flags
};
class Reference {
    u16 previous_=0;
    std::array<u8,4> levels_{};
    unsigned depth_=0, entryRemaining_=0;
    std::optional<Decision> entry_;
    std::uint64_t cycles_=0;
public:
    void reset() { *this=Reference{}; }
    unsigned depth() const { return depth_; }
    int activeLevel() const { return depth_ ? levels_[depth_-1] : -1; }
    unsigned entryRemaining() const { return entryRemaining_; }
    // Each call is one full, consecutive machine cycle. No inference of
    // instruction microcycles or asynchronous edges. Phase must identify the
    // last cycle of any IEN/IP write (including bit/RMW) and RETI explicitly.
    CycleResult advance(const Regs& now, Phase phase) {
        if((phase==Phase::EntryCycle)!=(entryRemaining_!=0))
            throw std::logic_error("call cycles must be observed explicitly");
        if(phase==Phase::RetiFinal && !depth_)
            throw std::logic_error("RETI outside observed ISR");
        if(cycles_==UINT64_MAX) throw std::overflow_error("machine cycle counter overflow");
        CycleResult out; out.cycle=++cycles_;
        bool unblocked=phase==Phase::InstructionFinal;
        if(phase==Phase::RetiFinal) --depth_; // RET is InstructionFinal, does not pop priority
        if(phase==Phase::EntryCycle && --entryRemaining_==0) {
            out.vectored=entry_; entry_.reset();
            unblocked=true; // higher request can chain at call end, before lower ISR executes
        }
        // No latch of denied requests: only preceding S5P2 sample is polled.
        if(unblocked) {
            if(auto d=choose(previous_,now,activeLevel())) {
                if(depth_>=levels_.size()) throw std::logic_error("priority stack overflow");
                levels_[depth_++]=d->level; entry_=d; entryRemaining_=2;
                out.accepted=d;
            }
        }
        previous_=sample(now);
        // At vector completion hardware auto-clears selected edge/overflow
        // flags. Caller must apply these masks before supplying a later S5P2
        // sample. Do not clear level-sensitive or software-managed flags.
        if(out.vectored) {
            Regs masked=now;
            masked.tcon&=static_cast<u8>(~out.vectored->clearOnVector.tcon);
            masked.ircon&=static_cast<u8>(~out.vectored->clearOnVector.ircon);
            previous_=sample(masked);
        }
        return out;
    }
};
}
