// The bench for the 80C196KB programs: the owner's virtual ECU (tools/vm_frame, untouched) with the engine model of plant_m50.inc on its pins.
// Included twice: FRAME_V8 0 for the six-cylinder 413 family, 1 for the V8 blocks 404 and 484.
// The factory program decides fuel, spark, idle valve and VANOS; the model gives back teeth, air, throttle, temperatures and the exhaust sensor.
// Found on the running program: fuel goes to the output chip at 0440 in packets of ten bytes, one per cylinder (byte 6: 80 = start, 40 = cut; bytes 8-9 the word);
// inputs 0 air meter, 1 air temperature, 2 throttle, 3 battery, 5 coolant, 6 oxygen sensor; VANOS is bit 3 of 0421, low = open.
#if FRAME_V8
namespace f404 {
#include "../vm_frame/core404.inc"
static constexpr unsigned CalBase = 0xC000;
#else
namespace f413 {
#include "../vm_frame/core413.inc"
static constexpr unsigned CalBase = 0xD000;
#endif
#include "why196.inc"

/// Sensor volts for a temperature, from the program's own table (006 in the list): RAM D7 for every input code.
static int ntc(double tempC) {
    static const int Raw[] = {70, 95, 120, 145, 170, 195, 220, 245, 270, 295, 320, 345, 370, 395, 420, 445, 470, 495, 520, 545, 570, 595, 620, 645, 670, 695, 720, 745, 770, 795, 820, 845, 870, 895, 920, 945, 970, 995};
    static const int Cell[] = {247, 229, 214, 204, 195, 186, 178, 172, 167, 161, 155, 151, 147, 142, 138, 134, 130, 127, 122, 119, 115, 112, 108, 104, 101, 97, 93, 89, 85, 81, 76, 71, 66, 61, 53, 45, 36, 21};
    double cell = clamp_d((tempC + 48.0) / 0.75, 21.0, 247.0);
    for (int i = 1; i < 38; ++i)
        if (cell >= Cell[i]) return static_cast<int>(Raw[i - 1] + (Raw[i] - Raw[i - 1]) * (Cell[i - 1] - cell) / (Cell[i - 1] - Cell[i]) + 0.5);
    return 995;
}

struct Owner {
    static inline vector<u8> sent; // what the ECU put on its serial line
    static void wire(u64, u16, u8 reg, u8 v, u8, u16, bool, u64) { if (reg == 7) sent.push_back(v); }
    mcs96_device c;
    Why why;
    M50B25CoupledPlant plant;
    static constexpr u64 Slot = 480000; // 40 ms
    static constexpr int Sweeps = 20, Cylinders = FRAME_V8 ? 8 : 6;
    u64 ews = 0, slots = 0, slotBegin = 0, hso2High = 0, last = 0;
    double ne = 0, half = 0, crankRpm = 0;
    unsigned hs = 1, ri = 0, seen = 0, stream = 0, traps = 0, sweep = 0, fullLoadTimer = 0, learned[2] = {0, 0};
    vector<unsigned> speedSince;
    bool open = false;
    u8 coils = 0; u64 coilOn[8]{}; double dwellMs = 0; // coil outputs are the bits of 0441
    int otherBank = 0; double corrected = 0; unsigned correctedOf = 0; // the correction by the oxygen sensor the output chip was told, over one answer
    size_t lineSeen = 0;
    deque<pair<u64, u8>> lineIn;
    function<void(mcs96_device&)> crank;

