// Streaming virtual bench for Motronic 1.7.3 (0 261 203 660 / 661, 64 KiB ROM).
// Runs the full 65536-byte image directly on f17::Cpu51 with NO 32 KiB mirror and NO external mask.bin.
// Uses the verified calibration window 0x42A0..0x6560 from docs/blocks/maps_m17.json (218 items):
//   AFM factors/exponents/fine: 0x4700, injector dead time: 0x4ABE.
// Note: EWS2 is NOT spoofed here; real pin pulses, sparks, and MOVC reads come straight from the CPU.
namespace m173_bench {
using f17::Cpu51;
using f17::Owner;

struct Bench {
    Cpu51 c;
    M50B25CoupledPlant plant;
    vector<u8> stock;
    vector<bool> seen = vector<bool>(0x10000), kept = seen;
    struct Table { unsigned at, len; u64 used; };
    vector<Table> tables;
    static constexpr unsigned Start = 0x42A0, End = 0x6560, Meter = 0x4700, Dead = 0x4ABE;
    static constexpr u64 Ms = 1000, Slot = 40 * Ms;

    u64 slots = 0, begun = 0, openAt = 0, lastShot = 0, lowSince = 0, lowSum = 0, turnBegan = 0;
    unsigned resets = 0, sparks = 0, injPulses = 0;
    double crankRpm = 0, nextFall = 0, nextRise = 0, turnMs = 0, lastTurnMs = 0, open = 0.3;
    int teeth = 0, turnShots = 0, lastShots = 0;
    vector<double> flow;
    double flowPerGs = 1.0, litres = 1.796;
    bool inSlot = false;
    int part = 0;
    double from = 0;
    array<u8, 10> spark{};

    static double meter_flow(const u8* t, int code) {
        return t[code >> 5] * ldexp(1.0, static_cast<signed char>(t[8 + (code >> 5)])) * t[16 + (code & 31)];
    }

    static double ntc(double t) {
        static const double T[] = {-30, -20, -10, 0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120, 130};
        static const double R[] = {26114, 15462, 9397, 5896, 3792, 2500, 1707, 1175, 834, 596, 436, 323, 243, 187, 144, 113, 89};
        t = clamp_d(t, -30, 130);
        int i = 1;
        while (i < 16 && t > T[i]) ++i;
        double r = R[i - 1] * pow(R[i] / R[i - 1], (t - T[i - 1]) / (T[i] - T[i - 1]));
        return 256.0 * r / (r + 980.0);
    }

    void init(const string& path, const string& car) {
        auto rom = load_file(path, 0x10000);
        stock = car.empty() ? rom : load_file(car, 0x10000);
        copy(rom.begin(), rom.end(), c.code.begin());

        // Detect M43B16 (660) vs M43B18 (661) from Bosch HW number written reversed at 0xFF02.
        string hw;
        for (int i = 9; i >= 0; --i) {
            u8 b = stock[0xFF02 + i];
            hw += (b >= '0' && b <= '9') ? static_cast<char>(b) : '?';
        }
        bool isB16 = (hw == "0261203660");
        litres = isB16 ? 1.596 : 1.796;
        double loadRef = isB16 ? 138.0 : 145.0;

        auto& b = plant.build;
        b.cylinders = 4;
        b.airPerCylinder = litres / 4.0 * 1.25;
        b.inertia = 0.16; b.friction = 14.5; b.frictionPerRpm = 0.0016;
        b.pumping = 11.0; b.starterNm = 55.0; b.breathing = 0.62; b.maxNm = 260;
        b.topRpm = 7400; b.sparkZero = 106.5; b.sparkStep = -0.75; b.sparkLater = 8.0;
        b.wet = 0.6; b.crankKeeps = 0.52; b.crankRuns = 0.5; b.crankEvens = 0.25;
        b.thickOil = 0.03; b.oilBend = 3.0; b.runNm = 2.5; b.coldRunNm = 8.0; b.quick = true;
        plant.ownFilling = isB16
            ? vector<pair<double, double>>{{0, .78}, {1000, .86}, {2000, .93}, {3000, .97}, {3900, .98}, {5000, .94}, {5500, .90}, {6000, .82}, {6500, .73}, {7000, .64}}
            : vector<pair<double, double>>{{0, .78}, {1000, .86}, {2000, .93}, {3000, .97}, {3900, .98}, {5000, .94}, {5500, .90}, {6000, .82}, {6500, .73}, {7000, .64}};
        double perGram = loadRef / (litres / 4.0 * 1.25);
        b.injectors = 1.0 / (2000.0 * 0.0540 * perGram * 14.7) / M50B25CoupledPlant::FuelGPerWord;

        flow.resize(256);
        for (int i = 0; i < 256; ++i) flow[i] = meter_flow(&stock[Meter], i);

        c.pull5 = 0xEF;
        c.seen = &seen;
        for (auto& r : c.xram) r = 0;
        c.onPin = [this](int pin, bool high) {
            if (pin == 2 || pin == 3) {
                if (!high) openAt = c.now;
                else if (openAt) {
                    double shot = static_cast<double>(c.now - openAt);
                    double net = max(0.0, shot - dead_us());
                    turnMs += net; ++turnShots; ++injPulses; lastShot = c.now; openAt = 0;
                }
            } else if (pin == 5) {
                if (high) ++sparks;
            } else if (pin == 7) {
                if (!high) lowSince = c.now;
                else lowSum += c.now - max(lowSince, begun);
            }
        };
        c.reset();
        inputs();
    }

