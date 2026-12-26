// Read-only sidecar for the stock 405/7951 coupled worker. No changes to the core.
#define main stock_worker_main
#include "../worker12/worker_12mhz_coupled_m50.cpp"
#undef main

namespace explain {
static mcs96_device* cpu;
static int header = -1;
static int operand = -1;
static int romRead = -1;
static vector<unsigned> cells;
static int word(unsigned a) {
    return cpu->mem[a] | (cpu->mem[a+1] << 8);
}

static void read(unsigned a) {
    unsigned p = cpu->PPC;
    if (p == 0x9a55 && a == 0x1e) operand = word(a);
    if (p == 0xa323 && a == 0x49) operand = cpu->mem[a];
    if (a < 0xea00 || a >= 0xf99c) return;
    romRead = int(a);
    if (p >= 0x36f0 && p <= 0x3722 &&
        find(cells.begin(), cells.end(), a) == cells.end()) cells.push_back(a);
}

static void emit(const char* label, initializer_list<int> values, bool lookup = false) {
    cout << cpu->cycles << ' ' << cpu->PPC << ' ' << label;
    for (int v : values) cout << ' ' << v;
    if (lookup) cout << ' ' << header;
    if (lookup) for (auto a : cells) cout << ' ' << a;
    cout << '\n';
}

static void observe(CoupledOwner& o, unsigned stream) {
    // Each tick executes a whole instruction. Values below are post-instruction.
    const auto& m = cpu->mem;
    switch (cpu->PPC) {
    case 0x363d: header = -1; cells.clear(); break;
    case 0x3657: header = word(0x4c); cells.clear(); break;
    case 0xa283: emit("ZERO", {word(0x22), romRead}); break;
    case 0xa293: emit("LOOKUP", {word(0x1c)}, true); break;
    case 0xa298: emit("INITIAL", {word(0x20)}); break;
    case 0xa3dd: emit("LOOKUP", {word(0x1c)}, true); break;
    case 0xa3e6: emit("ADD", {word(0x20)}); break;
    case 0xa314: emit("SHARE", {m[0x1c]}, true); break;
    case 0xa323: emit("RETARD", {operand, word(0x48)}, true); break;
    case 0xa32c: emit("LATER", {word(0x20),word(0x1c)}); break;
    case 0xa353: emit("VARIANT", {word(0x1c),romRead}); break;
    case 0xa35c: emit("CODE", {word(0x20)}); break;
    case 0xa386: emit("TARGET", {m[0xad]}); break;
    case 0xe597: emit("FOLLOW", {m[0xad],m[0xaf]}); break;
    case 0xe5ec: emit("AF", {m[0xaf]}); break;
    case 0xe641: emit("TRIM", {word(0x3a),word(0x3e)}); break;
    case 0xe64f: emit("CYL", {word(0x3e),romRead}); break;
    case 0xe654: emit("TRIM2", {word(0x3a)}); break;
    case 0xe6d4: emit("IDLE", {m[0xab],word(0x3c),word(0x3e)}); break;
    case 0xe6f5: case 0xe719: emit("IDLE_CELL", {romRead,word(0x3c)}); break;
    case 0xe6fa: case 0xe71e: emit("IDLE_SUM", {word(0x3a)}); break;
    case 0xe721: emit("BOUNDS", {m[0x3c],m[0x3d],word(0x3a)}); break;
    case 0xe745: emit("SPARK", {m[0xae],m[0xad],m[0xaf],m[0xcd],m[0xd2],m[0x8e]}); break;

    case 0x9a55: emit("MIX", {operand,word(0x48),word(0x1e),word(0x1c)}, true); break;
    case 0x9a59: emit("SCALED", {word(0x1e),m[0x27]}); break;
    case 0x9b9a: emit("D4", {word(0x44d4)}); break;
    case 0xc69d: emit("SLOW", {word(0x1e)}); break;
    case 0xc6a5: emit("LEARN", {word(0x4114),word(0x1e)}); break;
    case 0xc6b4: emit("FAST", {word(0x44de),word(0x20)}); break;
    case 0xc6cf: emit("NORM", {m[0x20],word(0x1e)}); break;
    case 0xc6c9: emit("COMBINE", {word(0x44d4),word(0x20),word(0x44ea),
                       word(0x4114),word(0x44de)}); break;
    case 0xc6e0: emit("E2", {word(0x44e2)}); break;
    case 0xe271: emit("BASE", {word(0xea16),word(0x8c)}); break;
    case 0xe27c: emit("DIV", {word(0x4472),word(0x40)}); break;
    case 0xe28f: emit("D0", {word(0x44d0)}); break;
    case 0xe2e8: emit("FILTER", {word(0x44ce)}); break;
    case 0xe384: emit("GAIN", {word(0x3a)}); break;
    case 0xe40b: emit("MULT", {word(0x42),word(0x44e2),word(0x3a),word(0x38)}); break;
    case 0xe418: emit("SHIFT", {m[0x3c],word(0x38),word(0x3a)}); break;
    case 0xe427: emit("PRE", {word(0x42)}); break;
    case 0xe4a7: emit("PLUS", {word(0x38),word(0x42)}); break;
    case 0xe4bc: emit("MORE", {word(0x455a),word(0x42)}); break;
    case 0xe4c9: emit("MIN", {word(0xea1a),word(0x42)}); break;
    case 0xe4d5: emit("FUEL", {word(0x44d8)}); break;
    }
    if (cpu->board.stream != stream) {
        const auto& b = cpu->board;
        if (b.stream != stream+1 || b.size != 5) throw runtime_error("bad stream");
        emit("FRAME", {b.complete[0],b.complete[1],b.complete[2],
                       b.complete[3],b.complete[4],word(0x44d8),int(b.stream)});
    }
}

struct State {
    array<u8,65536> mem;
    u64 cycles;
    unsigned stream;
    double rpm, air, afr;
};
static void session(bool cold, int pedal, int brake) {
    vector<State> control;
    for (bool record : {false,true}) {
        g_tx_wire.clear();
        auto owner = make_unique<CoupledOwner>();
        auto& o = *owner;
        o.init("7951.bin","mask.bin");
        cpu = &o.c;
        cpu->read_hook = record ? read : nullptr;
        cells.clear();
        header = -1;
        o.plant.ectC = cold ? -20 : 82;
        o.plant.iatC = cold ? -20 : 22;
        int n = cold ? 90 : 270;
        for (int i=0; i<n; i++) {
            if (i==10) o.plant.start_engine();
            if (i==90) {o.plant.pedalPct=pedal; o.plant.brakeNm=brake;}
            if (i==140) {o.plant.pedalPct=100; o.plant.brakeNm=70;}
            if (i==190) {o.plant.pedalPct=0; o.plant.brakeNm=0;}
            if (!record) o.run_slot();
            else {
                while (o.slot_index == unsigned(i)) {
                    const auto stream = cpu->board.stream;
                    operand = romRead = -1;
                    o.tick();
                    observe(o,stream);
                }
            }
            if (o.traps || cpu->resets || cpu->wd_resets || o.slot_index != unsigned(i+1))
                throw runtime_error("reset, trap or incomplete slot");
            if (!record) {
                control.push_back({cpu->mem,cpu->cycles,cpu->board.stream,
                                   o.plant.rpm,o.plant.airGs,o.plant.afr});
            } else {
                auto& a=control[i];
                if (a.mem!=cpu->mem || a.cycles!=cpu->cycles || a.stream!=cpu->board.stream ||
                    a.rpm!=o.plant.rpm || a.air!=o.plant.airGs || a.afr!=o.plant.afr)
                    throw runtime_error("observer changed execution");
                emit("SLOT",{i+1,int(o.plant.pedalPct),int(o.plant.brakeNm),
                             int(lround(o.plant.rpm)),int(lround(o.plant.ectC*10)),
                             int(cpu->board.stream),cpu->mem[0xae]});
            }
        }
        cpu->read_hook = nullptr;
    }
    cout << "DONE\n";
}
} // namespace explain

int main(int argc,char** argv) {
    try {
        if (argc!=4 || (string(argv[1])!="cold" && string(argv[1])!="warm"))
            throw runtime_error("expected cold|warm pedal brake");
        int pedal=stoi(argv[2]),brake=stoi(argv[3]);
        if (pedal<0 || pedal>100 || brake<0 || brake>400) throw runtime_error("input range");
        explain::session(string(argv[1])=="cold",pedal,brake);
        return 0;
    } catch(const exception& e) {
        cerr << e.what() << '\n';
        return 1;
    }
}