    /// A V8 of 4.0 or 3.0 litres. Filling fitted on this bench with the factory maps to BMW's published 400 Nm at 4500 and 210 kW at 5800 (M60B40), 290 Nm at 4500 and 160 kW at 5800 (M60B30).
    void v8(double litres) {
        auto& b = plant.build; bool big = litres > 3.5;
        b.cylinders = 8; b.airPerCylinder = 1.176 * litres / 8.0; b.inertia = big ? 0.34 : 0.30; b.friction = big ? 27.0 : 22.0; b.frictionPerRpm = big ? 0.0056 : 0.0046; b.pumping = 5.6 * litres; b.starterNm = 105.0;
        b.breathing = litres / 2.5; b.injectors = InjectorsV8; b.sparkZero = 54.0; b.sparkLater = big ? -8.0 : 0.0; b.maxNm = 520.0; b.manifold = 2.5; // fitted: with it the load smoothing maps of 404 and 484 keep the mixture when the throttle opens
        if (!big) b.wet = 0.7; // fitted: the 484 gives a third of the start fuel of a 404 at 20 degrees and has to start with it. So it does from -25 to 100
        if (big) plant.ownFilling = {{0, 0.75}, {1000, 0.82}, {2000, 0.90}, {3000, 0.96}, {4500, 1.04}, {5200, 1.01}, {5800, 0.955}, {6500, 0.85}, {7000, 0.77}};
        else plant.ownFilling = {{0, 0.75}, {1000, 0.82}, {2000, 0.90}, {3000, 0.96}, {4500, 1.02}, {5200, 1.02}, {5800, 0.99}, {6500, 0.88}, {7000, 0.80}};
        plant.displacement = 1.0;
    }
    // Load of these blocks counts more air per step: load = 12277 x meter word / rpm against 21737, and 60 / 4 against 60 / 3 firings a minute. The injectors are larger by the same factor.
    static constexpr double InjectorsV8 = 21737.0 / 12277.0 * 3.0 / 4.0;
    double litres = 0;
    void init(const string& path, unsigned meter) {
        auto rom = load_file(path, 65536);
        copy(rom.begin() + 0x2000, rom.end(), c.mem.begin() + 0x2000);
        why.find(c);
        plant.build.topRpm = 7400.0;
        if (FRAME_V8) v8(litres = 4.0); else { plant.vanosFitted = true; plant.build.sparkLater = 6.0; plant.build.fillHigh = 0.94; }
        plant.mafCurve.resize(256);
        for (int i = 0; i < 256; ++i) plant.mafCurve[i] = rom[meter + 2 * i] | rom[meter + 1 + 2 * i] << 8;
        // The program refuses the full-load maps until this counter runs out, 240 s after the ignition is switched on: CMP 0,[counter]; JNE; CMPB coolant.
        for (unsigned i = 0x2000; i + 9 < rom.size(); ++i)
            if (rom[i] == 0x8B && rom[i + 1] == 0x01 && rom[i + 4] == 0x00 && rom[i + 5] == 0xD7 && rom[i + 6] == 0x0A && rom[i + 7] == 0x9B) fullLoadTimer = rom[i + 2] | rom[i + 3] << 8;
        // The learned closed position of the throttle lives in battery-backed RAM: at the first power-up it would be 0 and the program would never see the pedal
        // released. LDB r26,[learned]; ADDB r26,#3, and 15 bytes earlier the copy it is compared with.
        for (unsigned i = 0x2010; i + 8 < rom.size(); ++i)
            if (rom[i] == 0xB3 && rom[i + 1] == 0x01 && rom[i + 4] == 0x26 && rom[i + 5] == 0x75 && rom[i + 6] == 0x03 && rom[i + 7] == 0x26 ){
                learned[0] = learned[1] = rom[i + 2] | rom[i + 3] << 8;
                if (rom[i - 15] == 0xB3) learned[1] = rom[i - 13] | rom[i - 12] << 8;
            }
        // No road speed under load for three seconds means a broken speed sensor to these programs: 5000 rpm at most and a wide idle valve. The bench has no wheels, so the
        // sensor is taken as good: its waiting time never runs. SUBB r1C,r7A,[since]; CMPB r1C,[limit].
        for (unsigned i = 0x2000; i + 10 < rom.size(); ++i)
            if (rom[i] == 0x5B && rom[i + 1] == 0x01 && rom[i + 4] == 0x7A && rom[i + 5] == 0x1C && rom[i + 6] == 0x9B && rom[i + 7] == 0x6B && rom[i + 10] == 0x1C) speedSince.push_back(rom[i + 2] | rom[i + 3] << 8);
        c.device_reset();
        c.echo = false;
        c.external_p23 = 1;
        c.serial_observer = wire;
        c.analog[4] = c.analog[7] = 512;
        c.board.in0 = 0x1B; // bits 5-7 are the lines of the traction control; with none fitted nobody asks for less torque. At 101 the program cuts the fuel
        inputs();
        crank = [this](mcs96_device& d) {
            if (half <= 0) return;
            double now = static_cast<double>(d.cycles);
            while (ne <= now) {
                if (hs <= 116 && !plant.noCrank) d.hsi_pin(1, hs % 2);
                if (!plant.noCam && hs == 60) d.external_p23 = ri % 2;
                if (++hs > 120) { hs = 1; ++ri; }
                ne += half;
            }
        };
        c.inject = [](mcs96_device& d, void* p) { (*static_cast<function<void(mcs96_device&)>*>(p))(d); };
        c.context = &crank;
    }
    void inputs() {
        auto& p = plant;
        c.analog[0] = static_cast<u16>(p.noMaf ? 0.0 : clamp_d(p.maf_adc(), 20.0, 1020.0));
        c.analog[1] = static_cast<u16>(p.noIat ? 1023 : ntc(p.iatC));
        c.analog[2] = static_cast<u16>(p.noTps ? 0.0 : clamp_d(100.0 + p.tpsPct * 8.0, 60.0, 960.0));
        c.analog[3] = static_cast<u16>(clamp_d(p.vbatt / 0.017025, 300.0, 950.0));
        c.analog[5] = static_cast<u16>(p.noEct ? 1023 : ntc(p.ectC));
        double nb = 0.45 + 0.37 * tanh((14.7 - p.lambdaAfr) * 20.0);
        // Unplugged: these programs take 104 to 160 of 255 for a sensor that says nothing (1127, 1128 in the list) and then leave the loop open. 90, the rest level of 405, was a lean
        // exhaust to them: they went to the limit of the correction and drove 37 % too rich.
        c.analog[6] = static_cast<u16>(p.noLambda ? 504.0 : clamp_d(nb / 0.00125, 20.0, 980.0));
    }
    /// The program works out the spark of cylinder 8E + B0 ahead, and keeps the number of the one it listens to in 90. Order of firing, not the numbers on the engine.
    unsigned clicks = 0, clicked = 255;
    unsigned firing = 99, listens = 0; double sparkOf[8]{}, loud = 1.0;
    /// The knock chip on ADC 7. The program sets it through 08FF: bits 4-6 the gain, one step = twice as much; every 995th time bit 0 = a test pulse, then bit 7 = nothing to listen to.
    /// At rest it gives 24h. The even hum of the engine, and a knock on top only when the driver of the bench asks for it. A chip that always gave the same number was taken for a broken one and cost 8 to 20 degrees of spark.
    u8 knockMode = 0;
    u16 knock(u8 mode) const {
        static const int Step[8] = {1, 2, 3, 3, 4, 5, 6, 7}; // 00 10 20 - 40 50 60 70
        double hum = mode & 1 ? 200.0 : mode & 0x80 ? 0.0 : (2.0 + plant.rpm / 1000.0) * (1 << Step[mode >> 4 & 7]) * loud;
        return static_cast<u16>(4.0 * min(255.0, 0x24 + hum));
    }
    void speed(double rpm) {
        if (rpm < 60.0) { half = 0; hs = 1; ri = 0; c.external_p23 = 1; return; } // an inductive sensor gives nothing usable below that; with slower teeth the program restarts itself
        double u = 6e6 / rpm, now = static_cast<double>(c.cycles);
        if (half <= 0) ne = now + u; else if (ne > now) ne = now + (ne - now) * u / half;
        half = u;
    }
    void tick() {
        EcuCommand& e = plant.ecu;
        if (!open) {
            open = true; inputs();
            e.frames = e.liveFrames = 0; e.deliveredCounts = 0; hso2High = 0; sweep = 0;
            slotBegin = last = c.cycles;
        }
        if (sweep < static_cast<unsigned>(Sweeps) && c.cycles >= slotBegin + Slot * sweep / Sweeps) { ++sweep; speed(crankRpm + (plant.rpm - crankRpm) * sweep / Sweeps); }
        step(c);
        if (why.on) why.look();
        if (FRAME_V8 && c.cycles >= ews) { ews = c.cycles + 60000; c.mem[0xE3] = (c.mem[0xE3] & ~1) | 16; } // the immobiliser is not modelled: taken as answered, as in the owner's vm404
        if (!lineIn.empty() && c.cycles >= lineIn.front().first) { c.receive9(lineIn.front().second, false); lineIn.pop_front(); }
        if (c.ios0 & 4) hso2High += c.cycles - last;
        if (unsigned now = c.mem[0x8E]; now != firing) {
            if (firing < Cylinders) sparkOf[(firing + c.mem[0xB0]) % Cylinders] = plant.build.sparkZero + plant.build.sparkStep * c.mem[0xAE];
            firing = now;
        }
        if (unsigned now = c.mem[0x90]; now != listens) { listens = now; int i = static_cast<int>(now % Cylinders); loud = plant.knocks(i, sparkOf[i]); c.analog[7] = knock(knockMode); }
        if (u8 now = c.mem[0x08FF]; now != knockMode) { knockMode = now; c.analog[7] = knock(now); }
        last = c.cycles;
        if (u8 now = c.mem[0x0441], ch = now ^ coils; ch) {
            for (int i = 0; i < Cylinders; ++i) if (ch >> i & 1) { if (now >> i & 1) coilOn[i] = c.cycles; else { dwellMs = static_cast<double>(c.cycles - coilOn[i]) / 12000.0; c.pending_irq |= 16; } } // the ignition stage reports every spark on pin HSI.0, which the program polls (INT_PEND.4). Without the answer it stores fault 15, no coil at all
            coils = now;
        }
        c.board.advance(c.cycles);
        if (c.board.frames != seen) {
            seen = c.board.frames;
            const auto& b = c.board.log.back();
            if (b.size() == 6 && b[0] == 0x88 && b[1] == 0x77) { ++clicks; clicked = b[2]; } // one pulse of one injector, ordered by the workshop
            if (b.size() == 10) {
                ++stream; ++e.frames;
                e.cmd = b[6]; e.fuelWord = static_cast<u16>(b[8] | b[9] << 8);
                bool dead = plant.deadInjectors >> (stream % Cylinders) & 1;
                if (!dead) ++e.liveFrames;
                // The chip itself multiplies the word: byte 1 is the trim of this cylinder, 80 = none, bytes 4-5 the correction by the oxygen sensor, 8000 = none, 65536 = 100 %
                // (the program doubles its own number, 32768 = 1.00, for it). In a start the first is FF and the word is another one.
                // Packets take turns in bytes 3-5: one carries the first bank, the next one the second. The V8 has a sensor on each. A six has one, its second bank always says 8000, and the
                // correction of the first is for the whole engine: given to every other cylinder only, the loop had to ask for twice as much and ran into its limit of 25 %.
                int bank = (b[4] | b[5] << 8) - 0x8000; double lambda = (FRAME_V8 ? bank : bank + otherBank) / 65536.0; otherBank = bank;
                corrected += lambda; ++correctedOf;
                double k = e.startMode() ? (FRAME_V8 ? 5.0 : M50B25CoupledPlant::StartWordGain) : (1.0 + (b[1] - 0x80) / 256.0) * (1.0 + lambda);
                // Injectors that open slower or faster than the table of the ECU says: the word holds the ECU's allowance, the fuel is what flows after the real opening.
                double word = e.fuelWord; if (!plant.opening.empty() && !plant.ecuOpening.empty() && !e.startMode()) word = max(0.0, word + (plant.ecu_open_ms() - plant.open_ms()) * 500.0);
                if (!e.fuelCut() && !dead) e.deliveredCounts += static_cast<decltype(e.deliveredCounts)>(word * k + 0.5);
            }
        }
        if (c.cycles < slotBegin + Slot) return;
        open = false;
        crankRpm = plant.rpm;
        double mean = 0; for (int i = 0; i < Cylinders; ++i) mean += sparkOf[i] / Cylinders;
        e.angleRaw = isnan(plant.knockAt) ? c.mem[0xAE] : static_cast<u8>(clamp_d((mean - plant.build.sparkZero) / plant.build.sparkStep + 0.5, 0, 255)); // with knock every cylinder has its own spark
        e.loadRaw = c.mem[0xD5]; e.rpmRaw = c.mem[0xD0];
        e.idleOpenShare = static_cast<double>(hso2High) / Slot;
        plant.vanosOpen = plant.vanosFitted && !(c.mem[0x0421] & 8);
        plant.step(0.04, e);
        // The bench engine starts warm, so its ECU is taken as switched on long ago. A cold one waits its four minutes.
        if (fullLoadTimer && plant.ectC > 60.0 && plant.runSeconds > 3.0) c.mem[fullLoadTimer] = c.mem[fullLoadTimer + 1] = 0;
        if (learned[0] && plant.rpm < 1.0) c.mem[learned[0]] = c.mem[learned[1]] = 25;
        for (unsigned a : speedSince) c.mem[a] = c.mem[0x7A];
        // The program has just cleared the battery RAM it found empty. A box from a car keeps a list of faults there, also when it is empty; without one the first start notes fault 202, the battery was off.
        if (slots == 0 && !(c.mem[0x11DC] | c.mem[0x11DD])) { c.mem[0x11DC] = 0x38; c.mem[0x11DD] = 0x10; }
        ++slots;
    }
    void run_slot() {
        try { for (u64 was = slots; slots == was;) tick(); }
        catch (exception&) { ++traps; c.device_reset(); }
    }
    string hexOf(initializer_list<pair<unsigned, unsigned>> l) {
        vector<u8> b; for (auto [a, n] : l) b.insert(b.end(), c.mem.begin() + a, c.mem.begin() + a + n); return to_hex(b);
    }
    /// Where the program keeps the retard of each cylinder: the zone with the common one, the quick part, two bytes a cylinder, and the row of the memory for this zone.
    unsigned knockZone = 0, knockJump = 0;
    string retard() { return knockZone ? hexOf({{knockZone, 4}, {knockJump, 16}, {0x11EC + min<unsigned>(c.mem[knockZone], 0xA0), 8}}) : string(); }
    string line() { vector<u8> b(sent.begin() + static_cast<long>(lineSeen), sent.end()); lineSeen = sent.size(); return to_hex(b); }
    /// The workshop tester at the other end of the line: the wake-up at 5 baud on K and L together, then blocks in which every byte but the last is answered by its complement.
    /// The program is the factory one, it asks and answers by itself: 9868 baud, 8E1.
    bool talking = false; u8 seq = 0; size_t heard = 0;
    void pass(u64 cycles) { u64 end = c.cycles + cycles; while (c.cycles < end) tick(); }
    int hear(u64 within) { u64 end = c.cycles + within; while (heard >= sent.size()) { if (c.cycles >= end) return -1; tick(); } return sent[heard++]; }
    void say(u8 b) { pass(20000); c.receive9(b, false); }
    void lines(bool high) { c.board.in0 = static_cast<u8>(high ? c.board.in0 | 2 : c.board.in0 & ~2); c.board.in1 = static_cast<u8>(high ? c.board.in1 | 2 : c.board.in1 & ~2); }
    bool block(vector<u8>& b, u64 within = 12000000) {
        b.clear(); int n = hear(within); if (n < 3 || n > 64) return false;
        b.push_back(static_cast<u8>(n)); say(static_cast<u8>(~n));
        for (int i = 1; i <= n; ++i) { int x = hear(6000000); if (x < 0) return false; b.push_back(static_cast<u8>(x)); if (i < n) say(static_cast<u8>(~x)); }
        seq = b[1]; return b.back() == 3;
    }
    bool tell(const vector<u8>& body) {
        vector<u8> q{static_cast<u8>(body.size() + 2), ++seq}; q.insert(q.end(), body.begin(), body.end()); q.push_back(3);
        for (size_t i = 0; i < q.size(); ++i) { say(q[i]); if (i + 1 < q.size() && hear(6000000) != static_cast<u8>(~q[i])) return false; }
        return true;
    }
    string wake(u8 address) {
        c.echo = false; talking = false; lines(true); pass(3600000); heard = sent.size();
        for (int i = 0; i < 10; ++i) { lines(i == 9 || (i > 0 && (address >> (i - 1) & 1))); pass(2400000); }
        int a = hear(24000000), b = hear(6000000), k = hear(6000000); if (a != 0x55 || b < 0 || k < 0) return "status=UNAVAILABLE reason=INIT_TIMEOUT";
        say(static_cast<u8>(~k)); string names; vector<u8> f;
        for (int i = 0; i < 10; ++i) { if (!block(f)) return "status=UNAVAILABLE reason=IDENT"; if (f[2] == 9) { talking = true; break; } names += (names.empty() ? "" : ",") + to_hex(vector<u8>(f.begin() + 2, f.end() - 1)); if (!tell({9})) break; }
        return talking ? "status=OK ident=" + names : "status=UNAVAILABLE reason=IDENT";
    }
    string ask(const vector<u8>& body) {
        if (!talking) return "status=UNAVAILABLE reason=NOT_OPEN";
        heard = sent.size(); vector<u8> f; if (tell(body) && block(f)) return "status=REPLY raw=" + to_hex(f);
        talking = false; return "status=UNAVAILABLE reason=NO_REPLY";
    }
    void frame() {
        auto& p = plant;
        cout << fixed << setprecision(2) << "FRAME idx=" << slots << " t=" << c.cycles << " rpm=" << p.rpm << " tps=" << p.tpsPct << " air_gs=" << p.airGs << " fuel_gs=" << p.fuelGs
             << " afr=" << p.afr << " ign=" << p.ignDeg << " nm=" << p.torqueNm << " ect=" << p.ectC << " vbatt=" << p.vbatt << " ecu_fuel_word=" << p.ecu.fuelWord
             << " ecu_load_ms=" << p.ecu.loadRaw * 0.05 << " ecu_rpm=" << p.ecu.rpmRaw * 40 << " ecu_cut=" << int(p.ecu.fuelCut()) << " ecu_start=" << int(p.ecu.startMode())
             << " lambda_afr=" << p.lambdaAfr << " iac=" << p.iacPct << " starter=" << int(p.crankSeconds > 0.0) << " pedal=" << p.pedalPct << " brake=" << p.brakeNm << " net=" << p.netNm
             << " adc=" << c.analog[0] << "," << c.analog[2] << "," << c.analog[6] << "," << c.analog[1] << "," << c.analog[5] << " iat=" << p.iatC
             << " idle_share=" << p.ecu.idleOpenShare * 100.0 << " idle_target=" << c.mem[0xAB] * 10 << " purge_raw=" << (FRAME_V8 ? 0 : int(c.mem[0x18A2])) << " dwell_raw=" << static_cast<int>(dwellMs * p.rpm / 125.0 + 0.5) << " vanos=" << int(p.vanosOpen) << " trk=" << hexOf({{0xAE, 64}, {0x14CC, 2}, {0x8A, 2}}) << retard() << " line=" << line()
             << " fuel_corr=" << (correctedOf ? corrected / correctedOf * 100.0 : 0.0) << " listens=" << (c.mem[FRAME_V8 ? 0x1282 : 0x1283] >> 3 & 1) << " kw=" << int(talking) << " out=" << int(p.ecu.idleOpenShare * 100.0 + 0.5) << "," << (~c.mem[0x0421] & 1) << "," << (c.mem[FRAME_V8 ? 0x08FF : 0x08FE] >> 1 & 1) << "," << clicks << "," << clicked << ",0 cmd=" << to_hex({p.ecu.cmd}) << " resets=" << c.resets + traps << " wd_resets=" << c.wd_resets;
        if (why.on) { cout << " why=" << why.notes; why.notes.clear(); }
        cout << "\n";
        corrected = 0; correctedOf = 0;
    }
};

int run(const string& rom, unsigned meter, unsigned calFrom, unsigned calTo, unsigned knockZone, unsigned knockJump) {
    auto keep = make_unique<Owner>(); Owner& o = *keep; o.knockZone = knockZone; o.knockJump = knockJump; auto& p = o.plant; o.init(rom, meter);
    string text;
    while (getline(cin, text)) {
        istringstream s(text); string cmd; if (!(s >> cmd)) continue;
        if (cmd == "SLOT" || cmd == "RUN_SLOTS") { int n = 1; s >> n; for (int i = max(1, min(n, 500)); i--;) o.run_slot(); o.frame(); }
        else if (cmd == "RUN_US") { // fine steps for a serial line in real time
            unsigned n = 1000, at; s >> n; int level; u64 from = o.c.cycles, end = from + 12ULL * max(50u, min(n, 200000u)); // then pairs: level of K and L, from this microsecond on
            try { while (s >> level >> at) { while (o.c.cycles < from + 12ULL * at) o.tick(); o.lines(level != 0); } while (o.c.cycles < end) o.tick(); } catch (exception&) { ++o.traps; o.c.device_reset(); }
            cout << "RUN rpm=" << p.rpm << " line=" << o.line() << "\n";
        }
        else if (plant_command(cmd, s, p, [&](double litres) { if (FRAME_V8) o.v8(clamp_d(litres, 2.5, 5.0)); else p.displacement = clamp_d(litres / 2.5, 0.6, 1.4); })) {}
        else if (cmd == "SET_MAF_CURVE") {
            string h; s >> h;
            if (h.size() != 1024 || h.find_first_not_of("0123456789abcdefABCDEF") != string::npos) cout << "SET_ERR maf_curve\n";
            else { double top = 0; for (int i = 0; i < 256; ++i) p.mafCurve[i] = top = max(top, static_cast<double>(stoul(h.substr(4 * i, 4), nullptr, 16))); cout << "SET_OK maf_curve\n"; }
        }
        else if (cmd == "READ_CAL") {
            string a; unsigned long n = 0; s >> a >> n; unsigned long at = strtoul(a.c_str(), nullptr, 16);
            if (at < calFrom || n < 1 || n > 512 || at + n > calTo) cout << "ERR read_range\n"; else cout << "CAL " << to_hex(vector<u8>(o.c.mem.begin() + at, o.c.mem.begin() + at + n)) << "\n";
        }
        else if (cmd == "WRITE_CAL") { // compare, write, read back; between two instructions, so the program never sees half a cell
            string a, was, now; s >> a >> was >> now; unsigned long at = strtoul(a.c_str(), nullptr, 16), n = now.size() / 2;
            if (now.empty() || now.size() % 2 || was.size() != now.size() || (was + now).find_first_not_of("0123456789abcdef") != string::npos || at < calFrom || n > 1024 || at + n > calTo) cout << "ERR write_format_or_range\n";
            else {
                auto m = o.c.mem.begin() + at; string is = to_hex(vector<u8>(m, m + n));
                if (is != was) cout << "ERR stale_expected current=" << is << "\n";
                else { for (size_t i = 0; i < n; ++i) m[i] = static_cast<u8>(stoul(now.substr(2 * i, 2), nullptr, 16)); cout << "WROTE " << to_hex(vector<u8>(m, m + n)) << "\n"; }
            }
        }
        else if (cmd == "WHY") { // WHY 1|0: the steps of the calculation come in the "why" field of every frame
            int v = 0; s >> v; o.why.on = v && o.why.known; o.why.notes.clear(); o.why.read.clear(); cout << (o.why.known ? "SET_OK why=" : "ERR why_program=") << v << "\n";
        }
        else if (cmd == "PEEK") { string a; unsigned n = 1; s >> a >> n; unsigned at = static_cast<unsigned>(strtoul(a.c_str(), nullptr, 16)); cout << "RAM " << (n < 1 || at + n > 0x2000 ? string("range") : to_hex(vector<u8>(o.c.mem.begin() + at, o.c.mem.begin() + at + n))) << "\n"; } // tests only
        else if (cmd == "ROM_READS") { // test ground truth: calibration bytes read since the last call, hex ranges
            cout << "ROM_READS" << hex; for (unsigned i = 0; i < o.c.rom.size();) { if (!o.c.rom[i]) { ++i; continue; } unsigned a = i; while (i < o.c.rom.size() && o.c.rom[i]) ++i; cout << " " << a + CalBase << "-" << i + CalBase; } cout << dec << "\n"; o.c.rom.fill(0);
        }
        else if (cmd == "KSEND") {
            string h; u64 each = 0, gap = 0; s >> h >> each >> gap; o.c.echo = true; u64 at = max<u64>(o.c.cycles, o.lineIn.empty() ? 0 : o.lineIn.back().first + gap);
            for (size_t i = 0; i + 1 < h.size(); i += 2) { at += each; o.lineIn.push_back({at, static_cast<u8>(stoul(h.substr(i, 2), nullptr, 16))}); at += gap; } cout << "KSENT\n";
        }
        else if (cmd == "KW71_HOLD") { // time passes with the session open: the tester acknowledges all the while, or the program hangs up
            int n = 2; s >> n; u64 end = o.c.cycles + Owner::Slot * max(1, min(n, 50));
            while (o.talking && o.c.cycles < end) o.ask({9});
            while (o.c.cycles < end) o.run_slot();
            o.frame();
        }
        else if (cmd == "KW71_OPEN" || cmd == "KW71_RAW") {
            string h, r; s >> h; vector<u8> b; for (size_t i = 0; i + 1 < h.size(); i += 2) b.push_back(static_cast<u8>(stoul(h.substr(i, 2), nullptr, 16)));
            try { r = cmd == "KW71_OPEN" ? o.wake(b.empty() ? 0x10 : b[0]) : o.ask(b); } catch (exception&) { ++o.traps; o.c.device_reset(); o.talking = false; r = "status=UNAVAILABLE reason=TRAP"; }
            cout << cmd << " " << r << "\n";
        }
        else if (cmd == "BYE" || cmd == "OFF") { cout << "BYE\n"; break; }
        else cout << "ERR unknown_cmd=" << cmd << "\n";
        cout << flush;
    }
    return 0;
}
} // namespace
