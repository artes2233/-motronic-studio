#include "m43_661_selector_connector.hpp"
#include "qualified_c535.hpp"
#include <algorithm>
#include <cassert>
#include <iostream>
using namespace motronic::m43;
using namespace motronic::m43::board661;
using namespace motronic::m43::cpu;
using namespace motronic::m43::selector;
using Q=QualifiedCpu535;
int main(int argc,char**argv){
    assert(pnAtConnector(Position::P,true)==true);
    assert(pnAtConnector(Position::N,true)==true);
    for(auto p:{Position::R,Position::D,Position::Three,Position::Two,Position::One})
        assert(pnAtConnector(p,true)==false);
    assert(!pnAtConnector(Position::P,false));
    assert(!pnAtConnector(std::nullopt,true));
    assert(!interventionAtConnector());
    if(argc!=3)return 2;
    const auto code=assemble(readFile(argv[1]),readFile(argv[2]));
    PlantInputs inputs;inputs.ignition=inputs.relayPowered=true;
    for(auto p:{Position::P,Position::N,Position::D}){
        Q q(code,inputs,true);
        assert(q.seedShaft(true,false));
        const auto pn=pnAtConnector(p,true);
        assert(pn.has_value());
        // Generate one full two-revolution logical 60-2 schedule at 200 rpm.
        // The known CKP route is connected; P/N remains only a connector value
        // because the internal input path has not been established.
        PlantHarness h(Board::M173_661,120,30);
        auto edges=h.step(600000,200);
        auto first=std::find_if(edges.begin(),edges.end(),[](const auto&e){
            return e.signal==Wire::Crank;
        });
        assert(first!=edges.end()&&first->us>18);
        unsigned ckps=0;for(const auto&e:edges)if(e.signal==Wire::Crank)++ckps;
        assert(ckps==232);
        for(unsigned i=0;i<100&&q.step();++i){}
        assert(q.halted()==Q::Halt::ExternalWrite);
        assert(q.machineCycles()==18&&q.instructions()==12);
        unsigned accepted=0;for(const auto&e:edges)accepted+=q.applyShaft(e);
        assert(!accepted&&!q.ckpEdges()&&!q.cmpEdges()&&q.imageUnchanged());
        std::cout<<"selector="<<(p==Position::P?"P":p==Position::N?"N":"D")
                 <<" X6000/65="<<(*pn?"HIGH_MODEL":"LOW_MODEL")
                 <<" internal_route=UNAVAILABLE intervention=UNAVAILABLE"
                 <<" first_CKP_us="<<first->us<<" CKP_edges_scheduled="<<ckps
                 <<" accepted="<<q.ckpEdges()<<" instr="<<q.instructions()
                 <<" cycles="<<q.machineCycles()<<" halt=EXTERNAL_WRITE engine=NOT_RUN ROM=UNCHANGED\n";
    }
}
