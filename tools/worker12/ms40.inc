// The bench for Siemens MS40.0 and MS40.1: the owner's emulator of the main processor (tools/vm_frame/ms40/emu196.c, untouched) with the engine model of plant_m50.inc.
// The box has two more processors that count teeth, read the air meter and time the outputs. Their programs are not known; they are replaced here by what the main program
// itself expects in the shared memory 0100-01FF. Read in the factory program and seen on the bench:
//   in, every 120 degrees with EXTINT: 0128/012A tooth time in us (rpm = 1000000 / it), 01A6 cylinder, 01A8.. air: count and sum, 1 = 0.25 kg/h, 014A.. camshaft edge, 0139.. knock sensors, 01AE supply, 0.1 V
//   out: 01B1/01B3 injection time in 4 us with the dead time of the injector, 012D spark (inverted), 01D3 how many of six cylinders get no fuel
//   pins: HSO2 = idle valve, 100 Hz, low = open; port 1 bit 0 = VANOS, low = on; ADC 0 throttle, 1 air, 2 coolant, 3 oxygen sensor
namespace f40 {
struct Any { void* p; template <class T> operator T*() const { return static_cast<T*>(p); } }; // the emulator is C: its malloc results are not cast
#define calloc(n, s) Any{calloc(n, s)}
#define malloc(n) Any{malloc(n)}
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wnarrowing"
#include "../vm_frame/ms40/emu196.c"
#pragma GCC diagnostic pop
#undef calloc
#undef malloc
#undef FZ
#undef FN
#undef FV
#undef FT
#undef FC_
#undef FI
#undef FS
#undef SETF
#undef sub16
#undef sub8

/// Where the two programs keep the same things.
struct Cells {
    unsigned romFrom, ramTo, calFrom, calTo, spark, total, dead, idle, flags, burn, knock; // knock: the retard of each cylinder, minus = later, 0.375 degrees
    double mgPerLoad; bool vanos;
    vector<array<unsigned, 3>> copies; // Zero Cal keeps a working copy of the maps in RAM: from, to, RAM address
};
static const Cells Ms400{0x2000, 0x1FFF, 0xDDD0, 0xF3A0, 0x2D3, 0x2B8, 0x380, 0x30A, 0xB4, 0x6FF, 0x2FB, 5.4257, false, {{0xDDFE, 0xECC4, 0x0E00}, {0xF29E, 0xF39E, 0x1CC6}}};
static const Cells Ms401{0x1C00, 0x1BFF, 0xCDA2, 0xE2DE, 0x2D9, 0x2BA, 0x388, 0x312, 0xB6, 0x722, 0x301, 2.71285, true, {{0xCDD8, 0xDBB8, 0x0E00}}};


/// «Расчёт ЭБУ»: where the two programs work out one injection and one spark, read in their code. A mark is the place of an instruction; when the program comes there,
/// the bench writes down a running value (the time of the injection, the factor of the mixture or the spark) and what goes with it. A step is the difference to the mark before;
/// Core/WhyMs40.cs knows what each step is. The program itself is not changed: the bench only looks.
enum Src : u8 { None, R6E, R68, R69, R6C, R99, RA2, R70, R80, R81, R83, Flags, Trim, At84, At86, Word };
struct Mark { u16 pc; u8 code; array<pair<Src, u16>, 4> v; };
/// The code the marks were read in: if a file has other code there, the marks would read the wrong places, and the bench says so in place of steps.
struct Code { vector<pair<u16, u16>> ranges; uint32_t fnv; };
static const Code Code400{{{0x5A78, 0x5E4D}, {0x5F05, 0x61D7}, {0xBA86, 0xBADE}}, 0xa7d129aa}, Code401{{{0x5EE5, 0x62F3}, {0x63AB, 0x671C}, {0xC340, 0xC396}}, 0xa73d20cf};
using V = array<pair<Src, u16>, 4>;
static V of(Src a, u16 x = 0) { return {{{a, x}, {None, 0}, {None, 0}, {None, 0}}}; }
static V of(Src a, Src b, u16 y = 0) { return {{{a, 0}, {b, y}, {None, 0}, {None, 0}}}; }
static V cells() { return {{{R6E, 0}, {R80, 0}, {R81, 0}, {R83, 0}}}; }
// Codes: 1-27 the injection, 50-71 the spark, 90 and 91 the cells of the fuel and the spark map. MS40.0: injection 5A78-5E48, spark 5F05-61D2, maps BA86-BAD9.
static const vector<Mark> Marks400{
    {0x5A7D, 1, of(R6E, Flags)}, {0x5A9C, 2, of(R6E)}, {0x5AB6, 3, of(R6E)}, {0x5AC9, 10, of(R68, RA2)}, {0x5AE9, 11, of(R68)}, {0x5AF1, 12, of(R68)}, {0x5AFF, 13, of(R68)},
    {0x5C43, 14, of(R68)}, {0x5C46, 15, of(R68)}, {0x5C54, 16, of(R68)}, {0x5C59, 17, of(R68)}, {0x5C66, 18, of(R6E)}, {0x5C80, 19, of(R6E)}, {0x5CAA, 21, of(R6E, At84, 0x8E)},
    {0x5DA8, 22, of(R6E, Word, 0x4BC)}, {0x5DC3, 23, of(Trim)}, {0x5DDB, 24, of(R70)}, {0x5E1C, 25, of(R6E)}, {0x5E28, 26, of(R6E, At86, 0x34)}, {0x5E3D, 27, of(R6E, R99)},
    {0x5F14, 50, of(R69, Flags)}, {0x5F2E, 51, of(R69)}, {0x5F56, 52, of(R69)}, {0x5F75, 53, of(R69)}, {0x5F94, 54, of(R69)}, {0x5FF1, 55, of(R69)}, {0x5FFE, 56, of(R69)},
    {0x603E, 57, of(R69)}, {0x605E, 58, of(R69)}, {0x6119, 70, of(R69)}, {0x618F, 71, of(R69, R6C)},
    {0xBAD9, 90, cells()}, {0xBAAC, 91, cells()}};
// MS40.1: injection 5EE5-62EE, spark 63AB-6717, maps C340-C391. More steps than in MS40.0, in places of their own.
static const vector<Mark> Marks401{
    {0x5EEA, 1, of(R6E, Flags)}, {0x5F12, 2, of(R6E)}, {0x5F2C, 3, of(R6E)}, {0x5F40, 10, of(R68, RA2)}, {0x5F68, 11, of(R68)}, {0x5F70, 12, of(R68)}, {0x5F81, 13, of(R68)},
    {0x60CB, 14, of(R68)}, {0x60CE, 15, of(R68)}, {0x60DC, 16, of(R68)}, {0x60E7, 17, of(R68)}, {0x60F4, 18, of(R6E)}, {0x610E, 19, of(R6E)}, {0x6126, 20, of(R6E, At84, 0x9D)},
    {0x6150, 21, of(R6E, At84, 0x99)}, {0x624E, 22, of(R6E, Word, 0x4EA)}, {0x6269, 23, of(Trim)}, {0x6281, 24, of(R70)}, {0x62C2, 25, of(R6E)}, {0x62CE, 26, of(R6E, At86, 0x3C)},
    {0x62E3, 27, of(R6E, R99)},
    {0x63B0, 50, of(R69, Flags)}, {0x63CD, 60, of(R69)}, {0x63EC, 61, of(R69)}, {0x6408, 62, of(R69)}, {0x6432, 63, of(R69)}, {0x6451, 64, of(R69)}, {0x6477, 65, of(R69)},
    {0x64BA, 66, of(R69)}, {0x64D9, 67, of(R69)}, {0x64E6, 68, of(R69)}, {0x6529, 69, of(R69)}, {0x6550, 72, of(R69, At84, 0xDD)}, {0x6647, 73, of(R69)}, {0x657A, 74, of(R69)},
    {0x6687, 70, of(R69)}, {0x66D4, 71, of(R69, R6C)},
    {0xC391, 90, cells()}, {0xC384, 91, cells()}};

struct Owner {
    unique_ptr<E, void (*)(E*)> holder{emu_new(), emu_free};
    E* e = holder.get();
    u8* m = emu_mem(e);
    Cells at = Ms400;
    M50B25CoupledPlant plant;
    static constexpr u64 Ms = 6000, Slot = 40 * Ms;
    static constexpr int Sweeps = 20;
    vector<u8> rom;
    u64 slots = 0, slotBegin = 0, nextSegment = 0, nextPulse = 0;
    double wheels = 0; // km/h
    double crankRpm = 0, open = 0.3;
    unsigned cylinder = 0, stream = 0, resets = 0, sweep = 0, silent = 0;
    int sent = 0;
    deque<pair<u64, u8>> lineIn;
    // «Расчёт ЭБУ»: the notes of the injection and the spark being worked out, and of the last ones finished
    const vector<Mark>* marks = &Marks400;
    vector<u8> markAt = vector<u8>(65536, 0);
    bool why = false, known = false;
    string fuelCells, sparkCells, fuelNow, sparkNow, fuelDone, sparkDone;

