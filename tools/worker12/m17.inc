// The bench for Motronic 1.3 and 1.7 of the four-cylinders: the program of the file and the mask of the processor on core51.inc, with the engine model of plant_m50.inc.
// What the pins and cells mean was read from github.com/marvin6197/motronic-m17-m42 (docs CC BY 4.0, measured on a real M42 box) and seen again on this bench:
//   in: crank wheel 60-2 on P1.0; converter 0 air flap, 1 supply, 2 air and 3 coolant temperature, 4 throttle, 5 oxygen sensor; A040 bit 3 the diagnostic line, at rest high.
//        A040 bit 7 the air conditioning: in the late programs low = on, in the early ones high = on.
//        A040 bit 2 low = the lock of the torque converter (1.7), a fault when it does not agree with the gear: rests high.
//        A041 bit 1 low = the automatic gearbox asks for a later spark; held low it is a fault, so it rests high.
//       1.7: A040 bit 0 high = the ignition is being switched off. 1.3: A040 bit 1 low = throttle closed, bit 0 low = full throttle (contacts, no potentiometer).
//   out: P1.2 and P1.3 low = both injector groups open, P1.5 low = coil charging, high = spark, P1.7 low = idle valve open, 100 Hz
//        P5.4 is let go after every spark and read back: high = the coil did not answer, and the program stops the fuel. A working coil holds it low.
//   RAM: 3B speed / 40, 40 load, 50 spark, 28.5 throttle closed, 28.4 full throttle, 36-3A the sensors
namespace f17 {
#include "core51.inc"
#include "m17_idle_observation.inc"
#include "why17.inc"

/// One engine. BMW gives torque and power at one speed each; the filling between them is this bench's own illustration.
/// load: the reading of RAM 40 at a filling of 1. msPerLoad: net injection for lambda 1, both measured on the factory maps of the block.
struct Engine { const char* name; double litres; vector<pair<double, double>> filling; double load, msPerLoad, later; };
static const vector<Engine> Engines{
    {"m42", 1.796, {{0, .74}, {1000, .80}, {2000, .87}, {3000, .92}, {4000, .98}, {4500, 1.0}, {5300, .99}, {6000, .97}, {6500, .90}, {7000, .80}}, 138, .0495, 8},
    {"m40b18", 1.796, {{0, .76}, {1000, .84}, {2000, .90}, {3000, .94}, {4250, .96}, {5000, .93}, {5500, .89}, {6000, .82}, {6500, .73}, {7000, .64}}, 145, .0535, 5},
    {"m40b16", 1.596, {{0, .76}, {1000, .84}, {2000, .90}, {3000, .94}, {4250, .94}, {5000, .92}, {5500, .90}, {6000, .83}, {6500, .74}, {7000, .65}}, 140, .0525, 5},
    {"m43b18", 1.796, {{0, .78}, {1000, .86}, {2000, .93}, {3000, .97}, {3900, .98}, {5000, .94}, {5500, .90}, {6000, .82}, {6500, .73}, {7000, .64}}, 145, .0540, 8},
    {"m43b16", 1.596, {{0, .78}, {1000, .86}, {2000, .93}, {3000, .97}, {3900, .98}, {5000, .94}, {5500, .90}, {6000, .82}, {6500, .73}, {7000, .64}}, 138, .0540, 8}};

static constexpr double Air = 1.25; // grams a litre of the cylinder takes in at a filling of 1: fitted so that the factory maps give the torque BMW names

struct Owner {
    Cpu51 c; M50B25CoupledPlant plant; QualifiedIdleTarget520 idleTarget; Why17 why;
#ifdef MOTRONIC_M17_BENCH_OBSERVE
    // Passive local test-only hook; not compiled into the worker.
    function<void(const Cpu51&)> observeBeforeInstruction;
#endif
     Engine engine = Engines[0];
    static constexpr u64 Ms = 1000, Slot = 40 * Ms;
    vector<u8> stock; vector<bool> seen = vector<bool>(0x10000), kept = seen; // stock: the file as it was opened, its air meter and injectors are the ones on the engine
    struct Table { unsigned at, len; u64 used; }; vector<Table> tables; // the tables of the app and when the program last read them
    unsigned start = 0, end = 0, meter = 0, dead = 0; bool old = false, acHigh = false, pot = false; // old: 1.3
    u64 slots = 0, begun = 0; unsigned resets = 0;
    double crankRpm = 0, nextFall = 0, nextRise = 0, tooth = 0; int teeth = 0;
    vector<double> flow; double flowPerGs = 1; // the air meter that is bolted on: its answer in the units of the program for every code
    u64 openAt = 0, lastShot = 0, lowSince = 0, lowSum = 0, turnBegan = 0; double shot = 0, turnMs = 0, lastTurnMs = 0; int shots = 0, turnShots = 0, lastShots = 0;
    double open = 0.3; unsigned sparks = 0;
    u8 out21 = 0xFF, out40 = 0xFF, out41 = 0xFF; int clicks = 0, clicked = 0; // the output chips as written last; injector pulses while the engine stands and the group of the last one, cylinders as bits

