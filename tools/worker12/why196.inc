// Why this spark and this injection, for the 80C196KB programs: the same idea as why.inc. Included by frame196.inc for the six-cylinder family and for the V8.
// Only looks: no byte of the ECU changes, and a program is accepted only when the right instruction stands in every place.
// The program keeps running values, so a note carries the value after the step and studio/app/Core/WhyFrame.cs takes the differences:
//   r1E, r20  the mixture, a product in floating point: mantissa and exponent, multiplied by the routine that ends in place 'm'
//   r42       the injection itself: load, acceleration, times the mixture, additions
//   r20, r3A  the spark, 0.75 degrees a step, more is later, 8000 is zero
struct Why {
#if FRAME_V8
    static constexpr int Programs = 2; // 404, then 404 with the immobiliser and 484
    struct Place { char tag; u8 op; u16 at[Programs]; };
    static inline const Place Places[] = {
    {'k', 0x11, {0x5D06, 0x602E}}, {'m', 0xF0, {0x6037, 0x635F}},
    {'d', 0xC3, {0x6009, 0x6331}}, {'c', 0xC3, {0xB09F, 0xD30C}},
    {'b', 0xC3, {0xB0CD, 0xD33A}}, {'s', 0xC3, {0xB170, 0xD3DD}},
    {'a', 0x89, {0xB23A, 0xD4A7}}, {'x', 0xC0, {0xB2C4, 0xD531}},
    {'r', 0xC0, {0xB308, 0xD575}}, {'l', 0x67, {0xB35F, 0xD5CC}},
    {'n', 0xC3, {0xB376, 0xD5E3}}, {'z', 0x20, {0xB2A5, 0xD512}},
    {'Z', 0x65, {0x65C9, 0x68F1}}, {'T', 0x48, {0x65D7, 0x68FF}},
    {'T', 0x68, {0x6906, 0x6C2E}}, {'T', 0x68, {0x6914, 0x6C3C}},
    {'T', 0x68, {0x6757, 0x6A7F}}, {'T', 0x68, {0x67B0, 0x6AD8}},
    {'N', 0x68, {0x67D0, 0x6AF8}}, {'V', 0x68, {0x67E8, 0x6B10}},
    {'O', 0x68, {0x6889, 0x6BB1}}, {'G', 0xC4, {0x68A4, 0x6BCC}},
    {'F', 0xB1, {0xB483, 0xD6F0}}, {'W', 0x64, {0xB4A4, 0xD711}},
    {'P', 0x64, {0xB4DB, 0xD748}}, {'Y', 0x64, {0xB4E7, 0xD754}},
    {'L', 0xA3, {0xB4F7, 0xD764}}, {'U', 0x64, {0xB542, 0xD7AF}},
    {'U', 0x68, {0xB566, 0xD7D3}}, {'U', 0x64, {0xB594, 0xD801}},
    {'U', 0x68, {0xB5B8, 0xD825}}, {'S', 0xC4, {0xB5DD, 0xD84A}},
    {'R', 0xB3, {0xB2EA, 0xD557}}, {'R', 0xB3, {0xB2F1, 0xD55E}},
    {'e', 0xAF, {0xB1C2, 0xD42F}}, {'5', 0x79, {0x5FFF, 0x6327}},
    {'6', 0x20, {0x5FE4, 0x630C}}, {'7', 0x79, {0x5F47, 0x626F}},
    {'8', 0x79, {0x5D61, 0x6089}}, {'9', 0x9B, {0x5E0F, 0x6137}},
    {'<', 0x64, {0x33C2, 0x2680}}, {'<', 0x64, {0x33AE, 0x266C}},
    {'<', 0x64, {0x343C, 0x26FA}}, {'<', 0x64, {0x3431, 0x26EF}},
    {'1', 0xB2, {0x33E6, 0x26A4}}, {'2', 0xB3, {0x340D, 0x26CB}},
    {'1', 0xB2, {0x34DA, 0x2798}}, {'2', 0xB3, {0x34E1, 0x279F}},
    {'1', 0xB2, {0x3519, 0x27D3}}, {'2', 0xB3, {0x3520, 0x27DA}}};
#else
    static constexpr int Programs = 5; // 413 0701, 413 609, 413 177, 413 0800, M3 506
    struct Place { char tag; u8 op; u16 at[Programs]; };
    static inline const Place Places[] = {
    {'k', 0x11, {0x5D6C, 0x5D1A, 0x5C8B, 0x5F0B, 0x5D83}}, {'m', 0xF0, {0x60E1, 0x6085, 0x5FF6, 0x6280, 0x60F8}},
    {'d', 0xC3, {0x60A8, 0x604C, 0x5FBD, 0x6247, 0x60BF}}, {'c', 0xC3, {0xAFB1, 0xAE9E, 0xADFE, 0xB716, 0xAFC5}},
    {'b', 0xC3, {0xAFDF, 0xAECC, 0xAE2C, 0xB744, 0xAFF3}}, {'s', 0xC3, {0xB049, 0xAF36, 0xAE96, 0xB7AE, 0xB05D}},
    {'a', 0x89, {0xB10D, 0xAFFA, 0xAF5A, 0xB872, 0xB121}}, {'x', 0xC0, {0xB194, 0xB081, 0xAFE1, 0xB8F9, 0xB1A8}},
    {'r', 0xC0, {0xB1D8, 0xB0C5, 0xB025, 0xB93D, 0xB1EC}}, {'l', 0x67, {0xB22F, 0xB11C, 0xB07C, 0xB994, 0xB243}},
    {'n', 0xC3, {0xB246, 0xB133, 0xB093, 0xB9AB, 0xB25A}}, {'z', 0x20, {0xB175, 0xB062, 0xAFC2, 0xB8DA, 0xB189}},
    {'Z', 0x65, {0x6689, 0x6638, 0x65A9, 0x6828, 0x66A0}}, {'T', 0x48, {0x6697, 0x6646, 0x65B7, 0x6836, 0x66AE}},
    {'T', 0x68, {0x6983, 0x6932, 0x68A3, 0x6B22, 0x699A}}, {'T', 0x68, {0x6991, 0x6940, 0x68B1, 0x6B30, 0x69A8}},
    {'T', 0x68, {0x681E, 0x67CD, 0x673E, 0x69BD, 0x6835}}, {'T', 0x68, {0x6872, 0x6821, 0x6792, 0x6A11, 0x6889}},
    {'N', 0x68, {0x6892, 0x6841, 0x67B2, 0x6A31, 0x68A9}}, {'V', 0x68, {0x68A1, 0x6850, 0x67C1, 0x6A40, 0x68B8}},
    {'O', 0x68, {0x6909, 0x68B8, 0x6829, 0x6AA8, 0x6920}}, {'G', 0xC4, {0x6924, 0x68D3, 0x6844, 0x6AC3, 0x693B}},
    {'F', 0xB1, {0xB417, 0xB304, 0xB26B, 0xBB7C, 0xB42B}}, {'W', 0x64, {0xB438, 0xB325, 0xB28C, 0xBB9D, 0xB44C}},
    {'P', 0x64, {0xB46F, 0xB35C, 0xB2C3, 0xBBD4, 0xB483}}, {'Y', 0x64, {0xB47B, 0xB368, 0xB2CF, 0xBBE0, 0xB48F}},
    {'L', 0xA0, {0xB4A3, 0xB390, 0xB2F7, 0xBC08, 0xB4B7}}, {'L', 0xA0, {0xB4B2, 0xB39F, 0xB306, 0xBC17, 0xB4C6}},
    {'U', 0x64, {0xB4FB, 0xB3E8, 0xB34F, 0xBC60, 0xB50F}}, {'U', 0x68, {0xB51F, 0xB40C, 0xB373, 0xBC84, 0xB533}},
    {'U', 0x64, {0xB54D, 0xB43A, 0xB3A1, 0xBCB2, 0xB561}}, {'U', 0x68, {0xB571, 0xB45E, 0xB3C5, 0xBCD6, 0xB585}},
    {'S', 0xC4, {0xB5A7, 0xB494, 0xB3FB, 0xBD0C, 0xB5BB}}, {'R', 0xB3, {0xB1BA, 0xB0A7, 0xB007, 0xB91F, 0xB1CE}},
    {'R', 0xB3, {0xB1C1, 0xB0AE, 0xB00E, 0xB926, 0xB1D5}}, {'e', 0xAF, {0xB091, 0xAF7E, 0xAEDE, 0xB7F6, 0xB0A5}},
    {'5', 0x79, {0x609E, 0x6042, 0x5FB3, 0x623D, 0x60B5}}, {'6', 0x20, {0x6083, 0x6027, 0x5F98, 0x6222, 0x609A}},
    {'7', 0x79, {0x5FC8, 0x5F6C, 0x5EDD, 0x6167, 0x5FDF}}, {'8', 0x79, {0x5DBB, 0x5D69, 0x5CDA, 0x5F5A, 0x5DD2}},
    {'9', 0xC3, {0x5EEF, 0x5E93, 0x5E04, 0x608E, 0x5F06}}, {'<', 0x64, {0x33C2, 0x33C2, 0x33C2, 0x33C2, 0x33C2}},
    {'<', 0x64, {0x33AE, 0x33AE, 0x33AE, 0x33AE, 0x33AE}}, {'<', 0x64, {0x343C, 0x343C, 0x343C, 0x343C, 0x343C}},
    {'<', 0x64, {0x3431, 0x3431, 0x3431, 0x3431, 0x3431}}, {'1', 0xB2, {0x33E6, 0x33E6, 0x33E6, 0x33E6, 0x33E6}},
    {'2', 0xB3, {0x340D, 0x340D, 0x340D, 0x340D, 0x340D}}, {'1', 0xB2, {0x34DA, 0x34DA, 0x34DA, 0x34DA, 0x34DA}},
    {'2', 0xB3, {0x34E1, 0x34E1, 0x34E1, 0x34E1, 0x34E1}}, {'1', 0xB2, {0x3519, 0x3519, 0x3519, 0x3519, 0x3519}},
    {'2', 0xB3, {0x3520, 0x3520, 0x3520, 0x3520, 0x3520}}};
#endif
    struct Lookup { unsigned header; vector<unsigned> cells; };
    mcs96_device* dev = nullptr;
    bool on = false, known = false;
    array<char, 65536> tag{};
    vector<Lookup> read; // tables looked up since the last step
    unsigned accel = 0, lambda[2] = {0, 0}, restart = 0, each = 0;
    string notes;

