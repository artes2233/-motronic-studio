#include "c535_irq_core_adapter.hpp"
#include "qualified_c535.hpp"
#include <cassert>
#include <iostream>
using C=motronic::m43::cpu::Cpu51;
namespace q=motronic::m43::c535irq;
using motronic::m43::cpu::u8;
static void bind(q::CoreAdapter& adaptor,C& c){c.reset();adaptor.bind(c);assert(c.depth==0);}
static void checkEntry(const C& c,unsigned pc,unsigned returnPc,unsigned time) {
    assert(c.pc==pc&&c.depth==1&&c.now==time&&c.sfr[C::SP]==9);
    assert((c.ram[9]*256u+c.ram[8])==returnPc);
}
int main(){
    // Actual MOV direct, NOP, hardware entry, RETI; TF0 initially pending.
    C c;q::CoreAdapter a;bind(a,c);c.sfr[C::TCON]=0x20;
    c.code[0]=0x75;c.code[1]=0xa8;c.code[2]=0x82;c.code[3]=0;c.code[4]=0;c.code[0x0b]=0x32;
    c.step();assert(c.pc==3&&c.depth==0&&c.now==2);
    c.step();checkEntry(c,0x0b,4,5);assert(!(c.sfr[C::TCON]&0x20));
    // A new flag is held during RETI; exact following instruction required.
    c.sfr[C::TCON]|=0x20;c.step();assert(c.pc==4&&c.depth==0&&c.now==7);
    c.step();checkEntry(c,0x0b,5,10);
    // All direct/RMW/bit writes that use wr() inhibit the final cycle,
    // including SETB EAL and writes that preserve the previous register.
    for(unsigned mode=0;mode<4;++mode){
        C e;q::CoreAdapter x;bind(x,e);e.sfr[C::TCON]=0x20;e.sfr[C::IEN0]=0x82;
        e.code[0]=0; // sample TF0 with global enable initially false
        e.sfr[C::IEN0]=2;e.step();assert(e.pc==1);
        if(mode==0){e.code[1]=0xd2;e.code[2]=0xaf;} // SETB EAL
        if(mode==1){e.code[1]=0x43;e.code[2]=0xa8;e.code[3]=0x80;} // ORL IEN0,#80
        if(mode==2){e.sfr[C::ACC]=0x82;e.code[1]=0xf5;e.code[2]=0xa8;} // MOV IEN0,A
        if(mode==3){e.sfr[C::IEN0]=0x82;e.code[1]=0x75;e.code[2]=0xa9;e.code[3]=0x00;} // MOV IP0,#0
        const unsigned next=(mode==0||mode==2)?3:4;
        e.code[next]=0;e.step();assert(e.pc==next&&e.depth==0);
        e.step();assert(e.pc==0x0b&&e.depth==1);
    }
    // A real internal Timer0 overflow occurring in the current cycle
    // cannot be recognized until the following cycle.
    C t;q::CoreAdapter ta;bind(ta,t);t.standard_timer01=true;
    t.sfr[C::IEN0]=0x82;t.sfr[C::TCON]=0x10;t.sfr[0x89]=1;t.sfr[0x8a]=0xff;t.sfr[0x8c]=0xff;
    t.code[0]=0;t.code[1]=0;t.step();assert(t.pc==1&&t.now==1&&(t.sfr[C::TCON]&0x20));
    t.step();checkEntry(t,0x0b,2,4);
    // Higher-priority Timer1 becomes pending during low Timer0's actual
    // two-cycle call. It chains immediately, before any lower ISR opcode.
    C nested;q::CoreAdapter na;bind(na,nested);nested.standard_timer01=true;
    nested.sfr[C::TCON]=0x60;nested.sfr[C::IEN0]=0x8a;nested.sfr[C::IP0]=8;
    nested.sfr[0x89]=0x10;nested.sfr[0x8d]=0xff;nested.sfr[0x8b]=0xfd;
    nested.code[0]=nested.code[1]=0;nested.code[0x0b]=0x32;nested.code[0x1b]=0x32;
    nested.step();assert(nested.pc==1&&nested.now==1);
    nested.step();assert(nested.pc==0x1b&&nested.now==6&&nested.depth==2&&nested.sfr[C::SP]==11);
    assert(nested.ram[8]==2&&nested.ram[9]==0&&nested.ram[10]==0x0b&&nested.ram[11]==0);
    nested.step();assert(nested.pc==0x0b&&nested.depth==1&&nested.sfr[C::SP]==9);
    nested.step();assert(nested.pc==2&&nested.depth==0&&nested.sfr[C::SP]==7);
    // Explicit synthetic observed external flag and mode, NOT electrical input generation.
    for(bool edge:{false,true}){
        C e;q::CoreAdapter x;bind(x,e);e.sfr[C::IEN0]=0x81;e.sfr[C::TCON]=static_cast<u8>(2|(edge?1:0));
        e.code[0]=0;e.code[1]=0;e.code[2]=0;e.code[3]=0x32;
        e.step();assert(e.pc==1);e.step();checkEntry(e,3,2,4);
        assert(bool(e.sfr[C::TCON]&2)!=edge);
        e.step();assert(e.pc==2&&e.depth==0);
        e.step();assert((e.pc==3&&e.depth==1)==!edge);
    }
    // Software may set edge flag, but not substitute level flag.
    for(bool edge:{false,true}){
        C e;q::CoreAdapter x;bind(x,e);e.sfr[C::TCON]=edge?1:0;
        e.code[0]=0xd2;e.code[1]=0x89;e.step();assert(bool(e.sfr[C::TCON]&2)==edge);
    }
    // Real 660/661 qualification class uses adapter; synthetic code only.
    // No ordinary external source is created; all its existing unknown gates stay in force.
    using namespace motronic::m43;
    using namespace motronic::m43::board661;
    for(auto board:{Board::M173_660,Board::M173_661}){
        motronic::m43::cpu::vector<u8> r(65536,0);
        r[0]=0x75;r[1]=0x88;r[2]=0x20; // MOV TCON,#TF0
        r[3]=0x75;r[4]=0xa8;r[5]=0x82;r[6]=0;
        PlantInputs i;i.ignition=i.relayPowered=true;QualifiedCpu535 q(board,r,i,true);
        assert(q.step()&&q.cpuState().pc==3);
        assert(q.step()&&q.cpuState().pc==6&&q.cpuState().depth==0);
        assert(q.step()&&q.cpuState().pc==0x0b&&q.cpuState().depth==1&&q.machineCycles()==7);
        assert(q.imageUnchanged());q.powerCycle();assert(q.cpuState().depth==0&&q.machineCycles()==0);
    }
    // Legacy ABI and behavior untouched when callback disabled.
    C old;old.reset();old.sfr[C::TCON]=0x20;old.code[0]=0x75;old.code[1]=0xa8;old.code[2]=0x82;old.step();
    assert(!old.qualifiedIrqCycle&&old.pc==0x0b&&old.now==4&&old.depth==1);
    std::cout<<"PASS existing Cpu51 adapted for isolated C535: IEN/IP bit/RMW/direct gating; actual Timer0 overflow latency; level/edge flags; RETI delay; PC stack and power-cycle; legacy mode unchanged\n";
}