    double dead_us() const {
        return plant.opening.empty() ? Owner::curve(&stock[Dead], 4, c.ram[0x36]) * Owner::DeadUs : plant.open_ms() * 1000.0;
    }

    void inputs() {
        auto& p = plant;
        auto code = [](double v) { return static_cast<u8>(clamp_d(v + 0.5, 0, 255)); };
        double want = p.meterGs * p.mafScale * (1.0 + p.mafShape * (2.0 * sqrt(clamp_d(p.meterGs / 90.0, 0.0, 1.0)) - 1.0)) * flowPerGs;
        int i = 13;
        while (i < 249 && flow[i + 1] < want) ++i;
        c.adc[0] = p.noMaf ? 0 : static_cast<u8>(i);
        c.adc[1] = code(p.vbatt * 15.0 - 10.0);
        c.adc[2] = code(p.noIat ? 254 : ntc(p.iatC));
        c.adc[3] = code(p.noEct ? 254 : ntc(p.ectC));
        c.adc[4] = code(p.noTps ? 254 : 35 + 1.71 * p.tpsPct);
        c.adc[5] = code(p.noLambda || p.ectC < 25 ? 95 : (0.45 + 0.37 * tanh((14.7 - p.lambdaAfr) * 20.0)) * 210.0);
    }

    void upto(u64 end) {
        while (c.now < end) {
            if (teeth >= 0 && crankRpm > 15 && !plant.noCrank) {
                double now = static_cast<double>(c.now);
                if (nextFall <= 0) { nextFall = now + 1000; nextRise = 0; }
                if (nextRise > 0 && now >= nextRise) { c.crank(true); nextRise = 0; }
                if (now >= nextFall) {
                    double one = 1e6 / crankRpm;
                    c.crank(false);
                    nextRise = nextFall + one / 2;
                    teeth = (teeth + 1) % 58;
                    nextFall += teeth ? one : 3 * one;
                    if (!teeth) { lastTurnMs = turnMs; lastShots = turnShots; turnMs = 0; turnShots = 0; turnBegan = c.now; }
                }
            } else nextFall = 0;
            c.step();
            if (c.bad) { ++resets; c.bad = false; c.reset(); }
        }
    }

    void advance(u64 end) {
        while (c.now < end) {
            if (!inSlot) { inSlot = true; inputs(); begun = c.now; lowSum = 0; from = crankRpm; }
            crankRpm = from + (plant.rpm - from) * (part + 1) / 10;
            u64 mark = begun + Slot * static_cast<u64>(part + 1) / 10;
            upto(min(end, mark));
            if (c.now >= mark) {
                spark[static_cast<size_t>(part)] = c.ram[0x50];
                if (++part == 10) { part = 0; inSlot = false; finish(); }
            }
        }
    }

