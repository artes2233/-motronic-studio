#define MOTRONIC_M43_PIN_OBSERVE
#include "qualified_c535.hpp"
#include <cassert>
#include <iostream>
using namespace motronic::m43;
using namespace motronic::m43::board661;
using namespace motronic::m43::cpu;
using Q=QualifiedCpu535;using C=Cpu51;
static PlantInputs nominal(){PlantInputs p;p.ignition=p.relayPowered=true;return p;}
static vector<u8> fixture(std::initializer_list<u8> bytes){vector<u8> r(65536,0);std::copy(bytes.begin(),bytes.end(),r.begin());return r;}
static vector<u8> reloadFixture(u8 run){
    // Set compare values so one address is skipped by an auto-reload,
    // one is visited in the remaining cycles, and one is the old maximum.
    // Program the mode/shadow explicitly while stopped; no external input.
    return fixture({
        0x75,0x90,0xf1, // P1.1..3 outputs initially low
        0x75,0xc8,static_cast<u8>(run&4),
        0x75,0xca,0x00,0x75,0xcb,0x10, // CRC=1000h
        0x75,0xc2,0x01,0x75,0xc3,0x00, // CC1=0001h
        0x75,0xc4,0x02,0x75,0xc5,0x10, // CC2=1002h
        0x75,0xc6,0xff,0x75,0xc7,0xff, // CC3=FFFFh
        0x75,0xcc,0xfc,0x75,0xcd,0xff, // timer=FFFCh, stopped
        0x75,0xc1,0xa8, // CC1..3 compare, CRC independent
        0x75,0x90,0xff, // mode1 shadow high; mode0 ignores
        0x75,0xc8,run, // start internal timer, two cycles
        0xa4, // MUL AB, four cycles
        0xe5,0x90, // read actual P1, not compare shadow
        0x80,0xfe});
}
static void qualifiedClock(Board board){
    Q q(board,reloadFixture(0x15),nominal(),true); // internal, mode0 reload, compare mode1
    for(int i=0;i<14;++i)assert(q.step());
    assert(q.cpuState().timer2Value()==0xfffc);
    assert(q.step()&&q.cpuState().timer2Value()==0xfffe);
    assert((q.cpuState().pins1&0x0e)==0);
    assert(q.step()&&q.cpuState().timer2Value()==0x1002);
    assert((q.cpuState().sfr[C::IRCON]&0x78)==0x70); // TF2 + CC2 + CC3, no false CC1
    assert((q.cpuState().pins1&0x0e)==0x0c);
    assert(q.step()&&q.cpuState().timer2Value()==0x1003);
    assert((q.cpuState().sfr[C::ACC]&0x0e)==0x0c); // actual pin, not shadow
    assert(q.imageUnchanged());
    q.powerCycle();assert(q.machineCycles()==0&&q.cpuState().timer2Value()==0);
    Q free(board,reloadFixture(0x05),nominal(),true);
    for(int i=0;i<16;++i)assert(free.step());
    assert(free.cpuState().timer2Value()==2);
    assert((free.cpuState().sfr[C::IRCON]&0x78)==0x68); // TF2 + CC1 + CC3
    assert((free.cpuState().pins1&0x0e)==0x0a);
    Q pwm(board,reloadFixture(0x11),nominal(),true);
    struct Edge{int pin;bool high;u64 cycle;};vector<Edge> edges;
    pwm.observePinChanges([&](int pin,bool high){if(pin>=1&&pin<=3)edges.push_back({pin,high,pwm.machineCycles()});});
    for(int i=0;i<15;++i)assert(pwm.step());
    auto start=pwm.machineCycles();edges.clear();assert(pwm.step());
    assert(edges.size()==3);
    assert(edges[0].pin==3&&edges[0].high&&edges[0].cycle==start+1);
    assert(edges[1].pin==3&&!edges[1].high&&edges[1].cycle==start+2);
    assert(edges[2].pin==2&&edges[2].high&&edges[2].cycle==start+4);
    assert(pwm.cpuState().timer2Value()==0x1002);
    assert((pwm.cpuState().pins1&0x0e)==0x04); // CC3 raised at FFFF then cleared at overflow; CC2 rises at reload+2
    assert((pwm.cpuState().sfr[C::IRCON]&0x78)==0x70);
    assert(pwm.step()&&(pwm.cpuState().sfr[C::ACC]&0x0e)==4);
    Q prescale(board,reloadFixture(0x95),nominal(),true);
    for(int i=0;i<16;++i)assert(prescale.step());
    assert(prescale.cpuState().timer2Value()==0xffff); // six machine cycles, three timer clocks
    assert((prescale.cpuState().sfr[C::IRCON]&0x78)==0x20);
    assert(prescale.step()&&prescale.cpuState().timer2Value()==0xffff); // one machine cycle, no clock
    assert(prescale.step()&&prescale.cpuState().timer2Value()==0x1000); // one clock, half phase kept
    assert((prescale.cpuState().sfr[C::IRCON]&0x78)==0x60);
    for(u8 unsupported:{u8(2),u8(3),u8(0x19)}){
        Q no(board,fixture({0x75,0xc8,unsupported}),nominal(),true);
        assert(!no.step()&&no.halted()==Q::Halt::CpuUnavailable);
    }
    Q wrong(board,fixture({0x75,0xc1,0x02,0x75,0xc8,0x01}),nominal(),true);
    assert(wrong.step()&&!wrong.step()&&wrong.halted()==Q::Halt::CpuUnavailable);
}
static void legacyUnchanged(){
    C c;c.code=reloadFixture(0x15);c.reset();
    for(int i=0;i<16;++i)c.step();
    // Preserve the old established backend, including its imperfect clock.
    assert(!c.qualified_timer2&&c.timer2Value()==0x1000);
    assert((c.sfr[C::IRCON]&0x78)==0x68);
}
int main(){
    qualifiedClock(Board::M173_660);qualifiedClock(Board::M173_661);legacyUnchanged();
    std::cout<<"PASS internal C535 Timer2: overflow reload keeps instruction residual clocks, compare skips, free-wrap, /24 clock, CC1..3 PWM/shadow, external modes unavailable; old worker unchanged\n";
}
