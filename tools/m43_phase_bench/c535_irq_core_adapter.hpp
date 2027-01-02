#pragma once
#include "m43_cpu.hpp"
#include "c535_interrupt_reference.hpp"

namespace motronic::m43::c535irq {
// Adapter over the existing core's actual instruction decoder/timers.
// No memory mapping, pins, input generation or authorization behavior.
class CoreAdapter {
    cpu::Cpu51* cpu_=nullptr;
    Reference reference_;
    using C=cpu::Cpu51;
    static Regs snapshot(const C& c) {
        return {c.sfr[C::TCON],c.sfr[C::SCON],c.sfr[C::IRCON],c.sfr[C::IEN0],
            c.sfr[C::IEN1],c.sfr[C::IP0],c.sfr[C::IP1]};
    }
    static Phase translate(C::IrqPhase p) {
        switch(p){
        case C::IrqPhase::InstructionOther:return Phase::InstructionOther;
        case C::IrqPhase::InstructionFinal:return Phase::InstructionFinal;
        case C::IrqPhase::ControlWriteFinal:return Phase::ControlWriteFinal;
        case C::IrqPhase::RetiFinal:return Phase::RetiFinal;
        case C::IrqPhase::EntryCycle:return Phase::EntryCycle;
        }
        throw std::logic_error("unknown core IRQ phase");
    }
public:
    CoreAdapter()=default;
    CoreAdapter(const CoreAdapter&)=delete;
    CoreAdapter& operator=(const CoreAdapter&)=delete;
    void bind(C& c) {
        if(c.depth) throw std::logic_error("IRQ adapter requires reset context");
        reference_.reset();cpu_=&c;
        c.qualifiedIrqCycle=[this](C::IrqPhase p){return cycle(p);};
    }
    void reset(){reference_.reset();}
    const Reference& reference()const{return reference_;}
    bool cycle(C::IrqPhase p) {
        if(!cpu_)throw std::logic_error("IRQ adapter not bound");
        auto& c=*cpu_;
        auto out=reference_.advance(snapshot(c),translate(p));
        if(p==C::IrqPhase::RetiFinal){if(!c.depth)throw std::logic_error("core RETI priority underflow");--c.depth;}
        if(out.vectored) {
            const auto& d=*out.vectored;
            if(c.depth>=4)throw std::logic_error("core IRQ nesting overflow");
            c.sfr[C::TCON]&=static_cast<u8>(~d.clearOnVector.tcon);
            c.sfr[C::IRCON]&=static_cast<u8>(~d.clearOnVector.ircon);
            c.push(static_cast<u8>(c.pc));c.push(static_cast<u8>(c.pc>>8));
            c.level[c.depth++]=d.level;c.pc=d.vector;
        }
        if(reference_.depth()!=static_cast<unsigned>(c.depth)+(reference_.entryRemaining()?1u:0u))
            throw std::logic_error("CPU and IRQ priority depth mismatch");
        return reference_.entryRemaining()!=0;
    }
};
}