    void run_slot() { u64 was = slots; while (slots == was) advance((inSlot ? begun : c.now) + Slot); }

    void finish() {
        nth_element(spark.begin(), spark.begin() + 5, spark.end());
        if (!(c.pins1 & 0x80)) lowSum += c.now - max(lowSince, begun);
        open = clamp_d(static_cast<double>(lowSum) / Slot, 0, 1);
        auto& e = plant.ecu;
        double turn = crankRpm > 15 ? 6e7 / crankRpm : 1e9;
        bool live = lastShot && static_cast<double>(c.now - lastShot) < 1.4 * turn + 2000;
        double amount = lastShots ? lastTurnMs : turnMs;
        if (static_cast<double>(c.now - turnBegan) > 1.3 * turn) amount = turnMs;
        e.frames = e.liveFrames = live ? 1 : 0;
        e.deliveredCounts = live ? static_cast<u32>(2.0 * amount) : 0;
        e.cmd = static_cast<u8>(((c.ram[0x28] & 2) ? 0x80 : 0) | (plant.rpm > 300 && !live ? 0x40 : 0));
        e.fuelWord = static_cast<u16>(min(65535.0, ti()));
        e.angleRaw = spark[5]; e.loadRaw = c.ram[0x40]; e.rpmRaw = c.ram[0x3B];
        plant.idleGs = min(16.0, 0.3 + 3.2 * pow(max(0.0, open - 0.25) / 0.2, 1.6));
        plant.step(0.04, e);
        ++slots;
        if (!tables.empty()) {
            for (unsigned i = Start; i < End; ++i) {
                if (seen[i]) {
                    kept[i] = true;
                    seen[i] = false;
                    for (auto& t : tables) if (i >= t.at && i < t.at + t.len) t.used = slots;
                }
            }
        }
    }

    double ti() const { return 2.0 * (65536 - (c.ram[0x5B] << 8 | c.ram[0x5C])); }
    string hexs(const u8* p, size_t n) const { return to_hex(vector<u8>(p, p + n)); }
    string uses() const {
        string h;
        for (size_t i = 0; i < tables.size(); i += 4) {
            int v = 0;
            for (size_t k = 0; k < 4; ++k) v = v * 2 + (i + k < tables.size() && tables[i + k].used && slots - tables[i + k].used < 25);
            h += "0123456789abcdef"[v];
        }
        return h;
    }

