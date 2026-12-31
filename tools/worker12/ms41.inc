// The bench for Siemens MS41 (M52, block 1429861): the factory program on openc166 (openc166/, MIT, Piotr Zdolski, changed for the 80C166: see openc166/CHANGES_RU.md) with the engine
// model of plant_m50.inc. Nothing here looks into the RAM of the program to run the engine: fuel, spark, idle valve and VANOS are what its pins do.
// The board, read in the program itself and compared with the description of the hardware by Diolum (MS41 Simulator, its guide):
//   80C166 at 12 MHz; flash 256 KB, the program sees it with address bit 14 turned over; RAM D800-F7FF; CAN chip D000-D7FF; EEPROM on P3.3 and P3.12
//   crank 60-2 on P2.15 and P3.2 (falling edge = tooth), cam on P2.13, one change every turn; injectors P2.0-P2.5, low = open; coils P1.0-P1.5, low = charging
//   P2.9 idle valve, 100 Hz, low = open; P2.10 road speed; P2.12 VANOS, low = early; P1.12-P1.14 the ASC; P2.14 the throttle for the gearbox, 100 Hz; P3.7 and AN3 what the coils send back; P3.6 the window of the knock sensors
//   AN0 coolant, AN2 throttle, AN4 air meter, AN5 battery, AN6 and AN7 oxygen sensors
//   a second controller on ASC1, 187500 baud, 9 bits: the number of a message with the 9th bit set, then its bytes one way or the other
namespace f41 {
using namespace oc166::sim;

struct Board41 final : Device {
    vector<u8> flash, ram = vector<u8>(8192), can = vector<u8>(2048);
    vector<u8>* seen = nullptr; // the calibration bytes the program has read, counted from its beginning; the routine that adds up the checksums does not count
    const Machine* cpu = nullptr; u32 adds = 0x2B61A;
    struct Copy { unsigned at, n, ram; }; vector<Copy> copies; bool filled = false; // our own addition for live tuning (studio/app/data/live41.py): the program works from copies of these tables in RAM
    void live() {
        const u8* p = flash.data() + (0x3E000 ^ 0x4000); copies.clear(); if (string(p, p + 6) != "FOMS41") return;
        auto w = [&](unsigned i) { return static_cast<unsigned>(p[i] | p[i + 1] << 8); }; for (unsigned i = 0, n = min(w(16), 32u); i < n; ++i) copies.push_back({w(18 + 6 * i), w(20 + 6 * i), w(22 + 6 * i)});
    }
    void copied(Addr a) { for (auto& c : copies) if (a >= c.ram && a < c.ram + c.n) (*seen)[c.at + a - c.ram] = 1; }
    string name() const override { return "board"; }
    static int where(Addr& a) { a &= 0x3FFFF; return a >= 0xD800 && a < 0xF800 ? 1 : a >= 0xD000 && a < 0xD800 ? 2 : 0; }
    u8 peek8(Addr a) override { switch (where(a)) { case 1: return ram[a - 0xD800]; case 2: return can[a - 0xD000]; default: return flash[a ^ 0x4000]; } }
    u8 read8(Addr a) override { int w = where(a); if (!w && seen && (a >> 15) == 2 && !(cpu && cpu->pc() >= adds && cpu->pc() < adds + 0x4C)) (*seen)[a - 0x10000] = 1; else if (w == 1 && seen && !copies.empty() && !(cpu && cpu->pc() >= 0x3E000)) copied(a); return peek8(a); }
    void write8(Addr a, u8 v) override { switch (where(a)) { case 1: ram[a - 0xD800] = v; if (!copies.empty() && a == copies.back().ram + copies.back().n - 1) filled = true; break; case 2: can[a - 0xD000] = v; break; default: break; } } // the program is not allowed to change its flash here
    void poke8(Addr a, u8 v) override { if (where(a)) write8(a, v); else flash[a ^ 0x4000] = v; }
    void peek_block(Addr a, u8* out, size_t n) override { for (size_t i = 0; i < n; ++i) out[i] = peek8(a + static_cast<Addr>(i)); }
    u8* direct_block(Addr a) override { return where(a) == 1 && (copies.empty() || a < 0xDC00 || a >= 0xE400) ? &ram[a - 0xD800] : nullptr; }
    void reset(bool power) override { if (power) { fill(ram.begin(), ram.end(), u8{0}); filled = false; } }
};

/// The 512 bytes that outlive the ignition: 24C04 on two pins. A new one is empty, the program then sets itself up.
struct Eeprom {
    vector<u8> cell = vector<u8>(512, 0xFF);
    bool scl = true, sda = true, out = true; int bit = -1, phase = 0; unsigned shift = 0, at = 0; bool reading = false;
    void lines(bool c, bool d) {
        if (scl && c && sda && !d) { bit = 0; phase = 1; shift = 0; reading = false; out = true; }
        else if (scl && c && !sda && d) { bit = -1; phase = 0; out = true; }
        else if (!scl && c && phase) { if (bit < 8) shift = (shift << 1 | d) & 0xFF; else if (reading && phase == 3) { if (d) phase = 0; } ++bit; }
        else if (scl && !c && phase) {
            if (bit == 8) {
                if (phase == 1) { if (shift >> 4 != 10) { phase = 0; out = true; } else { reading = shift & 1; at = (at & 0xFF) | (shift >> 1 & 1) << 8; out = false; } }
                else if (!reading) { out = false; if (phase == 2) at = (at & 0x100) | shift; else { cell[at & 511] = static_cast<u8>(shift); at = (at & 0x1F0) | ((at + 1) & 15); } }
                else out = true;
            }
            else if (bit == 9) { bit = 0; out = true; if (phase == 1) phase = reading ? 3 : 2; else if (phase == 2 && !reading) phase = 4; if (reading && phase == 3) { out = cell[at & 511] >> 7 & 1; } shift = 0; }
            else if (reading && phase == 3 && bit > 0 && bit < 8) out = cell[at & 511] >> (7 - bit) & 1;
            if (reading && phase == 3 && bit == 8) { out = true; at = (at + 1) & 511; }
        }
        scl = c; sda = d;
    }
};

#include "why41.inc"

struct Owner {
    Why41 why;
    shared_ptr<Board41> bus = make_shared<Board41>();
    unique_ptr<Machine> box;
    Asc0 *line0 = nullptr, *line1 = nullptr; Ports* pins = nullptr; Adc* adc = nullptr;
    M50B25CoupledPlant plant;
    Eeprom eeprom;
    static constexpr u64 Ms = 12000, Slot = 40 * Ms;
    static constexpr double Tdc = 84.13;          // degrees from the first tooth after the gap to the top of a cylinder: the 14th tooth; the program's own angle and the coil agree here to 0.03 degrees
    static constexpr double CamShift = 24.75;     // degrees of the crank the VANOS turns the inlet camshaft: what the program's own check of it expects
    static constexpr double MsPerCount = 0.004;   // fuel in 4 us, as on the bench of MS40
    u64 slots = 0, slotBegin = 0, nextTooth = 0; int half = 0; double crankRpm = 0; unsigned sweep = 0; bool inSlot = false;
    vector<u8> read_ = vector<u8>(0x8000), line; unsigned resets = 0;
    u16 p1 = 0xFFFF, p2 = 0xFFFF, p3 = 0xFFFF, p3d = 0;
    array<u64, 6> openAt{}, chargeAt{}; array<double, 6> width{}, advance{}; u64 burnEnd = 0, valveAt = 0, valveLow = 0; double open = 0.3; unsigned sparks = 0, stream = 0, clicks = 0, clicked = 0; u64 toothTime = 0;
    double wheels = 0; bool pulse = false; u64 nextPulse = 0; // the car: km/h and the speed signal
    vector<pair<double, double>> airCurve; // the air meter that belongs to this file: kg/h by a quarter of the ADC
    vector<pair<double, double>> valve, supply; // the idle valve: duty of 65536 - wanted percent; supply - correction
    vector<pair<double, double>> coolant, air; // degrees by the ADC, turned over: temperature first

