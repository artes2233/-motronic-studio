// Why this spark and this injection: the steps of the factory calculation, noted right after the instruction that makes each of them.
// Only looks: no byte of the ECU changes. The addresses are of 7951; 403 and 400 hold the same code moved, and a program is accepted only
// when the instruction stands in every place. studio/app/Core/Why.cs puts the notes together.
struct Why {
    struct Place { u16 a7951; char tag; u8 op; u16 a403, a400; };
    static inline const Place Places[] = {
    {0x9835, 'K', 0xB3, 0x977E, 0x9791},
    {0x983C, 'M', 0x4C, 0x9785, 0x9798},
    {0x9861, 'M', 0x4C, 0x97AA, 0x97BD},
    {0x9877, 'M', 0x4C, 0x97C0, 0x97D3},
    {0x9887, 'M', 0x4C, 0x97D0, 0x97E3},
    {0x98AA, 'M', 0x4C, 0x97F3, 0x9806},
    {0x98C3, 'M', 0x4C, 0x980C, 0x981F},
    {0x98D9, 'M', 0x4C, 0x9822, 0x9835},
    {0x98E9, 'M', 0x4C, 0x9832, 0x9845},
    {0x9999, 'N', 0x17, 0x98E2, 0x98F5},
    {0x99B3, 'M', 0x4C, 0x98FC, 0x990F},
    {0x99F8, 'N', 0x17, 0x9941, 0x9954},
    {0x99FA, 'M', 0x4C, 0x9943, 0x9956},
    {0x9A30, 'M', 0x4C, 0x9979, 0x998C},
    {0x9A55, 'M', 0x4C, 0x999E, 0x99B1},
    {0x9A73, 'M', 0x4C, 0x99BC, 0x0000},
    {0x9B5F, 'N', 0x17, 0x9AA8, 0x9A9D},
    {0x9B61, 'M', 0x4C, 0x9AAA, 0x9A9F},
    {0x9B8A, 'M', 0x4C, 0x9AD3, 0x9AC8},
    {0x9B9A, 'D', 0xC3, 0x9AE3, 0x9AD8},
    {0xA283, 'Z', 0xAF, 0xA1CC, 0xA1C1},
    {0xA298, 'I', 0x48, 0xA1E1, 0xA1D6},
    {0xA323, 'R', 0x5C, 0xA26C, 0xA261},
    {0xA35C, 'C', 0x68, 0xA2A5, 0xA29A},
    {0xA36B, 'V', 0x68, 0xA2B4, 0xA2A9},
    {0xA386, 'G', 0xC4, 0xA2CF, 0xA2C4},
    {0xA3E6, 'A', 0x68, 0xA32F, 0xA324},
    {0xC5ED, 'J', 0xC3, 0xC536, 0xC460},
    {0x0000, 'J', 0xC3, 0x0000, 0xC47B},
    {0xC6C9, 'Q', 0x4F, 0xC612, 0xC54F},
    {0xC6E0, 'H', 0xC3, 0xC629, 0xC566},
    {0xC6F0, 'H', 0xC3, 0xC639, 0xC576},
    {0xE25F, 'z', 0xC0, 0xE17C, 0xE077},
    {0xE28F, 'b', 0xC3, 0xE1AC, 0xE0A7},
    {0xE2E8, 's', 0xC3, 0xE205, 0xE100},
    {0xE384, 'a', 0x4C, 0xE2A1, 0xE19C},
    {0xE40B, 'm', 0x4F, 0xE328, 0xE1FD},
    {0xE459, 'c', 0x4C, 0xE376, 0xE24B},
    {0xE4A7, 'l', 0x64, 0xE3C4, 0xE299},
    {0xE4B5, 'l', 0x68, 0xE3D2, 0xE2A7},
    {0xE4BC, 'p', 0x67, 0xE3D9, 0xE2AE},
    {0xE4D5, 'w', 0xC3, 0xE3F2, 0xE2C7},
    {0xE597, 'F', 0x98, 0xE4B4, 0xE377},
    {0xE5EC, 'E', 0xB0, 0xE509, 0xE3CC},
    {0xE639, 'W', 0x64, 0xE556, 0xE419},
    {0xE641, 'P', 0x64, 0xE55E, 0xE421},
    {0xE654, 'Y', 0x64, 0xE571, 0xE434},
    {0xE664, 'X', 0xA0, 0xE581, 0xE444},
    {0xE6A8, 'U', 0x64, 0xE5C5, 0xE488},
    {0xE6CC, 'u', 0x68, 0xE5E9, 0xE4AC},
    {0xE6FA, 'U', 0x64, 0xE617, 0xE4DA},
    {0xE71E, 'u', 0x68, 0xE63B, 0xE4FE},
    {0xE721, 'B', 0xA3, 0xE63E, 0xE501},
    {0xE745, 'S', 0xC4, 0xE662, 0xE525}};
    struct Lookup { unsigned back, header; vector<unsigned> cells; }; // a table read by the lookup routine 363D of the mask ROM
    static inline Why* self = nullptr;
    mcs96_device* dev = nullptr;
    bool on = false, known = false;
    static inline array<char, 65536> tag{};
    static inline array<u16, 65536> name{};
    static inline array<bool, 65536> near{}; // just before a noted place: reads made there belong to it, reads of an interrupt do not
    vector<Lookup> open; deque<Lookup> done;
    unsigned lastRead = 0; bool twice = false;
    string notes;

