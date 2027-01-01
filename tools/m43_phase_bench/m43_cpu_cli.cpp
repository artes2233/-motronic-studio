#include "m43_cpu.hpp"
#include <iostream>
using namespace motronic::m43::cpu;
int main(int argc,char**argv){
    if(argc!=3){std::cerr<<"usage: m43_cpu <ROM> <mask>\n";return 2;}
    try{
        Session s(readFile(argv[1]),readFile(argv[2]));
        Status initial=s.run(25),end=s.run(100000);
        s.powerCycle();Status repeat=s.run(100025);
        if(initial.instructions!=25||repeat.instructions!=end.instructions||repeat.machineCycles!=end.machineCycles||
           repeat.reason!=end.reason||repeat.outputAttempts!=end.outputAttempts||!end.imageUnchanged||!repeat.imageUnchanged)
            throw std::runtime_error("nonrepeatable CPU");
        std::cout<<"CPU=8051_MODEL instructions="<<end.instructions<<" cycles="<<end.machineCycles<<" output_attempts="<<end.outputAttempts
          <<" stop="<<name(end.reason)<<" reset_repeat=PASS ROM=UNCHANGED engine=NOT_RUN\n";
        return end.instructions>0?0:1;
    }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