    u16 cpu(unsigned at) const { return static_cast<u16>(at < 0x2000 ? at + 0x8000 : at); }
    /// Factor, exponent and fine factor of the air meter: sections of 32 codes.
    static double meter_flow(const u8* t, int code) { return t[code >> 5] * ldexp(1.0, static_cast<signed char>(t[8 + (code >> 5)])) * t[16 + (code & 31)]; }
    /// A curve as the program reads it: number of points, distances between them, values.
    static double curve(const u8* values, int n, double x) {
        const u8* d = values - n; vector<double> at(static_cast<size_t>(n)); int sum = 0; for (int i = 0; i < n; ++i) sum += d[i];
        at[0] = (256 - sum % 256) % 256; for (int i = 1; i < n; ++i) at[i] = at[i - 1] + d[i - 1];
        if (x <= at[0]) return values[0]; for (int i = 1; i < n; ++i) if (x <= at[i]) return values[i - 1] + (values[i] - values[i - 1]) * (x - at[i - 1]) / max(1.0, at[i] - at[i - 1]);
        return values[n - 1];
    }
    static double ntc(double t) { // the usual 2.5 kOhm sensor on the 980 Ohm of this box
        static const double T[] = {-30, -20, -10, 0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120, 130}, R[] = {26114, 15462, 9397, 5896, 3792, 2500, 1707, 1175, 834, 596, 436, 323, 243, 187, 144, 113, 89};
        t = clamp_d(t, -30, 130); int i = 1; while (i < 16 && t > T[i]) ++i; double r = R[i - 1] * pow(R[i] / R[i - 1], (t - T[i - 1]) / (T[i] - T[i - 1])); return 256.0 * r / (r + 980.0);
    }
    /// what: engine, first address and end of the calibration, air meter, dead time of the injectors, 13 or 17, with h where the resting air conditioning reads high and c where channel 5 is the CO screw instead of the oxygen sensor
    void init(const string& path, const string& car, const string& mask, const string& what) {
        auto rom = load_file(path, 0x8000); stock = car.empty() ? rom : load_file(car, 0x8000); auto m = load_file(mask, 0x2000); idleTarget.configure(rom, stock, m, what); istringstream s(what); string name, kind; char x;
        getline(s, name, ',');
        const auto engineIt = find_if(Engines.begin(), Engines.end(), [&](const auto& e) { return name == e.name; });
        if (engineIt == Engines.end()) throw runtime_error("unsupported four-cylinder engine profile: " + name);
        if (!(s >> hex >> start >> x >> end >> x >> meter >> x >> dead >> x >> kind) || kind.size() < 2) throw runtime_error("invalid M1.7 bench profile");
        engine = *engineIt; old = kind[0] == '1' && kind[1] == '3'; acHigh = kind.find('h') != string::npos; pot = kind.find('c') != string::npos;
        copy(m.begin(), m.end(), c.code.begin()); copy(rom.begin() + 0x2000, rom.end(), c.code.begin() + 0x2000); copy(rom.begin(), rom.end(), c.code.begin() + 0x8000);
        auto& b = plant.build; b.cylinders = 4; b.airPerCylinder = engine.litres / 4 * Air; b.inertia = 0.16; b.friction = 14.5; b.frictionPerRpm = 0.0016; b.pumping = 11.0; b.starterNm = 55.0;
        b.breathing = 0.62; b.maxNm = 260; b.topRpm = 7400; b.sparkZero = 106.5; b.sparkStep = -0.75; b.sparkLater = engine.later; b.wet = 0.6; b.crankKeeps = 0.52; b.crankRuns = 0.5; b.crankEvens = 0.25; b.thickOil = 0.03; b.oilBend = 3.0; b.runNm = 2.5; b.coldRunNm = 8.0; b.quick = true;
        plant.ownFilling = engine.filling;
        // counts are net microseconds of one injection; a cylinder gets two of them in a cycle
        double perGram = engine.load / (engine.litres / 4 * Air); b.injectors = 1.0 / (2000.0 * engine.msPerLoad * perGram * 14.7) / M50B25CoupledPlant::FuelGPerWord;
        flow.resize(256); for (int i = 0; i < 256; ++i) flow[i] = meter_flow(&stock[meter], i);
        flowPerGs = 1;
        c.pull5 = 0xEF; c.seen = &seen; for (auto& r : c.xram) r = 0; c.onIn = [this](u16 a) { return a == 0xA040 ? inputs40() : u8(a == 0xA041 ? 2 : 0); };
        c.onPin = [this](int pin, bool high) {
            if ((pin == 2 || pin == 3) && !high && crankRpm < 15) { ++clicks; clicked = old == (pin == 2) ? 5 : 10; }
            if (pin == 2) { if (!high) openAt = c.now; else if (openAt) { shot = static_cast<double>(c.now - openAt); double net = max(0.0, shot - dead_us()); turnMs += net; ++turnShots; ++shots; lastShot = c.now; openAt = 0; } }
            else if (pin == 5) sparks += high;
            else if (pin == 7) { if (!high) lowSince = c.now; else lowSum += c.now - max(lowSince, begun); }
        };
        c.onSerial = [this](u8 v) { sent.push_back(v); };
        c.onOut = [this](u16 a, u8 v) { if (a == 0xA021) out21 = v; else if (a == 0xA040) out40 = v; else if (a == 0xA041) out41 = v; };
        c.reset(); inputs();
    }
    /// How long the injector needs to open: what the opened file allows for, or the user's own table.
    double dead_us() const { return plant.opening.empty() ? curve(&stock[dead], 4, c.ram[0x36]) * DeadUs : plant.open_ms() * 1000.0; }
    static constexpr double DeadUs = 10.0; // one unit of the table, from the injection of six supply voltages
    u8 inputs40() const { return static_cast<u8>(level40() & (lineLow ? ~8 : ~0)); }
    u8 level40() const { return old ? static_cast<u8>(0x1C | (acHigh ? 0x80 : 0) | (plant.tpsPct < 1.5 ? 0 : 2) | (plant.tpsPct > 80.0 ? 0 : 1)) : u8(acHigh ? 0x8C : 0x0C); }
    void inputs() {
        auto& p = plant; auto code = [](double v) { return static_cast<u8>(clamp_d(v + 0.5, 0, 255)); };
        double want = p.meterGs * p.mafScale * (1.0 + p.mafShape * (2.0 * sqrt(clamp_d(p.meterGs / 90.0, 0.0, 1.0)) - 1.0)) * flowPerGs; int i = 13; while (i < 249 && flow[i + 1] < want) ++i;
        c.adc[0] = p.noMaf ? 0 : static_cast<u8>(i);
        c.adc[1] = code(p.vbatt * 15.0 - 10.0); c.adc[2] = code(p.noIat ? 254 : ntc(p.iatC)); c.adc[3] = code(p.noEct ? 254 : ntc(p.ectC));
        c.adc[4] = code(p.noTps ? 254 : 35 + 1.71 * p.tpsPct);
        c.adc[5] = code(pot ? 130 : p.noLambda || p.ectC < 25 ? 95 : (0.45 + 0.37 * tanh((14.7 - p.lambdaAfr) * 20.0)) * 210.0); // 210 to a volt: the programs take 0-80 for lean, 80-110 for a cold sensor and more for rich
    }
    void upto(u64 end) {
        while (c.now < end) {
            if (teeth >= 0 && crankRpm > 15 && !plant.noCrank) {
                double now = static_cast<double>(c.now);
                if (nextFall <= 0) { nextFall = now + 1000; nextRise = 0; }
                if (nextRise > 0 && now >= nextRise) { c.crank(true); nextRise = 0; }
                if (now >= nextFall) {
                    double one = 1e6 / crankRpm; c.crank(false); nextRise = nextFall + one / 2; teeth = (teeth + 1) % 58; nextFall += teeth ? one : 3 * one;
                    if (!teeth) { lastTurnMs = turnMs; lastShots = turnShots; turnMs = 0; turnShots = 0; turnBegan = c.now; }
                }
            } else nextFall = 0;
#ifdef MOTRONIC_M17_BENCH_OBSERVE
            if (observeBeforeInstruction) observeBeforeInstruction(c);
#endif
            idleTarget.observe(c); if (why.on) why.look(c, c.now / Ms);
            c.step(); if (c.bad) { idleTarget.beginSlot(); ++resets; c.bad = false; c.reset(); }
        }
    }
    array<u8, 10> spark{}; int part = 0; bool inSlot = false; double from = 0; // the slot that is running, in ten parts
    /// The engine and the program together, up to a moment in time; the tester on the line may stop in the middle of a slot.
    void advance(u64 end) {
        while (c.now < end) {
            if (!inSlot) { inSlot = true; idleTarget.beginSlot(); inputs(); begun = c.now; lowSum = 0; shots = 0; from = crankRpm; }
            crankRpm = from + (plant.rpm - from) * (part + 1) / 10; u64 mark = begun + Slot * static_cast<u64>(part + 1) / 10; upto(min(end, mark));
            if (c.now >= mark) { spark[static_cast<size_t>(part)] = c.ram[0x50]; if (++part == 10) { part = 0; inSlot = false; finish(); } }
        }
    }
    void run_slot() { u64 was = slots; while (slots == was) advance((inSlot ? begun : c.now) + Slot); }
    void finish() {
        nth_element(spark.begin(), spark.begin() + 5, spark.end()); // the program works in this cell too: the middle one of ten readings is the angle it uses
        if (!(c.pins1 & 0x80)) lowSum += c.now - max(lowSince, begun); open = clamp_d(static_cast<double>(lowSum) / Slot, 0, 1);
        auto& e = plant.ecu; double turn = crankRpm > 15 ? 6e7 / crankRpm : 1e9; bool live = lastShot && static_cast<double>(c.now - lastShot) < 1.4 * turn + 2000;
        // The amount of a whole turn: at idle a slot holds half of one. In the first turn after a pause there is only the running one.
        double amount = lastShots ? lastTurnMs : turnMs; if (static_cast<double>(c.now - turnBegan) > 1.3 * turn) amount = turnMs;
        e.frames = e.liveFrames = live ? 1 : 0; e.deliveredCounts = live ? static_cast<u32>(2.0 * amount) : 0;
        e.cmd = static_cast<u8>((starting() ? 0x80 : 0) | (plant.rpm > 300 && !live ? 0x40 : 0)); e.fuelWord = static_cast<u16>(min(65535.0, ti())); e.angleRaw = spark[5]; e.loadRaw = c.ram[0x40]; e.rpmRaw = c.ram[0x3B];
        plant.idleGs = min(16.0, 0.3 + 3.2 * pow(max(0.0, open - 0.25) / 0.2, 1.6));
        plant.step(0.04, e); ++slots;
        if (!tables.empty()) for (unsigned i = start; i < this->end; ++i) if (seen[i]) { kept[i] = true; seen[i] = false; for (auto& t : tables) if (i >= t.at && i < t.at + t.len) t.used = slots; }
    }
    /// The workshop tester at the other end of the line, KW71 as on M3.1: the address at 5 baud, then blocks in which every byte but the last is answered by its complement.
    /// The program itself wakes up, answers and hangs up. Cells read through it: see Core/Workshop17.cs.
    vector<u8> sent; size_t heard = 0; bool talking = false, lineLow = false; u8 seq = 0;
    size_t lineSeen = 0; // what the program sent on the K-Line since the last report, for a tester behind a serial port
    string line_out() { string h; for (; lineSeen < sent.size(); ++lineSeen) { static const char* x = "0123456789abcdef"; h += x[sent[lineSeen] >> 4]; h += x[sent[lineSeen] & 15]; } return h; }
    int hear(u64 within) { u64 end = c.now + within; while (heard >= sent.size()) { if (c.now >= end) return -1; advance(min(end, c.now + 200)); } u8 b = sent[heard++]; if (c.sending > 0) advance(c.now + static_cast<u64>(c.sending) + 1); return b; }
    void say(u8 b) { advance(c.now + 2500 + static_cast<u64>(c.byte_time())); c.receive(b); }
    bool block(vector<u8>& b, u64 within = 1500 * Ms) {
        b.clear(); int n = hear(within); if (n < 3 || n > 64) return false;
        b.push_back(static_cast<u8>(n)); say(static_cast<u8>(~n));
        for (int i = 1; i <= n; ++i) { int x = hear(500 * Ms); if (x < 0) return false; b.push_back(static_cast<u8>(x)); if (i < n) say(static_cast<u8>(~x)); }
        seq = b[1]; return b.back() == 3;
    }
    bool tell(const vector<u8>& body) {
        vector<u8> q{static_cast<u8>(body.size() + 2), ++seq}; q.insert(q.end(), body.begin(), body.end()); q.push_back(3);
        for (size_t i = 0; i < q.size(); ++i) { say(q[i]); if (i + 1 < q.size() && hear(500 * Ms) != static_cast<u8>(~q[i])) return false; }
        return true;
    }
    string wake(u8 address) {
        talking = false; lineLow = false; advance(c.now + 500 * Ms);
        for (int i = 0; i < 10; ++i) { lineLow = !(i == 9 || (i > 0 && (address >> (i - 1) & 1))); advance(c.now + 200 * Ms); }
        heard = sent.size(); int a = hear(3000 * Ms), b = hear(500 * Ms), k = hear(500 * Ms); if (a != 0x55 || b < 0 || k < 0) return "status=UNAVAILABLE reason=INIT_TIMEOUT";
        say(static_cast<u8>(~k)); string names; vector<u8> f;
        for (int i = 0; i < 10; ++i) { if (!block(f)) return "status=UNAVAILABLE reason=IDENT"; if (f[2] == 9) { talking = true; break; } names += (names.empty() ? "" : ",") + to_hex(vector<u8>(f.begin() + 2, f.end() - 1)); if (!tell({9})) break; }
        return talking ? "status=OK ident=" + names : "status=UNAVAILABLE reason=IDENT";
    }
    string ask(const vector<u8>& body) {
        if (!talking) return "status=UNAVAILABLE reason=NOT_OPEN";
        heard = sent.size(); vector<u8> f; if (tell(body) && block(f)) return "status=REPLY raw=" + to_hex(f);
        talking = false; return "status=UNAVAILABLE reason=NO_REPLY";
    }
    bool starting() const { return c.ram[0x28] & 2; } // the program still counts the start amount
    double ti() const { return 2.0 * (65536 - (c.ram[0x5B] << 8 | c.ram[0x5C])); }
    /// What the outputs do now, for the workshop page, as the other engines tell it: idle valve %, purge valve, oxygen sensor heater (0 = on), injector clicks, 255 less the cylinders of the last, kickdown valve, fuel pump, compressor.
    string outputs() const {
        return to_string(static_cast<int>(open * 100 + 0.5)) + "," + to_string(~out21 >> 3 & 1) + "," + to_string(old ? c.sfr[0xE8] >> 2 & 1 : out40 >> 2 & 1) + "," + to_string(clicks) + "," + to_string(255 - clicked) + "," + to_string(old ? ~out41 & 1 : 0) + ",0," + to_string(old ? 0 : ~out40 & 1);
    }
    string hexs(const u8* p, size_t n) const { return to_hex(vector<u8>(p, p + n)); }
    /// One bit a table in the order of the app: read in the last second.
    // listens: the oxygen sensor gives the program a signal it may follow. Where the program follows it, and by how much, stands in its outer RAM and is not reported.
    string uses() const { string h; for (size_t i = 0; i < tables.size(); i += 4) { int v = 0; for (size_t k = 0; k < 4; ++k) v = v * 2 + (i + k < tables.size() && tables[i + k].used && slots - tables[i + k].used < 25); h += "0123456789abcdef"[v]; } return h; }
    void frame() {
        auto& p = plant; bool ran = c.ram[0x3B] > 0;
        cout << fixed << setprecision(2) << "FRAME idx=" << slots << " t=" << c.now * 12 << " rpm=" << p.rpm << " tps=" << p.tpsPct << " air_gs=" << p.airGs << " fuel_gs=" << p.fuelGs << " afr=" << p.afr << " ign=" << p.ignDeg << " nm=" << p.torqueNm
             << " ect=" << p.ectC << " vbatt=" << p.vbatt << " ecu_fuel_word=" << (ran && p.ecu.frames ? static_cast<int>(ti()) : 0) << " ecu_load_ms=" << static_cast<double>(c.ram[0x40]) << " ecu_rpm=" << c.ram[0x3B] * 40 << " ecu_cut=" << int(p.ecu.fuelCut()) << " ecu_start=" << int(p.ecu.startMode())
             << " lambda_afr=" << p.lambdaAfr << " iac=" << open * 100 << " starter=" << int(p.crankSeconds > 0) << " pedal=" << p.pedalPct << " brake=" << p.brakeNm << " net=" << p.netNm << " adc=" << int(c.adc[0]) << "," << int(c.adc[1]) << "," << int(c.adc[4]) << "," << int(c.adc[5])
             << " iat=" << p.iatC << " idle_target=" << (ran && (c.ram[0x28]&0x20) ? idleTarget.rpm : 0) << " purge_raw=0 dwell_raw=" << int(c.ram[0x55]) << " trk= line=" << line_out() << " kw=" << int(talking) << " out=" << outputs() << " uses=" << uses() << " listens=" << int(!pot && !p.noLambda && p.ectC >= 25) << " cells=" << hexs(c.ram.data(), 256) << " resets=" << resets << (why.on ? " why=" + why.take(ran && p.ecu.fuelCut()) : string()) << "\n";
    }
};
static int run(const string& path, const string& car, const string& mask, const string& what, bool timed_adc=false) {
    auto keep = make_unique<Owner>(); Owner& o = *keep; auto& p = o.plant; o.init(path, car, mask, what);o.c.timed_adc=timed_adc;
    { // the program turns the air meter into a load with a constant of its own: found once, by turning a second box at 3000 rpm with a known code
        auto probe = make_unique<Owner>(); probe->init(car.empty() ? path : car, "", mask, what); /* the file as it was opened: an edit of the air meter table has to show */ auto& q = *probe; q.c.timed_adc=timed_adc; q.c.adc = {140, 197, 185, 65, 120, 95, 0, 1}; q.crankRpm = 200; q.plant.tpsPct = 30; q.upto(1500 * Owner::Ms); q.crankRpm = 3000; q.upto(3000 * Owner::Ms);
        double load = max<double>(1, q.c.ram[0x40]); o.flowPerGs = q.flow[140] / load / 3000 * o.engine.load * 60.0 / (2 * o.engine.litres / 4 * Air) ;
    }
    string text;
    while (getline(cin, text)) {
        istringstream s(text); string cmd; if (!(s >> cmd)) continue;
        if (cmd == "SLOT" || cmd == "RUN_SLOTS") { int n = 1; s >> n; for (int i = max(1, min(n, 500)); i--;) o.run_slot(); o.frame(); }
        else if (cmd == "READ_CAL") {
            string a; unsigned long n = 0; s >> a >> n; unsigned long from = strtoul(a.c_str(), nullptr, 16);
            if (from < o.start || n < 1 || n > 8192 || from + n > o.end) cout << "ERR read_range\n"; else cout << "CAL " << o.hexs(&o.c.code[from], n) << "\n";
        }
        else if (cmd == "WRITE_CAL") {
            string a, was, now; s >> a >> was >> now; unsigned long from = strtoul(a.c_str(), nullptr, 16), n = now.size() / 2;
            if (now.empty() || now.size() % 2 || was.size() != now.size() || (was + now).find_first_not_of("0123456789abcdef") != string::npos || from < o.start || n > 8192 || from + n > o.end) cout << "ERR write_format\n";
            else if (string is = o.hexs(&o.c.code[from], n); is != was) cout << "ERR stale_expected current=" << is << "\n";
            else { o.idleTarget.invalidate(); for (size_t i = 0; i < n; ++i) o.c.code[from + i] = static_cast<u8>(stoul(now.substr(2 * i, 2), nullptr, 16)); cout << "WROTE " << o.hexs(&o.c.code[from], n) << "\n"; }
        }
        else if (cmd == "WHY") { // WHY 1: the steps of the calculation come in the "why" field of every frame
            int v = 0; s >> v; bool known = o.why.find(o.c.code, o.start, o.end); o.why.on = v && known; o.why.told.clear(); o.why.now.clear(); o.why.notes.clear(); o.why.open.clear();
            cout << (known ? "SET_OK why=" : "ERR why_program=") << v << "\n";
        }
        else if (cmd == "MAPS") { // the tables of the app, address and length in bytes: FRAME then tells which of them the program reads
            o.tables.clear(); string a; unsigned n = 0; while (s >> a >> n) { unsigned long from = strtoul(a.c_str(), nullptr, 16); if (n < 1 || from < o.start || from + n > o.end) { o.tables.clear(); break; } o.tables.push_back({static_cast<unsigned>(from), n, 0}); }
            cout << (o.tables.empty() ? "SET_ERR maps\n" : "SET_OK maps=" + to_string(o.tables.size()) + "\n");
        }
        else if (cmd == "PEEK") { string a; unsigned n = 1; s >> a >> n; unsigned from = static_cast<unsigned>(strtoul(a.c_str(), nullptr, 16)); cout << "RAM " << (n < 1 || from + n > 0x500 ? string("range") : o.hexs(from < 0x100 ? &o.c.ram[from] : &o.c.xram[from - 0x100], n)) << "\n"; } // 0-FF inside, 100-4FF the outer RAM
        else if (cmd == "ROM_READS") { // calibration bytes read since the last call
            for (unsigned i = o.start; i < o.end; ++i) if (o.kept[i]) o.seen[i] = true; fill(o.kept.begin(), o.kept.end(), false);
            cout << "ROM_READS" << hex; for (unsigned i = o.start; i < o.end;) { if (!o.seen[i]) { ++i; continue; } unsigned from = i; while (i < o.end && o.seen[i]) ++i; cout << " " << from << "-" << i - 1; } cout << dec << "\n"; fill(o.seen.begin(), o.seen.end(), false);
        }
        else if (cmd == "KSEND") { // bytes from a tester behind a serial port, one after the other at the speed of the line; the answer comes in the "line" of later reports
            string h; s >> h; for (size_t i = 0; i + 1 < h.size(); i += 2) o.say(static_cast<u8>(stoul(h.substr(i, 2), nullptr, 16))); cout << "OK\n";
        }
        else if (cmd == "RUN_US") { // time in microseconds, with the level of the K-Line on the way: pairs of 0 or 1 and the millisecond it begins at
            u64 n = 1000; s >> n; n = max<u64>(1, min<u64>(n, 200000)); u64 from = o.c.now; string x; u64 at;
            while (s >> x >> at) { o.advance(from + min(n, at * Owner::Ms)); o.lineLow = x == "0"; }
            o.advance(from + n); cout << "RUN rpm=" << o.plant.rpm << " line=" << o.line_out() << "\n";
        }
        else if (cmd == "KW71_HOLD") { // time passes with the session open: the tester acknowledges all the while, or the program hangs up
            int n = 2; s >> n; u64 end = o.c.now + Owner::Slot * static_cast<u64>(max(1, min(n, 50)));
            while (o.talking && o.c.now < end) o.ask({9});
            while (o.c.now < end) o.run_slot();
            o.frame();
        }
        else if (cmd == "KW71_OPEN" || cmd == "KW71_RAW") {
            string h; s >> h; vector<u8> b; for (size_t i = 0; i + 1 < h.size(); i += 2) b.push_back(static_cast<u8>(stoul(h.substr(i, 2), nullptr, 16)));
            cout << cmd << " " << (cmd == "KW71_OPEN" ? o.wake(b.empty() ? 0x10 : b[0]) : o.ask(b)) << "\n";
        }
        else if (cmd == "BYE" || cmd == "OFF") { cout << "BYE\n"; break; }
        else if (!plant_command(cmd, s, p, [&](double litres) { p.displacement = clamp_d(litres / o.engine.litres, 0.7, 1.6); })) cout << "ERR unknown_cmd=" << cmd << "\n";
        cout << flush;
    }
    return 0;
}
} // namespace