    Machine& m() { return *box; }
    /// The box runs two programs here: BMW's 1429861, whose addresses this file speaks of, and MS41.3 by Abhishek Shinde, made out of BMW's 1406464. Both come from one source.
    /// Where a cell or a table of the first stands in the second was found by laying the code of the two side by side, instruction by instruction.
    bool late = false;
    static unsigned cell(unsigned a) {
        struct Moved { unsigned from, to, by; }; static constexpr Moved M[] = {{0xEC80, 0xED8F, 0x2C2}, {0xED90, 0xEDC9, 0x334}, {0xEDCA, 0xEF72, 0x3A6}, {0xF082, 0xF0E0, 0x3DA}, {0xF0E6, 0xF190, 0x5A4}, {0xFACA, 0xFB56, 0x156}};
        for (auto& x : M) if (a >= x.from && a <= x.to) return a + x.by; return a;
    }
    struct Places { unsigned maf, mafUnit, valve, valveAxis, supply, supplyAxis, opening, coolant, air, fuel, cols, load, pulses; double loadUnit; }; // supplyAxis: its length, the values follow
    static constexpr Places Bmw{0x2B4A, 64, 0x55C, 0x4D8, 0x56E, 0x4CC, 0x59C, 0x5A4, 0x576, 0x9F8, 12, 0x77C, 0xE2, 0.0212}, Shinde{0x2AD6, 16, 0x682, 0x5FE, 0x694, 0x5F2, 0x6C2, 0x6CA, 0x69C, 0x369E, 20, 0x3662, 0x166, 0.0848};
    const Places& at() const { return late ? Shinde : Bmw; }
    /// Told by the routine that adds up the checksums: the same code at another place.
    void which() { static constexpr u8 Mark[] = {0x88, 0x90, 0xF0, 0x4C, 0xF0, 0x5D, 0x7C, 0xE4}; late = equal(std::begin(Mark), std::end(Mark), bus->flash.begin() + 0x3744E); bus->adds = late ? 0x3344E : 0x2B61A; calFrom = late ? 0x10000 : 0x14000; calTo = late ? 0x18000 : 0x16E00; }
    unsigned w(unsigned a) { return box->peek16(late ? cell(a) : a); }
    u8 b(unsigned a) { return box->peek8(late ? cell(a) : a); }
    /// The calibration as the program sees it: 10000 is 14000 in the file.
    unsigned calw(unsigned a) const { return bus->flash[(a + 0x10000) ^ 0x4000] | bus->flash[(a + 0x10001) ^ 0x4000] << 8; }
    u8 calb(unsigned a) const { return bus->flash[(a + 0x10000) ^ 0x4000]; }
    /// The same byte as the program has it now: out of its copy in RAM, if it works from one.
    double used(unsigned a) const { if (bus->filled) for (auto& c : bus->copies) if (a >= c.at && a < c.at + c.n) return bus->ram[c.ram + a - c.at - 0xD800]; return calb(a); }

