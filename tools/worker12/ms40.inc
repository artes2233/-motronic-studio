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
        bool late = rom[0x2000] == 0x92; at = late ? Ms401 : Ms400;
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
    /// What the program has just ordered for one cylinder.
    void order() {
        EcuCommand& c = plant.ecu;
        unsigned slot = 0x1B1 + 2 * (m[0x1B0] & 1), dead = w(at.dead), word = w(slot), extra = w(0x1D5 + 2 * (m[0x1D4] & 1));
        word = word > dead ? word - dead : 0;
        c.fuelWord = static_cast<u16>(min(65535u, word)); ++stream; ++c.frames;
        bool cut = stream % 6 < m[0x1D3], start = m[at.flags + 2] >> 7 & 1, broken = plant.deadInjectors >> (stream % 6) & 1;
        c.cmd = static_cast<u8>((m[0x1D3] >= 6 ? 0x40 : 0) | (start ? 0x80 : 0));
        if (cut) ++silent;
        if (broken) return;
        if (!cut || m[0x1D3] >= 6) ++c.liveFrames; // some of the six silent: the others burn as before
        unsigned t = 0x1B5 + 5 * (stream % 6); int trim = static_cast<int16_t>(w(t + 1 + 2 * (m[t] & 1))); // the correction of this cylinder comes apart, with its sign
        if (!cut) c.deliveredCounts += max(0, static_cast<int>(word) + (word ? trim : 0)) + (start ? 0 : extra);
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
            if (int why = emu_run(e, max(until, now + 1), 0)) { (void)why; ++resets; reset(); talking = false; } // it waits for the watchdog, or ran away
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
             << " fuel_net=" << c.fuelWord * 4 << " listens=" << (m[0x236] >> 2 & 1) << " kw=" << int(talking) << " out=" << int(open * 100.0 + 0.5) << "," << int(m[0x2A3]) << ",1," << clicks << "," << clicked << "," << int(p.vanosOpen) << "," << int(!(e->p1out >> 2 & 1)) << "," << int(!(e->p2out >> 7 & 1)) << " cmd=" << to_hex({c.cmd}) << " resets=" << resets << " wd_resets=0\n";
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
        else if (cmd == "SET_MAF_CURVE") cout << "SET_OK none\n"; // this program gets the air ready-made from another processor
        else if (cmd == "BYE" || cmd == "OFF") { cout << "BYE\n"; break; }
        else if (!plant_command(cmd, s, p, [&](double litres) { p.displacement = clamp_d(litres / 2.0, 0.7, 1.6); })) cout << "ERR unknown_cmd=" << cmd << "\n";
        cout << flush;
    }
    return 0;
}
} // namespace
