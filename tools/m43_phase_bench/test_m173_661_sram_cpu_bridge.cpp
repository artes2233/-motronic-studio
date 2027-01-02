#include "qualified_c535.hpp"
#include <cassert>
#include <iostream>
using namespace motronic::m43;
using namespace motronic::m43::board661;
using namespace motronic::m43::cpu;
using Q=QualifiedCpu535;
using B=m173_661::SramCpuBridge;
using S=B::Samples;
using P=B::PinCycle::Pins;
static PlantInputs inputs(){PlantInputs p;p.ignition=p.relayPowered=true;return p;}
static vector<u8> image(std::initializer_list<u8> bytes){vector<u8> r(65536,0);std::copy(bytes.begin(),bytes.end(),r.begin());return r;}
static constexpr B::PinCycle::Timing timing{2,3,2,2,3};
// Synthetic, fully specified independent pin stimulus used only by this
// component test. It is not a proposed S702 decoder or production timings.
static S observedFixture(const B::Request&r){
    const auto lo=static_cast<u8>(r.address),hi=static_cast<u8>(r.address>>8);
    S observations;
    P p{r.firstTick,true,lo,hi,true,true,true,true,true,true,false,{}};
    observations.push_back(p);
    p.tick+=2;p.ale=false;observations.push_back(p);
    p.tick+=2;p.ce1High=false;p.ad=r.writeData;p.cpuWriteData=r.writeData;observations.push_back(p);
    if(r.writeData){
        p.tick+=3;p.weHigh=false;observations.push_back(p);
        p.tick+=4;p.weHigh=true;observations.push_back(p);
        p.tick+=3;observations.push_back(p);
    }else{
        p.tick+=3;p.oeHigh=false;observations.push_back(p);
        p.tick+=4;observations.push_back(p);
    }
    return observations;
}
static const auto writeRead=image({0x90,0x01,0x23,0x74,0xa5,0xf0,0x74,0,0xe0,0x80,0xfe});
static void ordinary(){
    Q q(writeRead,inputs(),true);unsigned requests=0;
    assert(q.attachSramPinSource(timing,[&](const B::Request&r)->std::optional<S>{
        assert(r.address==0x123);
        if(requests==0){assert(r.firstTick==3*12&&r.writeData==0xa5);}
        else{assert(requests==1&&r.firstTick==6*12&&!r.writeData);}
        ++requests;return observedFixture(r);
    }));
    for(int i=0;i<5;++i)assert(q.step());
    const auto count=q.sramCounts();
    assert(requests==2&&count.writes==1&&count.reads==1);
    assert(q.cpuState().sfr[Cpu51::ACC]==0xa5&&q.imageUnchanged());
    // CPU and bridge share the same instruction-boundary time, and result
    // is from the modeled SRAM rather than a supplied read byte.
    assert(q.machineCycles()==8);
    assert(!q.attachSramPinSource(timing,observedFixture));
    q.powerCycle();
    assert(q.sramCounts().writes==0&&q.sramCounts().reads==0);
    assert(q.step()&&q.step()&&!q.step()&&q.halted()==Q::Halt::RamUnavailable);
    std::cout<<"PASS actual MOVX write/read through S702 observed ALE + SRAM pin-cycle adapter; 1 write 1 read, exact data, reset invalidates source\n";
}
static void negative(){
    // Unknown byte cannot be replaced by zero/default fill.
    Q read(image({0x90,0x01,0x23,0xe0}),inputs(),true);
    assert(read.attachSramPinSource(timing,observedFixture));
    assert(read.step()&&!read.step()&&read.halted()==Q::Halt::RamUnavailable);
    assert(read.address()==0x123&&read.sramCounts().reads==0);
    // Reject wrong address, absent selections, contested bus, timing,
    // incomplete observation, changed write data and wrong cycle window.
    for(unsigned fault=0;fault<11;++fault){
        Q q(writeRead,inputs(),true);
        assert(q.attachSramPinSource(timing,[=](const B::Request&r)->std::optional<S>{
            auto s=observedFixture(r);
            switch(fault){
            case 0:s[1].ad=0x99;break;
            case 1:s[3].high=0xe1;break;
            case 2:s[3].ce1High.reset();break;
            case 3:s[3].ce2High=false;break;
            case 4:s[3].otherDriver=true;break;
            case 5:s[3].tick=s[2].tick+1;break;
            case 6:s.pop_back();break;
            case 7:s[3].cpuWriteData=0xaa;break;
            case 8:for(auto&f:s)f.tick+=24;break;
            case 9:s[3].retention5v.reset();break;
            case 10:s[3].ad=0xaa;break;
            }
            return s;
        }));
        assert(q.step()&&q.step()&&!q.step()&&q.halted()==Q::Halt::RamUnavailable);
        assert(q.sramCounts().writes==0&&q.sramCounts().reads==0&&q.imageUnchanged());
    }
    // An externally suggested read byte is corroborating evidence only;
    // it cannot override the byte previously written by the CPU.
    Q wrongRead(writeRead,inputs(),true);
    assert(wrongRead.attachSramPinSource(timing,[](const B::Request&r)->std::optional<S>{
        auto s=observedFixture(r);
        if(!r.writeData)s.back().ad=0x11;
        return s;
    }));
    assert(wrongRead.step()&&wrongRead.step()&&wrongRead.step()&&wrongRead.step());
    assert(!wrongRead.step()&&wrongRead.halted()==Q::Halt::RamUnavailable);
    assert(wrongRead.sramCounts().writes==1&&wrongRead.sramCounts().reads==0);
    // 660 and ASIC I/O are not qualified by this board source.
    Q wrong(Board::M173_660,writeRead,inputs(),true);
    assert(!wrong.attachSramPinSource(timing,observedFixture));
    Q io(image({0x90,0xa0,0x81,0xf0}),inputs(),true);
    assert(io.attachSramPinSource(timing,[](const B::Request&)->std::optional<S>{
        assert(false);return {};
    }));
    assert(io.step()&&!io.step()&&io.halted()==Q::Halt::ExternalWrite);
    std::cout<<"PASS unknown byte, 11 invalid observations, wrong board, external I/O isolation\n";
}
int main(){
    ordinary();negative();
}
