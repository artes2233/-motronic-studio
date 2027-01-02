// «Расчёт ЭБУ» for Motronic 1.3 and 1.7: what the program has in its registers where a step of the injection or of the spark is ready. Only looks, no byte of the box changes.
// The mask of the processor is the same in every box: its routine at 0400 reads a table by its number, the caller names it by the place its axes begin.
// The program of the file differs from box to box, so its places are found by the bytes of the instructions around them, the same in all forty programs of the archive.
// A note carries the running value after a step, studio/app/Core/WhyM17.cs takes the differences. Read on the bench in 0261200175 and 0261200950:
//   injection, in counts of 2 us: b load (air per turn, smoothed) and the mixture word 57:58 it is multiplied by, x after that, a after the acceleration, l after the addition of the
//     oxygen sensor 5E, o after the addition of the CO screw 60, n after the shortest time, g before the opening time of the injectors, 5 times 6C
//   mixture word: w learnt addition with the oxygen sensor (08 + 0A), learnt factor; v the product of the tables (0B:0C, exponent 0D); W the word
//   product of the tables: m one factor (number in, number out, as mantissa and exponent), with the tables read for it
//   spark, raw 0.75 degrees a step, more is later: Z start, T one table taken off (its value, the sum before, its zero), G the wanted spark 56; S where 50 is written: 51, the retard
//     after a jump of the air 7C, the spark before the limits (register B) and after them
struct Why17 {
    vector<char> tag = vector<char>(0x10000);
    bool on = false, known = false;
    struct Read { unsigned header = 0, value = 0; vector<unsigned> cells; };
    vector<Read> open;                  // the routine at 0400, nested when an interrupt comes in between
    std::map<unsigned, string> told;    // what was written of every table last time
    std::map<unsigned, string> now;     // of this slot
    struct Seen { u64 n; unsigned header, value; }; vector<Seen> since; u64 reads = 0, fuelFrom = 0, sparkFrom = 0; // the last tables read, with the value each gave; the product and the spark each take those since their last step
    unsigned lo = 0, hi = 0;            // the calibration
    bool pending = false; long inMant = 0; int inExp = 0;
    string notes;