    void build() {
        Board board; board.name = "MS41"; board.cpu = oc166::isa::Cpu::C166; board.clock_hz = 12'000'000; board.iram_start = 0xFA00;
        board.interrupts = c167_interrupts(); add_c167_peripherals(board, true); for (auto& x : board.chip_selects) x = bus;
        box = make_unique<Machine>(move(board)); bus->cpu = box.get(); line0 = line1 = nullptr;
        for (const auto& d : box->devices()) if (auto* a = dynamic_cast<Asc0*>(d.get())) (line0 ? line1 : line0) = a;
        pins = box->find_device<Ports>(); adc = box->find_device<Adc>(); box->reset();
        pins->set_input(*box, 1, static_cast<u16>(~0x7400)); // P1.12-P1.14: the three lines of the ASC, low = it asks for nothing
        pins->set_input(*box, 2, static_cast<u16>(~0x8000)); pins->set_input(*box, 3, static_cast<u16>(~0x0080));
        line0->echo = true; // one wire: the box hears itself
    }
    /// The sensors are those the opened file was made for: their curves are read once and stay when the user changes the file.
    void sensors() {
        airCurve.clear(); for (unsigned i = 0; i < 256; ++i) airCurve.push_back({calw(at().maf + 2 * i) / static_cast<double>(at().mafUnit), 4.0 * i});
        auto curve = [&](unsigned head, bool words) {
            unsigned at = calw(head), n = calb(at); vector<pair<double, double>> o;
            for (unsigned i = 0; i < n; ++i) o.push_back({0.747 * calb(head + 2 + i) - 48.0, words ? calw(at + 2 + 2 * i) : 4.0 * calb(at + 1 + i)});
            sort(o.begin(), o.end()); return o;
        };
        coolant = curve(at().coolant, true); air = curve(at().air, false);
        valve.clear(); supply.clear();
        for (unsigned i = 0; i < 8; ++i) { valve.push_back({calw(at().valve + 2 * i), calw(at().valveAxis + 2 * i) / 655.35}); supply.push_back({calb(at().supplyAxis + 1 + i), calb(at().supply + i) / 128.0}); }
        // Whose file it is: the fuel map tells the injectors apart (load / 14.7 / time gives 131 g/min for the 2.0 and the 2.5, 170 for the 2.8); the meter of the 2.0 ends at 518 kg/h, the other at 725.
        // What they really flow is Bosch's own number: 120.4 g/min of n-heptane at 3 bar for the 0 280 150 415, 158 (231 cm3) for the 440. The rail holds 3.5 bar, and petrol is denser, 0.745 against 0.684:
        // 1.080 by the pressure, 1.044 by the density. So the map is about 4 % richer than 14.7 without the lambda control.
        double sum = 0; int n = 0; for (int y = 6; y < 13; ++y) for (int x = 5; x < 11; ++x) if (double ms = calw(at().fuel + 2 * (at().cols * y + x)) * 0.0053333; ms > 1) { sum += calw(at().load + 2 * x) * at().loadUnit / 14.7 / ms * 60.0; ++n; }
        bool big = n && sum / n > 150.0; gramsPerMs = (big ? 158.0 : 120.4) * sqrt(3.5 / 3.0 * .745 / .684) / 60000.0; litres = big ? 2.8 : airCurve.back().first < 620.0 ? 2.0 : 2.5;
    }
    double gramsPerMs = 135.8 / 60000.0, litres = 2.5;
    /// The program's own table of the opening time of the injectors, as it stands in the file now; the axis is the supply in steps of 0.102 V.
    double program_opening() const {
        double raw = clamp_d(plant.vbatt / 0.10196, 0, 255); unsigned n = calb(at().supplyAxis), axis = at().supplyAxis, ms = at().opening; if (n < 2 || n > 8) return 0.5;
        unsigned i = 1; while (i + 1 < n && raw > calb(axis + 1 + i)) ++i; double a = calb(axis + i), b = calb(axis + 1 + i), k = b > a ? clamp_d((raw - a) / (b - a), 0, 1) : 0;
        return (used(ms + i - 1) + k * (used(ms + i) - used(ms + i - 1))) * 0.04264;
    }
    /// The engine by its size. The M52 breathes through narrower ports than the M50 whose curve this is. Fitted with the factory maps to BMW's two points of each: 190 Nm at 4200 and 110 kW at 5900 (2.0),
    /// 245 at 3950 and 125 at 5500 (2.5), 280 at 3950 and 142 at 5300 (2.8). The S52 of the American M3, 3152 cm3, has the injectors (0 280 150 440), the air meter and the manifold of the 2.8 and longer, higher cams
    /// (252 and 244 degrees): 320 at 3800 and 179 kW at 6000. No file says that it is an S52, the owner chooses it.
    void engine(double l) {
        auto& p = plant.build; bool s52 = l > 3.0; double k = (s52 ? 3.152 / 2.494 * 2.5 : l) / 2.5; plant.displacement = k; p.friction = 20.0 * k; p.frictionPerRpm = 0.0024 * k; p.pumping = 12.0 * k; p.maxNm = s52 ? 400.0 : 340.0; p.breathing = s52 ? 0.9 : 0.55;
        if (s52) p.shape = {{1500, 0.95}, {3800, 1.075}, {6000, 1.05}, {6500, 0.95}};
        else if (l > 2.7) p.shape = {{1500, 1.0}, {3950, 1.1}, {5300, 1.165}, {6000, 1.06}, {6500, 0.98}}; else if (l > 2.2) p.shape = {{1500, 1.0}, {3950, 1.034}, {5500, 1.004}, {6000, 0.94}, {6500, 0.9}}; else p.shape = {{1500, 1.0}, {4200, 0.942}, {5900, 0.965}, {6500, 0.93}};
    }
    /// car: the file the sensors and the idle valve of this car were made for; without it the opened one.
    void init(const string& path, const string& car = "") {
        bus->flash = load_file(car.empty() ? path : car, 0x40000); bus->seen = &read_; which(); build(); sensors(); if (!car.empty()) { bus->flash = load_file(path, 0x40000); which(); build(); }
        auto& p = plant.build;
        p.airPerCylinder = 0.525; p.fillHigh = 0.95; p.inertia = 0.22; p.topRpm = 7400.0; p.quick = true; p.idleNm = 12.0; p.starterNm = 95.0;
        p.thickOil = 0.32; p.oilBend = 1.3; p.walls = 0.15; p.wallsBend = 0.5; p.wallsTime = 45.0; p.crankTime = 2.4; p.runLoss = 0.0006; // the cold: fitted so that the three files start from -25 to 100 degrees
        p.sparkZero = 72.0; p.sparkStep = -0.375; p.injectors = gramsPerMs * MsPerCount / M50B25CoupledPlant::FuelGPerWord; plant.vanosFitted = true; engine(litres);
        bus->live(); inputs(); ignition();
    }
    struct Table { unsigned at, size; u64 seen = 0; }; vector<Table> tables;
    bool key = true, ran = false; u64 past = 0; // past: the time before the last power-up
    /// The driver turns the key off and on: the program works on for some seconds, writes what it has learnt and the faults into the EEPROM, lets the main relay go (P3.0) and starts again with an empty RAM.
    void key_off_on() {
        key = false; inputs(); u64 end = box->cycles() + 20000 * Ms; bool held = false;
        while (box->cycles() < end) { piece(box->cycles() + 10 * Ms); bool on = !(box->sfr_get(0xFFC4) & 1); held |= on; if (held && !on) break; }
        key = true; ran = false; past += box->cycles(); for (auto& x : tables) x.seen = 0; bus->reset(true); box->reset(Machine::ResetKind::PowerOn); said.clear(); p1 = p2 = p3 = 0xFFFF; p3d = 0; inSlot = false; inputs(); ignition();
    }
    bool locked = false; u8 coded = 0; // what the immobiliser and the coding byte (cell 8 of the calibration) were when the box woke up: it asks once
    void ignition() { locked = plant.noKey; coded = calb(8); u64 end = box->cycles() + 1500 * Ms; while (box->cycles() < end) piece(min(end, box->cycles() + Ms)); slotBegin = box->cycles(); }

