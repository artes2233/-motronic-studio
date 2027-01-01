#include "m173_661_sram_pin_cycle.hpp"
#include <cassert>
#include <iostream>
using C=m173_661::SramPinCycle;
using S=C::State;
struct Harness {
    C c;
    C::Pins p{0,false,0,0,true,true,false,true,true,true,false,{}};
    explicit Harness(std::optional<C::Timing> t=C::Timing{2,3,2,2,3}):c(t){}
    C::Result tick(unsigned d=3){p.tick+=d;return c.observe(p);}
    void address(unsigned a){
        p.ale=true;p.ad=uint8_t(a);p.high=uint8_t(a>>8);tick();
        p.ale=false;tick();
    }
    C::Result write(uint8_t v,unsigned pulse=3){
        p.oeHigh=true;p.weHigh=true;p.cpuWriteData=v;tick();
        p.weHigh=false;tick();
        p.weHigh=true;auto mid=tick(pulse);assert(mid.state!=S::Written);
        return tick();
    }
    C::Result read(){
        p.cpuWriteData.reset();p.weHigh=true;p.oeHigh=false;tick();return tick();
    }
};
int main(){
    Harness h;h.address(0x0001);
    assert(h.read().state==S::UnknownByte);
    assert(h.write(0x12).state==S::Written);
    assert(h.read().value==0x12);
    h.address(0xe001);assert(h.read().value==0x12); // same physical pins; not CPU alias claim
    h.address(0x1fff);assert(h.read().state==S::UnknownByte);
    assert(h.write(0x34).state==S::Written);
    assert(h.read().value==0x34);
    h.address(0x001f);assert(h.write(0x77,1).state==S::Timing);assert(h.read().state==S::UnknownByte);
    // Missing chip select cannot produce a response or change RAM.
    h.p.ce1High.reset();assert(h.write(0x9a).state==S::Unavailable);
    h.p.ce1High=false;assert(h.read().state==S::UnknownByte);
    h.p.ce1High=true;assert(h.write(0x9a).state==S::Floating);
    h.p.ce1High=false;h.p.ce2High=false;assert(h.write(0x9a).state==S::Floating);
    h.p.ce2High=true;assert(h.read().state==S::UnknownByte);
    h.p.otherDriver=true;assert(h.write(0x99).state==S::Conflict);
    h.p.otherDriver=false;assert(h.read().state==S::UnknownByte);
    h.p.weHigh=false;h.p.oeHigh=false;assert(h.tick().state==S::Conflict);
    h.p.weHigh=true;assert(h.read().state==S::UnknownByte);
    // Change address within a pulse: cannot commit on rising WE.
    h.p.oeHigh=true;h.p.cpuWriteData=0x54;h.tick();
    h.p.weHigh=false;h.tick();h.p.high=1;h.p.weHigh=true;h.tick();
    assert(h.tick().state!=S::Written);
    h.address(0x001f);assert(h.read().state==S::UnknownByte);
    h.address(0x011f);assert(h.read().state==S::UnknownByte);
    // Unknown retention invalidates even previous selected contents.
    h.address(0x0001);assert(h.read().value==0x12);
    h.p.retention5v.reset();assert(h.tick().state==S::Unavailable);
    h.p.retention5v=true;h.address(0x0001);assert(h.read().state==S::UnknownByte);
    Harness j(std::nullopt);j.address(0);assert(j.write(0x22).state==S::Timing);
    assert(j.read().state==S::Timing);
    Harness k;k.address(0);assert(k.c.observe(k.p).state==S::Timing);
    std::cout<<"PASS conditional 661 observed ALE/SRAM pin read/write, selection, timing, contention, retention and unknowns; no decode or CPU integration\n";
}
