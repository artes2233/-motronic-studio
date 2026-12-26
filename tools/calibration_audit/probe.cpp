// Offline observer. Reuse the production owner, including its crank and ADC paths.
#define main unused_7951_worker_main
#include "../worker12/worker_12mhz_coupled_m50.cpp"
#undef main
#include <tuple>

namespace audit7951 {
struct Region { int id, begin, size, width, step; };
struct Hit {
    unsigned count = 0, slot = 0, pc = 0, address = 0, changed = 0;
    bool operator==(const Hit& b) const {
        return tie(count, slot, pc, address, changed) ==
               tie(b.count, b.slot, b.pc, b.address, b.changed);
    }
};
using Hits = array<Hit, 503>;
using Sample = array<double, 13>;
struct Trace { Hits hits{}; vector<Sample> rows; bool valid = true; };

static array<int, 65536> indexByAddress{};
static CoupledOwner* active;
static const CoupledOwner* stock;
static Hits* hits;
static unsigned slot;

static void observe(unsigned a) {
    const int id = indexByAddress[a];
    if (!id) return;
    auto& h = (*hits)[id];
    if (!h.count++) {
        h.slot = slot;
        h.pc = active->c.PPC;
        h.address = a;
    }
    if (!h.changed && active->c.mem[a] != stock->c.mem[a]) h.changed = slot;
}

static void check(bool ok, const char* message) {
    if (!ok) throw runtime_error(message);
}

static vector<Region> readPlan() {
    vector<Region> plan;
    array<bool, 503> seen{};
    Region r;
    while (cin >> r.id >> r.begin >> r.size >> r.width >> r.step) {
        check(r.id > 0 && r.id <= 502 && !seen[r.id], "duplicate or invalid ID");
        seen[r.id] = true;
        check(r.begin >= 0xea00 && r.begin < 0xf99c && r.size > 0 &&
              r.size <= 0xf99c - r.begin && (r.width == 1 || r.width == 2) &&
              r.size % r.width == 0 && r.step >= 0 && r.step <= 2, "invalid region");
        for (int i = r.begin; i < r.begin + r.size; ++i) {
            check(!indexByAddress[i], "overlap");
            indexByAddress[i] = r.id;
        }
        plan.push_back(r);
    }
    check(cin.eof() && plan.size() == 383, "incomplete plan");
    return plan;
}

static Trace run(CoupledOwner& vm, unsigned n) {
    Trace t;
    active = &vm;
    hits = &t.hits;
    check(vm.c.context == &vm.crank_cb && !vm.slotOpen, "bad owner");
    const auto start = vm.slot_index;
    mcs96_device::read_hook = observe;
    for (slot = 1; slot <= n; ++slot) {
        vm.run_slot();
        if (vm.traps || vm.c.resets || vm.c.wd_resets || vm.slot_index != start + slot) {
            t.valid = false;
            break;
        }
        const auto& p = vm.plant;
        const auto& e = p.ecu;
        Sample s{double(e.frames), double(e.fuelWord), double(e.fuelCut()),
                 78.0 - 0.75 * e.angleRaw, 0.05 * e.loadRaw, e.rpmRaw * 40.0,
                 e.idleTargetRaw * 10.0, e.idleOpenShare * 100.0,
                 p.rpm, p.afr, p.netNm, p.airGs, p.ectC};
        for (double v : s) if (!isfinite(v)) t.valid = false;
        t.rows.push_back(s);
    }
    mcs96_device::read_hook = nullptr;
    hits = nullptr;
    return t;
}

static void shift(CoupledOwner& vm, const Region& r) {
    auto& m = vm.c.mem;
    for (int i = r.begin; i < r.begin + r.size; i += r.width) {
        int raw = m[i];
        if (r.width == 2) raw |= m[i + 1] << 8;
        const int cap = r.width == 1 ? 255 : 65535;
        raw += raw + r.step > cap ? -r.step : r.step;
        m[i] = u8(raw);
        if (r.width == 2) m[i + 1] = u8(raw >> 8);
    }
}

static void printRows(char marker, const Trace& trace) {
    for (const auto& row : trace.rows) {
        cout << marker;
        for (double v : row) cout << ' ' << v;
        cout << '\n';
    }
}

struct Phase { const char* name; int slots, pedal, brake; };
static void audit(const char* rom, const char* mask, bool cold, bool quick) {
    const auto plan = readPlan();
    auto owner = make_unique<CoupledOwner>();
    auto& vm = *owner;
    vm.init(rom, mask);
    vm.plant.ectC = cold ? -20 : 82;
    vm.plant.iatC = cold ? -20 : 22;
    const auto original = vm.c.mem;
    vector<Phase> phases{{"key",10,0,0},{"start",20,0,0},{"idle",60,0,0}};
    if (quick) phases = {{"key",10,0,0},{"start",10,0,0}};
    else if (!cold) {
        phases.insert(phases.end(), {{"partial",50,18,45},{"full",50,100,70},
            {"lift",80,0,0},{"ac",40,0,0},{"maf_off",40,10,20}});
    }
    int windows = 0;
    for (const auto& ph : phases) {
        cerr << ph.name << " " << (cold ? "cold" : "warm") << endl;
        const string name = ph.name;
        if (name == "start") vm.plant.start_engine();
        vm.plant.pedalPct = ph.pedal;
        vm.plant.brakeNm = ph.brake;
        vm.plant.noMaf = name == "maf_off";
        vm.c.board.in0 = vm.inputs = name == "ac" ? 0xff : 0xbf;
        array<bool, 503> tried{};
        for (int k = 0; k < ph.slots; k += 10) {
            // Always execute at the ORIGINAL address. The callback captures 'this'.
            auto saved = make_unique<CoupledOwner>(vm);
            stock = saved.get();
            const auto wire = g_tx_wire.size();
            auto restore = [&]() {
                vm = *saved;
                g_tx_wire.resize(wire);
            };
            const auto a = run(vm, 10);
            check(a.valid, "invalid stock run");
            const auto endMem = vm.c.mem;
            const auto endCycles = vm.c.cycles;
            check(equal(original.begin()+0x8000, original.end(), endMem.begin()+0x8000),
                  "stock ROM drift");
            cout << "W " << name << ' ' << saved->slot_index << ' ' << ph.pedal
                 << ' ' << ph.brake << '\n';
            printRows('A', a);
            for (const auto& r : plan) {
                const auto& h = a.hits[r.id];
                if (!h.count) continue;
                cout << "H " << r.id << ' ' << h.count << ' ' << h.slot << ' '
                     << h.pc << ' ' << h.address;
                if (tried[r.id] || !r.step || name == "key") {
                    cout << " 0 0 0\n";
                    continue;
                }
                tried[r.id] = true;
                restore();
                shift(vm, r);
                const auto edited = vm.c.mem;
                const auto b = run(vm, 10);
                bool ok = b.valid && equal(edited.begin()+0x8000, edited.end(),
                                            vm.c.mem.begin()+0x8000);
                const auto& hb = b.hits[r.id];
                cout << ' ' << (ok ? 1 : -1) << ' ' << hb.count << ' ' << hb.changed << '\n';
                if (ok) printRows('B', b);
            }
            restore();
            const auto a2 = run(vm, 10);
            check(a2.valid && a2.hits == a.hits && a2.rows == a.rows &&
                  vm.c.mem == endMem && vm.c.cycles == endCycles, "A/A2 mismatch");
            cout << "OK\n" << flush;
            ++windows;
        }
    }
    cout << "DONE " << windows << ' ' << vm.c.cycles << endl;
}
} // namespace audit7951

int main(int argc, char** argv) {
    try {
        if (argc != 4) throw runtime_error("expected ROM MASK warm|cold|smoke");
        string mode = argv[3];
        if (mode != "warm" && mode != "cold" && mode != "smoke")
            throw runtime_error("invalid mode");
        cout << setprecision(17);
        audit7951::audit(argv[1], argv[2], mode == "cold", mode == "smoke");
        return 0;
    } catch (const exception& e) {
        cerr << "audit: " << e.what() << endl;
        return 1;
    }
}
