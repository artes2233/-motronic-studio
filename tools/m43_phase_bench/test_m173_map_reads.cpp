// Tests operand-only semantics with a tiny synthetic processor program;
// real archive engines are exercised separately through the production CLI.
#define MOTRONIC_M43_PIN_OBSERVE
#include "qualified_c535.hpp"
#include "m173_port_capture.hpp"
#include <cassert>
#include <iostream>
int main(){
    using namespace motronic::m43;
    using Q=board661::QualifiedCpu535;
    // Same callback as production worker. Known pin-test program: clear P1.2,
    // execute NOP, then set P1.2. No external I/O and no crank or engine.
    std::vector<std::uint8_t> pinProgram(65536,0);
    const std::uint8_t pinCode[]={0xc2,0x92,0,0xd2,0x92};
    std::copy(std::begin(pinCode),std::end(pinCode),pinProgram.begin());
    Q qp(Board::M173_661,std::move(pinProgram),PlantInputs{},false);
    board661::PortCapture pin;
    qp.observePinChanges([&](int i,bool high){if(i==2)pin.edge(qp.machineCycles(),high);});
    assert(qp.step()&&pin.valid&&!pin.high&&pin.changes==1&&pin.complete==0);
    assert(qp.step()&&qp.step()&&pin.valid&&pin.high&&pin.changes==2&&pin.complete==1);
    board661::PortCapture edge;
    edge.edge(7,false);edge.edge(7,true);
    assert(edge.zeroWidth==1&&edge.complete==0&&edge.valid);
    edge.edge(6,false);assert(!edge.valid);
    std::cout<<"PASS CPU pin observer: actual core callback, open LOW, complete LOW, zero width and invalid chronology\n";
    std::vector<std::uint8_t> code(65536,0);
    // MOV DPTR,#table; MOV A,#2; MOVC A,@A+DPTR; NOP.
    std::uint8_t test[]={0x90,0x53,0x24,0x74,2,0x93,0};
    std::copy(std::begin(test),std::end(test),code.begin());code[0x5326]=42;
    Q q(Board::M173_661,std::move(code),PlantInputs{},false);
    assert(q.observeCodeDataFromReset());
    for(int i=0;i<2;i++)assert(q.step());
    assert(!q.sawCodeData(0x5326));assert(!q.observeCodeDataFromReset());
    assert(q.step());assert(q.sawCodeData(0x5326));assert(!q.sawCodeData(0x5325));
    for(unsigned i=0;i<7;i++)assert(!q.sawCodeData(i));
    q.powerCycle();assert(!q.sawCodeData(0x5326));assert(q.step());assert(q.step());assert(q.step());
    assert(q.sawCodeData(0x5326));std::cout<<"PASS synthetic core: MOVC operand, not fetch; fresh reset scope\n";
}
