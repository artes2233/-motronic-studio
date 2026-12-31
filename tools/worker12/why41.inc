// «Расчёт ЭБУ» for Siemens MS41: what the program has in its registers at the places of its code where a step of the spark or of the injection is ready. Only looks, no byte of the box changes.
// The places were read in 1429861 and found again in MS41.3 by laying the code of the two side by side; each is checked by its first byte. studio/app/Core/WhyMs41.cs puts the notes together.
//   1-9 injection of the first bank (255A6-258D0): the sum of the two tables, the factor of the oxygen sensor, what was learnt, the enrichments, the shift after a cut, the shortest time, the opening time; 20 the start
//   50-72 spark (31940-31F9A): the base, seventeen things that may be added, the wanted spark, the smoothed one, the one that is given out
//   90, 91 the routines that read a table: which one, at which row and column. Only the tables named in the command WHY are told
struct Why41 {
    struct Mark { u8 code; u32 bmw, shinde; u8 op; };
    static constexpr Mark Marks[] = {
        {1, 0x255A6, 0x272A8, 0xF2}, {2, 0x255B2, 0x272B4, 0xC4}, {3, 0x25690, 0x273A2, 0xF0}, {4, 0x2569A, 0x273AC, 0xF0}, {5, 0x256AA, 0x273BC, 0xF0},
        {6, 0x2578C, 0x274A6, 0xF0}, {7, 0x25798, 0x274B2, 0xF0}, {8, 0x257C4, 0x274DE, 0xF6}, {9, 0x258D0, 0x275EA, 0x9A}, {20, 0x25592, 0x27294, 0xF2},
        {50, 0x31944, 0x3C288, 0xE7}, {51, 0x31960, 0x3C2A4, 0xF0}, {52, 0x3197E, 0x3C2C2, 0xF0}, {53, 0x3198E, 0x3C2D2, 0xF0}, {54, 0x319C2, 0x3C306, 0xF0},
        {55, 0x319EE, 0x3C332, 0xF0}, {56, 0x31A32, 0x3C376, 0xF0}, {57, 0x31B24, 0x3C458, 0xF0}, {58, 0x31B66, 0x3C49A, 0xF0}, {59, 0x31BE2, 0x3C4FC, 0xF0},
        {60, 0x31C42, 0x3C55C, 0xF0}, {60, 0x31C64, 0x3C57E, 0xF0}, {61, 0x31D44, 0x3C65E, 0xF0}, {62, 0x31D7E, 0x3C698, 0xF0}, {63, 0x31E1C, 0x3C736, 0xF0},
        {64, 0x31E34, 0x3C74E, 0xF0}, {65, 0x31E8E, 0x3C7A8, 0xF0}, {66, 0x31F4A, 0x3C864, 0xF0}, {70, 0x31F9A, 0x3C8B4, 0xF6}, {71, 0x317E4, 0x3C0FE, 0xC2},
        {72, 0x31922, 0x3C266, 0xF6}, {90, 0x2C27A, 0x34A34, 0xC2}, {90, 0x2C296, 0x34A50, 0xC2}, {90, 0x2C3EC, 0x34BA6, 0xC2}, {90, 0x2C3F8, 0x34BB2, 0xC2},
        {91, 0x2C2B0, 0x34A6A, 0xC2}, {91, 0x2C2FE, 0x34AB8, 0xC2}, {91, 0x2C404, 0x34BBE, 0xC2}};
    vector<u8> at = vector<u8>(0x20000); // by pc / 2: the code of the mark there
    bool on = false, bank = false; u8 lastFuel = 0, lastSpark = 0; std::map<unsigned, string> now, told; string fuel, spark, fuelDone, sparkDone; vector<unsigned> tables;

