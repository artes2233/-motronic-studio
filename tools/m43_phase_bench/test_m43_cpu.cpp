#include "m43_cpu.hpp"
#include <iostream>
#include <cassert>
using namespace motronic::m43::cpu;
static void put(Cpu51& c,std::initializer_list<u8> bytes){
    c=Cpu51{}; c.reset(); c.standard_timer01=true;
    std::copy(bytes.begin(),bytes.end(),c.code.begin());
}
int main(){
    unsigned long long checks=0;
    // Exhaustive ADD, ADDC and SUBB operands and carry states.
    Cpu51 c;
    for(unsigned op:{0x24,0x34,0x94})for(int a=0;a<256;++a)for(int b=0;b<256;++b)for(int carry=0;carry<2;++carry){
        c.pc=0;c.sfr[Cpu51::ACC]=a;c.sfr[Cpu51::PSW]=carry?0x80:0;c.code[0]=op;c.code[1]=b;c.bad=false;
        const int in=op==0x24?0:carry, v=op==0x94?a-b-in:a+b+in;
        const int sa=a<128?a:a-256,sb=b<128?b:b-256,sv=op==0x94?sa-sb-in:sa+sb+in;
        const bool ac=op==0x94?(a&15)<(b&15)+in:(a&15)+(b&15)+in>15;
        const bool cy=op==0x94?v<0:v>255;
        c.step();
        assert(!c.bad&&c.pc==2&&c.sfr[Cpu51::ACC]==u8(v)&&c.cy()==cy);
        assert(bool(c.sfr[Cpu51::PSW]&64)==ac&&bool(c.sfr[Cpu51::PSW]&4)==(sv< -128||sv>127));
        ++checks;
    }
    // All 256 opcode encodings: smoke only; A5 reserved.
    for(unsigned op=0;op<256;++op){
        put(c,{u8(op),0,0,0});c.step();assert(c.bad==(op==0xA5));++checks;
    }
    // Dedicated timer mode tests (both timers), including carry and reload remainder.
    for(unsigned t=0;t<2;++t){
        const auto tl=0x8A+t,th=0x8C+t;const auto run=0x10<<(2*t),flag=0x20<<(2*t);
        for(unsigned m=0;m<3;++m){
            put(c,{0});c.sfr[0x89]=m<<(4*t);c.sfr[Cpu51::TCON]=run;c.sfr[tl]=m==0?0x9f:0xfe;c.sfr[th]=m==2?0xf0:0xff;
            c.tick(m==0?1:4);
            assert(c.sfr[Cpu51::TCON]&flag);
            if(m==0)assert(c.sfr[tl]==0x80&&c.sfr[th]==0);
            if(m==1)assert(c.sfr[tl]==2&&c.sfr[th]==0);
            if(m==2)assert(c.sfr[tl]==0xf2&&c.sfr[th]==0xf0);
            ++checks;
        }
    }
    // Stack, register bank, data memory, MOVC, and internal XRAM.
    put(c,{0x74,0x35,0x12,0,0x10,0x75,0xd0,0x08,0x78,0x89,0x90,0,0x30,0xf0,0xe4,0xe0});
    c.code[0x10]=0x24;c.code[0x11]=0x12;c.code[0x12]=0x22;
    for(int i=0;i<10;++i)c.step();
    assert(c.sfr[Cpu51::ACC]==0x47&&c.ram[8]==0x89&&c.xram[0x30]==0x47&&c.sfr[Cpu51::SP]==7);++checks;
    put(c,{0x90,0,0x20,0x74,3,0x93});c.code[0x23]=0x6d;c.step();c.step();c.step();assert(c.sfr[Cpu51::ACC]==0x6d);++checks;
    // Fresh session, budget continuation, read stop and immutable ROM.
    vector<u8> rom(65536,0),mask(8192,0);rom[8192]=0;rom[8193]=0;
    // Test program lives entirely in the first bytes of the test mask.
    rom[0]=0x02;rom[1]=0x20;rom[2]=0;std::copy(rom.begin(),rom.begin()+8192,mask.begin());
    rom[8194]=0x90;rom[8195]=0x10;rom[8196]=0;rom[8197]=0xe0;
    Session s(rom,mask);auto a=s.run(2);assert(a.reason==Stop::Budget&&a.instructions==2);
    auto b=s.run(20);assert(b.reason==Stop::ExternalInput&&b.instructions==4&&b.imageUnchanged);
    assert(s.run(20).instructions==b.instructions);s.powerCycle();assert(s.status().instructions==0&&s.run(50).instructions==b.instructions);++checks;
    // An absent serial device must not return a fabricated byte.
    rom[8194]=0xe5;rom[8195]=0x99;
    Session serial(rom,mask);assert(serial.run(20).reason==Stop::SerialInput);++checks;
    bool rejected=false;rom[1]^=1;try{Session bad(rom,mask);}catch(const std::invalid_argument&){rejected=true;}assert(rejected);++checks;
    std::cout<<"PASS "<<checks<<" CPU checks (ALU exhaustive; opcode smoke; timers; stack; memory; lifecycle)\n";
}