    unsigned word(unsigned a) const { return dev->mem[a] | dev->mem[a + 1] << 8; }
    void find(mcs96_device& device) { // after the image is loaded
        dev = &device; const auto& m = device.mem; unsigned crank = 0;
        for (int p = 0; p < Programs && !known; ++p) {
            known = true;
            for (const auto& x : Places) if (m[x.at[p]] != x.op) known = false;
            if (known) for (const auto& x : Places) { tag[x.at[p]] = x.tag; if (x.tag == 'e') accel = word(x.at[p] + 2); if (x.tag == 'c') crank = x.at[p]; }
        }
        // LD r40,[first bank]; JBC r8E.0; LD r40,[second bank]: the correction of the oxygen sensor on its way to the injector chip
        for (unsigned a = crank - 0x60; crank && a < crank && !lambda[0]; ++a)
            if (m[a] == 0xA3 && m[a + 1] == 1 && m[a + 4] == 0x40 && m[a + 8] == 0xA3 && m[a + 9] == 1 && m[a + 12] == 0x40) { lambda[0] = word(a + 2); lambda[1] = word(a + 10); }
        for (unsigned a = 0x2080; a < 0xFFF0 && !each; ++a) if (m[a] == 0xB3 && m[a + 1] == 0x8F && m[a + 4] == 0x43 && m[a + 5] == 0x35 && m[a + 6] == 0xC3) each = word(a + 2); // LDB r43,[share of the cylinder]+r8E, then JBC rC3.5
        known = known && lambda[0] && each;
    }
    void put(char t, initializer_list<int> v, bool tables = false) {
        notes += t; bool first = true;
        for (int x : v) { notes += first ? "" : ","; notes += to_string(x); first = false; }
        if (tables) { for (const auto& l : read) { notes += "|" + to_string(l.header); for (unsigned a : l.cells) notes += "," + to_string(a); } read.clear(); }
        notes += ";";
    }
    void look() { // after every instruction
        const unsigned p = dev->PPC; const char t = tag[p];
        if (!t) return;
        const auto& m = dev->mem; auto zero = [&](unsigned a) { return static_cast<int>(word(a)) - 0x8000; };
        switch (t) {
        case '<': if (read.size() > 11) read.erase(read.begin()); read.push_back({word(word(0x1A)), {}}); break;
        case '1': case '2': if (!read.empty()) for (unsigned a = word(0x4C); a <= word(0x4C) + (t == '2'); ++a) read.back().cells.push_back(a); break;
        // the mixture
        case 'k': if (read.size() > 1) read.erase(read.begin(), read.end() - 1); put('k', {m[0x1F], static_cast<int>(word(0x68) + word(p - 3))}); break;
        case 'm': { // back from the multiplication; the exponent is put right by the next instruction of the caller
            unsigned back = word(word(0x18) - 2); int e = static_cast<int8_t>(m[0x20]) - (m[back] == 0x79 && m[back + 2] == 0x20 ? m[back + 1] : 0); char w = tag[back];
            put('m', {static_cast<int>(word(0x1E)), e, w >= '5' && w <= '9' ? w - '0' : 0, w == '7' ? static_cast<int>(word(0x6A) + word(back - 5)) : w == '8' ? static_cast<int>(word(0x68) + word(back - 7)) : 0}, true); break;
        }
        case 'd': put('d', {static_cast<int>(word(0x1E)), static_cast<int8_t>(m[0x20])}); break;
        // the injection
        case 'c': case 'b': case 's': case 'x': put(t, {static_cast<int>(word(0x42))}); break;
        case 'a': put('a', {static_cast<int>(word(0x42)), static_cast<int>(word(0x6C) + accel)}); break;
        case 'R': restart = word(0x38) + word(p + 2); break;
        case 'r': put('r', {static_cast<int>(word(0x42)), static_cast<int>(restart)}); break;
        case 'l': put('l', {static_cast<int>(word(0x42)), static_cast<int>(word(word(p + 2)))}); break;
        case 'n': put('n', {static_cast<int>(word(0x42)), static_cast<int>(word(lambda[0])), static_cast<int>(word(lambda[1])), m[0x8E], m[0xB6] >> 2 & 1, static_cast<int>(dev->cycles / 12000), m[each + m[0x8E]]}); break;
        case 'z': put('z', {m[0x8E], m[0xB6] >> 2 & 1, static_cast<int>(dev->cycles / 12000)}); break;
        // the spark
        case 'Z': read.clear(); put('Z', {zero(0x22) - 0x3C}); break;
        case 'T': put('T', {zero(0x20)}, true); break;
        case 'N': put('N', {zero(0x20), static_cast<int>(word(0x68) + word(p - 7))}); break;
        case 'V': case 'O': put(t, {zero(0x20)}); break;
        case 'G': put('G', {m[0xAD], zero(0x20)}); break;
        case 'F': put('F', {m[0xAD], m[0xAF]}); break;
        case 'W': case 'P': case 'Y': case 'L': put(t, {zero(0x3A)}); break;
        case 'U': put('U', {zero(0x3A), static_cast<int>(word(0x3E) + word(p - 3))}); break;
        case 'S': put('S', {m[0xAE], m[0xAD], m[0xAF], m[0x8E], m[0xB0], static_cast<int>(dev->cycles / 12000)}); break;
        }
    }
};
