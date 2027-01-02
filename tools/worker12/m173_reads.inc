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
    // Optional shaft input, 60-2 wheel. Keep the old recording format when omitted.
    unsigned rpm=0;
    input >> ws;
    const bool shaftRequest=!input.eof();
    if (shaftRequest && (!(input>>rpm) || rpm>7000)) return 2;
    unsigned edges=0, tooth=0;
    u64 edgePhase=0;
    bool high=true;
    array<unsigned,8> pulses{};
    array<bool,8> opened{};
    cpu.onPin=[&](int pin,bool next){
        if(next && opened[pin]) ++pulses[pin];
        opened[pin]=!next;
    };
    bool overflow=false;
    cpu.observedMovc=[&](u16 addr){
        if (addr<0x42a0 || addr>=0x6560) return;
        if (events.size()>=100000) { overflow=true; return; }
        events.push_back({static_cast<u16>(cpu.pc-1),addr,static_cast<unsigned>(cpu.now)});
    };
    while (cpu.now<slot*frames) {
        if(rpm && cpu.now*rpm*2>=edgePhase){
            high=!high;
            cpu.crank(high);
            ++edges;
            if(high) tooth=(tooth+1)%58;
            edgePhase+=high && tooth==0 ? 5000000 : 1000000;
        }
        cpu.step();
        if (overflow) return 3;
        if (cpu.bad) return 4;
    }
    out << "MOVC1 " << cpu.now << " " << events.size() << "\n";
    for (auto& e:events) out << e.tick << " " << e.pc << " " << e.addr << "\n";
    if(shaftRequest) out<<"SHAFT "<<rpm<<" "<<edges<<" "<<pulses[2]<<" "<<pulses[3]<<" "<<pulses[5]<<"\n";
    return 0;
}
}
