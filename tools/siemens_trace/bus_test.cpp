#include "bus.hpp"
#include <iostream>
using namespace trace;

void check(bool ok) {
    if (!ok) throw std::runtime_error("bus assertion");
}
template<class F> void rejects(F action, const std::string& reason) {
    try { action(); }
    catch (const Halt& h) { check(h.reason==reason); return; }
    throw std::runtime_error("missing rejection: "+reason);
}
int main() {
    Memory ram("MEM",0x40000,8192,16384);
    rejects([&]{ram.read8(0x40000);},"MEM_UNWRITTEN");
    ram.write8(0x40000,0);
    check(ram.read8(0x42000)==0);
    ram.write8(0x42000,42);
    check(ram.read8(0x40000)==42);
    ram.reset(true);
    rejects([&]{ram.read8(0x42000);},"MEM_UNWRITTEN");
    rejects([&]{ram.write8(0x44000,0);},"MEM_RANGE");
    Memory wide("WIDE",0x40000,16384,16384);
    wide.write8(0x40000,1);
    rejects([&]{wide.read8(0x42000);},"WIDE_UNWRITTEN");
    Memory msg("MSG",0xef00,256,256,true);
    rejects([&]{msg.write8(0xef00,1);},"CAN_REGISTER");
    rejects([&]{msg.write8(0xef16,1);},"CAN_REGISTER");
    rejects([&]{msg.read8(0xef17);},"MSG_UNWRITTEN");
    msg.write8(0xef17,84);
    check(msg.read8(0xef17)==84);
    Board b;
    Machine cpu(std::move(b));
    Capture cs(cpu,0x10000);
    rejects([&]{cs.read8(0x10000);},"CS3_READ");
    rejects([&]{cs.write8(0x10000,0);},"CS3_CONFIG");
    cpu.sfr_set(reg::RP0H,6);
    cpu.sfr_set(reg::ADDRSEL1+4,0x100);
    cpu.sfr_set(reg::BUSCON1+4,0x84af);
    cs.write8(0x10000,0xf8);
    check(cs.events.size()==1 && cs.events.front()==Transfer{0x10000,1,0xf8});
    rejects([&]{cs.write16(0x10fff,0);},"CS3_CONFIG");
    cpu.sfr_set(reg::BUSCON1+4,0x44af);
    rejects([&]{cs.write8(0x10000,0);},"CS3_CONFIG");
    Bytes image(524288,0x21);
    Flash exact(image,false,false,false), mirror(image,false,true,false);
    exact.cpu=mirror.cpu=&cpu;
    cpu.sfr_set(reg::BUSCON0,0);
    rejects([&]{exact.read8(1);},"CS0_DISABLED");
    cpu.sfr_set(reg::BUSCON0,0x400);
    rejects([&]{exact.read8(0xefff0);},"ROM_RANGE");
    check(mirror.read8(0xefff0)==0x21 && mirror.mirrored==1);
    rejects([&]{mirror.read8(0x100000);},"ROM_RANGE");
    rejects([&]{mirror.write8(0,1);},"ROM_WRITE");
    rejects([&]{mirror.poke8(0,1);},"DEBUG_WRITE");
    check(image.at(0)==0x21);
    std::cout<<"PASS memory, cold state, CS3, ROM and alias guards\n";
}
