// Standalone observation of the late 64 KiB ROM. No 32 KiB mirror, pin overrides,
// RAM writes by the host or diagnostic connection. Retain only MOVC data reads.
// The physical board is not modelled here. Input lines use core51 reset defaults.
namespace m173_reads {
struct Hit { unsigned pc, addr, tick; };
static int run(istream& input, ostream& out) {
    f17::Cpu51 cpu;
    string hex;
    if (!(input >> hex) || hex.size()!=131072) return 2;
    auto digit=[](char x)->int { return '0'<=x && x<='9' ? x-'0' :
        'A'<=x && x<='F' ? x-'A'+10 : 'a'<=x && x<='f' ? x-'a'+10 : -1; };
    for (unsigned i=0; i<65536; ++i) {
        int a=digit(hex[2*i]), b=digit(hex[2*i+1]);
        if (a<0 || b<0) return 2;
        cpu.code[i]=static_cast<u8>(a*16+b);
    }
    cpu.reset();
    vector<Hit> events;
    constexpr unsigned slot=40000, frames=50;
    // Read six independent virtual ADC codes. No alteration of program state by a debugger.
    for (int channel=0; channel<6; ++channel) {
        int v;
        if (!(input>>v) || v<0 || v>255) return 2;
        cpu.adc[channel]=static_cast<u8>(v);
    }
    bool overflow=false;
    cpu.observedMovc=[&](u16 addr){
        if (addr<0x42a0 || addr>=0x6560) return;
        if (events.size()>=100000) { overflow=true; return; }
        events.push_back({static_cast<u16>(cpu.pc-1),addr,static_cast<unsigned>(cpu.now)});
    };
    while (cpu.now<slot*frames) {
        cpu.step();
        if (overflow) return 3;
        if (cpu.bad) return 4;
    }
    out << "MOVC1 " << cpu.now << " " << events.size() << "\n";
    for (auto& e:events) out << e.tick << " " << e.pc << " " << e.addr << "\n";
    return 0;
}
}