    void frame() {
        auto& p = plant;
        bool ran = c.ram[0x3B] > 0;
        cout << fixed << setprecision(2) << "FRAME idx=" << slots << " t=" << c.now * 12
             << " rpm=" << p.rpm << " tps=" << p.tpsPct << " air_gs=" << p.airGs << " fuel_gs=" << p.fuelGs
             << " afr=" << p.afr << " ign=" << p.ignDeg << " nm=" << p.torqueNm
             << " ect=" << p.ectC << " vbatt=" << p.vbatt
             << " ecu_fuel_word=" << (ran && p.ecu.frames ? static_cast<int>(ti()) : 0)
             << " ecu_load_ms=" << static_cast<double>(c.ram[0x40]) << " ecu_rpm=" << c.ram[0x3B] * 40
             << " ecu_cut=" << int(p.ecu.fuelCut()) << " ecu_start=" << int(p.ecu.startMode())
             << " lambda_afr=" << p.lambdaAfr << " iac=" << open * 100
             << " starter=" << int(p.crankSeconds > 0) << " pedal=" << p.pedalPct << " brake=" << p.brakeNm << " net=" << p.netNm
             << " adc=" << int(c.adc[0]) << "," << int(c.adc[1]) << "," << int(c.adc[4]) << "," << int(c.adc[5])
             << " iat=" << p.iatC << " idle_target=0 purge_raw=0 dwell_raw=" << int(c.ram[0x55])
             << " trk= line= kw=0 pulses=" << injPulses << " sparks=" << sparks
             << " uses=" << uses() << " cells=" << hexs(c.ram.data(), 256) << " resets=" << resets << "\n";
    }
};

static int run(const string& path, const string& car) {
    auto keep = make_unique<Bench>();
    Bench& o = *keep;
    auto& p = o.plant;
    o.init(path, car);
    string text;
    while (getline(cin, text)) {
        istringstream s(text);
        string cmd;
        if (!(s >> cmd)) continue;
        if (cmd == "SLOT" || cmd == "RUN_SLOTS") {
            int n = 1; s >> n;
            for (int i = max(1, min(n, 500)); i--;) o.run_slot();
            o.frame();
        } else if (cmd == "READ_CAL") {
            string a; unsigned long n = 0; s >> a >> n;
            unsigned long from = strtoul(a.c_str(), nullptr, 16);
            if (from < Bench::Start || n < 1 || n > 8192 || from + n > Bench::End) cout << "ERR read_range\n";
            else cout << "CAL " << o.hexs(&o.c.code[from], n) << "\n";
        } else if (cmd == "WRITE_CAL") {
            string a, was, now; s >> a >> was >> now;
            unsigned long from = strtoul(a.c_str(), nullptr, 16), n = now.size() / 2;
            if (now.empty() || now.size() % 2 || was.size() != now.size() || (was + now).find_first_not_of("0123456789abcdef") != string::npos || from < Bench::Start || n > 8192 || from + n > Bench::End)
                cout << "ERR write_format\n";
            else if (string is = o.hexs(&o.c.code[from], n); is != was)
                cout << "ERR stale_expected current=" << is << "\n";
            else {
                for (size_t i = 0; i < n; ++i) o.c.code[from + i] = static_cast<u8>(stoul(now.substr(2 * i, 2), nullptr, 16));
                cout << "WROTE " << o.hexs(&o.c.code[from], n) << "\n";
            }
        } else if (cmd == "MAPS") {
            o.tables.clear();
            string a; unsigned n = 0;
            while (s >> a >> n) {
                unsigned long from = strtoul(a.c_str(), nullptr, 16);
                if (n < 1 || from < Bench::Start || from + n > Bench::End) { o.tables.clear(); break; }
                o.tables.push_back({static_cast<unsigned>(from), n, 0});
            }
            cout << (o.tables.empty() ? "SET_ERR maps\n" : "SET_OK maps=" + to_string(o.tables.size()) + "\n");
        } else if (cmd == "PEEK") {
            string a; unsigned n = 1; s >> a >> n;
            unsigned from = static_cast<unsigned>(strtoul(a.c_str(), nullptr, 16));
            cout << "RAM " << (n < 1 || from + n > 0x500 ? string("range") : o.hexs(from < 0x100 ? &o.c.ram[from] : &o.c.xram[from - 0x100], n)) << "\n";
        } else if (cmd == "ROM_READS") {
            for (unsigned i = Bench::Start; i < Bench::End; ++i) if (o.kept[i]) o.seen[i] = true;
            fill(o.kept.begin(), o.kept.end(), false);
            cout << "ROM_READS" << hex;
            for (unsigned i = Bench::Start; i < Bench::End;) {
                if (!o.seen[i]) { ++i; continue; }
                unsigned from = i;
                while (i < Bench::End && o.seen[i]) ++i;
                cout << " " << from << "-" << i - 1;
            }
            cout << dec << "\n";
            fill(o.seen.begin(), o.seen.end(), false);
        } else if (cmd == "BYE" || cmd == "OFF") {
            cout << "BYE\n"; break;
        } else if (!plant_command(cmd, s, p, [&](double litres) { p.displacement = clamp_d(litres / o.litres, 0.7, 1.6); })) {
            cout << "ERR unknown_cmd=" << cmd << "\n";
        }
        cout << flush;
    }
    return 0;
}
} // namespace m173_bench
