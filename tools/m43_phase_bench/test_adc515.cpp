#include "m43_cpu.hpp"
#include "adc515_ideal.hpp"
#include <cassert>
#include <iostream>
using namespace motronic::m43;
using namespace motronic::m43::cpu;
static void prepare(Cpu51& c){c=Cpu51{};c.reset();c.timed_adc=true;}
int main(int argc,char**argv){
    unsigned n=0;
    // All nominal ADC codes for full range.
    for(unsigned i=0;i<256;++i){assert(adc515Ideal(5*(i+0.5)/256,0)==i);++n;}
    assert(adc515Ideal(2.5,0xa6)==128); // programmed 1.875..3.125 V
    assert(adc515Ideal(1,0xa6)==0&&adc515Ideal(4,0xa6)==255);
    bool bad=false;try{adc515Ideal(2.5,0x66);}catch(const std::invalid_argument&){bad=true;}assert(bad);n+=3;
    Cpu51 c;
    for(unsigned ch=0;ch<8;++ch){
        prepare(c);
        c.onAdcSource=[ch](unsigned a,u8 range){assert(a==ch&&range==0);return adc515Ideal(0.25+0.5*ch,range);};
        c.wr(Cpu51::ADDAT,0x5a);c.wr(Cpu51::ADCON,ch);c.wr(Cpu51::ADDAT+1,0);c.tick(2);
        assert(c.rd(Cpu51::ADCON)&16);assert(c.rd(Cpu51::ADDAT)==0x5a);
        c.wr(Cpu51::ADCON,ch);assert(c.rd(Cpu51::ADCON)&16);
        c.tick(12);assert(c.rd(Cpu51::ADDAT)==0x5a&&c.adc_completed==0&&!(c.rd(Cpu51::IRCON)&1));
        c.tick(1);assert(!(c.rd(Cpu51::ADCON)&16)&&c.rd(Cpu51::ADDAT)==adc515Ideal(0.25+0.5*ch,0)&&c.adc_completed==1&&(c.rd(Cpu51::IRCON)&1));++n;
    }
    // Continuous mode, input changes only after next sample, software stops mode.
    prepare(c);c.adc[2]=19;c.wr(Cpu51::ADCON,10);c.wr(Cpu51::ADDAT+1,0);c.tick(1);
    c.adc[2]=33;c.tick(13);assert(c.rd(Cpu51::ADDAT)==19&&(c.rd(Cpu51::ADCON)&16));
    c.wr(Cpu51::ADCON,2);c.tick(13);assert(c.rd(Cpu51::ADDAT)==33&&!(c.rd(Cpu51::ADCON)&16)&&c.adc_completed==2);++n;
    // Restarting DAPR aborts old conversion; no phantom conversion on reset.
    prepare(c);c.adc[1]=20;c.adc[2]=40;c.wr(Cpu51::ADCON,1);c.wr(Cpu51::ADDAT+1,0);c.tick(1);c.tick(5);
    c.wr(Cpu51::ADCON,2);c.wr(Cpu51::ADDAT+1,0);c.tick(1);c.tick(12);assert(c.adc_completed==0);c.tick(1);assert(c.rd(Cpu51::ADDAT)==40&&c.adc_completed==1);
    c.wr(Cpu51::ADDAT+1,0);c.tick(1);c.reset();c.tick(20);assert(c.adc_completed==0&&!(c.rd(Cpu51::ADCON)&16));++n;
    // Real 8051 instructions drive the SFRs; check polling loop reaches result.
    prepare(c);c.adc[3]=137;
    const vector<u8> code={0x75,0xd8,3,0x75,0xda,0,0x20,0xdc,0xfd,0xe5,0xd9,0x80,0xfe};
    std::copy(code.begin(),code.end(),c.code.begin());
    for(int i=0;i<20;++i)c.step();assert(c.sfr[Cpu51::ACC]==137&&c.adc_completed==1);++n;
    // Strict CPU mode with no late-board ADC provider must fail at the converter.
    vector<u8> rom(65536,0),mask(8192,0);std::copy(code.begin(),code.end(),rom.begin());std::copy(rom.begin(),rom.begin()+8192,mask.begin());
    Session unbound(rom,mask,true,true);assert(unbound.run(100).reason==Stop::UnmodeledCpuPeripheral);++n;
    std::cout<<"PASS "<<n<<" ADC conversion/timing checks\n";
    if(argc==3){Session s(readFile(argv[1]),readFile(argv[2]),true,true);auto r=s.run(100000);
        assert(r.imageUnchanged);
        std::cout<<"strict ROM steps="<<r.instructions<<" cycles="<<r.machineCycles<<" stop="<<name(r.reason)<<" engine=NOT_RUN\n";
    }
}
