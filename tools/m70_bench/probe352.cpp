#include "../m43_phase_bench/m43_cpu.hpp"
#include <iostream>
#include <stdexcept>
using namespace motronic::m43::cpu;
static void check(bool ok,const char* message){if(!ok)throw std::runtime_error(message);}
static void emit(const char* bank,const Status& s){
    std::cout<<bank<<" stop="<<name(s.reason)<<" instructions="<<s.instructions
        <<" cycles="<<s.machineCycles<<" output_attempts="<<s.outputAttempts
        <<" rom="<<(s.imageUnchanged?"UNCHANGED":"MUTATED")<<" engine=NOT_RUN\n";
}
static bool same(const Status&a,const Status&b){
    return a.reason==b.reason&&a.instructions==b.instructions&&a.machineCycles==b.machineCycles&&a.outputAttempts==b.outputAttempts&&a.imageUnchanged==b.imageUnchanged;
}
int main(int argc,char** argv){
    if(argc!=3)return 2;
    try{
        auto rom=readFile(argv[1]),mask=readFile(argv[2]);
        check(rom.size()==32768&&mask.size()==8192,"wrong original sizes");
        const auto before=rom, beforeMask=mask;
        // Two independent 8051 sessions of the *same* archive ROM.  Not a
        // matched pair of actual ECUs and no EML/engine/peripheral model.
        // Historical 1KiB XRAM representation remains a candidate only.
        Session a(rom,mask,false,true),b(rom,mask,false,true);
        auto a0=a.run(16);
        check(a0.reason==Stop::Budget&&a0.instructions==16,"first CPU budget");
        check(b.status().reason==Stop::Ready&&b.status().instructions==0,"second CPU was advanced by first");
        const auto ar=a.run(2000000),br=b.run(2000016);
        emit("CPU_1",ar);emit("CPU_2",br);
        check(ar.reason!=Stop::Budget&&ar.reason!=Stop::Ready,"unqualified run reported completion");
        check(ar.instructions>0&&ar.imageUnchanged&&same(ar,br),"non-deterministic probe");
        check(same(a.run(1),ar),"missing external source did not stop CPU");
        a.powerCycle();
        check(a.status().reason==Stop::Ready&&a.status().instructions==0&&same(b.status(),br),"power cycle leaked to other CPU");
        check(same(a.run(2000016),ar),"repeat mismatch");
        check(rom==before&&mask==beforeMask,"input ROM modified");
        std::cout<<"PASS two independent bounded CPU sessions; EML=NOT_MODELED; physical=NOT_RUN\n";
    }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