    static bool at(const vector<u8>& m, unsigned a, initializer_list<int> b) { unsigned i = 0; for (int x : b) { if (x >= 0 && m[a + i] != x) return false; ++i; } return true; }
    static int findIn(const vector<u8>& m, unsigned from, unsigned to, initializer_list<int> b) { int hit = -1; for (unsigned a = from; a + b.size() <= to; ++a) if (at(m, a, b)) { if (hit >= 0) return -2; hit = static_cast<int>(a); } return hit; }
    /// After the image is loaded. A place that is not found once and only once makes the whole program unknown.
    bool find(const vector<u8>& m, unsigned start, unsigned end) {
        fill(tag.begin(), tag.end(), char{0}); lo = start; hi = end; known = false;
        auto one = [&](initializer_list<int> b, int by, char t) { int a = findIn(m, 0x2000, 0x8000, b); if (a < 0) return false; tag[static_cast<unsigned>(a + by)] = t; return true; };
        bool ok = one({0xA9, 0x57, 0xE5, 0x58, 0x12, 0x05, 0x62, 0xE5, 0x59, 0x12, 0x05, 0xC8}, 4, 'b') && one({0xA9, 0x57, 0xE5, 0x58, 0x12, 0x05, 0x62, 0xE5, 0x59, 0x12, 0x05, 0xC8}, 12, 'x')
            && one({0x12, 0x05, 0x4E, 0x74, 0x02, 0x12, 0x05, 0xC8, 0xD0, 0x83, 0xD0, 0x82, 0xA7, 0x2E}, 12, 'a') && one({0x20, 0x41, -1, 0x75, 0xF0, 0x05, 0xE5, 0x60}, 0, 'l')
            && one({0x93, 0x75, 0xF0, 0x19, 0xA4, 0xFD, 0x9E}, -2, 'o') && one({0xED, 0xFE, 0xAF, 0xF0, 0xD2, 0x29}, 4, 'n') && one({0x74, 0x05, 0x85, 0x6C, 0xF0, 0xA4, 0x2E, 0xF4, 0xF5, 0x5C}, 0, 'g')
            && one({0x60, 0x0F, 0x24, 0x80, 0x50, 0x02, 0x13, 0x0C, 0x12, 0x05, 0x4E, 0xEC, 0x04, 0x12, 0x05, 0xC8, 0xFC}, 0, 'p') && one({0x60, 0x0F, 0x24, 0x80, 0x50, 0x02, 0x13, 0x0C, 0x12, 0x05, 0x4E}, 8, 'q')
            && one({0x60, 0x0F, 0x24, 0x80, 0x50, 0x02, 0x13, 0x0C, 0x12, 0x05, 0x4E, 0xEC, 0x04, 0x12, 0x05, 0xC8, 0xFC}, 16, 'm')
            && one({0x74, 0x00, 0x93, 0xFD, 0x7A, 0x00, 0x12, 0x04, 0x00}, 4, 'Z') && one({0xCD, 0xC3, 0x9D, 0x40, 0x08, 0x24}, 0, 'T') && one({0xB5, 0x50, 0x00, 0x50, 0x02, 0xF5, 0x50}, 5, 'S');
        // the two places where the wanted spark is kept
        for (unsigned a = 0x2000; ok && a + 2 < 0x8000; ++a) if ((a < lo || a >= hi) && m[a] == 0xF5 && m[a + 1] == 0x56) tag[a] = 'G';
        // the mixture word: in the program of the file, or the routine of the mask
        int pre = findIn(m, 0x2000, 0x8000, {0x74, 0x1A, 0x93, 0xF4, 0x04, 0x25, 0x08, 0x25, 0x0A, 0xFF, 0xAE, 0x09});
        if (pre == -1) pre = findIn(m, 0, 0x2000, {0x74, 0x1A, 0x93, 0xF4, 0x04, 0x25, 0x08, 0x25, 0x0A, 0xFF, 0xAE, 0x09});
        if (ok && pre >= 0) {
            int w1 = findIn(m, static_cast<unsigned>(pre), static_cast<unsigned>(pre) + 0x40, {0x12, 0x05, 0x4E}), w2 = findIn(m, static_cast<unsigned>(pre), static_cast<unsigned>(pre) + 0x48, {0x12, 0x05, 0x62}),
                w4 = findIn(m, static_cast<unsigned>(pre), static_cast<unsigned>(pre) + 0x50, {0x8F, 0x57, 0x8E, 0x58, 0x85, 0x0D, 0x59});
            if (w1 > 0 && w2 > 0 && w4 > 0) { tag[static_cast<unsigned>(w1)] = 'w'; tag[static_cast<unsigned>(w2)] = 'v'; tag[static_cast<unsigned>(w4)] = 'W'; } else ok = false;
        } else ok = false;
        known = ok && m[0x0400] == 0xC0 && m[0x042F] == 0x40 && m[0x045F] == 0xC2; return known;
    }
    void put(char t, initializer_list<long> v, u64* from = nullptr) {
        notes += t; bool first = true; for (long x : v) { notes += first ? "" : ","; notes += to_string(x); first = false; }
        if (from) { for (auto& r : since) if (r.n > *from) notes += "|" + to_string(r.header) + "," + to_string(r.value); *from = reads; }
        notes += ";";
    }
    /// Before every instruction.
    template <class C> void look(C& c, u64 ms) {
        const unsigned p = c.pc;
        if (p == 0x0400) { open.push_back({}); return; }
        if (!open.empty()) {
            if (p == 0x042F) open.back().header = c.dptr();
            else if (c.code[p] == 0x93) { unsigned a = (c.sfr[C::ACC] + c.dptr()) & 0xFFFF; if (open.back().header && a >= lo && a < hi) open.back().cells.push_back(a); }
            else if (p == 0x045F) {
                Read r = open.back(); open.pop_back();
                if (r.header >= lo && r.header < hi) {
                    string s = to_string(r.header) + "," + to_string(c.sfr[C::ACC]); for (unsigned a : r.cells) s += "," + to_string(a);
                    now[r.header] = s; if (since.size() > 47) since.erase(since.begin()); since.push_back({++reads, r.header, c.sfr[C::ACC]});
                }
            }
        }
        const char t = tag[p]; if (!t) return;
        auto rr = [&](int n) { return static_cast<long>(c.rn(n)); }; auto b = [&](unsigned a) { return static_cast<long>(c.ram[a]); };
        long r76 = rr(7) << 8 | rr(6), acc = c.sfr[C::ACC];
        switch (t) {
        case 'b': put('b', {r76, rr(1) << 8 | acc, b(0x28) >> 1 & 1}); break;
        case 'x': case 'a': case 'n': put(t, {r76}); break;
        case 'l': put('l', {r76, b(0x5E), b(0x2A) >> 1 & 1}); break;
        case 'o': put('o', {r76, b(0x60)}); break;
        case 'g': put('g', {r76, b(0x6C), b(0x28) >> 1 & 1, static_cast<long>(ms)}); break;
        case 'w': put('w', {r76, acc, b(0x08), b(0x09), b(0x0A)}); break;
        case 'v': put('v', {rr(1) << 8 | acc, b(0x0D)}); break;
        case 'W': put('W', {r76, b(0x0D)}); break;
        // one factor of the product: in at 'p' when the table is an addition to one, else at 'q'; out when the exponent is put back
        case 'p': if (acc) { pending = true; inMant = r76; inExp = c.rn(4); } break;
        case 'q': if (!pending) { inMant = r76; inExp = c.rn(4); } pending = false; break;
        case 'm': put('m', {inMant, inExp, r76, acc}, &fuelFrom); break;
        case 'Z': sparkFrom = reads; put('Z', {rr(5)}); break;
        case 'T': put('T', {acc, rr(5), c.code[p + 6]}, &sparkFrom); break;
        case 'G': put('G', {acc}, &sparkFrom); break;
        case 'S': put('S', {b(0x51), b(0x7C), static_cast<long>(c.sfr[C::B]), acc}); break;
        }
    }
    /// For the frame: the tables read at another place or to another value than the time before, u for the others read again, then the notes; z when the fuel is cut.
    string take(bool cut) {
        string s; for (auto& [h, v] : now) if (auto& old = told[h]; old != v) { old = v; s += "t" + v + ";"; } else s += "u" + to_string(h) + ";"; now.clear();
        s += notes; notes.clear(); if (cut) s += "z;"; return s;
    }
};
