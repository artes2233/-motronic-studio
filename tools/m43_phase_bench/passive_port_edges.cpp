// Offline observation of raw CPU pin transitions only. No board stimulus.
#include "m43_cpu.hpp"
#include <bitset>
#include <iostream>
using namespace motronic::m43::cpu;
struct Pin {
    bool high = true;
    u64 changes = 0, lowAt = 0, complete = 0, zeroWidth = 0;
    void edge(u64 now, bool level) {
        if (level == high || now < lowAt) throw std::logic_error("bad transition");
        high = level;
        ++changes;
        if (!level) lowAt = now;
        else if (now > lowAt) ++complete;
        else ++zeroWidth;
    }
};
static void selfTest() {
    Pin p;
    p.edge(0,false);
    if (p.complete || p.high) throw std::logic_error("open interval counted");
    p.edge(7,true);
    p.edge(9,false);
    p.edge(9,true);
    if (p.changes!=4 || p.complete!=1 || p.zeroWidth!=1 || !p.high)
        throw std::logic_error("interval count error");
    try { p.edge(10,true); } catch (const std::logic_error&) { return; }
    throw std::logic_error("duplicate edge accepted");
}
int main(int argc, char** argv) try {
    selfTest();
    if (argc<3) return 2;
    const auto mask=readFile(argv[1]);
    if (mask.size()!=8192) return 3;
    std::cout<<"sample,limit,cycles,instructions,unique_pc,rom_equal,status";
    for (int j=1; j<=7; ++j)
        for (auto field : {"edges","low_complete","open_low","zero_width"})
            std::cout<<",p1_"<<j<<'_'<<field;
    std::cout<<",ignition_driver,injector_driver\n";
    for (int i=2; i<argc; ++i) {
        const auto image=readFile(argv[i]);
        if (image.size()!=65536 || !std::equal(mask.begin(),mask.end(),image.begin())) return 3;
        for (u64 limit : {2000000ULL,10000000ULL}) {
            Cpu51 c;
            c.code=image;
            c.reset();
            if (c.pins1!=0xff) return 4;
            array<Pin,8> pins{};
            c.onPin=[&](int j,bool level){pins.at(j).edge(c.now,level);};
            c.onSerialRead=[]() -> u8 {throw std::runtime_error("serial read");};
            c.onSerial=[](u8){throw std::runtime_error("serial write");};
            u64 completed=0;
            std::bitset<65536> visited;
            while (c.now<limit) {
                auto pc=c.pc;
                auto prev=c.now;
                c.step();
                if (c.bad || c.now<=prev) return 5;
                ++completed;
                visited.set(pc);
                for (int j=1; j<=7; ++j)
                    if (pins[j].high != bool(c.pins1 & (1u<<j))) return 6;
            }
            if (c.code!=image) return 7;
            std::cout<<i-1<<','<<limit<<','<<c.now<<','<<completed<<','<<visited.count()<<",1,limit";
            for (int j=1; j<=7; ++j) {
                const auto& p=pins[j];
                std::cout<<','<<p.changes<<','<<p.complete<<','<<!p.high<<','<<p.zeroWidth;
            }
            std::cout<<",UNOBSERVED,UNOBSERVED\n";
        }
    }
} catch (const std::exception& e) {
    std::cerr<<e.what()<<'\n';
    return 8;
}
