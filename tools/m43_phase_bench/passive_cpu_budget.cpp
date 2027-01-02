#include "m43_cpu.hpp"
#include <bitset>
#include <iostream>
using namespace motronic::m43::cpu;

// Offline CPU accounting only. No board, serial, or external stimulus.
int main(int argc, char **argv) try {
    if (argc < 3) {
        std::cerr << "usage: passive_cpu_budget MASK IMAGE64 [IMAGE64 ...]\n";
        return 2;
    }
    const auto mask = readFile(argv[1]);
    std::cout << "sample,limit,cycles,instructions,unique_pc,rom_equal,status\n";
    for (int i=2; i<argc; ++i) {
        const auto rom = readFile(argv[i]);
        if (rom.size()!=65536 || mask.size()!=8192 ||
            !std::equal(mask.begin(), mask.end(), rom.begin())) {
            std::cerr << "sample " << i-1 << " invalid image layout or mask\n";
            return 3;
        }
        for (const u64 limit : {2000000ULL, 10000000ULL}) {
            Cpu51 c;
            c.code = rom;
            c.reset();
            c.onSerialRead=[]() -> u8 {throw "serial_read";};
            c.onSerial=[](u8){throw "serial_write";};
            std::bitset<65536> visited;
            u64 completed=0;
            const char *status="limit";
            try {
                while(c.now < limit) {
                    const auto prev=c.now;
                    const auto pc=c.pc;
                    c.step();
                    if (c.bad) throw "unsupported";
                    if (c.now<=prev) throw "no_progress";
                    visited.set(pc);
                    ++completed;
                }
            } catch (const char *err) {status=err;}
            std::cout << i-1 << ',' << limit << ',' << c.now << ',' << completed
                      << ',' << visited.count() << ',' << (rom==c.code) << ',' << status << '\n';
            if (rom!=c.code || c.bad || c.now<limit || std::string(status)!="limit") return 4;
        }
    }
} catch (const std::exception& err) {
    std::cerr << err.what() << '\n';
    return 5;
}