    unsigned w(unsigned a) const { return m[a] | m[a + 1] << 8; }
    void put(unsigned a, unsigned v) { m[a] = static_cast<u8>(v); m[a + 1] = static_cast<u8>(v >> 8); }

    /// The usual 2.5 kOhm sensor on a 1 kOhm pull-up, 0-255. The program's own density table (115 at code 40, 128 at 182, 141 at 248) puts exactly these temperatures at these codes.
    static double ntc(double t) {
        static const double T[] = {-30, -20, -10, 0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120, 130}, R[] = {26114, 15462, 9397, 5896, 3792, 2500, 1707, 1175, 834, 596, 436, 323, 243, 187, 144, 113, 89};
        t = clamp_d(t, -30, 130); int i = 1; while (i < 16 && t > T[i]) ++i;
        double r = R[i - 1] * pow(R[i] / R[i - 1], (t - T[i - 1]) / (T[i] - T[i - 1]));
        return 1023.0 * r / (r + 1000.0);
    }
    void init(const string& path) {
        rom = load_file(path, 65536);
        bool late = rom[0x2000] == 0x92; at = late ? Ms401 : Ms400; marks = late ? &Marks401 : &Marks400;
        for (size_t i = 0; i < marks->size(); ++i) markAt[(*marks)[i].pc] = static_cast<u8>(i + 1);
        uint32_t h = 2166136261u; for (auto [a, b] : (late ? Code401 : Code400).ranges) for (unsigned x = a; x < b; ++x) h = (h ^ rom[x]) * 16777619u;
        known = h == (late ? Code401 : Code400).fnv;
        u8* kind = emu_kind(e);
        for (unsigned a = at.romFrom; a < 65536; ++a) { m[a] = rom[a]; kind[a] = 2; }
        for (unsigned a = 0x200; a <= at.ramTo; ++a) { kind[a] = 1; m[a] = static_cast<u8>(a * 37 + 11); } // battery RAM of a box that lay on a shelf: the program finds rubbish and sets itself up
        for (unsigned a = 0x100; a < 0x200; ++a) kind[a] = 3;
        emu_port0(e, 0xFF); emu_port1(e, 0xFF); emu_port2(e, 0xFF);
        // A two-litre M50. BMW: 110 kW at 5900 and 190 Nm at 4700, with VANOS 190 Nm at 4200. Filling fitted on this bench with the factory maps.
        auto& b = plant.build;
        b.airPerCylinder = 0.392; b.inertia = 0.20; b.friction = 23.5; b.frictionPerRpm = 0.0022; b.pumping = 11.5; b.breathing = 0.8; b.maxNm = 260.0; b.topRpm = 7400.0;
        b.wet = late ? 0.86 : 0.78; b.thickOil = 0.2; // fitted so that both start from -25 to 100 degrees
        b.idleNm = 15.0; // Equiptech for MS40: 14-22 kg/h and 4.1 +- 0.5 ms at a warm idle; without this the bench took 10.4 kg/h and 3.2 ms
        b.sparkZero = -23.625; b.sparkStep = 0.375;
        b.injectors = GramsPerCount / M50B25CoupledPlant::FuelGPerWord;
        plant.vanosFitted = late; if (late) { b.fillLow = 1.04; b.fillHigh = 0.97; }
        reset();
        emu_run(e, emu_now(e) + 28 * Ms, 0);
        for (int i = 0; i < 4; ++i) { m[0x1ED + i] = rom[0xFD6A + i]; m[0x146 + i] = rom[0xFD6E + i]; } // the other two processors name their programs
        inputs();
        ignition();
        copied = w(0x86) == at.copies[0][2]; // the program took its working copy: its constants begin there (the copy has its pointers moved, so it is not equal to the file)
    }
    void ignition() { inputs(); emu_run(e, emu_now(e) + 2200 * Ms, 0); }
    /// The injector: 4 us of it are this much fuel. The unit follows from the start maps (every cell a multiple of 0.5 ms) and from the dead time; the flow, 127 g/min, is fitted: cruising a little lean and full throttle rich, as a map without a lambda sensor is written.
    static constexpr double GramsPerCount = 8.5e-6;
    void reset() { emu_reset(e); nextSegment = emu_now(e) + 1000; }
    void inputs() {
        auto& p = plant;
        emu_adc(e, 0, static_cast<int>(p.noTps ? 0.0 : clamp_d(120.0 + p.tpsPct * 7.6, 60.0, 960.0)));
        emu_adc(e, 1, static_cast<int>(p.noIat ? 1023 : ntc(p.iatC)));
        emu_adc(e, 2, static_cast<int>(p.noEct ? 1023 : ntc(p.ectC)));
        emu_adc(e, 3, static_cast<int>(p.noLambda ? 512.0 : 512.0 + 450.0 * tanh((14.7 - p.lambdaAfr) * 8.0)));
        m[0x1AE] = static_cast<u8>(clamp_d(p.vbatt * 10.0 + 0.5, 0, 255));
        m[0x1E9] = m[at.flags - 3]; // gearbox in D, a shift request, air conditioning: the level the coding of the file calls "off". Zero here meant a gearbox that asks for a shift for ever
    }
    void segment() {
        double rpm = plant.noCrank ? 0.0 : crankRpm;
        if (rpm < 40.0) { nextSegment = emu_now(e) + 20 * Ms; put(0x128, 0); put(0x12A, 0); return; }
        unsigned tooth = static_cast<unsigned>(clamp_d(1e6 / rpm + 0.5, 1, 65535));
        put(0x128, tooth); put(0x12A, tooth); m[0x127] ^= 1;
        cylinder = (cylinder + 1) % 6; m[0x1A6] = static_cast<u8>(cylinder); m[0x1A7] ^= 1;
        double kgh = plant.meterGs * 3.6 * plant.mafScale * (1.0 + plant.mafShape * (2.0 * sqrt(clamp_d(plant.meterGs / 140.0, 0.0, 1.0)) - 1.0));
        unsigned flow = plant.noMaf ? 0 : static_cast<unsigned>(clamp_d(kgh * 4.0 + 0.5, 0, 65535));
        for (unsigned a : {0x1A8u, 0x1ABu}) { m[a] = 1; put(a + 1, flow); }
        for (unsigned i = 0; i < 6; ++i) m[0x13F + i] = static_cast<u8>(min(250, m[at.burn] ? m[at.burn] + 60 : 100)); // how long each spark burnt: in the middle of what the program expects. Zero = no spark, and MS40.1 then drops the lambda control
        for (unsigned i = 0; i < 6; ++i) m[0x139 + i] = static_cast<u8>(clamp_d(min(12.0 + rpm / 150.0, 90.0) * plant.knocks(static_cast<int>(i), plant.build.sparkZero + plant.build.sparkStep * (m[at.spark] + static_cast<signed char>(m[at.knock + i]))), 0, 250)); // the hum of the knock sensors, louder when it knocks: silence means a broken sensor and 18 degrees less spark
        if (at.vanos) { // the camshaft edge: 4 teeth after the learned mark, VANOS brings it 66/16 of a tooth (24.75 degrees) earlier
            double v = 64.0 + 66.0 * plant.camAdvance; int whole = static_cast<int>(ceil(v / 16.0)); unsigned us = static_cast<unsigned>((whole - v / 16.0) * tooth);
            for (unsigned a : {0x14Au, 0x14Eu}) { if (a == 0x14A) m[a] = 0; unsigned at3 = a == 0x14A ? 0x14B : 0x14E; put(at3, us); m[at3 + 2] = static_cast<u8>(plant.noCam ? 0 : 46 - whole); }
        }
        emu_extint(e);
        nextSegment = emu_now(e) + static_cast<u64>(20e6 / rpm * 6.0);
    }
    /// The emulator's own loop, with a look at the marks before each instruction while «Расчёт ЭБУ» is on.
    int go(u64 until) {
        if (!why) return emu_run(e, until, 0);
        while (e->st < until) { if (e->stop) return e->stop; periph(e); irq(e); if (markAt[e->pc]) look(); step(e); }
        return e->stop;
    }
    /// A map's cell may be read from the working copy Zero Cal keeps in RAM: the note names its place in the file.
    unsigned file(unsigned a) const { for (const auto& c : at.copies) if (a >= c[2] && a < c[2] + c[1] - c[0]) return a - c[2] + c[0]; return a; }
    int value(Src s, unsigned x, bool cell) const {
        switch (s) {
            case R6E: return static_cast<int>(cell ? file(w(0x6E)) : w(0x6E));
            case R68: return static_cast<int>(w(0x68)); case R69: return m[0x69]; case R6C: return m[0x6C]; case R99: return m[0x99]; case RA2: return static_cast<int>(w(0xA2));
            case R70: return static_cast<int16_t>(w(0x70)); case R80: return m[0x80]; case R81: return m[0x81]; case R83: return m[0x83]; case Flags: return m[at.flags + 2];
            case Trim: return static_cast<int>(file(w(0x76) + 5)); case At84: return static_cast<int>(file(w(0x84) + x)); case At86: return static_cast<int>(file(w(0x86) + x));
            case Word: return static_cast<int>(w(x)); default: return 0;
        }
    }
    /// One mark: a note. The notes of one injection and of one spark are kept together; the frame carries the last finished ones.
    void look() {
        const Mark& k = (*marks)[markAt[e->pc] - 1];
        string n = "n" + to_string(k.code);
        for (const auto& [s, x] : k.v) if (s != None) n += "," + to_string(value(s, x, k.code >= 90));
        n += ";";
        auto add = [&](string& now, string& done, const string& cells, int first, int last) {
            if (k.code == first) now = cells + n; else if (!now.empty()) now += n;
            if (now.size() > 2000) now.clear(); // a run that never ended
            if (k.code == last && !now.empty()) { done = now; now.clear(); }
        };
        if (k.code == 90) fuelCells = n; else if (k.code == 91) sparkCells = n;
        else if (k.code < 50) add(fuelNow, fuelDone, fuelCells, 1, 27); else add(sparkNow, sparkDone, sparkCells, 50, 71);
    }
    /// What the program has just ordered for one cylinder.
    void order() {
        EcuCommand& c = plant.ecu;
        unsigned slot = 0x1B1 + 2 * (m[0x1B0] & 1), dead = w(at.dead), total = w(slot), extra = w(0x1D5 + 2 * (m[0x1D4] & 1));
        unsigned word = total > dead ? total - dead : 0; // what the program ordered beyond its allowance for the opening of the injector
        // Injectors that open slower or faster than the program's table says: the fuel is what flows after their real opening. The program's own allowance stands in RAM.
        int flows = static_cast<int>(word); if (!plant.opening.empty() && !(m[at.flags + 2] >> 7 & 1)) flows = max(0, static_cast<int>(lround(total - plant.open_ms() * 250.0)));
        c.fuelWord = static_cast<u16>(min(65535u, word)); ++stream; ++c.frames;
        bool cut = stream % 6 < m[0x1D3], start = m[at.flags + 2] >> 7 & 1, broken = plant.deadInjectors >> (stream % 6) & 1;
        c.cmd = static_cast<u8>((m[0x1D3] >= 6 ? 0x40 : 0) | (start ? 0x80 : 0));
        if (cut) ++silent;
        if (broken) return;
        if (!cut || m[0x1D3] >= 6) ++c.liveFrames; // some of the six silent: the others burn as before
        unsigned t = 0x1B5 + 5 * (stream % 6); int trim = static_cast<int16_t>(w(t + 1 + 2 * (m[t] & 1))); // the correction of this cylinder comes apart, with its sign
        if (!cut) c.deliveredCounts += max(0, flows + (word ? trim : 0)) + (start ? 0 : extra);
    }
    void begin() {
        inputs();
        auto& c = plant.ecu; c.frames = c.liveFrames = 0; c.deliveredCounts = 0; sweep = silent = 0;
        slotBegin = emu_now(e); emu_hclr(e);
    }
    /// Runs to this moment, over as many slots as it takes. A question of the tester may end in the middle of one; the next call goes on from there.
    void upto(u64 end) {
        while (emu_now(e) < end) { if (!inSlot) { begin(); inSlot = true; } work(min(end, slotBegin + Slot)); if (emu_now(e) >= slotBegin + Slot) { close(); inSlot = false; } }
    }
    void run_slot() { u64 was = slots; while (slots == was) upto(inSlot ? slotBegin + Slot : emu_now(e) + Slot); }
    bool inSlot = false;
    void work(u64 end) {
        while (emu_now(e) < end) {
            u64 now = emu_now(e);
            answer();
            if (sweep < static_cast<unsigned>(Sweeps) && now >= slotBegin + Slot * sweep / Sweeps) { ++sweep; crankRpm += (plant.rpm - crankRpm) / (Sweeps - sweep + 1); }
            if (now >= nextSegment) { if (plant.ecu.frames || crankRpm >= 40.0) order(); segment(); }
            if (wheels > 2.0 && now >= nextPulse) { // 4535 pulses a kilometre, the number in both programs. MS40.1 counts them for a second; MS40.0 times one from low to low and takes it only if it stays low for 1.75-3.1 ms, else the speed sensor is broken for it
                level = !level; double whole = 6e6 * 3600.0 / 4535.0 / wheels, low = min(14400.0, whole / 2.0);
                nextPulse = now + static_cast<u64>(at.vanos ? whole : level ? whole - low : low); emu_hsi(e, at.vanos || level ? 0x0C : 0x04);
            }
            // while a test of the workshop is on, the two other processors look often
            u64 until = min({end, nextSegment, m[0x18A] != m[0x198] || m[0x10A] != m[0x118] || m[0x18A] ? now + Ms / 10 : UINT64_MAX, wheels > 2.0 ? nextPulse : UINT64_MAX, slotBegin + Slot * min<u64>(sweep, Sweeps) / Sweeps + (sweep >= Sweeps ? Slot : 0)});
            if (!lineIn.empty()) { if (now >= lineIn.front().first) { emu_rx(e, lineIn.front().second); lineIn.pop_front(); continue; } until = min(until, lineIn.front().first); }
            if (int why = go(max(until, now + 1))) { (void)why; ++resets; reset(); talking = false; } // it waits for the watchdog, or ran away
        }
    }
    /// The orders of a workshop test go to the two other processors through 018A-0190 and 010A-010C. They repeat the number of the order when it is done; 13 = one injector pulse, the cylinder is the zero bit of 018C.
    unsigned clicks = 0, clicked = 255;
    void answer() {
        if (m[0x198] != m[0x18A]) { if (m[0x18A] == 13) { ++clicks; clicked = m[0x18C]; } m[0x198] = m[0x18A]; }
        m[0x118] = m[0x10A];
    }
    /// The workshop tester at the other end of the line: 5 baud on K, then blocks in which every byte but the last is answered by its complement. The program is the factory one: 9615 baud, 8 data bits.
    bool talking = false, lineHigh = true; u8 seq = 0; int heard = 0;
    static constexpr u64 Bit = 78 * 8;
    void pass(u64 states) { upto(emu_now(e) + states); }
    int hear(u64 within) {
        u64 end = emu_now(e) + within;
        for (;;) {
            if (heard < emu_txn(e)) { u8 b = static_cast<u8>(emu_txb(e, heard)); u64 done = emu_txt(e, heard) + Bit * 11; ++heard; if (done > emu_now(e)) upto(done); return b; }
            if (emu_now(e) >= end) return -1; pass(Ms / 5);
        }
    }
    void say(u8 b) { pass(Ms + Bit * 10); for (int i = 0; i < 40 && !emu_rxd(e, b, 77, 0); ++i) pass(Ms / 4); }
    void level5(bool high) { emu_port2(e, high ? 0xFF : 0xEF); }
    bool block(vector<u8>& b, u64 within = 1000 * Ms) {
        b.clear(); int n = hear(within); if (n < 3 || n > 80) return false;
        b.push_back(static_cast<u8>(n)); say(static_cast<u8>(~n));
        for (int i = 1; i <= n; ++i) { int x = hear(300 * Ms); if (x < 0) return false; b.push_back(static_cast<u8>(x)); if (i < n) say(static_cast<u8>(~x)); }
        seq = b[1]; return b.back() == 3;
    }
    bool tell(const vector<u8>& body) {
        vector<u8> q{static_cast<u8>(body.size() + 2), ++seq}; q.insert(q.end(), body.begin(), body.end()); q.push_back(3); pass(5 * Ms);
        for (size_t i = 0; i < q.size(); ++i) { say(q[i]); if (i + 1 < q.size() && hear(300 * Ms) != static_cast<u8>(~q[i])) return false; }
        return true;
    }
    string wake(u8 address) {
        emu_echo(e, 0); talking = false; level5(true); pass(300 * Ms); heard = emu_txn(e);
        bool was = true, odd = true; for (int i = 0; i < 7; ++i) odd ^= address >> i & 1; // seven bits and odd parity
        for (int i = 0; i < 10; ++i) {
            bool now = i == 9 || (i == 8 ? odd : i > 0 && (address >> (i - 1) & 1)); level5(now);
            if (!now && was) { pass(Ms); emu_rxd(e, 0, 77, 1); pass(199 * Ms); } else pass(200 * Ms); // the receiver takes the long low for a zero with a broken stop bit
            was = now;
        }
        int a = hear(3000 * Ms), b = hear(300 * Ms), k = hear(300 * Ms); if (a != 0x55 || b < 0 || k < 0) return "status=UNAVAILABLE reason=INIT_TIMEOUT";
        pass(25 * Ms); say(static_cast<u8>(~k)); string names; vector<u8> f;
        for (int i = 0; i < 12; ++i) { if (!block(f)) return "status=UNAVAILABLE reason=IDENT"; if (f[2] == 9) { talking = true; break; } names += (names.empty() ? "" : ",") + to_hex(vector<u8>(f.begin() + 2, f.end() - 1)); if (!tell({9})) break; }
        return talking ? "status=OK ident=" + names : "status=UNAVAILABLE reason=IDENT";
    }
    string ask(const vector<u8>& body) {
        if (!talking) return "status=UNAVAILABLE reason=NOT_OPEN";
        heard = emu_txn(e); vector<u8> f; if (tell(body) && block(f)) return "status=REPLY raw=" + to_hex(f);
        talking = false; return "status=UNAVAILABLE reason=NO_REPLY";
    }
    void close() {
        // idle valve: the share of the slot with the pin low
        u64 from = slotBegin, high = 0, end = emu_now(e);
        for (u32 i = 0; i < emu_hn(e); ++i) { if (pin) high += emu_ht(e)[i] - from; from = emu_ht(e)[i]; pin = emu_hv(e)[i] >> 2 & 1; }
        if (pin) high += end - from;
        open = 1.0 - static_cast<double>(high) / static_cast<double>(end - slotBegin);
        finish();
    }
    bool pin = false, level = false; // HSO2 as it was left; the speed signal
    /// Air through the idle valve, from the program's own curve "wanted air -> duty" and its battery correction: at the stock calibration the valve gives what is asked.
    double valveGs() const {
        static const double Duty[] = {14746, 16056, 17564, 19857, 21955, 24904, 30802, 46531}, Air[] = {0, 5, 15, 41, 77, 128, 192, 255}, Volt[] = {60, 70, 80, 100, 118, 139, 159, 248}, More[] = {255, 255, 255, 224, 187, 160, 140, 90};
        auto line = [](const double* x, const double* y, double v) { int i = 1; while (i < 7 && v > x[i]) ++i; return y[i - 1] + (y[i] - y[i - 1]) * (v - x[i - 1]) / (x[i] - x[i - 1]); };
        double want = open * 65536.0 / (line(Volt, More, clamp_d(plant.vbatt * 10.0, 60, 248)) / 128.0);
        return (30.0 + 256.0 * 282.0 / 65536.0 * clamp_d(line(Duty, Air, want), 0.0, 400.0)) / 4.0 / 3.6;
    }
    void finish() {
        auto& c = plant.ecu;
        int late = 0; for (int i = 0; i < 6; ++i) late += static_cast<signed char>(m[at.knock + i]);
        c.angleRaw = static_cast<u8>(clamp_d(m[at.spark] + late / 6.0, 0, 255)); c.loadRaw = m[0xA1]; c.rpmRaw = m[0x9D];
        c.idleOpenShare = (open * 100.0 - 6.0) / 90.0 + 0.2; // so that the shown opening is the duty itself
        plant.idleGs = valveGs();
        plant.vanosOpen = at.vanos && !(e->p1out & 1);
        plant.silent = c.frames && !c.fuelCut() ? static_cast<double>(silent) / c.frames : 0.0;
        plant.step(0.04, c);
        ++slots;
        // The brake holds the engine through a gearbox, as on a chassis dyno: fourth gear, 30 km/h for 1000 rpm. Without load it is neutral. The factory program opens VANOS only on a moving car.
        wheels += ((plant.brakeNm > 1.0 ? plant.rpm * 0.03 : 0.0) - wheels) * 0.2;
    }
    /// The cell the running program uses: with Zero Cal inside it is the working copy in RAM.
    unsigned place(unsigned a) const { for (auto [from, to, ram] : at.copies) if (a >= from && a < to && copied) return a - from + ram; return a; }
    bool copied = false;
    vector<u8> read(unsigned a, unsigned n) const { vector<u8> b(n); for (unsigned i = 0; i < n; ++i) b[i] = m[place(a + i)]; return b; }
    void write(unsigned a, u8 v) { m[a] = v; m[place(a)] = v; }
    /// The working cells, in the order of the owner's telemetry (06) and then the flags; ui/activity.js uses the same list.
    string watch() const {
        vector<u8> b;
        for (unsigned a : {0x9Au, 0x9Eu, 0x296u, 0x21Eu, at.spark - 1, 0x23Cu, 0x23Eu, 0x240u, 0x242u, 0x2A6u, 0x8Au}) { b.push_back(m[a]); b.push_back(m[a + 1]); }
        b.push_back(0); b.push_back(0); b.insert(b.end(), m + 0xB0, m + 0xD0); b.insert(b.end(), m + at.knock, m + at.knock + 8); return to_hex(b);
    }
    void frame() {
        auto& p = plant; auto& c = p.ecu;
        cout << fixed << setprecision(2) << "FRAME idx=" << slots << " t=" << emu_now(e) * 2 << " rpm=" << p.rpm << " tps=" << p.tpsPct << " air_gs=" << p.airGs << " fuel_gs=" << p.fuelGs
             << " afr=" << p.afr << " ign=" << p.ignDeg << " nm=" << p.torqueNm << " ect=" << p.ectC << " vbatt=" << p.vbatt << " ecu_fuel_word=" << c.fuelWord * 4 // us
             << " ecu_load_ms=" << w(0x9E) / 256.0 * at.mgPerLoad << " ecu_rpm=" << (p.rpm > 0 ? w(0x9A) : 0) << " ecu_cut=" << int(c.fuelCut()) << " ecu_start=" << int(c.startMode())
             << " lambda_afr=" << p.lambdaAfr << " iac=" << open * 100.0 << " starter=" << int(p.crankSeconds > 0.0) << " pedal=" << p.pedalPct << " brake=" << p.brakeNm << " net=" << p.netNm
             << " adc=0," << e->adc[0] << "," << e->adc[3] << "," << e->adc[1] << "," << e->adc[2] << " iat=" << p.iatC
             << " idle_share=" << open * 100.0 << " idle_target=" << m[0x28F] * 8 << " purge_raw=0 dwell_raw=0 vanos=" << int(p.vanosOpen) << " trk=" << watch() << " line=" << line()
             << " fuel_net=" << c.fuelWord * 4 << " listens=" << (m[0x236] >> 2 & 1) << " kw=" << int(talking) << " out=" << int(open * 100.0 + 0.5) << "," << int(m[0x2A3]) << ",1," << clicks << "," << clicked << "," << int(p.vanosOpen) << "," << int(!(e->p1out >> 2 & 1)) << "," << int(!(e->p2out >> 7 & 1)) << (why ? " why=" + fuelDone + sparkDone : string()) << " cmd=" << to_hex({c.cmd}) << " resets=" << resets << " wd_resets=0\n";
        fuelDone.clear(); sparkDone.clear();
    }
    string line() { string s; int n = emu_txn(e); vector<u8> b; for (; sent < n; ++sent) b.push_back(static_cast<u8>(emu_txb(e, sent))); if (n > 1000000) { emu_txclr(e); sent = heard = 0; } return to_hex(b); }
};

int run(const string& path) {
    auto keep = make_unique<Owner>(); Owner& o = *keep; auto& p = o.plant; o.init(path);
    string text;
    while (getline(cin, text)) {
        istringstream s(text); string cmd; if (!(s >> cmd)) continue;
        if (cmd == "START_ENGINE" && p.rpm < 1.0) o.ignition(); // the driver waits two seconds: the program reads the coolant and works out the start fuel once a second
        if (cmd == "SLOT" || cmd == "RUN_SLOTS") { int n = 1; s >> n; for (int i = max(1, min(n, 500)); i--;) o.run_slot(); o.frame(); }
        else if (cmd == "READ_CAL") {
            string a; unsigned long n = 0; s >> a >> n; unsigned long from = strtoul(a.c_str(), nullptr, 16);
            if (from < o.at.calFrom || n < 1 || n > 512 || from + n > o.at.calTo) cout << "ERR read_range\n"; else cout << "CAL " << to_hex(o.read(from, n)) << "\n";
        }
        else if (cmd == "WRITE_CAL") { // compare, write, read back; between two instructions, so the program never sees half a cell
            string a, was, now; s >> a >> was >> now; unsigned long from = strtoul(a.c_str(), nullptr, 16), n = now.size() / 2;
            if (now.empty() || now.size() % 2 || was.size() != now.size() || (was + now).find_first_not_of("0123456789abcdef") != string::npos || from < o.at.calFrom || n > 512 || from + n > o.at.calTo) cout << "ERR write_format_or_range\n";
            else if (string is = to_hex(o.read(from, n)); is != was) cout << "ERR stale_expected current=" << is << "\n";
            else { for (size_t i = 0; i < n; ++i) o.write(from + i, static_cast<u8>(stoul(now.substr(2 * i, 2), nullptr, 16))); cout << "WROTE " << to_hex(o.read(from, n)) << "\n"; }
        }
        else if (cmd == "PEEK") { string a; unsigned n = 1; s >> a >> n; unsigned from = static_cast<unsigned>(strtoul(a.c_str(), nullptr, 16)); cout << "RAM " << (n < 1 || from + n > 0x2000 ? string("range") : to_hex(vector<u8>(o.m + from, o.m + from + n))) << "\n"; }
        else if (cmd == "WLOG") { // research: every write of the program to lo..hi with the place of the instruction; WLOG off, WLOG lo hi, WLOG dump
            string a, b; s >> a >> b; if (a == "dump") { cout << "WLOG"; for (u32 i = 0; i < o.e->logn; ++i) cout << " " << hex << o.e->la[i] << "=" << int(o.e->lv[i]) << "@" << o.e->lp[i] << dec; cout << "\n"; emu_logclr(o.e); }
            else if (a == "off") { emu_log(o.e, 0, 0, 0); cout << "WLOG off\n"; }
            else { emu_logclr(o.e); emu_log(o.e, 1, static_cast<int>(strtoul(a.c_str(), nullptr, 16)), static_cast<int>(strtoul(b.c_str(), nullptr, 16))); cout << "WLOG on\n"; }
        }
        else if (cmd == "RESET") { o.reset(); o.talking = false; cout << "RESET ok\n"; } // research: the program starts again, its RAM stays as with the standby supply of a parked car
        else if (cmd == "COV") { // research: COV clear, then COV dump: the first byte of every instruction the program ran since
            string a; s >> a; u8* cv = emu_cov(o.e);
            if (a == "clear") { memset(cv, 0, 65536); cout << "COV clear\n"; } else { cout << "COV"; for (unsigned i = 0; i < 65536; ++i) if (cv[i]) cout << " " << hex << i << dec; cout << "\n"; }
        }
        else if (cmd == "ROM_READS") { // test ground truth: calibration bytes read since the last call, hex ranges
            u8* r = emu_rd(o.e); cout << "ROM_READS" << hex;
            for (unsigned i = o.at.calFrom; i < o.at.calTo;) { if (!r[o.place(i)]) { ++i; continue; } unsigned from = i; while (i < o.at.calTo && r[o.place(i)]) ++i; cout << " " << from << "-" << i - 1; }
            cout << dec << "\n"; fill(r, r + 65536, static_cast<u8>(0));
        }
        else if (cmd == "RUN_US") { // for a serial port in real time: so many microseconds, then pairs: level of the K line, from this microsecond on
            unsigned n = 1000, at; s >> n; int high; u64 from = emu_now(o.e), end = from + 6ULL * max(50u, min(n, 200000u));
            while (s >> high >> at) { o.upto(from + 6ULL * at); if (!high && o.lineHigh) emu_rxd(o.e, 0, 77, 1); o.lineHigh = high; o.level5(high); }
            o.upto(end); o.frame();
        }
        else if (cmd == "KW71_HOLD") { // time passes with the session open: the tester acknowledges all the while, or the program hangs up
            int n = 2; s >> n; u64 end = emu_now(o.e) + Owner::Slot * max(1, min(n, 50));
            while (o.talking && emu_now(o.e) < end) o.ask({9});
            while (emu_now(o.e) < end) o.run_slot();
            o.frame();
        }
        else if (cmd == "KW71_OPEN" || cmd == "KW71_RAW") {
            string h; s >> h; vector<u8> b; for (size_t i = 0; i + 1 < h.size(); i += 2) b.push_back(static_cast<u8>(stoul(h.substr(i, 2), nullptr, 16)));
            cout << cmd << " " << (cmd == "KW71_OPEN" ? o.wake(b.empty() ? 0x10 : b[0]) : o.ask(b)) << "\n";
        }
        else if (cmd == "KSEND") {
            string h; u64 each = 0, gap = 0; s >> h >> each >> gap; emu_echo(o.e, 1); u64 t = max<u64>(emu_now(o.e), o.lineIn.empty() ? 0 : o.lineIn.back().first + gap / 2);
            for (size_t i = 0; i + 1 < h.size(); i += 2) { t += each / 2; o.lineIn.push_back({t, static_cast<u8>(stoul(h.substr(i, 2), nullptr, 16))}); t += gap / 2; } cout << "KSENT\n";
        }
        else if (cmd == "WHY") { // WHY 1|0: the steps of the calculation come in the "why" field of every frame
            int v = 0; s >> v; o.why = v != 0 && o.known; o.fuelNow.clear(); o.sparkNow.clear(); o.fuelDone.clear(); o.sparkDone.clear(); cout << (o.known ? "SET_OK why=" : "ERR why_program=") << v << "\n";
        }
        else if (cmd == "SET_MAF_CURVE") cout << "SET_OK none\n"; // this program gets the air ready-made from another processor
        else if (cmd == "BYE" || cmd == "OFF") { cout << "BYE\n"; break; }
        else if (!plant_command(cmd, s, p, [&](double litres) { p.displacement = clamp_d(litres / 2.0, 0.7, 1.6); })) cout << "ERR unknown_cmd=" << cmd << "\n";
        cout << flush;
    }
    return 0;
}
} // namespace