    static u16 volts(double v) { return static_cast<u16>(clamp_d(v / 5.0 * 1023.0 + 0.5, 0, 1023)); }
    unsigned dice = 7919; double ripple = 0.0;
    array<int, 5> sense{}; double charge = 0.0; // ms the last coil was charged
    void inputs() {
        auto& p = plant;
        auto put = [&](unsigned pin, double v, unsigned as) { adc->set_input(pin, static_cast<u16>(v)); sense[as] = static_cast<int>(v); }; // sense: what the window shows, in the order air, throttle, oxygen, air and coolant temperature
        put(0, static_cast<u16>(p.noEct ? 1023 : M50B25CoupledPlant::line(coolant, p.ectC)), 4);
        put(2, p.noTps ? 1023 : volts(0.63 + 0.0382 * p.tpsPct), 1); // without the sensor a resistor of the board pulls the input up
        double kgh = p.meterGs * 3.6 * p.mafScale * (1.0 + p.mafShape * (2.0 * sqrt(clamp_d(p.meterGs / 140.0, 0.0, 1.0)) - 1.0));
        put(4, p.noMaf ? 10 : clamp_d(M50B25CoupledPlant::line(airCurve, kgh), 0, 1023), 0);
        adc->set_input(5, volts(key ? p.vbatt * 0.1923 : 0.0)); // the ignition lock; the main relay keeps the box alive
        adc->set_input(3, volts(2.5));
        // Titania sensors: lean = high. The mixture of a real engine trembles from stroke to stroke; without that a sensor on the lean side would never move, and the program calls it dead after 30 seconds.
        dice = static_cast<unsigned>(dice * 48271ull % 2147483647ull); ripple += ((dice % 2001 / 1000.0 - 1.0) * 0.5 - ripple) * 0.25;
        double nb = p.noLambda ? 4.5 : 2.45 + 2.05 * tanh((p.lambdaAfr + ripple - 14.7) * 8.0); put(6, volts(nb), 2); adc->set_input(7, volts(nb));
        pins->set_input(*box, 1, p.noMaf ? 0x0400 : 0, 0x0400);
    }
    /// The hum of the engine at the knock sensors before the amplifier: such that the gains of the program's own table give the level it wants at every speed.
    static double noise(double rpm) { return 20.0 + 770.0 * pow(clamp_d(rpm, 0, 7000) / 6500.0, 2.2); }
    unsigned gain() { return said[1].empty() ? 128 : said[1][0]; }
    /// The second controller. Its program is not known; it is replaced by what the main program expects from it.
    unsigned message = 0, stage = 0; map<unsigned, vector<u8>> said; u8 listened = 0, heard = 0;
    /// An output with nothing connected. Which of the 24 is which was surveyed on the board by Diolum (MS41 Simulator): injectors 1-6 = 4, 0, 5, 9, 1, 8; heaters of the oxygen sensors = 3, 11.
    unsigned broken(unsigned s) const {
        static constexpr u8 Injector[] = {4, 0, 5, 9, 1, 8}; for (int i = 0; i < 6; ++i) if (Injector[i] == s && plant.deadInjectors >> i & 1) return Open;
        return plant.noLambda && (s == 3 || s == 11) ? Open : 0;
    }
    static constexpr unsigned Open = 1; // the program then stores the code with 72: no connection
    void second() {
        for (auto [word, baud] : line1->take_output9_with_baud()) {
            (void)baud; if (!(word & 0x100)) { said[message].push_back(static_cast<u8>(word)); continue; }
            message = word & 0xFF; said[message].clear(); vector<u8> r;
            switch (message) {
                case 0x02: r = {static_cast<u8>(clamp_d(noise(plant.rpm) * gain() / 256.0 * plant.knocks(heard, advance[heard % 6]), 0, 255)), heard}; break;
                case 0x03: r = {static_cast<u8>(stage | broken(stage) << 5), 1}; stage = (stage + 1) % 24; break; // one of the 24 outputs and what is wrong with it; the switch of the air conditioning at rest
                case 0x05: { u8 state = static_cast<u8>(0x80 | (said[7].size() == 7 ? 4 : 0)); r = {bus->peek8(0x205A), bus->peek8(0x205B), state, static_cast<u8>(~state)}; break; } // its program is the one that belongs to this box; 80 = checked itself, 4 = has got its settings (message 7)
                case 0x08: { double v = plant.noIat ? 1023 : clamp_d(M50B25CoupledPlant::line(air, plant.iatC), 0, 1023); sense[3] = static_cast<int>(v); r = {static_cast<u8>(v / 4.0), 0xFF, 30, 20, 0}; } break;
                case 0x09: { unsigned c = w(0xF0BE) & 0xFFF; r = {0, static_cast<u8>(c >> 8), static_cast<u8>(c), static_cast<u8>((c >> 8) + (c & 0xFF) + 1), 0xA0}; if (plant.noKey) r = {0, 0, 0, 0, 0xFF}; break; } // the bench is the whole car, its start release included; without the immobiliser nobody answers
                case 0x0A: { const char* id = "6577205203  "; r.assign(id, id + 12); break; }
                case 0x0E: r = {0}; break;
                default: break;
            }
            for (u8 x : r) line1->receive(*box, x);
        }
    }
    /// How many steps of 0.375 degrees the program holds each cylinder back because of knock, in the firing order. The cells keep it turned over; before the first turns they are empty and count as one step.
    int held(int i) { return static_cast<signed char>(b(0xFB26 + static_cast<unsigned>(i))) + 1; }
    string knock() { string s; for (int i = 0; i < 6; ++i) s += (i ? "," : "") + to_string((w(0xFD12) & 7) < 2 ? 0 : max(0, held(i))); return s; }
    double degrees() const { return half * 3.0 + (crankRpm > 1.0 ? static_cast<double>(box->cycles() - toothTime) * crankRpm * 6.0 / 12e6 : 0.0); }
    /// What the pins have just done.
    void look() {
        u16 a = box->sfr_get(0xFF04), c = box->sfr_get(0xFFC0), d = box->sfr_get(0xFFC4), e = box->sfr_get(0xFFC6); if (a == p1 && c == p2 && d == p3 && e == p3d) return;
        u64 now = box->cycles();
        for (int i = 0; i < 6; ++i) {
            if ((a ^ p1) >> i & 1) {
                if (!(a >> i & 1)) chargeAt[i] = now;
                else if (now - chargeAt[i] > Ms / 4 && crankRpm > 40.0) { double x = fmod(Tdc - degrees() + 720.0 + 60.0, 120.0) - 60.0 ; if (x < -36.0) x += 120.0; advance[i] = x; charge = static_cast<double>(now - chargeAt[i]) / Ms; ++sparks; pins->set_input(*box, 3, 0x0080, 0x0080); burnEnd = now + Ms * 3 / 2; }
            }
            if ((c ^ p2) >> i & 1) { if (!(c >> i & 1)) openAt[i] = now; else if (openAt[i]) shot(i, static_cast<double>(now - openAt[i]) / Ms); }
        }
        if ((c ^ p2) >> 9 & 1) { if (c >> 9 & 1) valveLow += now - max(valveAt, slotBegin); valveAt = now; }
        if (((d ^ p3) | (e ^ p3d)) & 0x1008) { eeprom.lines(d >> 3 & 1, !(e >> 12 & 1) || (d >> 12 & 1)); pins->set_input(*box, 3, eeprom.out ? 0x1000 : 0, 0x1000); }
        if ((d ^ p3) >> 6 & 1) { if (d >> 6 & 1) listened = said[1].size() > 1 ? said[1][1] : 0; else heard = listened; } // the knock window, from the top of a cylinder for 60 degrees
        p1 = a; p2 = c; p3 = d; p3d = e;
    }
    double allowance = 0; // what the program adds for the opening of the injectors now, ms
    void shot(int i, double ms) {
        EcuCommand& c = plant.ecu; width[i] = ms; ++c.frames; ++stream; if (plant.rpm < 1.0) { ++clicks; clicked = 1u << i; }
        double flows = max(0.0, ms - (plant.opening.empty() ? allowance : plant.open_ms()));
        c.fuelWord = static_cast<u16>(min(65535.0, max(0.0, ms - allowance) / MsPerCount)); if (plant.deadInjectors >> i & 1) return;
        ++c.liveFrames; c.deliveredCounts += static_cast<u32>(flows / MsPerCount + 0.5);
    }
    void piece(u64 end) {
        while (box->cycles() < end) {
            u64 now = box->cycles(), until = min(end, now + Ms / 2); if (burnEnd) until = min(until, burnEnd); bool turns = crankRpm > 40.0 && !plant.noCrank; if (turns) until = min(until, max(now + 1, nextTooth)); if (wheels > 1.0) until = min(until, max(now + 1, nextPulse));
            while (box->cycles() < until) {
#ifdef F41_TRACE
                F41_TRACE(box->pc());
#endif
                if (why.on) if (u8 k = why.at[box->pc() >> 1 & 0x1FFFF]) why.see(*this, k);
                box->step(); look();
            }
            if (box->reset_total() != resets) { resets = static_cast<unsigned>(box->reset_total()); p1 = p2 = p3 = 0xFFFF; }
            now = box->cycles(); second(); for (u8 x : line0->take_output()) line.push_back(x);
            if (burnEnd && now >= burnEnd) { burnEnd = 0; pins->set_input(*box, 3, 0, 0x0080); }
            if (turns && now >= nextTooth) {
                half = (half + 1) % 240; toothTime = now; nextTooth = max(nextTooth, now - Ms) + static_cast<u64>(6e6 / crankRpm); int tooth = half / 2; bool down = !(half & 1);
                if (tooth % 60 < 58) { pins->set_input(*box, 2, down ? 0 : 0x8000, 0x8000); pins->set_input(*box, 3, down ? 0 : 4, 4); }
                if (!plant.noCam) { int at = half + static_cast<int>(plant.camAdvance * CamShift / 3.0 + 0.5); if (at == 82) pins->set_input(*box, 2, 0, 0x2000); else if (at == 202) pins->set_input(*box, 2, 0x2000, 0x2000); }
            }
            else if (!turns) nextTooth = now + Ms;
            if (wheels > 1.0 && now >= nextPulse) { pulse = !pulse; pins->set_input(*box, 2, pulse ? 0x0400 : 0, 0x0400); nextPulse = max(nextPulse, now - Ms) + static_cast<u64>(12e6 / (2.0 * wheels / 3600.0 * calw(at().pulses))); }
            else if (wheels <= 1.0) nextPulse = now + Ms;
        }
    }
    void begin() { inputs(); allowance = program_opening(); auto& c = plant.ecu; c.frames = c.liveFrames = 0; c.deliveredCounts = 0; sweep = 0; sparks = 0; slotBegin = box->cycles(); valveLow = 0; }
    void upto(u64 end) {
        while (box->cycles() < end) {
            if (!inSlot) { begin(); inSlot = true; }
            u64 stop = min(end, slotBegin + Slot * (sweep + 1) / 8); piece(stop);
            if (box->cycles() >= slotBegin + Slot * (sweep + 1) / 8) { ++sweep; crankRpm += (plant.rpm - crankRpm) / (9 - min(sweep, 8u)); }
            if (sweep >= 8) { close(); inSlot = false; }
        }
    }
    void run_slot() { u64 was = slots; while (slots == was) upto((inSlot ? slotBegin : box->cycles()) + Slot); }
    void close() {
        u64 now = box->cycles(); double whole = static_cast<double>(now - slotBegin);
        if (!(p2 >> 9 & 1)) valveLow += now - max(valveAt, slotBegin);
        open = clamp_d(static_cast<double>(valveLow) / whole, 0, 1);
        auto& c = plant.ecu; double mean = 0; for (double x : advance) mean += x / 6.0;
        c.angleRaw = static_cast<u8>(clamp_d((72.0 - mean) / 0.375 + 0.5, 0, 255)); c.cmd = b(0xE9ED) < 2 ? 0x80 : 0; // 0 = ignition on, 1 = start, then the engine runs
        c.idleOpenShare = open; plant.vanosOpen = !(p2 >> 12 & 1); plant.idleGs = valveGs();
        // Above the rev limit the program silences the cylinders one by one, 0 to 6 of them: a cylinder is silent when its injector has not opened for a cycle and a quarter.
        plant.silent = 0.0; if (b(0xE9ED) == 2 && crankRpm > 400.0) for (int i = 0; i < 6; ++i) if (!(plant.deadInjectors >> i & 1) && static_cast<double>(now - openAt[i]) > 1.25 * 120000.0 / crankRpm * Ms) plant.silent += 1.0 / 6.0;
        plant.step(0.04, c); ++slots; ran |= plant.rpm > 300.0;
        wheels += ((plant.brakeNm > 1.0 ? plant.rpm * 0.03 : 0.0) - wheels) * 0.2;
    }
    /// One question of the workshop tester and the answer, DS2: 12, length, body, the sum of all bytes by XOR; 9600 baud, even parity.
    vector<u8> ask(const vector<u8>& body, u64 pause = 20 * Ms, u64 within = 1500 * Ms) {
        vector<u8> q{0x12, static_cast<u8>(body.size() + 3)}; q.insert(q.end(), body.begin(), body.end()); u8 sum = 0; for (u8 x : q) sum ^= x; q.push_back(sum);
        upto(box->cycles() + pause); size_t from = line.size(); for (u8 x : q) line0->receive(*box, x);
        for (u64 end = box->cycles() + within; box->cycles() < end;) {
            upto(box->cycles() + Ms / 2);
            for (size_t i = from; i + 4 <= line.size(); ++i) if (size_t n = line[i + 1]; line[i] == 0x12 && n >= 4 && i + n <= line.size() && line[i + 2] != 0x5A) { vector<u8> r(line.begin() + static_cast<ptrdiff_t>(i), line.begin() + static_cast<ptrdiff_t>(i + n)); u8 s = 0; for (u8 x : r) s ^= x; if (!s) return r; } // 5A: a frame of the stream of our addition
        }
        return {};
    }
    /// Air through the idle valve. The program's substitute table (load by speed and valve, 3DE) gives 0.77 kg/h for every percent it wants; what duty it makes of the wanted
    /// percent is its table 55C, and 56E corrects that by the supply. A closed throttle lets a little through besides.
    double valveGs() const {
        double raw = clamp_d(plant.vbatt / 0.10196, 0, 255), more = M50B25CoupledPlant::line(supply, raw);
        return Leak + 0.77 / 3.6 * clamp_d(M50B25CoupledPlant::line(valve, open / max(0.5, more) * 65536.0), 0, 100);
    }
    static constexpr double Leak = 0.8;
    // ---- what the app asks for
    unsigned calFrom = 0x14000, calTo = 0x16E00; // the calibration by its place in the file. The program sees 14000-17FFF as 10000 and, in MS41.3, 10000-11FFF as 14000
    static unsigned seenAt(unsigned file) { return (file ^ 0x4000) - 0x10000; }
    vector<u8> read(unsigned a, unsigned n) const { return vector<u8>(bus->flash.begin() + a, bus->flash.begin() + a + n); }
    static unsigned crc(unsigned v, const u8* p, const u8* end) { for (; p < end; ++p) { v ^= *p; for (int i = 0; i < 8; ++i) v = v & 1 ? v >> 1 ^ 0xA001 : v >> 1; } return v; }
    /// The program checks its calibration by parts, CRC-16 with the first word of the calibration's own choice. The app writes one table at a time; the sums follow here, as they do when a file is saved.
    void sums() {
        u8* c = bus->flash.data() + 0x14000; const u8* list = bus->flash.data() + 0x11E00; unsigned first = c[0xE] << 8 | c[0xF], room = late ? 0x33B0 : 0x2E00;
        for (unsigned i = 0; i < 16; ++i) {
            unsigned from = (list[2 * i] | list[2 * i + 1] << 8) - 2; if (from >= room) break;
            unsigned end = c[from] | c[from + 1] << 8; if (end <= from || end + 2 > room) break;
            unsigned v = crc(first, c + from, c + end); c[end] = static_cast<u8>(v); c[end + 1] = static_cast<u8>(v >> 8);
        }
    }
    void write(unsigned a, u8 v) { bus->flash[a] = v; }
    /// The cells of the program the window shows, start and length; ui/activity.js has the same list. Which axis takes which cell was read in the program (docs/notes/ms40-ms41-nahodki.md).
    static constexpr pair<unsigned, unsigned> Watch[] = {{0xDA4A, 6}, {0xE8C8, 2}, {0xE8D0, 7}, {0xE8E4, 4}, {0xE902, 2}, {0xE92A, 2}, {0xE93C, 2}, {0xE962, 2}, {0xE9B6, 2}, {0xE9E2, 1}, {0xE9ED, 1}, {0xECA0, 5}, {0xECBA, 2},
        {0xECCF, 1}, {0xECD4, 5}, {0xECE5, 3}, {0xED47, 1}, {0xED5C, 2}, {0xED66, 2}, {0xED6E, 2}, {0xEDA0, 2}, {0xEDA8, 2}, {0xEDCE, 2}, {0xEDF4, 1}, {0xF0C1, 1}, {0xF0EC, 5}, {0xFAE4, 3}, {0xFAFC, 4}, {0xFB47, 1}, {0xFD0E, 6}, {0xFD46, 2}, {0xE80A, 2}}; // the last: the load of MS41.3, a quarter of BMW's number
    string watch() { vector<u8> v; for (auto [a, n] : Watch) for (unsigned i = 0; i < n; ++i) v.push_back(b(a + i)); return to_hex(v); }
    /// Which of the tables (MAPS) the program has read in the last second, one bit for each.
    string uses() {
        string s; unsigned bits = 0, n = 0; u64 now = box->cycles();
        for (auto& t : tables) {
            for (unsigned i = seenAt(t.at); i < seenAt(t.at) + t.size; ++i) if (read_[i]) { t.seen = now; break; }
            bits = bits << 1 | (t.seen && now - t.seen < 1000 * Ms); if (++n % 4 == 0) { s += "0123456789abcdef"[bits]; bits = 0; }
        }
        if (n % 4) s += "0123456789abcdef"[bits << (4 - n % 4) & 15];
        for (auto& t : tables) fill(read_.begin() + seenAt(t.at), read_.begin() + (seenAt(t.at) + t.size), u8{0});
        return s.empty() ? "-" : s;
    }
    /// What the outputs do now, for the workshop page: idle valve %, purge valve, not used, clicks of the injectors while the engine stood, the last of them, VANOS, fuel pump, compressor clutch, and by bits:
    /// 1 secondary air pump, 2 its valve, 4 the three-way fuel valve, 8 the shut-off valve of the charcoal filter, 16 the engine lamp. The relays go to the second controller in its message 4, low = on.
    string outputs() {
        auto& r = said[4]; bool k = r.size() == 4; auto on = [&](unsigned i, unsigned bit) { return k && !(r[i] & bit); }; ostringstream o; o << fixed << setprecision(0) << open * 100.0 << "," << (k ? int(r[2]) : 0) << ",0," << clicks << "," << 255 - clicked << "," << int(plant.vanosOpen)
          << "," << int(!(p3 >> 5 & 1)) << "," << int(on(1, 0x20)) << "," << (on(0, 4) ? 1 : 0) + (on(0, 2) ? 2 : 0) + (on(1, 2) ? 4 : 0) + (on(0, 1) ? 8 : 0) + (p3 >> 1 & 1 ? 0 : 16); return o.str();
    }
    size_t told = 0;
    /// kw: a tester is being talked to (bit 4 of FDDE); 30 seconds after its last question the program lets go of the line and stops the test of an output.
    void frame() {
        auto& p = plant; auto& c = p.ecu; vector<u8> said_(line.begin() + static_cast<ptrdiff_t>(told), line.end()); told = line.size(); bool turns = p.rpm > 0;
        if (line.size() > 1000000) { line.clear(); told = 0; }
        cout << fixed << setprecision(2) << "FRAME idx=" << slots << " t=" << past + box->cycles() << " rpm=" << p.rpm << " tps=" << p.tpsPct << " air_gs=" << p.airGs << " fuel_gs=" << p.fuelGs
             << " afr=" << p.afr << " ign=" << p.ignDeg << " nm=" << p.torqueNm << " ect=" << p.ectC << " vbatt=" << p.vbatt << " ecu_fuel_word=" << (c.frames ? static_cast<int>(width[0] * 1000) : 0) // us
             << " ecu_load_ms=" << w(0xE8E4) * 0.0212 << " ecu_rpm=" << (turns ? w(0xFAE4) : 0) << " ecu_cut=" << int(turns && !c.liveFrames && p.rpm > 300) << " ecu_start=" << int(c.startMode())
             << " lambda_afr=" << p.lambdaAfr << " iac=" << open * 100.0 << " starter=" << int(p.crankSeconds > 0.0) << " pedal=" << p.pedalPct << " brake=" << p.brakeNm << " net=" << p.netNm << " resets=" << resets
             << " idle_target=" << w(0xE92A) << " adc=" << sense[0] << "," << sense[1] << "," << sense[2] << "," << sense[3] << "," << sense[4] << " iat=" << p.iatC << " idle_share=" << open * 100.0 << " purge_raw=" << int(b(0xECA0)) << " dwell_raw=" << int(charge * p.rpm / 125.0 + 0.5) << " vanos=" << int(p.vanosOpen) << " trk=" << watch() << " uses=" << uses()
             << " line=" << to_hex(said_) << " fuel_net=" << max(0.0, (width[0] - allowance) * 1000.0) << " listens=" << int(regulates()) << " fuel_corr=" << (w(0xED5C) + w(0xED5E)) / 655.36 - 100.0 << " kw=" << (w(0xFDDE) >> 4 & 1) << " out=" << outputs() << " knock=" << knock() << (why.on ? " why=" + why.take() : "") << "\n";
    }
    /// The factors of the two halves of the engine by their sensors, 8000 = 1. They move while the control works, at idle and under way; at full throttle and with the sensor unplugged they stand.
    unsigned factor = 0; u64 moved = 0;
    bool regulates() { unsigned f = w(0xED5C) << 16 | w(0xED5E); if (f != factor) { factor = f; moved = box->cycles(); } return key && f != 0x80008000u && f && box->cycles() - moved < 1500 * Ms; }
    string trace() {
        string s = "slot=" + to_string(slots); ostringstream o; auto& p = plant;
        o << fixed << setprecision(2) << " rpm=" << p.rpm << " air=" << p.meterGs * 3.6 << "kg/h afr=" << p.afr << " adv=" << p.ignDeg << " ti=" << width[0] << " idle=" << open * 100 << "% ect=" << p.ectC << " nm=" << p.torqueNm << " net=" << p.netNm << " tps=" << p.tpsPct << " resets=" << resets << " erpm=" << w(0xFAE4);
        return s + o.str();
    }
};

int run(const string& path, const string& car) {
    auto keep = make_unique<Owner>(); Owner& o = *keep; auto& p = o.plant; o.init(path, car);
    string text;
    while (getline(cin, text)) {
        istringstream s(text); string cmd; if (!(s >> cmd)) continue;
        auto inside = [&](unsigned long from, unsigned long n) { return from >= o.calFrom && n >= 1 && n <= 2048 && from + n <= o.calTo; };
        if (cmd == "START_ENGINE" && p.rpm < 1.0) { if (o.ran || o.b(0xE9ED) == 5 || o.locked != p.noKey || o.coded != o.calb(8)) o.key_off_on(); else { o.inputs(); o.ignition(); } } // the driver waits: the program works out the start fuel from the coolant. State 5: an output was tried by the tester, and the program lets no engine start before the ignition was off
        if (cmd == "SLOT" || cmd == "RUN_SLOTS") { int n = 1; s >> n; for (int i = max(1, min(n, 500)); i--;) o.run_slot(); o.frame(); }
        else if (cmd == "READ_CAL") {
            string a; unsigned long n = 0; s >> a >> n; unsigned long from = strtoul(a.c_str(), nullptr, 16);
            if (!inside(from, n)) cout << "ERR read_range\n"; else cout << "CAL " << to_hex(o.read(from, n)) << "\n";
        }
        else if (cmd == "WRITE_CAL") { // compare, write, read back; between two instructions, so the program never sees half a cell
            string a, was, now; s >> a >> was >> now; unsigned long from = strtoul(a.c_str(), nullptr, 16), n = now.size() / 2;
            if (now.empty() || now.size() % 2 || was.size() != now.size() || (was + now).find_first_not_of("0123456789abcdef") != string::npos || !inside(from, n)) cout << "ERR write_format_or_range\n";
            else if (string is = to_hex(o.read(from, n)); is != was) cout << "ERR stale_expected current=" << is << "\n";
            else { for (size_t i = 0; i < n; ++i) o.write(from + i, static_cast<u8>(stoul(now.substr(2 * i, 2), nullptr, 16))); string back = to_hex(o.read(from, n)); o.sums(); cout << "WROTE " << back << "\n"; }
        }
        else if (cmd == "MAPS") { // the tables of the app, address and length in bytes: FRAME then tells which of them the program reads
            o.tables.clear(); string a; unsigned n = 0; while (s >> a >> n) { unsigned long from = strtoul(a.c_str(), nullptr, 16); if (!inside(from, n)) { o.tables.clear(); break; } o.tables.push_back({static_cast<unsigned>(from), n}); }
            cout << (o.tables.empty() ? "SET_ERR maps\n" : "SET_OK maps=" + to_string(o.tables.size()) + "\n");
        }
        else if (cmd == "PEEK") { string a; unsigned n = 1; s >> a >> n; unsigned from = static_cast<unsigned>(strtoul(a.c_str(), nullptr, 16)); vector<u8> v; for (unsigned i = 0; i < min(n, 1024u); ++i) v.push_back(o.box->peek8(from + i)); cout << "RAM " << (from < 0xD800 || from + n > 0x10000 ? string("range") : to_hex(v)) << "\n"; }
        else if (cmd == "RESET") { o.box->reset(); cout << "RESET ok\n"; }
        else if (cmd == "ROM_READS") { // test ground truth: calibration bytes read since the last call, hex ranges
            auto& r = o.read_; unsigned end = o.late ? 0x8000 : o.calTo - o.calFrom; cout << "ROM_READS" << hex;
            for (unsigned i = 0; i < end;) { if (!r[i]) { ++i; continue; } unsigned from = i; while (i < end && r[i]) ++i; cout << " " << ((from + 0x10000) ^ 0x4000) << "-" << ((i - 1 + 0x10000) ^ 0x4000); }
            cout << dec << "\n"; fill(r.begin(), r.end(), u8{0});
        }
        else if (cmd == "DS2") { // one question of the workshop tester: the body in hex, ms to wait before it and for the answer. The program lets a tester in below 2000 rpm; after that it answers at any speed, until nobody has asked for 20 s or more
            string h; int pause = 20, within = 1500; s >> h; if (!(s >> pause) || pause < 0 || pause > 1000) pause = 20; if (!(s >> within) || within < 5 || within > 5000) within = 1500; vector<u8> b; for (size_t i = 0; i + 1 < h.size(); i += 2) b.push_back(static_cast<u8>(stoul(h.substr(i, 2), nullptr, 16)));
            cout << "DS2 " << (b.empty() || b.size() > 250 ? string("format") : to_hex(o.ask(b, static_cast<u64>(pause) * Owner::Ms, static_cast<u64>(within) * Owner::Ms))) << "\n";
        }
        else if (cmd == "LINE") { // the speed of the line now; "LINE stray n wait": after so many ms a tester asks a question of n bytes at 9600, which the ECU at its higher speed hears as bytes without a stop bit
            string what; int n = 1, pause = 0; s >> what >> n >> pause; if (what == "stray") { o.upto(o.box->cycles() + static_cast<u64>(clamp(pause, 0, 1000)) * Owner::Ms); for (int i = 0; i < clamp(n, 1, 250); ++i) { o.line0->receive(*o.box, 0, true); o.upto(o.box->cycles() + 13750); } }
            cout << "LINE baud=" << 12000000 / 32 / ((o.box->sfr_get(0xFEB4) & 0x1FFF) + 1) << "\n";
        }
        else if (cmd == "WHY") { // WHY 1 table...: the steps of the calculation come in the "why" field of every frame; the tables by their places in the calibration
            int v = 0; s >> v; bool known = o.why.find(o); o.why.on = v && known; o.why.tables.clear(); unsigned t; s >> hex; while (s >> t) o.why.tables.push_back(t); sort(o.why.tables.begin(), o.why.tables.end()); o.why.told.clear(); o.why.now.clear();
            cout << (known ? "SET_OK why=" : "ERR why_program=") << v << "\n";
        }
        else if (cmd == "SET_MAF_CURVE") { // 256 words of the meter that stands in the engine, 64 to a kg/h
            string h; s >> h; vector<pair<double, double>> v; for (size_t i = 0; i + 3 < h.size(); i += 4) v.push_back({strtoul(h.substr(i, 4).c_str(), nullptr, 16) / 64.0, 4.0 * v.size()}); if (v.size() == 256) o.airCurve = v; cout << (v.size() == 256 ? "SET_OK curve\n" : "SET_ERR curve\n");
        }
        else if (cmd == "BYE" || cmd == "OFF") { cout << "BYE\n"; break; }
        else if (!plant_command(cmd, s, p, [&](double litres) { o.engine(clamp_d(litres, 1.9, 3.2)); })) cout << "ERR unknown_cmd=" << cmd << "\n";
        cout << flush;
    }
    return 0;
}
} // namespace
