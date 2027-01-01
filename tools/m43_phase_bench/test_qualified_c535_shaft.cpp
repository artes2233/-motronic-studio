#include "qualified_c535.hpp"
#include <cassert>
#include <iostream>
using namespace motronic::m43;
using namespace motronic::m43::board661;
using namespace motronic::m43::cpu;
using Q=QualifiedCpu535;using C=Cpu51;
static PlantInputs source(){PlantInputs p;p.ignition=p.relayPowered=true;return p;}
static vector<u8> image(std::initializer_list<u8> bytes){vector<u8> a(65536,0);std::copy(bytes.begin(),bytes.end(),a.begin());return a;}
static unsigned crc(const Q& q){auto&s=q.cpuState().sfr;return unsigned(s[C::CRCL])|(unsigned(s[C::CRCL+1])<<8);}
static unsigned timer2(const Q&q){auto&s=q.cpuState().sfr;return unsigned(s[C::TL2])|(unsigned(s[C::TH2])<<8);}
static void testInputs(){
    // 661 actual TTL connector routes, logical generated phase intentionally not OEM calibration.
    Q q(image({0x75,0x89,0x05,0x75,0x88,0x10,0x75,0xc1,0x01,0x75,0xc8,0x41,0x80,0xfe}),source(),true);
    const auto start=q.machineCycles();
    assert(q.seedShaft(true,false)&&!q.seedShaft(true,false));
    for(int i=0;i<4;++i)assert(q.step()); // T0 counter mode1, Timer2 up, CC0 capture positive
    assert(!q.applyShaft({double(q.machineCycles()+1),Wire::Crank,67,false})); // future
    assert(!q.applyShaft({double(q.machineCycles()),Wire::Crank,44,false})); // wrong pin
    assert(!q.applyShaft({double(q.machineCycles()),Wire::Crank,67,true})); // duplicate level
    PlantHarness harness(Board::M173_661,120,30);
    auto edges=harness.step(600000,200);
    unsigned crankRises=0,camFalls=0;
    for(const auto& e:edges){
        const auto target=start+static_cast<std::uint64_t>(std::llround(e.us));
        while(q.machineCycles()<target)assert(q.step());
        assert(q.machineCycles()==target);
        const unsigned old=crc(q),oldT0=q.cpuState().sfr[0x8a];
        assert(q.applyShaft(e));
        if(e.signal==Wire::Crank){
            if(e.high){assert(crc(q)==timer2(q)&&(q.cpuState().sfr[C::IRCON]&4));++crankRises;}
            else assert(crc(q)==old);
        }else if(!e.high){
            ++camFalls;assert(q.cpuState().sfr[0x8a]==oldT0); // sampled, not immediate
            assert(q.step());assert(q.cpuState().sfr[0x8a]==oldT0+1); // next-cycle increment
        }
    }
    assert(crankRises==116&&camFalls==1&&q.ckpEdges()>200&&q.cmpEdges()==2);
    assert(q.cpuState().sfr[0x8a]==1&&q.imageUnchanged());
    std::cout<<"PASS old harness: crank edges="<<q.ckpEdges()<<" positive CRC captures="<<crankRises
        <<" cam edges="<<q.cmpEdges()<<" external T0 sampled count="<<camFalls<<" MODEL_ONLY\n";
    // Same source + same CPU session, dropout is no new CKP edge (held last
    // logical state), never an invented electrical fault waveform.
    const auto holdCrc=crc(q);const auto holdCkp=q.ckpEdges();
    harness.sensorFaults(true,false);
    for(const auto& e:harness.step(600000,200)){
        assert(e.signal==Wire::Cam);
        const auto target=start+static_cast<std::uint64_t>(std::llround(e.us));
        while(q.machineCycles()<target)assert(q.step());
        assert(q.applyShaft(e));
    }
    while(q.machineCycles()<start+1200000)assert(q.step());
    assert(crc(q)==holdCrc&&q.ckpEdges()==holdCkp&&q.cmpEdges()==4&&q.cpuState().sfr[0x8a]==2);
    harness.sensorFaults(false,false);
    unsigned restored=0;
    for(const auto& e:harness.step(600000,200)){
        const auto target=start+static_cast<std::uint64_t>(std::llround(e.us));
        while(q.machineCycles()<target)assert(q.step());
        assert(q.applyShaft(e));
        if(e.signal==Wire::Crank&&e.high){assert(crc(q)==timer2(q));++restored;}
    }
    assert(restored==116&&q.ckpEdges()==holdCkp*2&&q.cmpEdges()==6&&q.cpuState().sfr[0x8a]==3);
    std::cout<<"PASS same CPU model CKP dropout no new capture, resumed captures="<<restored<<" T0 retains cam count=3 MODEL_ONLY\n";
    Q bits(image({0xa2,0x90,0xa2,0xb4,0x80,0xfe}),source(),true);
    assert(bits.seedShaft(true,false));assert(bits.step()&&bits.cpuState().cy());
    assert(bits.step()&&!bits.cpuState().cy());
    Q absent(image({0xa2,0x90}),source(),true);assert(!absent.step()&&absent.halted()==Q::Halt::SfrUnavailable);
    Q wrong(Board::M173_660,image({0}),source(),true);assert(!wrong.seedShaft(true,false));
    Q released(image({0xc2,0x90,0x80,0xfe}),source(),true);assert(released.seedShaft(true,false)&&released.step());
    assert(!released.applyShaft({double(released.machineCycles()),Wire::Crank,67,false}));
    // Count the same logical cam falling edge across implemented T0 modes.
    for(unsigned mode=0;mode<3;++mode){
      Q counter(image({0x75,0x89,u8(4|mode),0x75,0x8a,u8(mode==0?0x1f:0xff),0x75,0x8c,0xff,0x75,0x88,0x10,0x80,0xfe}),source(),true);
      assert(counter.seedShaft(true,true));for(int i=0;i<4;++i)assert(counter.step());
      assert(counter.applyShaft({double(counter.machineCycles()),Wire::Cam,16,false}));
      assert(counter.step()&&(counter.cpuState().sfr[C::TCON]&0x20));
      assert(counter.cpuState().sfr[0x8a]==(mode==2?0xff:0));
      assert(counter.cpuState().sfr[0x8c]==(mode==2?0xff:0));
      assert(counter.step()); // no duplicate count
    }
    // Unknown T0 source remains unavailable, or any other external counter mode
    // is still rejected by the existing strict core.
    Q noCam(image({0x75,0x89,0x05,0x75,0x88,0x10}),source(),true);
    assert(noCam.step()&&!noCam.step()&&noCam.halted()==Q::Halt::SfrUnavailable);
}
int main(int argc,char**argv){
    testInputs();if(argc==1)return 0;if(argc!=3)return 2;
    auto rom=readFile(argv[1]),mask=readFile(argv[2]);Q q(assemble(rom,mask),source(),true);
    assert(q.seedShaft(true,false));
    PlantHarness h(Board::M173_661,120,30);auto e=h.step(10000,200);assert(!e.empty()&&e.front().us>18);
    for(unsigned i=0;i<100&&q.step();++i){}
    assert(q.halted()==Q::Halt::ExternalWrite&&q.address()==0xa081&&q.instructions()==12&&q.machineCycles()==18);
    assert(q.ckpEdges()==0&&q.cmpEdges()==0&&q.imageUnchanged());
    assert(!q.applyShaft(e.front())); // stopped CPU cannot accept another connector edge
    std::cout<<"exact stock strict stopped before first generated edge; engine=NOT_RUN ROM=UNCHANGED\n";
}
