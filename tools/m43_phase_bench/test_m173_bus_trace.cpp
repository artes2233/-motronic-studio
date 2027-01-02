#define MOTRONIC_M43_BUS_TRACE
#define MOTRONIC_M43_PIN_OBSERVE
#include "qualified_c535.hpp"
#include <iostream>
#include <sstream>
using namespace motronic::m43;
using namespace motronic::m43::board661;
using namespace motronic::m43::cpu;
using Trace=BusTrace;
using Cpu=QualifiedCpu535;
using Capture=Trace::Capture;
using Captures=std::vector<Capture>;
using Timing=Trace::Cycle::Timing;
using Mode=Trace::Mode;
constexpr auto b661=Board::M173_661;
constexpr auto b660=Board::M173_660;
constexpr Timing fixtureTicks{2,3,2,2,3};
static void check(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}

// Independent fixture for the three low-aperture stores of the tested binaries.
// These are synthetic enable levels and intervals, not measured on an ECU.
static Capture store(u64 cycle,u16 addr,u8 value){
    Capture frame{};
    frame.cycle=cycle;
    for(unsigned i=0;i<6;++i){
        frame.samples[i]={cycle*16+3*i,i==0,i<2?u8(addr):value,u8(addr>>8),
                          true,true,false,true,true,i!=3,false,{}};
        if(i>=2)frame.samples[i].cpuWriteData=value;
    }
    return frame;
}
static Captures fixture(){return {store(83,0x162,0xc7),store(91,0x157,0),store(94,0x158,0)};}
static PlantInputs plant(){PlantInputs p;p.ignition=p.relayPowered=true;return p;}
static void strict(Cpu& q){
    for(int i=0;i<100&&q.step();++i){}
    check(q.instructions()==12 && q.machineCycles()==18 && q.address()==0xa081 &&
          q.halted()==Cpu::Halt::ExternalWrite && q.imageUnchanged(),"strict boundary");
}
static std::string trial(Board board,const vector<u8>& image,Mode mode,Captures data={},
                         std::optional<Timing> timing={},unsigned expected=0,bool fail=false){
    Cpu q(board,image,plant(),true);
    q.startTrace(Trace(board,mode,timing,std::move(data)));
    unsigned edges=0;
    q.observePinChanges([&](int,bool){++edges;});
    if(board==b661)check(q.seedShaft(true,false),"shaft seed");
    for(int i=0;i<160&&q.step();++i){}
    const auto& trace=q.busTrace();
    const auto& ev=trace.events();
    check(q.imageUnchanged() && !q.ckpEdges() && !q.cmpEdges() && !edges &&
          !q.adcSamples() && !q.watchdog().resetCount(),"unexpected output or reset");
    check(trace.matchingAddresses()==13 && trace.differentData()==2,"initialization mismatch");
    check(trace.committed()==expected,"unexpected number of writes");
    if(fail){
        check(q.halted()==Cpu::Halt::RamUnavailable && !trace.completeCapture(),"missing RAM stop");
        check(ev.size()==14+expected && q.address()==ev.back().address,"wrong RAM event");
        check(!q.step(),"stopped CPU advanced");
        return {};
    }
    check(q.halted()==Cpu::Halt::ExternalRead && q.address()==0xa040 &&
        q.instructions()==76 && q.machineCycles()==126,"first input");
    check(ev.size()==21 && trace.lowWrites()==3 && !ev.back().data &&
        trace.completeCapture()==(mode==Mode::CheckPins),"unaccounted bus transfer");
    unsigned diffs=0;
    for(unsigned i=0;i<measuredEarlyInit.size();++i){
        check(ev[i].data && ev[i].address==measuredEarlyInit[i].addr,"init ordering");
        if(ev[i].data!=measuredEarlyInit[i].data)diffs|=1u<<i;
    }
    check(diffs==((1u<<2)|(1u<<11)),"different earlier-board comparison");
    if(board==b661){
        PlantHarness harness(board,120,30);
        auto seq=harness.step(10000,200);
        check(!seq.empty() && seq.front().us>q.machineCycles() &&
              !q.applyShaft(seq.front()),"cannot accept future event");
    }
    std::ostringstream report;
    for(const auto& e:ev){
        report<<std::dec<<e.cycle<<','<<std::hex<<e.pc<<','<<e.address<<','
              <<(e.data?"write":"read")<<','<<(e.lowAperture?"low":"external")<<',';
        if(e.data)report<<unsigned(*e.data);
        report<<'\n';
    }
    q.powerCycle();
    strict(q);
    return report.str();
}
static void faults(const vector<u8>& image){
    auto bad=[&](auto change,unsigned count=0){
        auto c=fixture();change(c);
        trial(b661,image,Mode::CheckPins,c,fixtureTicks,count,true);
    };
    trial(b661,image,Mode::CheckPins,{},fixtureTicks,0,true);
    trial(b661,image,Mode::CheckPins,fixture(),{},0,true);
    bad([](auto& f){f[0].samples[2].ce1High.reset();});
    bad([](auto& f){f[0].samples[3].ce1High=true;});
    bad([](auto& f){f[0].samples[4].ce2High=false;});
    bad([](auto& f){f[0].samples[0].ale=false;});
    bad([](auto& f){f[0].samples[1].ad=0x00;});
    bad([](auto& f){f[0].samples[3].high=0x21;}); // 13-bit alias
    bad([](auto& f){f[0].samples[4].tick=f[0].samples[3].tick+1;});
    bad([](auto& f){f[0].samples[5].tick=f[0].samples[4].tick;});
    bad([](auto& f){f[0].samples[4].cpuWriteData=0;});
    bad([](auto& f){f[0].samples[3].otherDriver=true;});
    bad([](auto& f){f[0].samples[3].oeHigh=false;});
    bad([](auto& f){f[0].samples[3].weHigh=true;});
    bad([](auto& f){f[0].samples[2].main5v=false;});
    bad([](auto& f){f[0].samples[4].retention5v.reset();});
    bad([](auto& f){f[0].cycle++;});
    bad([](auto& f){std::swap(f[1],f[2]);},1);
    bad([](auto& f){f[1].samples[0].tick=f[0].samples[5].tick;},1);
    bad([](auto& f){f.pop_back();},2);
    bool rejected=false;
    try{Trace t(b660,Mode::CheckPins,fixtureTicks,fixture());}
    catch(const std::invalid_argument&){rejected=true;}
    check(rejected,"660 must not inherit 661 pins");
    Cpu q(b661,image,plant(),true);
    check(q.step(),"initial step");
    rejected=false;
    try{q.startTrace(Trace(b661));}catch(const std::logic_error&){rejected=true;}
    check(rejected,"late attach");
}
int main(int argc,char** argv)try{
    if(argc!=5)return 2;
    const auto mask=readFile(argv[1]);
    std::string common;
    for(int i=2;i<=4;i++){
        auto image=assemble(readFile(argv[i]),mask);
        auto board=i==2?b660:b661;
        Cpu original(board,image,plant(),true);
        strict(original);
        auto log=trial(board,image,Mode::ObserveWrites);
        check(log==trial(board,image,Mode::ObserveWrites),"different cold repetitions");
        if(i==2)common=log;
        check(log==common,"different CPU bus events");
        if(board==b661){
            faults(image);
            auto pinRun=[&](){return trial(board,image,Mode::CheckPins,fixture(),fixtureTicks,3);};
            check(log==pinRun() && log==pinRun(),"pin integration changed CPU events");
        }
        std::cerr<<(i==2?"660":i==3?"661":"661_KAT")
          <<" strict=12/18 observation=76/126 writes=20 low=3 external_reads_supplied=0"
          <<" pins="<<(i==2?"UNAVAILABLE":"SYNTHETIC_3_WRITES_20_NEGATIVES")
          <<" P1_changes=0 CKP_accepted=0 ignition=UNOBSERVED engine=NOT_RUN ROM=UNCHANGED\n";
    }
    std::cout<<"machine_cycle_start,pc_hex,xdata_hex,operation,route,data_hex\n"<<common;
    return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