    unsigned word(unsigned a) const { return dev->mem[a] | dev->mem[a + 1] << 8; }
    static unsigned rom(unsigned a) { return a >= 0x5000 && a < 0x5ECE ? a + 0x9A00 : a; } // Zero Cal reads its maps from RAM
    void find(mcs96_device& device) { // after the image is loaded
        dev = &device; const auto& c = device;
        for (int p = 0; p < 3 && !known; ++p) {
            known = true;
            for (const auto& x : Places) { unsigned a = p == 0 ? x.a7951 : p == 1 ? x.a403 : x.a400; if (a && c.mem[a] != x.op) known = false; }
            if (known) for (const auto& x : Places) if (unsigned a = p == 0 ? x.a7951 : p == 1 ? x.a403 : x.a400) { tag[a] = x.tag; name[a] = x.a7951; for (unsigned q = 0; q <= 14; ++q) near[a - q] = true; }
        }
    }
    static void hook(unsigned a) {
        a = rom(a);
        if (a < 0xEA00 || a >= 0xF99C) return;
        unsigned p = self->dev->PPC;
        if (self->near[p]) self->lastRead = a;
        if (p >= 0x36F0 && p <= 0x3722 && !self->open.empty()) { auto& l = self->open.back().cells; if (find_if(l.begin(), l.end(), [&](unsigned x) { return x == a; }) == l.end() && l.size() < 8) l.push_back(a); }
    }
    void put(char t, initializer_list<int> v, bool lookups = false) {
        const auto& c = *dev; notes += t; bool first = true;
        for (int x : v) { notes += first ? "" : ","; notes += to_string(x); first = false; }
        if (lookups) { for (const auto& l : done) if (c.PPC >= l.back && c.PPC - l.back <= 0x80) { notes += "|" + to_string(l.header); for (unsigned a : l.cells) notes += "," + to_string(a); } done.clear(); }
        notes += ";";
    }
    void look() { // after every instruction
        const auto& c = *dev; const unsigned p = c.PPC; const auto& m = c.mem;
        if (!open.empty() && p == open.back().back) { done.push_back(open.back()); open.pop_back(); if (done.size() > 12) done.pop_front(); }
        if (p == 0x363D) { if (open.size() > 3) open.clear(); open.push_back({word(word(0x18)), 0, {}}); }
        else if (p == 0x3657 && !open.empty()) open.back().header = rom(word(0x4C));
        switch (tag[p]) {
        case 0: return;
        case 'K': twice = false; put('K', {m[0x1F], int(lastRead)}); break;
        case 'N': twice = true; break;
        case 'M': put('M', {name[p], int(word(0x48)), twice}, true); twice = false; break;
        case 'D': put('D', {int(word(0x1E)), m[0x20]}); break;
        case 'Z': done.clear(); put('Z', {int(word(0x22) & 255)}); break;
        case 'I': case 'A': put(tag[p], {int(word(0x1C))}, true); break;
        case 'R': put('R', {m[0x1C], int(word(0x48))}, true); break;
        case 'C': put('C', {int(word(0x1C)), int(lastRead)}); break;
        case 'V': put('V', {int(word(0x1C))}); break;
        case 'G': put('G', {m[0xAD]}); break;
        case 'Q': put('Q', {int(word(0x20)), int(word(0x44EA)), int(word(0x4114)), int(word(0x44DE))}); break;
        case 'J': put('J', {int(word(0x44E2))}); break;
        case 'H': put('H', {int(word(0x44E2)), m[0x21]}); break;
        case 'z': case 'b': put(tag[p], {int(word(0x40))}); break;
        case 's': put('s', {int(word(0x44CE))}); break;
        case 'a': put('a', {int(word(0x3A))}); break;
        case 'm': put('m', {int(word(0x42)), int(word(0x44E2)), m[0x464E]}); break;
        case 'c': put('c', {m[0x3D], int(lastRead)}); break;
        case 'l': put('l', {name[p] == 0xE4A7 ? int(word(0x38)) : -int(word(0x38))}); break;
        case 'p': put('p', {int(word(0x455A))}); break;
        case 'w': put('w', {int(word(0x44D8))}); break;
        case 'F': put('F', {m[0xAD], m[0xAF]}); break;
        case 'E': put('E', {m[0xAF]}); break;
        case 'P': case 'Y': put(tag[p], {int(word(0x3E)), int(lastRead)}); break;
        case 'W': put('W', {static_cast<int16_t>(word(0x3E))}); break;
        case 'X': put('X', {int(word(0x3C)) - 0x8000}); break;
        case 'U': put('U', {int(word(0x3C)), int(lastRead)}); break;
        case 'u': put('U', {-int(word(0x3C)), int(lastRead)}); break;
        case 'B': put('B', {int(word(0x3A)) - 0x8000}); break;
        case 'S': put('S', {m[0xAE], m[0xAD], m[0xAF], m[0xCD], m[0xD2], m[0x8E], int(c.cycles / 12000)}); break;
        }
    }
    void frame() { const auto& c = *dev; const auto& b = c.board; put('f', {b.complete[2], b.complete[3] | b.complete[4] << 8, int(c.cycles / 12000)}); }
};
