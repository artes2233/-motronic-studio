#include "m43_cpu.hpp"
#include <cassert>
#include <iostream>
using namespace motronic::m43::cpu;
static void unchanged(const Status& a,const Status& b){
    assert(a.reason==b.reason && a.instructions==b.instructions && a.machineCycles==b.machineCycles);
    assert(a.outputAttempts==b.outputAttempts && a.sramReads==b.sramReads && a.sramWrites==b.sramWrites);
    assert(a.firstExternalRead==b.firstExternalRead && a.firstExternalWrite==b.firstExternalWrite);
    assert(a.imageUnchanged && b.imageUnchanged);
}
static void fixture(){
    // RAM write/read, then external write/read, no transport.
    vector<u8> rom(65536,0),mask(8192,0);
    const vector<u8> program={0x90,0,0x10,0x74,0x25,0xf0,0xe0,0x90,0xb0,0x10,0xf0,0xe0};
    std::copy(program.begin(),program.end(),rom.begin());std::copy(rom.begin(),rom.begin()+8192,mask.begin());
    Session trace(rom,mask,true,true),stop(rom,mask,true,true,true);
    auto a=trace.run(100),b=stop.run(100);
    assert(a.reason==Stop::ExternalInput && a.firstExternalRead==0xb010 && a.firstExternalWrite==0xb010);
    assert(b.reason==Stop::ExternalOutput && !b.firstExternalRead && b.firstExternalWrite==0xb010);
    assert(a.outputAttempts==1 && b.outputAttempts==1 && a.instructions==b.instructions+1);
    assert(a.sramWrites==1&&a.sramReads==1&&b.sramWrites==1&&b.sramReads==1);
    unchanged(stop.run(100),b);stop.powerCycle();unchanged(stop.run(100),b);
}
int main(int argc,char**argv){
    fixture();
    if(argc==1){std::cout<<"PASS first-event and fail-closed boundary model\n";return 0;}
    if(argc!=3)return 2;
    auto rom=readFile(argv[1]),mask=readFile(argv[2]);
    Session trace(rom,mask,true,true),stop(rom,mask,true,true,true);
    auto a=trace.run(200000),b=stop.run(200000);
    trace.powerCycle();stop.powerCycle();
    unchanged(a,trace.run(200000));unchanged(b,stop.run(200000));
    assert(a.reason==Stop::ExternalInput && a.instructions==76 && a.machineCycles==126 && a.firstExternalRead==0xa040);
    assert(b.reason==Stop::ExternalOutput && b.firstExternalWrite==a.firstExternalWrite);
    assert(b.firstExternalWrite && !b.firstExternalRead && b.outputAttempts==1);
    assert(b.instructions<a.instructions && b.machineCycles<=a.machineCycles);
    std::cout<<"legacy_observe read=0x"<<std::hex<<*a.firstExternalRead<<" first_write=0x"<<*a.firstExternalWrite
        <<std::dec<<" steps="<<a.instructions<<" cycles="<<a.machineCycles<<" writes="<<a.outputAttempts
        <<"; fail_closed steps="<<b.instructions<<" cycles="<<b.machineCycles<<" writes="<<b.outputAttempts
        <<" stop="<<name(b.reason)<<" reset_repeat=PASS ROM=UNCHANGED engine=NOT_RUN\n";
}
