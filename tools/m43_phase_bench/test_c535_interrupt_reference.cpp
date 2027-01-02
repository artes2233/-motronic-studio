#include "c535_interrupt_reference.hpp"
#include "m43_cpu.hpp"
#include <cassert>
#include <iostream>
namespace q=motronic::m43::c535irq;
using q::Source; using q::Regs; using q::Phase;
static void setSource(Regs& r,unsigned n) {
    // Independent register test oracle (flag and enable bit tables differ).
    switch(n){
    case 0:r.tcon|=2;break; case 1:r.ircon|=1;break;
    case 2:r.tcon|=0x20;break; case 3:r.ircon|=2;break;
    case 4:r.tcon|=8;break; case 5:r.ircon|=4;break;
    case 6:r.tcon|=0x80;break; case 7:r.ircon|=8;break;
    case 8:r.scon|=1;break; case 9:r.ircon|=0x10;break;
    case 10:r.ircon|=0x40;break;case 11:r.ircon|=0x20;break;
    default: assert(false);
    }
}
static void clearVector(Regs& r,const q::Decision& d) {
    r.tcon&=static_cast<q::u8>(~d.clearOnVector.tcon);
    r.ircon&=static_cast<q::u8>(~d.clearOnVector.ircon);
}
int main(){
    constexpr std::array<q::u8,12> vectors={3,0x43,0xb,0x4b,0x13,0x53,0x1b,0x5b,0x23,0x63,0x2b,0x6b};
    std::uint64_t checks=0;
    for(unsigned mask=0;mask<4096;++mask){
        Regs r;r.ien0=0xbf;r.ien1=0x3f;
        for(unsigned i=0;i<12;++i)if(mask&(1u<<i))setSource(r,i);
        assert(q::sample(r)==mask);
        for(unsigned group=0;group<6;++group)for(unsigned level=0;level<4;++level){
            r.ip0=(level&1)?q::u8(1u<<group):0;r.ip1=(level&2)?q::u8(1u<<group):0;
            for(int active=-1;active<4;++active){
                int expected=-1,max=active;
                for(unsigned j=0;j<12;++j)if(mask&(1u<<j)){
                    int p=j/2==group?int(level):0;
                    if(p>max){max=p;expected=int(j);}
                }
                auto d=q::choose(q::sample(r),r,active);
                assert(bool(d)==(expected>=0));
                if(d)assert(q::index(d->source)==unsigned(expected)&&d->vector==vectors[expected]&&d->level==max);
                ++checks;
            }
        }
    }
    // Each source individually, independent enable bits + global mask.
    for(unsigned i=0;i<12;++i){Regs r;setSource(r,i);r.ien0=0x80;
        assert(!q::choose(q::sample(r),r,-1));
        auto& enable=(i%2)?r.ien1:r.ien0;enable|=q::u8(1u<<(i/2));
        assert(q::choose(q::sample(r),r,-1)->vector==vectors[i]);
        r.ien0&=0x7f;assert(!q::choose(q::sample(r),r,-1));
    }
    // RI/TI and TF2/EXF2 share vectors and neither flag auto-clears.
    for(auto s:{1,2,3}){Regs r;r.scon=s;r.ien0=0x90;auto d=q::choose(q::sample(r),r,-1);assert(d&&d->source==Source::Serial&&!d->clearOnVector.ircon&&!d->clearOnVector.tcon);}
    for(auto s:{0x40,0x80,0xc0}){Regs r;r.ircon=s;r.ien0=0xa0;auto d=q::choose(q::sample(r),r,-1);assert(d&&d->source==Source::Timer2&&!d->clearOnVector.ircon&&!d->clearOnVector.tcon);}
    for(unsigned i=0;i<12;++i){Regs r;r.tcon=5;auto c=q::clearFor(static_cast<Source>(i),r);
        constexpr std::array<q::u8,12> ct={2,0,0x20,0,8,0,0x80,0,0,0,0,0};
        constexpr std::array<q::u8,12> cr={0,0,0,2,0,4,0,8,0,0x10,0,0x20};
        assert(c.tcon==ct[i]&&c.ircon==cr[i]);
    }
    assert(!q::clearFor(Source::Int0,Regs{}).tcon&&!q::clearFor(Source::Int1,Regs{}).tcon);
    // Timer0 low, ADC higher. Flag from cycle 1 is usable at cycle 2.
    Regs r;r.ien0=0x82;r.ien1=1;r.tcon=0x20;r.ip0=1;
    q::Reference ref;
    auto a=ref.advance(r,Phase::InstructionFinal);assert(!a.accepted&&a.cycle==1);
    a=ref.advance(r,Phase::InstructionFinal);assert(a.accepted&&a.accepted->source==Source::Timer0&&ref.entryRemaining()==2);
    r.ircon=1; // higher ADC asserted in first call cycle
    a=ref.advance(r,Phase::EntryCycle);assert(!a.accepted&&!a.vectored&&ref.entryRemaining()==1);
    a=ref.advance(r,Phase::EntryCycle);assert(a.vectored&&a.vectored->source==Source::Timer0&&a.accepted&&a.accepted->source==Source::Adc);
    clearVector(r,*a.vectored);
    assert(ref.depth()==2&&ref.activeLevel()==1);
    assert(!ref.advance(r,Phase::EntryCycle).vectored);
    a=ref.advance(r,Phase::EntryCycle);assert(a.vectored&&a.vectored->source==Source::Adc&&!a.accepted);
    assert(r.ircon==1); // IADC software clear, not vector clear
    r.ircon=0;assert(!ref.advance(r,Phase::RetiFinal).accepted&&ref.depth()==1);
    assert(!ref.advance(r,Phase::InstructionFinal).accepted);
    assert(!ref.advance(r,Phase::RetiFinal).accepted&&ref.depth()==0);
    // IEN/IP writes inhibit their final cycle, and a short request disappearing
    // while inhibited is not remembered beyond the previous sample.
    ref.reset();r={};r.ien0=0x82;r.tcon=0x20;
    assert(!ref.advance(r,Phase::InstructionOther).accepted);
    r.tcon=0;assert(!ref.advance(r,Phase::ControlWriteFinal).accepted);
    assert(!ref.advance(r,Phase::InstructionFinal).accepted);
    r.tcon=0x20;assert(!ref.advance(r,Phase::ControlWriteFinal).accepted);
    a=ref.advance(r,Phase::InstructionFinal);assert(a.accepted&&a.accepted->source==Source::Timer0);
    assert(!ref.advance(r,Phase::EntryCycle).vectored);
    a=ref.advance(r,Phase::EntryCycle);assert(a.vectored);clearVector(r,*a.vectored);
    // Ordinary final instruction masks same priority; RETI cannot vector on its own cycle.
    r.tcon=0x20;assert(!ref.advance(r,Phase::InstructionFinal).accepted&&ref.depth()==1);
    assert(!ref.advance(r,Phase::RetiFinal).accepted&&ref.depth()==0);
    assert(ref.advance(r,Phase::InstructionFinal).accepted);
    bool bad=false;try{ref.advance(r,Phase::InstructionFinal);}catch(const std::logic_error&){bad=true;}assert(bad&&ref.entryRemaining()==2);
    ref.reset();bad=false;try{ref.advance(r,Phase::RetiFinal);}catch(const std::logic_error&){bad=true;}assert(bad&&ref.depth()==0);
    // Explicit level-versus-edge INT0: low level keeps the flag asserted
    // until the external producer withdraws it. A single edge is consumed.
    for(bool edge:{false,true}){
        q::Reference e;Regs p;p.ien0=0x81;p.tcon=static_cast<q::u8>(2|(edge?1:0));
        assert(!e.advance(p,Phase::InstructionFinal).accepted);
        assert(e.advance(p,Phase::InstructionFinal).accepted);
        assert(!e.advance(p,Phase::EntryCycle).vectored);
        auto v=e.advance(p,Phase::EntryCycle);assert(v.vectored&&v.vectored->source==Source::Int0);
        clearVector(p,*v.vectored);assert(bool(p.tcon&2)!=edge);
        // A normal final instruction (including RET) never drops IRQ priority.
        assert(!e.advance(p,Phase::InstructionFinal).accepted&&e.depth()==1);
        assert(!e.advance(p,Phase::RetiFinal).accepted&&e.depth()==0);
        auto repeat=e.advance(p,Phase::InstructionFinal);assert(bool(repeat.accepted)!=edge);
    }
    // Exact C535 supports four nested levels. Ordinary pending IRQs from
    // different pairs ascend 0,1,2,3 with no same-level preemption.
    q::Reference four;Regs p;p.ien0=0x80;p.ien1=0x0f;p.ip0=0x0a;p.ip1=0x0c;
    constexpr std::array<q::u8,4> masks={1,2,4,8};
    for(unsigned i=0;i<4;++i){
        p.ircon|=masks[i];assert(!four.advance(p,Phase::InstructionOther).accepted);
        auto entered=four.advance(p,Phase::InstructionFinal);
        assert(entered.accepted&&entered.accepted->level==i&&four.depth()==i+1);
        assert(!four.advance(p,Phase::EntryCycle).vectored);
        auto arrived=four.advance(p,Phase::EntryCycle);assert(arrived.vectored&&arrived.vectored->level==i&&!arrived.accepted);
        clearVector(p,*arrived.vectored);
        // Software-managed ADC at level 0 is explicitly cleared by caller.
        if(i==0)p.ircon&=0xfe;
    }
    for(int i=3;i>=0;--i){assert(!four.advance(p,Phase::RetiFinal).accepted&&four.depth()==unsigned(i));}
    // Real instruction fixture on existing core demonstrates the known boundary
    // defect, without changing or executing ECU firmware. MOV IEN0,#82h; NOP.
    // The pending TF0 must not be vectored at the MOV instruction's end.
    motronic::m43::cpu::Cpu51 old;old.reset();old.code[0]=0x75;old.code[1]=0xa8;old.code[2]=0x82;old.code[3]=0;
    old.sfr[0x88]=0x20;old.step();assert(old.pc==0x0b&&old.depth==1);
    // Same baseline incorrectly clears a level-mode external INT0 flag.
    motronic::m43::cpu::Cpu51 oldLevel;oldLevel.reset();oldLevel.code[0]=0;oldLevel.sfr[0xa8]=0x81;oldLevel.sfr[0x88]=2;
    oldLevel.step();assert(oldLevel.pc==3&&!(oldLevel.sfr[0x88]&2));
    q::Reference newer;Regs n;n.tcon=0x20;
    assert(!newer.advance(n,Phase::InstructionOther).accepted);
    n.ien0=0x82;assert(!newer.advance(n,Phase::ControlWriteFinal).accepted);
    auto d=newer.advance(n,Phase::InstructionFinal);assert(d.accepted&&d.accepted->source==Source::Timer0);
    std::cout<<"PASS "<<checks<<" priority combinations, 12 vectors and flag clear policy; previous-cycle sampling, IEN/IP-write and RETI blocks, entry latency, nested preemption, invalid phase rejection\n";
    std::cout<<"BASELINE synthetic MOV IEN0 vectored immediately (PC 000B); reference waits until next instruction. Isolated reference only; no worker/ECU change, ENGINE_NOT_RUN.\n";
}
