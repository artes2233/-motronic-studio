// Tests operand-only semantics with a tiny synthetic processor program;
// real archive engines are exercised separately through the production CLI.
#include "qualified_c535.hpp"
#include <cassert>
#include <iostream>
int main(){
    using namespace motronic::m43;
    using Q=board661::QualifiedCpu535;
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
