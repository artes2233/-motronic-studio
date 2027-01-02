#define MOTRONIC_M43_PIN_OBSERVE
#include "qualified_c535.hpp"
#include <cassert>
#include <iostream>
using namespace motronic::m43;
using namespace motronic::m43::board661;
using namespace motronic::m43::cpu;
int main(int argc,char**argv){
 if(argc!=4)return 2;
 auto board=std::string(argv[3])=="661"?Board::M173_661:Board::M173_660;
 PlantInputs p;p.ignition=p.relayPowered=true;
 QualifiedCpu535 q(board,assemble(readFile(argv[1]),readFile(argv[2])),p,true);
 unsigned changes=0,inj2=0,inj3=0;
 q.observePinChanges([&](int pin,bool){++changes;inj2+=pin==2;inj3+=pin==3;});
 if(board==Board::M173_661){assert(q.seedShaft(true,false));PlantHarness h(board,120,30);auto edges=h.step(600000,200);assert(!edges.empty()&&edges.front().us>18);
  for(int i=0;i<100&&q.step();++i){}
  for(auto&e:edges)assert(!q.applyShaft(e));
 }else for(int i=0;i<100&&q.step();++i){}
 assert(q.instructions()==12&&q.machineCycles()==18&&q.halted()==QualifiedCpu535::Halt::ExternalWrite);
 assert(!changes&&!inj2&&!inj3&&!q.ckpEdges()&&q.imageUnchanged());
 std::cout<<"late board="<<argv[3]<<" instructions="<<q.instructions()<<" cycles="<<q.machineCycles()
  <<" port1_changes="<<changes<<" P1.2_changes="<<inj2<<" P1.3_changes="<<inj3
  <<" CKP_accepted="<<q.ckpEdges()<<" ignition_driver=UNOBSERVED engine=NOT_RUN ROM=UNCHANGED\n";
}
