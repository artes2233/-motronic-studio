#include "qualified_c535.hpp"
#include <cassert>
#include <iostream>
using namespace motronic::m43;
using namespace motronic::m43::board661;
using namespace motronic::m43::cpu;
using Q=QualifiedCpu535;using C=Cpu51;
namespace clk=motronic::v12::c515;
static PlantInputs nominal(){PlantInputs p;p.relayPowered=p.ignition=true;p.batteryV=13.8;p.ectC=80;p.iatC=20;p.vafV=1.2;return p;}
static vector<u8> fixture(std::initializer_list<u8> bytes){vector<u8> r(65536,0);std::copy(bytes.begin(),bytes.end(),r.begin());return r;}
static void testOrdinary(){
    Q q(fixture({0xe5,0xa9,0xd2,0xbe,0xe5,0xa9,0xd2,0xde,0xd2,0xae,0xd2,0xbe,0xe5,0xa9,0x75,0xa9,0x00,0xe5,0xa9,0x80,0xfe}),nominal(),true);
    assert(q.step()&&q.cpuState().sfr[C::ACC]==0&&!q.watchdog().wdts());
    assert(q.step()&&q.watchdog().wdts()&&q.watchdog().swdt()&&q.cpuState().sfr[C::IP0]==0x40);
    assert(q.step()&&q.cpuState().sfr[C::ACC]==0x40);
    assert(q.step()&&q.clockHz()==1'000'000.0);
    assert(q.clockSample(4).route==clk::Route::ClockOutput&&q.clockSample(4).level==true);
    assert(q.clockSample(0).level==false&&!q.clockSample(std::nullopt).level);
    assert(q.step()&&q.watchdog().wdt()&&q.step()&&q.watchdog().refreshCount()==1);
    assert(q.step()&&!q.watchdog().wdt()&&q.step()&&q.step());
    assert(q.cpuState().sfr[C::ACC]==0x40&&q.watchdog().wdts());
    q.powerCycle();assert(!q.watchdog().wdts()&&q.instructions()==0&&!q.clockSample(4).level);
    Q timeout(fixture({0xd2,0xbe,0x80,0xfe}),nominal(),true);
    assert(timeout.step());
    for(unsigned i=0;i<33000&&timeout.step();++i){}
    assert(timeout.halted()==Q::Halt::WatchdogReset&&timeout.watchdog().resetActive()&&timeout.watchdog().wdts());
    assert(timeout.watchdog().resetCount()==1&&timeout.cpuState().pc==0&&!timeout.clockSample(4).level&&!timeout.step());
    timeout.powerCycle();assert(!timeout.watchdog().wdts()&&timeout.halted()==Q::Halt::Ready);
    Q bad(fixture({0x75,0xb8,0x40}),nominal(),true);
    assert(!bad.step()&&bad.halted()==Q::Halt::SfrUnavailable&&!bad.watchdog().wdts());
    Q pulse(fixture({0xd2,0xbe,0x75,0xb8,0x40}),nominal(),true);
    assert(pulse.step()&&pulse.watchdog().swdt());
    assert(!pulse.step()&&pulse.halted()==Q::Halt::SfrUnavailable);
    Q adc(fixture({0x75,0xd8,0x01,0x75,0xda,0x00,0x20,0xdc,0xfd,0xe5,0xd9,0x80,0xfe}),nominal(),true);
    for(unsigned i=0;i<20;++i)assert(adc.step());
    AnalogModel analog(Board::M173_661,nominal(),true);
    assert(adc.cpuState().sfr[C::ACC]==*analog.raw(1,0)&&adc.adcSamples()==1);
    Q unknown(fixture({0x75,0xd8,0x05,0x75,0xda,0x00}),nominal(),true);
    assert(unknown.step()&&!unknown.step()&&unknown.halted()==Q::Halt::AdcUnavailable);
    Q device(fixture({0x90,0xa0,0x81,0xf0}),nominal(),true);
    assert(device.step()&&!device.step()&&device.halted()==Q::Halt::ExternalWrite&&device.address()==0xa081);
    assert(device.imageUnchanged());
    std::cout<<"PASS qualified CPU SFR WDTS/SWDT/refresh, timeout fail-closed, CLKOUT phase/ref, ordinary ADC and unknown boundaries\n";
}
int main(int argc,char**argv){
    testOrdinary();
    if(argc==1)return 0;
    if(argc!=3)return 2;
    auto rom=readFile(argv[1]),mask=readFile(argv[2]);if(rom.size()!=65536)return 2;
    Q q(assemble(rom,mask),nominal(),true);
    for(int run=0;run<2;++run){
        for(unsigned i=0;i<100&&q.step();++i){}
        assert(q.halted()==Q::Halt::ExternalWrite&&q.address()==0xa081&&q.instructions()==12&&q.machineCycles()==18);
        assert(q.watchdog().wdts()&&q.watchdog().counter()==11&&q.adcSamples()==0&&q.imageUnchanged());
        assert(q.clockSample(4).level==true&&q.clockSample(0).level==false&&q.clockHz()==1'000'000.0);
        std::cout<<"661 ordinary SFR startup completed="<<q.instructions()<<" cycles="<<q.machineCycles()
          <<" WDT_ACTIVE=1 WDT_COUNT="<<q.watchdog().counter()<<" CLOCKOUT_HZ="<<*q.clockHz()
          <<" ADC_SAMPLES="<<q.adcSamples()<<" stop=EXTERNAL_OUTPUT_UNMODELED ROM=UNCHANGED engine=NOT_RUN\n";
        q.powerCycle();
    }
}
