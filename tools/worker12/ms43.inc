// Siemens MS42 (M52TU) and MS43 (M54) on the table: the factory program runs on openc166 as a C167 with its ignition on and the engine standing, and answers the workshop
// tester on its line. There is no engine here yet: the inputs are what an unconnected box reads, so the program stores the faults of the sensors it misses.
// The board, as far as the programs need it to come up and to answer (read in 0110C6, 0110AD, 430037, 430055 and 430056 on this bench):
//   C167 at 24 MHz (ASC0 then runs at 9600 with S0BG 4D, the DS2 speed); flash 512 KB on CS0; RAM on the other chip selects; MS42 with the 2 KB XRAM at E000 of the C167CR
//   ASC0 on P3.10/P3.11 is the diagnostic line: DS2, 8 data bits, even parity, address 12 (the DME)
namespace f43 {
using namespace oc166::sim;

struct Owner {
    unique_ptr<Machine> box; Asc0* line = nullptr; bool ms42 = false;
    static constexpr u64 Ms = 24000, Slot = 40 * Ms; // cycles
    void init(const string& path) {
        auto img = load_file(path, 0x80000);
        ms42 = string(img.begin(), img.end()).find("0110") != string::npos && string(img.begin(), img.end()).find("4300") == string::npos;
        Board b; b.name = ms42 ? "MS42" : "MS43"; b.cpu = oc166::isa::Cpu::C167; b.clock_hz = 24'000'000; b.interrupts = c167_interrupts(); add_c167_peripherals(b, false);
        b.chip_selects[0] = make_shared<Rom>("flash", img, 0x7FFFF);
        for (int i = 1; i < 5; ++i) b.chip_selects[static_cast<size_t>(i)] = make_shared<Ram>("cs" + to_string(i), 0x10000, 0xFFFF);
        if (ms42) { Region r; r.start = 0xE000; r.size = 0x800; r.xpercon_bit = Region::kXpenOnly; r.device = make_shared<Ram>("xram", 0x800, 0x7FF); b.internal.push_back(r); }
        box = make_unique<Machine>(move(b)); line = box->find_device<Asc0>(); box->reset(Machine::ResetKind::PowerOn);
    }
    void upto(u64 end) { while (box->cycles() < end) box->run_until(box->instructions() + 20000); }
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
        cout << fixed << setprecision(2) << "FRAME idx=0 t=" << box->cycles() / 2 << " rpm=0.00 tps=0.00 ect=20.00 vbatt=12.00 ecu_rpm=0 ecu_fuel_word=0 resets=0\n";
    }
};

static int run(const string& path) {
    auto keep = make_unique<Owner>(); Owner& o = *keep; o.init(path);
    o.upto(2500 * Owner::Ms); // the program tests its RAM and comes up in about two seconds
    string text;
    while (getline(cin, text)) {
        istringstream s(text); string cmd; if (!(s >> cmd)) continue;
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
