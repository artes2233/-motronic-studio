#include "qualified_c535.hpp"
#include <cassert>
#include <iostream>
using namespace motronic::m43;
using namespace motronic::m43::board661;
using namespace motronic::m43::cpu;
using Q=QualifiedCpu535;using C=Cpu51;
namespace clk=motronic::v12::c515;
static PlantInputs inputs(){PlantInputs p;p.relayPowered=p.ignition=true;p.batteryV=13.8;p.vafV=1.2;p.ectC=80;p.iatC=20;return p;}
static vector<u8> fixture(std::initializer_list<u8> bytes){vector<u8> r(65536,0);std::copy(bytes.begin(),bytes.end(),r.begin());return r;}
static void testNoBoardTransfer(){
    // CPU silicon behavior is common: ordinary register instruction tests.
    Q q(Board::M173_660,fixture({0xe5,0xa9,0xd2,0xbe,0xe5,0xa9,0xd2,0xde,0xd2,0xae,0xd2,0xbe,0x80,0xfe}),inputs(),true);
    assert(q.board()==Board::M173_660&&q.step()&&q.cpuState().sfr[C::ACC]==0);
    assert(q.step()&&q.watchdog().wdts()&&q.step()&&q.cpuState().sfr[C::ACC]==0x40);
    assert(q.step()&&q.clockSample(4).route==clk::Route::ClockOutput&&q.clockSample(4).level==true);
    assert(q.clockSample(0).level==false&&!q.clockSample(std::nullopt).level&&!q.clockHz());
    assert(q.step()&&q.step()&&q.watchdog().refreshCount()==1);
    // Matched CPU does not qualify the 660 analog board or SRAM decode. Even
    // ordinary channels with model input/reference present must fail closed.
    for(unsigned ch=0;ch<8;++ch){
        Q adc(Board::M173_660,fixture({0x75,0xd8,u8(ch),0x75,0xda,0x00}),inputs(),true);
        assert(adc.step()&&!adc.step()&&adc.halted()==Q::Halt::AdcUnavailable&&adc.adcSamples()==0);
    }
    Q ram(Board::M173_660,fixture({0x90,0x00,0x10,0xf0}),inputs(),true);
    assert(ram.step()&&!ram.step()&&ram.halted()==Q::Halt::RamUnavailable&&ram.address()==0x0010);
    bool denied=false;try{Q unknown(Board::Late277,fixture({0}),inputs(),true);}catch(const std::invalid_argument&){denied=true;}
    assert(denied);
    std::cout<<"PASS 660 photo-matched S700 ordinary CPU SFR; 660 oscillator, all 8 ADC channels and SRAM decode unavailable; 277 rejected\n";
}
int main(int argc,char**argv){
    testNoBoardTransfer();
    if(argc==1)return 0;
    if(argc!=3)return 2;
    auto rom=readFile(argv[1]),mask=readFile(argv[2]);if(rom.size()!=65536)return 2;
    Q q(Board::M173_660,assemble(rom,mask),inputs(),true);
    for(int r=0;r<2;++r){
        for(unsigned i=0;i<100&&q.step();++i){}
        assert(q.halted()==Q::Halt::ExternalWrite&&q.address()==0xa081);
        assert(q.instructions()==12&&q.machineCycles()==18&&q.watchdog().wdts()&&q.watchdog().counter()==11);
        assert(q.clockSample(4).level==true&&q.clockSample(0).level==false&&!q.clockHz());
        assert(q.adcSamples()==0&&q.imageUnchanged());
        std::cout<<"660/5934 ordinary C535 CPU completed="<<q.instructions()<<" cycles="<<q.machineCycles()
          <<" WDT_ACTIVE=1 WDT_COUNT="<<q.watchdog().counter()
          <<" CLKOUT_LOGICAL_ROUTE=1 CLOCK_HZ=UNAVAILABLE ADC_SAMPLES="<<q.adcSamples()
          <<" stop=EXTERNAL_OUTPUT_UNMODELED address=0x"<<std::hex<<*q.address()<<std::dec
          <<" ROM=UNCHANGED engine=NOT_RUN\n";
        q.powerCycle();
    }
}
