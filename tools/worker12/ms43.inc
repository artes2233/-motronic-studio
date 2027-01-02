// Siemens MS42 (M52TU) and MS43 (M54) on the table: the factory program runs on openc166 as a C167 with its ignition on and the engine standing, and answers the workshop
// tester on its line. There is no engine here yet: the inputs are what an unconnected box reads, so the program stores the faults of the sensors it misses.
// The board, as far as the programs need it to come up and to answer (read in 0110C6, 0110AD, 430037, 430055 and 430056 on this bench):
//   C167 at 24 MHz (ASC0 then runs at 9600 with S0BG 4D, the DS2 speed); flash 512 KB on CS0; RAM on the other chip selects; MS42 with the 2 KB XRAM at E000 of the C167CR
//   ASC0 on P3.10/P3.11 is the diagnostic line: DS2, 8 data bits, even parity, address 12 (the DME)
namespace f43 {
using namespace oc166::sim;

// The monitoring processor of the MS43 (and MS42) board, as the program expects it: the master of an SPI link on which the C167 is the slave. The C167 selects it with bit 6 of the latch at 080000
// (active low), has 9 bytes ready for it and takes 9 back: 8 bytes and their XOR. The states are the first byte: 12 hello, CF acknowledgement, AD running. Running, the monitor asks the
// C167 one of 40 questions in byte 1, one after the other; every 8 frames bits 1-5 of byte 2 turn over; once in 31 frames byte 3 is not 0; byte 4 is its own reading of pedal sensor 2.
// What the checks want was read in the program 430055 (the handler at 0D88D8), with the description of github.com/dader34/ms43-emu (docs/status.md) as the guide; no code of it is here.
// The chip-select latch of the MS42/MS43 board at 080000 (CS3): a byte the program writes with the selects of its SPI devices, bit 6 the monitoring processor (low), bit 7 the
// EEPROM (high), bits 0-2 the address of the sensor multiplexers. The board's parts watch it when it changes.
class Latch final : public Device {
public:
    std::string name() const override { return "latch"; }
    std::uint8_t read8(Addr a) override { return a & 1 ? 0xFF : v; }
    void write8(Addr a, std::uint8_t x) override { if (a & 1) return; std::uint8_t was = v; v = x; if (was != x && changed) changed(was, x); }
    std::uint8_t peek8(Addr a) override { return read8(a); }
    void poke8(Addr a, std::uint8_t x) override { if (!(a & 1)) v = x; }
    std::uint8_t v = 0xFF;
    std::function<void(std::uint8_t was, std::uint8_t now)> changed;
};

// The serial EEPROM 93C86 in its 16-bit organisation (1024 words), on the SSC as Microwire: while its select is high it takes a start bit, a 2-bit code and a 10-bit address,
// then gives or takes 16 data bits; a dummy 0 comes with the last address bit of a read, and a read runs on through the next words. Writes need EWEN first. DO reads 1 when idle (ready).
struct Eeprom93c86 {
    std::array<std::uint16_t, 1024> words{}; bool enabled = false; std::uint64_t writes = 0, reads = 0;
    int phase = 0, n = 0; std::uint32_t got = 0; std::uint16_t addr = 0, data = 0; int out = -1; // phase 0 wait start, 1 code+addr, 2 reading, 3 write data
    Eeprom93c86() { words.fill(0xFFFF); }
    void deselect() { phase = 0; n = 0; got = 0; out = -1; }
    int bit(int in) { // one clock: the bit from the C167 in, the bit to it out
        int o = 1;
        if (phase == 2) { o = out; next_out(); return o; }
        if (phase == 0) { if (in) { phase = 1; n = 0; got = 0; } return 1; }
        if (phase == 1) {
            got = got << 1 | static_cast<std::uint32_t>(in); if (++n < 12) return 1;
            int code = static_cast<int>(got >> 10); addr = static_cast<std::uint16_t>(got & 0x3FF);
            if (code == 2) { ++reads; phase = 2; data = words[addr]; cnt = 16; next_out(); return 0; } // the dummy 0 comes with the last address bit, the data from the next clock
            if (code == 1 || (code == 0 && (addr >> 8) == 1)) { phase = 3; n = 0; got = 0; wall = code == 0; return 1; }
            if (code == 3) { if (enabled) { words[addr] = 0xFFFF; ++writes; } phase = 0; return 1; }
            int sub = addr >> 8; if (sub == 3) enabled = true; else if (sub == 0) enabled = false; else if (sub == 2 && enabled) { words.fill(0xFFFF); ++writes; }
            phase = 0; return 1;
        }
        if (phase == 3) {
            got = got << 1 | static_cast<std::uint32_t>(in); if (++n < 16) return 1;
            if (enabled) { if (wall) words.fill(static_cast<std::uint16_t>(got)); else words[addr] = static_cast<std::uint16_t>(got); ++writes; }
            phase = 0; return 1;
        }
        return o;
    }
    std::uint16_t word(std::uint16_t in, int bits) { std::uint16_t r = 0; for (int i = bits - 1; i >= 0; --i) r = static_cast<std::uint16_t>(r << 1 | bit((in >> i) & 1)); return r; }
private:
    int cnt = 0; bool wall = false;
    void next_out() { if (cnt > 0) { out = (data >> (cnt - 1)) & 1; --cnt; if (cnt == 0) { addr = (addr + 1) & 0x3FF; data = words[addr]; cnt = 16; } } }
};

// The electronic throttle: a DC motor on an H-bridge, its drive the duty of PWM channel 2 with P6.5 giving the direction (drive = PW2 / (PP2 + 1) - P6.5, the reading of
// github.com/dader34/ms43-emu, checked in 430055), against the springs that hold the plate at its limp-home point. Two sensors: 1 rises from 068 and 2 falls from 39C,
// about 0.1 degree a count. The numbers of the plate are plausible ones, not measured; the program closes the loop around them itself.
struct Throttle {
    double deg = 4.9, vel = 0, drive = 0; static constexpr double Limp = 4.9, Top = 85, PerCount = 14 * 0.0073;
    void step(Machine& m, Pwm& pwm, double dt) {
        const double pp = m.sfr_get(0xF03C) + 1.0, pw = pwm.shadow(2), on = (m.sfr_get(0xFF30) & 0x0004) != 0; // PWMCON0 PTR2: channel 2 runs
        drive = on ? pw / pp - ((m.sfr_get(0xFFCC) >> 5) & 1) : 0;
        // a geared motor: its speed follows the drive (back-EMF), the springs pull the plate back to limp-home; full drive holds it about 100 degrees from there
        const double vmax = 1200, spring = 12;
        for (int i = 0; i < 10; ++i) {
            const double h = dt / 10; vel = vmax * drive - spring * (deg - Limp); deg += vel * h;
            if (deg < 0) { deg = 0; vel = 0; } else if (deg > Top) { deg = Top; vel = 0; }
        }
    }
    u16 sensor1() const { return static_cast<u16>(std::clamp(0x68 + deg / PerCount, 0.0, 1023.0)); }
    u16 sensor2() const { return static_cast<u16>(std::clamp(0x39C - deg / PerCount, 0.0, 1023.0)); }
};

// The sensors of the board as counts of the A/D converter. The two temperatures are NTCs behind multiplexer A on channel 13 (slot 1 intake air, slot 3 coolant, slots 0 and 2 get
// the coolant too), the address of the slot in bits 0-2 of the latch; the curves are what 430055 itself makes of the counts (swept on this bench: the DS2 status block gives the
// temperature as 0.75 x - 48). The pedal has two sensors: 1 on channel 10, 2 on channel 6 at about half the voltage, scaled in the program as (count - 0A7) x 4822H / 256 and
// (count - 065) x 9044H / 256, 100 % being FFFF.
struct Sensors43 {
    double coolant = 20, air = 20, pedal = 0;
    static double counts(const double (&t)[15], double c) { // t: degrees for counts 040, 080, ... 3C0, falling
        if (c >= t[0]) return 0x40; if (c <= t[14]) return 0x3C0;
        for (int i = 0; i < 14; ++i) if (c <= t[i] && c >= t[i + 1]) return 0x40 * (i + 1) + 0x40 * (t[i] - c) / (t[i] - t[i + 1]);
        return 0x200;
    }
    u16 cool() const { static const double t[15] = {138.8, 109.5, 93.0, 81.0, 71.2, 63.8, 56.2, 49.5, 42.8, 36.0, 29.2, 22.5, 14.2, 4.5, -9.8}; return static_cast<u16>(counts(t, coolant)); }
    u16 iat() const { static const double t[15] = {126.0, 99.0, 83.2, 72.0, 63.0, 54.8, 48.0, 42.0, 35.2, 29.2, 22.5, 15.0, 8.2, -1.5, -16.5}; return static_cast<u16>(counts(t, air)); }
    u16 pedal1() const { return static_cast<u16>(std::clamp(0xA7 + pedal / 100 * 65535 * 256 / 0x4822, 0.0, 1023.0)); }
    u16 pedal2() const { return static_cast<u16>(std::clamp(0x65 + pedal / 100 * 65535 * 256 / 0x9044, 0.0, 1023.0)); }
};

struct Monitor {
    u8 state = 0x12, q = 0, bits = 0; bool inframe = false; int left = 0; u64 next = 0; u8 out[9]{}; u64 frames = 0;
    static constexpr u64 Gap = 480; // cycles between the bytes, 20 us: time for the PEC of the C167
    void make(Machine& m) {
        u8 c = m.peek8(0xE01C), e20 = m.peek8(0xE020);
        for (u8& b : out) b = 0;
        if (state == 0x12) { out[0] = 0x12; out[2] = 0x32; }
        else if (state == 0xCF) { out[0] = 0xCF; out[4] = m.peek8(0xE013); }
        else {
            out[0] = 0xAD; q = m.peek8(0xE01E); if (q > 0x27) q = 0; out[1] = q;
            if (e20 == 7) bits ^= 0x3E; out[2] = bits;
            out[3] = c == 28 ? 1 : 0;
            out[4] = m.peek8(0xE013);
        }
        u8 x = 0; for (int i = 0; i < 8; ++i) x ^= out[i]; out[8] = x;
    }
    /// <summary>Called often: a frame starts when the C167 selects the monitor and runs its bytes out with the time between them.</summary>
    void tick(Machine& m, Ssc& ssc) {
        bool sel = !(m.peek8(0x080000) & 0x40);
        if (!inframe) { if (!sel) return; make(m); inframe = true; left = 9; next = m.cycles() + Gap; return; }
        if (m.cycles() < next) return;
        if (left > 0) {
            auto r = ssc.slave_transfer(m, out[9 - left]); if (!r) { inframe = false; return; }
            got[9 - left] = static_cast<u8>(*r); --left; next = m.cycles() + Gap; return;
        }
        if (sel) return; // wait for the C167 to let go
        inframe = false; ++frames;
        u8 x = 0; for (int i = 0; i < 8; ++i) x ^= got[i];
        if (x == got[8]) state = got[0] == 0x12 ? 0xCF : got[0] == 0xCF || got[0] == 0xAD ? 0xAD : 0x12; // the C167 moves on after each state it has had answered
    }
    u8 got[9]{};
};


struct Owner {
    unique_ptr<Machine> box; Asc0* line = nullptr; Ssc* spi = nullptr; Monitor mon; shared_ptr<Latch> latch; Eeprom93c86 ee; Throttle plate; Sensors43 in; Adc* adc = nullptr; Pwm* pwm = nullptr; u64 plate_at = 0, asked = 0; bool booted = false; vector<u8> shown; bool ms42 = false;
    static constexpr u64 Ms = 24000, Slot = 40 * Ms; // cycles
    void init(const string& path) {
        auto img = load_file(path, 0x80000);
        ms42 = string(img.begin(), img.end()).find("0110") != string::npos && string(img.begin(), img.end()).find("4300") == string::npos;
        Board b; b.name = ms42 ? "MS42" : "MS43"; b.cpu = oc166::isa::Cpu::C167; b.clock_hz = 24'000'000; b.interrupts = c167_interrupts(); add_c167_peripherals(b, false);
        b.chip_selects[0] = make_shared<Rom>("flash", img, 0x7FFFF);
        // the MS43 sizes its RAM at start-up: it opens a 128 KB window at 040000 and writes to its upper half, so a smaller RAM would mirror those writes over its variables
        for (int i = 1; i < 5; ++i) b.chip_selects[static_cast<size_t>(i)] = make_shared<Ram>("cs" + to_string(i), 0x20000, 0x1FFFF);
        if (!ms42) { latch = make_shared<Latch>(); b.chip_selects[3] = latch; latch->changed = [this](u8 was, u8 now) { if ((was & 0x80) && !(now & 0x80)) ee.deselect(); if ((was ^ now) & 7) mux(); }; }
        if (ms42) { Region r; r.start = 0xE000; r.size = 0x800; r.xpercon_bit = Region::kXpenOnly; r.device = make_shared<Ram>("xram", 0x800, 0x7FF); b.internal.push_back(r); }
        box = make_unique<Machine>(move(b)); line = box->find_device<Asc0>(); spi = box->find_device<Ssc>(); adc = box->find_device<Adc>(); pwm = box->find_device<Pwm>();
        if (!ms42) { // the EEPROM answers while its select (latch bit 7) is high; its ready line P3.8 stays high, as after a finished write
            spi->reply = [this](u16 sent, u16) -> u16 { return latch->v & 0x80 ? ee.word(sent, 16) : u16{0xFFFF}; };
            auto* ports = box->find_device<Ports>(); ports->set_input(*box, ports->find("P3"), 0x0100, 0x0100);
        }
        box->reset(Machine::ResetKind::PowerOn); feed();
    }
    void upto(u64 end) {
        while (box->cycles() < end) {
            box->run_until(box->instructions() + (mon.inframe ? 100 : 2000)); if (ms42) continue;
            mon.tick(*box, *spi);
            if (box->cycles() - plate_at >= 12000) { plate.step(*box, *pwm, static_cast<double>(box->cycles() - plate_at) / 24e6); plate_at = box->cycles(); adc->set_input(12, plate.sensor1()); adc->set_input(11, plate.sensor2()); }
        }
    }
    void mux() { const int a = latch->v & 7; adc->set_input(13, a == 1 ? in.iat() : in.cool()); }
    void feed() { if (ms42) return; adc->set_input(10, in.pedal1()); adc->set_input(6, in.pedal2()); adc->set_input(12, plate.sensor1()); adc->set_input(11, plate.sensor2()); mux(); }
    void boot() { if (!booted) { booted = true; upto(2500 * Ms); } } // the program tests its RAM and comes up in about two seconds
    /// <summary>One question of the tester and the answer, as far as it came within the time.</summary>
    vector<u8> ask(vector<u8> body, u64 within) {
        body.insert(body.begin(), {u8{0x12}, static_cast<u8>(body.size() + 3)}); u8 x = 0; for (u8 c : body) x ^= c; body.push_back(x); line->take_output(); // address and length first, the XOR of all last
        for (u8 c : body) { line->receive(*box, c); upto(box->cycles() + Ms * 11 / 10); } // a byte at 9600 takes 1.15 ms
        vector<u8> got; u64 end = box->cycles() + within, quiet = 0;
        while (box->cycles() < end) {
            upto(box->cycles() + Ms); auto o = line->take_output();
            if (o.empty()) { if (!got.empty() && ++quiet > 20) break; continue; }
            quiet = 0; got.insert(got.end(), o.begin(), o.end());
            if (got.size() >= 2 && got.size() >= got[1]) break; // the second byte is the length of the whole answer
        }
        return got;
    }
    void frame() {
        // what the program itself reports, from its DS2 status block 0B 03 (the same places in 430037 and 430055): pedal bytes 3-4 and throttle 5-6 of FFFF, intake air 9 and coolant 10
        // as 0.75 x - 48. It is asked once a second, as a tester would, so the values lag by up to that.
        if (!ms42 && (shown.empty() || box->cycles() >= asked + 1000 * Ms)) { auto g = ask({0x0B, 0x03}, 300 * Ms); asked = box->cycles(); if (g.size() >= 17 && g[2] == 0xA0) shown.assign(g.begin() + 3, g.end() - 1); }
        auto at = [&](size_t i) { return i < shown.size() ? shown[i] : u8{0}; };
        const bool own = shown.size() >= 11; const double ect = own ? at(10) * 0.75 - 48 : in.coolant, iat = own ? at(9) * 0.75 - 48 : in.air;
        const double ped = own ? (at(3) << 8 | at(4)) * 100.0 / 65535 : 0, tps = own ? (at(5) << 8 | at(6)) * 100.0 / 65535 : 0;
        cout << fixed << setprecision(2) << "FRAME idx=0 t=" << box->cycles() / 2 << " rpm=0.00 tps=" << tps << " ect=" << ect << " iat=" << iat << " pedal=" << ped << " vbatt=12.00 ecu_rpm=0 ecu_fuel_word=0 resets="
             << (ms42 ? 0 : int(box->peek8(0xE7EA))) << " monitor=" << (ms42 ? 0 : int(box->peek8(0xE027))) << " plate=" << plate.deg<< " plate_drive=" << plate.drive << "\n";
    }
};

static int run(const string& path) {
    auto keep = make_unique<Owner>(); Owner& o = *keep; o.init(path);
    string text;
    while (getline(cin, text)) {
        istringstream s(text); string cmd; if (!(s >> cmd)) continue;
        if (cmd == "SET_COOLANT" || cmd == "SET_AIR" || cmd == "SET_PEDAL") { // before the first slot they are what the program finds at switch-on
            double v = 0; s >> v; (cmd == "SET_COOLANT" ? o.in.coolant : cmd == "SET_AIR" ? o.in.air : o.in.pedal) = cmd == "SET_PEDAL" ? clamp(v, 0.0, 100.0) : clamp(v, -40.0, 140.0); o.feed(); cout << "SET_OK\n" << flush; continue;
        }
        if (cmd != "BYE" && cmd != "OFF") o.boot();
        if (cmd == "SLOT" || cmd == "RUN_SLOTS") { int n = 1; s >> n; o.upto(o.box->cycles() + Owner::Slot * static_cast<u64>(clamp(n, 1, 500))); o.frame(); }
        else if (cmd == "DS2") { // one question, as on MS41: the body in hex, without the address, the length and the sum; then ms to wait for the answer
            string h; int within = 1500; s >> h; if (!(s >> within) || within < 5 || within > 5000) within = 1500; vector<u8> b; for (size_t i = 0; i + 1 < h.size(); i += 2) b.push_back(static_cast<u8>(stoul(h.substr(i, 2), nullptr, 16)));
            cout << "DS2 " << (b.empty() || b.size() > 250 ? string("format") : to_hex(o.ask(b, static_cast<u64>(within) * Owner::Ms))) << "\n";
        }
        else if (cmd == "PEEK") { string a; unsigned n = 1; s >> a >> n; unsigned from = static_cast<unsigned>(strtoul(a.c_str(), nullptr, 16)); vector<u8> v; for (unsigned i = 0; i < min(n, 1024u); ++i) v.push_back(o.box->peek8(from + i)); cout << "RAM " << to_hex(v) << "\n"; }
        else if (cmd == "BYE" || cmd == "OFF") { cout << "BYE\n"; break; }
        else cout << "ERR unknown_cmd=" << cmd << "\n";
        cout << flush;
    }
    return 0;
}
} // namespace f43
