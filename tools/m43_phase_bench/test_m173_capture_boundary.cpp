#define MOTRONIC_M43_BUS_TRACE
#define MOTRONIC_M43_PIN_OBSERVE
#include "qualified_c535.hpp"
#include <iostream>
using namespace motronic::m43;
using namespace motronic::m43::cpu;
using namespace motronic::m43::board661;
using Q=QualifiedCpu535;

// Observe a cold start only up to the first unsupported operation. In trace
// mode outgoing writes are recorded. No board read or pin level is inferred.
int main(int argc,char** argv) try {
    if(argc<3)return 2;
    const auto mask=readFile(argv[1]);
    if(mask.size()!=8192)return 3;
    const auto board=Board::M173_661;
    PlantInputs p;
    p.ignition=p.relayPowered=true;
    PlantHarness harness(board,120,30);
    const auto shaft=harness.step(600000,200);
    if(shaft.empty() || shaft.front().signal!=Wire::Crank)return 4;
    std::cout<<"sample,profile,stop,instructions,cycles,first_ckp_due,ckp_seen,p12_edges,p13_edges,injector,coil,rom_equal\n";
    for(int i=2;i<argc;++i) {
        const auto image=readFile(argv[i]);
        if(image.size()!=65536 || assemble(image,mask)!=image)return 5;
        for(bool trace : {false,true}){
            Q q(board,image,p,true);
            if(trace)q.startTrace(BusTrace(board,BusTrace::Mode::ObserveWrites));
            unsigned a=0,b=0;
            q.observePinChanges([&](int pin,bool){a+=pin==2;b+=pin==3;});
            if(!q.seedShaft(true,false))return 6;
            while(q.machineCycles()<shaft.front().us && q.step()){}
            if(q.machineCycles()>=shaft.front().us)
                throw std::runtime_error("reached shaft window: requalify capture");
            if(q.halted()!=(trace?Q::Halt::ExternalRead:Q::Halt::ExternalWrite)
                || q.ckpEdges() || q.cmpEdges() || !q.imageUnchanged() || q.step())return 7;
            if(trace && (q.busTrace().events().empty() || q.busTrace().events().back().data))return 8;
            std::cout<<i-1<<','<<(trace?"trace,read":"strict,write")<<','
                <<q.instructions()<<','<<q.machineCycles()<<','<<shaft.front().us<<','
                <<q.ckpEdges()<<','<<a<<','<<b<<",NOT_RUN,NOT_RUN,1\n";
        }
    }
} catch(const std::exception& ex){std::cerr<<ex.what()<<'\n';return 9;}
