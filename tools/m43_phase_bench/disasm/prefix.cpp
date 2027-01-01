#include "m43_cpu.hpp"
#include <cassert>
#include <iostream>
using namespace motronic::m43::cpu;
struct StopRead {};
int main(int argc,char**argv){
    if(argc!=4)return 2;
    auto rom=readFile(argv[1]),mask=readFile(argv[2]),image=assemble(rom,mask);
    std::ofstream binary(argv[3],std::ios::binary);
    binary.write(reinterpret_cast<const char*>(image.data()),image.size());
    binary.close();assert(binary.good());
    Cpu51 c;c.code=image;c.standard_timer01=true;c.timed_adc=true;
    c.onOut=[](u16,u8){}; // passive observer; no effects or delivered device replies
    c.onIn=[](u16)->u8{throw StopRead{};};
    c.onSerial=[](u8){throw std::logic_error("unexpected serial");};
    c.onSerialRead=[]()->u8{throw std::logic_error("unexpected serial");};
    c.onAdcSource=[](unsigned,u8)->u8{throw std::logic_error("unexpected ADC");};
    c.onRamRead=[](u16)->u8{throw std::logic_error("unexpected SRAM read");};
    c.onRamWrite=[](u16,u8){}; // observer only; no SRAM effects
    c.reset();unsigned count=0;bool stopped=false;
    for(;count<100;++count){
      const auto pc=c.pc;const auto before=c.now;
      try{c.step();}catch(const StopRead&){std::cout<<std::hex<<pc<<" - -\n";stopped=true;break;}
      assert(!c.bad);
      std::cout<<std::hex<<pc<<" "<<c.pc<<" "<<(c.now-before)<<"\n";
    }
    assert(stopped&&count==76&&c.now==126&&c.code==image);
}