    template <class O> bool find(O& o) {
        fill(at.begin(), at.end(), u8{0});
        for (auto& m : Marks) { u32 a = o.late ? m.shinde : m.bmw; if (o.bus->flash[a ^ 0x4000] != m.op) return false; at[a / 2] = m.code; }
        return true;
    }
    static void add(string& s, initializer_list<long> v) { string n = "n"; for (long x : v) { if (n.size() > 1) n += ","; n += to_string(x); } s += (s.empty() ? "" : ";") + n; }
    template <class O> void see(O& o, u8 code) {
        auto r = [&](int n) { return static_cast<long>(o.box->gpr(n)); }; auto w = [&](unsigned a) { return static_cast<long>(o.w(a)); }; auto b = [&](unsigned a) { return static_cast<long>(o.b(a)); };
        if (code >= 90) {
            unsigned t = static_cast<unsigned>(r(12)); for (auto& c : o.bus->copies) if (t >= c.ram && t < c.ram + c.n) { t = c.at + t - c.ram; break; }
            if (!binary_search(tables.begin(), tables.end(), t)) return;
            unsigned i = o.late ? 0xFAE0 : 0xFB60, row = o.box->peek8(i), col = o.box->peek8(i + 1), cols = o.box->peek8(i + 2), one = o.box->peek8(o.late ? 0xFD64 : 0xFD54) >> 4 & 3; // bits 4 and 5: exactly on a column, on a row
            now[t] = "t" + to_string(t) + "," + to_string(code == 90 ? row : row * cols + col) + "," + to_string(code == 90 ? 0 : cols) + "," + to_string(one); return;
        }
        u8& before = code < 50 ? lastFuel : lastSpark; if (before == code && code != 1 && code != 50) return; before = code; // an interrupt came first and the same place is passed again
        switch (code) {
            case 1: fuel.clear(); bank = true; add(fuel, {1, w(0xECB6), w(0xECC6), w(0xECEA), w(0xECE2), w(0xECEC), w(0xECD6), w(0xECE0), w(0xED16), w(0xFD12), w(0xFD40), w(0xFD26)}); break;
            case 20: fuel.clear(); bank = false; add(fuel, {20, w(0xECCA), b(0xECCC), b(0xECCD), w(0xECBA)}); break;
            case 2: if (bank) add(fuel, {2, r(4)}); break;
            case 3: if (bank) add(fuel, {3, r(4), w(0xED70)}); break;
            case 4: case 5: case 7: if (bank) add(fuel, {code, r(4)}); break;
            case 6: if (bank) add(fuel, {6, r(4), w(0xECB8), (b(0xFADF) || b(0xFADE) ? 1 : 0) + (w(0xFD44) >> 1 & 1) * 2}); break;
            case 8: if (bank) { bank = false; add(fuel, {8, r(8), o.calw(o.late ? 0x156 : 0xDE)}); } break;
            case 9: if (fuel.empty()) break; add(fuel, {9, w(0xF0EA), w(0xFAD2), w(0xFACA), w(0xFD04)}); fuelDone.swap(fuel); fuel.clear(); break;
            case 50: spark.clear(); add(spark, {50, r(8), w(0xFD12), b(0xE97C), b(0xE9E0), w(0xFD2A), w(0xFD18), w(0xFD4C)}); break;
            case 70: if (!spark.empty()) add(spark, {70, r(4) >> 8}); break;
            case 71: if (!spark.empty()) add(spark, {71, r(9)}); break;
            case 72: if (spark.empty()) break; add(spark, {72, r(9), static_cast<long>(o.held(0)), static_cast<long>(o.held(1)), static_cast<long>(o.held(2)), static_cast<long>(o.held(3)), static_cast<long>(o.held(4)), static_cast<long>(o.held(5))}); sparkDone.swap(spark); spark.clear(); break;
            default: if (!spark.empty()) add(spark, {code, r(4)}); break;
        }
    }
    /// For the frame: the last whole calculation of each, before it the cells of the tables that were read at another place than the time before.
    string take() {
        string s; for (auto& [t, v] : now) if (auto& old = told[t]; old != v) { old = v; s += v + ";"; }
        s += fuelDone; if (!fuelDone.empty() && !sparkDone.empty()) s += ";"; s += sparkDone; fuelDone.clear(); sparkDone.clear(); return s.empty() ? "-" : s;
    }
};
