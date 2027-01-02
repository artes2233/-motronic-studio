// The processor of Motronic 1.3 and 1.7: an 8051 with the timer 2, the capture and compare registers, the four interrupt levels and the converter of the SAB 80C515.
// Written after the virtual ECU in Python of github.com/marvin6197/motronic-m17-m42 (tools/emu, MIT licence, Copyright (c) 2026 marvin6197): the same parts are modelled, and the
// two were compared on the same programs. One cycle here is a machine cycle, 1 us at 12 MHz.
struct Cpu51 {
    vector<u8> code = vector<u8>(0x10000, 0xFF);
    array<u8, 256> ram{}, sfr{};
    array<u8, 0x400> xram{};
    array<u8, 8> adc{};
    u16 pc = 0; u64 now = 0;
    int level[8], depth = 0; bool half = false;
    u8 pins1 = 0xFF, line = 1;                    // port 1 as it stands on the pins; the crank signal on P1.0
    function<bool(u8,bool)> filterBitRead; // optional qualified pin-level read (non-RMW)
    function<unsigned(unsigned,bool)> sampleT0; // opt-in external T0 sampled count events
    function<u8(u8,u8)> filterSfrWrite; // optional variant-qualified SFR rules; legacy empty
    function<void(int, bool)> onPin;              // a pin of port 1 changed
    function<void(u16, u8)> onOut;                // a write to the output chips, A000 and up
    function<u8(u16)> onIn;
    function<u8(u16)> onRamRead; // optional chip model within existing decoded aperture
    function<void(u16,u8)> onRamWrite;
    function<void(u8)> onSerial;
    function<u8()> onSerialRead; // optional, default legacy behavior unchanged
    u8 serialIn = 0; bool bad = false;
    bool timed_adc = false; // opt-in C515 functional timing, legacy immediate ADC retained
    bool adc_pending=false; unsigned adc_remaining=0; u8 adc_sample=0;
    u64 adc_completed=0;
    function<u8(unsigned,u8)> onAdcSource; // channel, DAPR; returns a qualified RAW result
    bool standard_timer01 = false; // opt-in, do not alter established virtual benches
    bool qualified_timer2 = false; // opt-in C515/535 internal Timer2; preserve old engine benches
    // Opt-in machine-cycle IRQ arbiter. The ordinary legacy worker leaves
    // this empty; the isolated C535 wrapper supplies reference decisions.
    enum class IrqPhase { InstructionOther, InstructionFinal, ControlWriteFinal, RetiFinal, EntryCycle };
    function<bool(IrqPhase)> qualifiedIrqCycle; // true means hardware entry is pending
    bool irqControlWrite=false;
    vector<bool>* seen = nullptr;                 // the bytes of the image that the program read as data
    enum : u8 { P0 = 0x80, SP = 0x81, DPL = 0x82, DPH = 0x83, TCON = 0x88, P1 = 0x90, SCON = 0x98, SBUF = 0x99, P2 = 0xA0, IEN0 = 0xA8, IP0 = 0xA9, IEN1 = 0xB8, IP1 = 0xB9, IRCON = 0xC0, CCEN = 0xC1, T2CON = 0xC8, CRCL = 0xCA, TL2 = 0xCC, TH2 = 0xCD, PSW = 0xD0, ADCON = 0xD8, ADDAT = 0xD9, ACC = 0xE0, B = 0xF0 };
    static constexpr u8 CapLow[4] = {0xCA, 0xC2, 0xC4, 0xC6}, Hit[4] = {0x04, 0x08, 0x10, 0x20};

    void reset() {
        sfr.fill(0); sfr[SP] = 7; for (u8 p : {0x80, 0x90, 0xA0, 0xB0, 0xE8, 0xF8}) sfr[p] = 0xFF;
        pc = 0; depth = 0; half = false; adc_pending=false; adc_remaining=0; adc_completed=0; set_pins(0xFF); // the RAM keeps what it had
    }
    u8 parity() const { return static_cast<u8>(__builtin_popcount(sfr[ACC]) & 1); }
    u8 latch(u8 a) const { return a < 0x80 ? ram[a] : a == PSW ? static_cast<u8>((sfr[PSW] & 0xFE) | parity()) : sfr[a]; }
    u8 pull4 = 0xFF, pull5 = 0xFF;                // what stands outside on ports 4 and 5: a zero bit holds the pin low when the program reads it
    u8 compareMask() const {
        u8 mask=0;for(int i=1;i<4;++i)if(mode(i)==2)mask|=static_cast<u8>(1<<i);
        return mask;
    }
    u16 timer2Value()const{return static_cast<u16>(sfr[TH2]<<8|sfr[TL2]);}
    u16 compareValue(int i)const{return static_cast<u16>(sfr[CapLow[i]+1]<<8|sfr[CapLow[i]]);}
    u8 rd(u8 a) const {
        if(qualified_timer2&&a==P1){const auto m=compareMask();return static_cast<u8>((latch(a)&~m)|(pins1&m));}
        return a == SBUF ? (onSerialRead ? onSerialRead() : serialIn) : a == 0xE8 ? sfr[a] & pull4 : a == 0xF8 ? sfr[a] & pull5 : latch(a);
    }
    void wr(u8 a, u8 v) {
        if (a < 0x80) { ram[a] = v; return; }
        if(filterSfrWrite) v=filterSfrWrite(a,v);
        if(qualifiedIrqCycle){
            if(a==IEN0||a==IEN1||a==IP0||a==IP1)irqControlWrite=true;
            // Level-mode IE0/IE1 reflect the external source; software
            // does not set or clear these flags by writing TCON.
            if(a==TCON){
                if(!(v&1))v=static_cast<u8>((v&~2)|(sfr[TCON]&2));
                if(!(v&4))v=static_cast<u8>((v&~8)|(sfr[TCON]&8));
            }
        }
        if(timed_adc && a==ADCON) v=static_cast<u8>((v&~0x10)|(sfr[ADCON]&0x10)); // BSY is read-only
        if(qualified_timer2&&a==P1&&!(sfr[T2CON]&4)){
            const auto m=compareMask();v=static_cast<u8>((v&~m)|(sfr[P1]&m)); // compare mode 0 ignores software latch writes
        }
        sfr[a] = v;
        switch (a) {
        case ADDAT + 1: if(timed_adc){adc_pending=true;adc_remaining=0;}else{sfr[ADDAT] = adc[sfr[ADCON] & 7]; sfr[IRCON] |= 1;} break; // DAPR starts conversion
        case P1: { u8 keep = compareMask();
            if(qualified_timer2&&(sfr[T2CON]&4))for(int i=1;i<4;++i)
                if(mode(i)==2&&timer2Value()==compareValue(i))keep&=static_cast<u8>(~(1<<i)); // transparent shadow at match
            set_pins(static_cast<u8>((v & ~keep) | (pins1 & keep))); break; }
        case SBUF: if (onSerial) onSerial(v); break;
        case 0xCA: case 0xC2: case 0xC4: case 0xC6: if (int i = a == 0xCA ? 0 : (a - 0xC0) / 2; mode(i) == 3) { sfr[a] = sfr[TL2]; sfr[a + 1] = sfr[TH2]; } break;
        default: break;
        }
    }
    int mode(int i) const { return sfr[CCEN] >> 2 * i & 3; }
    void set_pins(u8 next) { u8 d = next ^ pins1; pins1 = next; if (d && onPin) for (int i = 1; i < 8; ++i) if (d >> i & 1) onPin(i, next >> i & 1); }
    /// The square wave of the crank sensor. The program turns the edge it waits for with bit 6 of T2CON.
    void crank(bool high) {
        line = high; if (high != bool(sfr[T2CON] & 0x40)) return;
        sfr[IRCON] |= 4; if ((sfr[CCEN] & 3) == 1) { sfr[CRCL] = sfr[TL2]; sfr[CRCL + 1] = sfr[TH2]; }
    }
    u8 xr(u16 a) const { return a < 0x400 ? (onRamRead ? onRamRead(a) : xram[a]) : onIn ? onIn(a) : 0; }
    void xw(u16 a, u8 v) { if (a < 0x400) { if(onRamWrite)onRamWrite(a,v); else xram[a] = v; } else if (onOut) onOut(a, v); }
    u8 bitbyte(u8 b) const { return b < 0x80 ? static_cast<u8>(0x20 + (b >> 3)) : static_cast<u8>(b & 0xF8); }
    bool rbit(u8 b) const { const bool value=(rd(bitbyte(b)) >> (b & 7)) & 1; return filterBitRead?filterBitRead(b,value):value; }
    void wbit(u8 b, bool on) { u8 a = bitbyte(b), m = static_cast<u8>(1 << (b & 7)), v = latch(a); wr(a, on ? v | m : v & ~m); }
    u8& rn(int n) { return ram[(sfr[PSW] & 0x18) + (n & 7)]; }
    bool cy() const { return sfr[PSW] >> 7; }
    void cy(bool c) { sfr[PSW] = static_cast<u8>((sfr[PSW] & 0x7F) | c << 7); }
    void push(u8 v) { ram[++sfr[SP]] = v; }
    u8 pop() { return ram[sfr[SP]--]; }
    u16 dptr() const { return static_cast<u16>(sfr[DPH] << 8 | sfr[DPL]); }
    u8 fetch() { return code[pc++]; }
    void jump(bool on) { auto r = static_cast<signed char>(fetch()); if (on) pc = static_cast<u16>(pc + r); }
    u8 movc(u16 a) { if (seen) (*seen)[a] = true; return code[a]; }
    void add(u8 b, int c) {
        u8 a = sfr[ACC]; int r = a + b + c; u8 p = sfr[PSW] & 0x3B;
        if (r > 255) p |= 0x80; if ((a & 15) + (b & 15) + c > 15) p |= 0x40; if ((a ^ r) & (b ^ r) & 0x80) p |= 4; sfr[PSW] = p; sfr[ACC] = static_cast<u8>(r);
    }
    void sub(u8 b) {
        u8 a = sfr[ACC]; int c = cy(), r = a - b - c; u8 p = sfr[PSW] & 0x3B;
        if (r < 0) p |= 0x80; if ((a & 15) - (b & 15) - c < 0) p |= 0x40; if ((a ^ b) & (a ^ r) & 0x80) p |= 4; sfr[PSW] = p; sfr[ACC] = static_cast<u8>(r);
    }
    void beginAdc() {
        const unsigned ch=sfr[ADCON]&7;
        adc_sample=onAdcSource?onAdcSource(ch,sfr[ADDAT+1]):adc[ch];
        adc_remaining=13; sfr[ADCON]|=0x10;
    }
    void tickAdc(int c) {
        if(!timed_adc)return;
        // The first sample is taken at the next instruction boundary; 13
        // machine cycles thereafter (ACMOS). Sub-cycle sampling and exact
        // interrupt lead are not modeled.
        if(adc_pending){adc_pending=false;beginAdc();return;}
        for(int i=0;i<c;++i){
            if(!adc_remaining)continue;
            if(--adc_remaining==0){
                sfr[ADDAT]=adc_sample; sfr[IRCON]|=1; ++adc_completed;
                sfr[ADCON]&=static_cast<u8>(~0x10);
                if(sfr[ADCON]&8)beginAdc();
            }
        }
    }
    // C515/535 user manual §§7.5.1-7.5.2: internal clock and reload mode 0.
    // Advance one timer clock at a time, so reload overwrites the would-be
    // zero immediately and does not discard the remainder of a CPU instruction.
    // Compare signals use the actual visited count, never numeric intervals
    // skipped by reload. Only CC1..3 cycle-boundary outputs are qualified;
    // no sub-cycle PWM spikes or unknown external Timer2 pins are synthesized.
    void tickQualifiedTimer2(int c) {
        const u8 con=sfr[T2CON];
        if((con&3)==0)return;
        if((con&3)!=1||(con&0x18)==0x18||mode(0)==2)
            throw std::runtime_error("C535 Timer2 external input/reload or CC0 output unmodeled");
        for(int j=0;j<c;++j){
            if(con&0x80){half=!half;if(half)continue;}
            const auto previous=timer2Value();
            const bool overflow=previous==0xffff;
            const u16 value=overflow&&(con&0x18)==0x10?compareValue(0):static_cast<u16>(previous+1);
            sfr[TL2]=static_cast<u8>(value);sfr[TH2]=static_cast<u8>(value>>8);
            if(overflow)sfr[IRCON]|=0x40;
            u8 nextPins=pins1;
            for(int i=1;i<4;++i)if(mode(i)==2){
                const auto m=static_cast<u8>(1<<i);
                const auto at=compareValue(i);
                const bool match=value==at, rise=match&&previous!=at;
                if(rise)sfr[IRCON]|=Hit[i];
                if(con&4){
                    if(match)nextPins=static_cast<u8>((nextPins&~m)|(sfr[P1]&m));
                }else{
                    if(overflow){sfr[P1]&=static_cast<u8>(~m);nextPins&=static_cast<u8>(~m);}
                    if(match){sfr[P1]|=m;nextPins|=m;}
                }
            }
            // One settled state per clock. In particular, simultaneous
            // overflow/match must not create two artificial same-time edges.
            if(nextPins!=pins1){
                const auto finish=now;
                now=finish-static_cast<unsigned>(c-1-j); // tick is called after step advances `now`
                try{set_pins(nextPins);}catch(...){now=finish;throw;}
                now=finish;
            }
        }
    }
    void tick(int c, bool skipAdc=false) {
        if(!skipAdc)tickAdc(c);
        const unsigned cfg0=sfr[0x89]&15;
        const bool extT0=standard_timer01&&(sfr[TCON]&0x10)&&(cfg0&4)&&!(cfg0&8)&&(cfg0&3)!=3;
        const unsigned sampledT0=sampleT0?sampleT0(static_cast<unsigned>(c),extT0):0;
        for (int t = 0; t < 2; ++t) if (sfr[TCON] & (0x10 << 2 * t)) {
            // Original engine benches keep their historical 16-bit model.
            // CPU qualification mode implements the 8051 internal-clock modes 0/1/2.
            const unsigned cfg = (sfr[0x89] >> (4 * t)) & 15;
            const unsigned mode = standard_timer01 ? cfg & 3 : 1;
            const bool countExternal=standard_timer01&&bool(cfg&4);
            if (standard_timer01 && ((cfg&8)||mode==3||(countExternal&&(t!=0||!sampleT0))))
                throw std::runtime_error("timer01 external input or split mode unmodeled");
            const unsigned by=countExternal?sampledT0:static_cast<unsigned>(c);
            auto& lo=sfr[0x8A+t]; auto& hi=sfr[0x8C+t];
            bool overflow=false;
            if (mode==0) {
                const unsigned v=(unsigned(hi)<<5 | (lo&31))+by;
                overflow=v>=8192; hi=static_cast<u8>(v>>5);
                lo=static_cast<u8>((lo&0xE0)|(v&31));
            } else if (mode==1) {
                const unsigned v=(unsigned(hi)<<8 | lo)+by;
                overflow=v>=65536; hi=static_cast<u8>(v>>8);lo=static_cast<u8>(v);
            } else {
                // Auto-reload must also account for cycles after overflow.
                for(unsigned i=0;i<by;++i) { if(lo==255){lo=hi;overflow=true;}else ++lo; }
            }
            if(overflow) sfr[TCON] |= static_cast<u8>(0x20 << 2*t);
        }
        if(qualified_timer2){tickQualifiedTimer2(c);return;}
        u8 con = sfr[T2CON]; if ((con & 3) != 1) return;
        int by = c; if (con & 0x80) { int all = c + half; by = all >> 1; half = all & 1; } if (!by) return;
        unsigned was = sfr[TH2] << 8 | sfr[TL2], v = was + static_cast<unsigned>(by); bool over = v > 0xFFFF;
        if (over) { sfr[IRCON] |= 0x40; v &= 0xFFFF; if (con & 0x10) v = sfr[CRCL + 1] << 8 | sfr[CRCL]; }
        sfr[TH2] = static_cast<u8>(v >> 8); sfr[TL2] = static_cast<u8>(v);
        if (sfr[CCEN] & 0xAA) for (int i = 0; i < 4; ++i) if (mode(i) == 2) {
            unsigned at = sfr[CapLow[i] + 1] << 8 | sfr[CapLow[i]];
            if (v >= was ? at > was && at <= v : at > was || at <= v) { sfr[IRCON] |= Hit[i]; if (i) set_pins(static_cast<u8>((pins1 & ~(1 << i)) | (sfr[P1] & 1 << i))); }
        }
    }
    void interrupts() {
        struct Source { u8 vector, flag, bit, enable, on, group; bool clears; };
        static const Source All[] = {{0x03, TCON, 1, IEN0, 0, 0, true}, {0x43, IRCON, 0, IEN1, 0, 0, false}, {0x0B, TCON, 5, IEN0, 1, 1, true}, {0x4B, IRCON, 1, IEN1, 1, 1, true}, {0x13, TCON, 3, IEN0, 2, 2, true},
            {0x53, IRCON, 2, IEN1, 2, 2, true}, {0x1B, TCON, 7, IEN0, 3, 3, true}, {0x5B, IRCON, 3, IEN1, 3, 3, true}, {0x23, SCON, 0, IEN0, 4, 4, false}, {0x23, SCON, 1, IEN0, 4, 4, false}, {0x63, IRCON, 4, IEN1, 4, 4, true},
            {0x2B, IRCON, 6, IEN0, 5, 5, false}, {0x2B, IRCON, 7, IEN0, 5, 5, false}, {0x6B, IRCON, 5, IEN1, 5, 5, true}};
        if (!(sfr[IRCON] | (sfr[TCON] & 0xAA) | (sfr[SCON] & 3))) return;
        int cur = depth ? level[depth - 1] : -1, best = cur; const Source* take = nullptr;
        for (auto& s : All) if (sfr[s.flag] >> s.bit & 1 && sfr[s.enable] >> s.on & 1) if (int l = (sfr[IP1] >> s.group & 1) * 2 + (sfr[IP0] >> s.group & 1); l > best) { best = l; take = &s; }
        if (!take || depth == 8) return;
        if (take->clears) sfr[take->flag] &= static_cast<u8>(~(1 << take->bit));
        push(static_cast<u8>(pc)); push(static_cast<u8>(pc >> 8)); level[depth++] = best; pc = take->vector; now += 2; tick(2);
    }
    u8 source(u8 op) { int l = op & 15; return l == 4 ? fetch() : l == 5 ? rd(fetch()) : l < 8 ? ram[rn(op & 1)] : rn(op); }
    static int cycles(u8 op) {
        static const array<u8, 256> C = [] {
            array<u8, 256> c; c.fill(1);
            for (int i : {0x02, 0x12, 0x22, 0x32, 0x40, 0x50, 0x60, 0x70, 0x80, 0x73, 0x83, 0x93, 0x85, 0x86, 0x87, 0x90, 0xB0, 0xA0, 0x82, 0x72, 0x92, 0xA3, 0xA6, 0xA7, 0xC0, 0xD0, 0xD5, 0xE0, 0xE2, 0xE3, 0xF0, 0xF2, 0xF3, 0x10, 0x20, 0x30, 0x43, 0x53, 0x63, 0x75}) c[i] = 2;
            for (int i = 0; i < 8; ++i) c[0x88 + i] = c[0xA8 + i] = c[0xD8 + i] = 2; for (int i = 0xB4; i < 0xC0; ++i) c[i] = 2; for (int i = 0; i < 16; ++i) c[i << 4 | 1] = 2;
            c[0xA4] = c[0x84] = 4; return c; }();
        return C[op];
    }
    void step() {
        if(!qualifiedIrqCycle) {
            u8 op = fetch(); run(op); int c = cycles(op); now += static_cast<u64>(c); tick(c); if (sfr[IEN0] & 0x80) interrupts();
            return;
        }
        irqControlWrite=false;
        const u8 op=fetch();run(op);const int c=cycles(op);
        bool entering=false;
        // Keep existing ADC launch at the end of the DAPR instruction
        // while sampling ordinary IRQ flags after each actual model tick.
        // Register writes retain the established instruction-boundary
        // model; exact oscillator subphase ordering is not qualified.
        const bool pendingAdcLaunch=timed_adc&&adc_pending;
        for(int i=0;i<c;++i){
            ++now;
            const bool final=i+1==c;
            tick(1,pendingAdcLaunch&&!final);
            const auto phase=!final?IrqPhase::InstructionOther:
                op==0x32?IrqPhase::RetiFinal:irqControlWrite?IrqPhase::ControlWriteFinal:IrqPhase::InstructionFinal;
            entering=qualifiedIrqCycle(phase);
        }
        // The reference handles two entry cycles, including chaining a
        // higher level at the final call cycle; no guest instruction runs
        // between chained entries.
        while(entering){++now;tick(1);entering=qualifiedIrqCycle(IrqPhase::EntryCycle);}
    }
    void run(u8 op) {
        u8& A = sfr[ACC];
        if ((op & 0x1F) == 0x01 || (op & 0x1F) == 0x11) { u8 lo = fetch(); if (op & 0x10) { push(static_cast<u8>(pc)); push(static_cast<u8>(pc >> 8)); } pc = static_cast<u16>((pc & 0xF800) | (op & 0xE0) << 3 | lo); return; }
        int hi = op >> 4, lo = op & 15;
        if (lo >= 4) switch (hi) {
            case 0: case 1: { int by = hi ? -1 : 1; if (lo == 4) A = static_cast<u8>(A + by); else if (lo == 5) { u8 a = fetch(); wr(a, static_cast<u8>(latch(a) + by)); } else (lo < 8 ? ram[rn(op & 1)] : rn(op)) += static_cast<u8>(by); return; }
            case 2: add(source(op), 0); return;
            case 3: add(source(op), cy()); return;
            case 4: A |= source(op); return;
            case 5: A &= source(op); return;
            case 6: A ^= source(op); return;
            case 7: if (lo == 4) A = fetch(); else if (lo == 5) { u8 a = fetch(); wr(a, fetch()); } else (lo < 8 ? ram[rn(op & 1)] : rn(op)) = code[pc]; if (lo > 5) ++pc; return;
            case 8: if (lo == 4) { u8 d = sfr[B]; sfr[PSW] &= 0x7B; if (d) { sfr[B] = A % d; A = A / d; } else sfr[PSW] |= 4; }
                    else if (lo == 5) { u8 s = fetch(), d = fetch(); wr(d, rd(s)); } else { u8 a = fetch(); wr(a, lo < 8 ? ram[rn(op & 1)] : rn(op)); } return;
            case 9: sub(source(op)); return;
            case 10: if (lo == 4) { unsigned r = A * sfr[B]; A = static_cast<u8>(r); sfr[B] = static_cast<u8>(r >> 8); sfr[PSW] = static_cast<u8>((sfr[PSW] & 0x7B) | (r > 255 ? 4 : 0)); return; }
                     if (lo == 5) break; { u8 v = rd(fetch()); (lo < 8 ? ram[rn(op & 1)] : rn(op)) = v; } return;
            case 11: { u8 x = lo < 6 ? A : lo < 8 ? ram[rn(op & 1)] : rn(op), y = lo == 5 ? rd(fetch()) : fetch(); cy(x < y); jump(x != y); return; }
            case 12: if (lo == 4) { A = static_cast<u8>(A << 4 | A >> 4); return; } if (lo == 5) { u8 a = fetch(), v = latch(a), was = A; A = v; wr(a, was); if (a == ACC) A = was; return; } swap(A, lo < 8 ? ram[rn(op & 1)] : rn(op)); return;
            case 13: if (lo == 4) { int a = A; bool c = cy(); if ((a & 15) > 9 || sfr[PSW] & 0x40) { a += 6; if (a > 255) c = true; } if ((a >> 4 & 0x1F) > 9 || c) { a += 0x60; if (a > 255) c = true; } A = static_cast<u8>(a); cy(c); return; }
                     if (lo == 5) { u8 a = fetch(), v = static_cast<u8>(latch(a) - 1); wr(a, v); jump(v != 0); return; }
                     if (lo < 8) { u8& m = ram[rn(op & 1)]; u8 v = m, a = A; m = static_cast<u8>((v & 0xF0) | (a & 15)); A = static_cast<u8>((a & 0xF0) | (v & 15)); return; }
                     { u8 v = --rn(op); jump(v != 0); } return;
            case 14: A = lo == 4 ? 0 : source(op); return;
            default: if (lo == 4) A = static_cast<u8>(~A); else if (lo == 5) wr(fetch(), A); else (lo < 8 ? ram[rn(op & 1)] : rn(op)) = A; return;
        }
        switch (op) {
        case 0x00: return;
        case 0x02: { u8 h = fetch(), l = fetch(); pc = static_cast<u16>(h << 8 | l); return; }
        case 0x12: { u8 h = fetch(), l = fetch(); push(static_cast<u8>(pc)); push(static_cast<u8>(pc >> 8)); pc = static_cast<u16>(h << 8 | l); return; }
        case 0x22: case 0x32: { u8 h = pop(), l = pop(); pc = static_cast<u16>(h << 8 | l); if (op == 0x32 && depth && !qualifiedIrqCycle) --depth; return; }
        case 0x03: A = static_cast<u8>(A >> 1 | A << 7); return;
        case 0x23: A = static_cast<u8>(A << 1 | A >> 7); return;
        case 0x13: { bool c = cy(); cy(A & 1); A = static_cast<u8>(A >> 1 | c << 7); return; }
        case 0x33: { bool c = cy(); cy(A & 0x80); A = static_cast<u8>(A << 1 | c); return; }
        case 0x10: { u8 b = fetch(), a = bitbyte(b), v = latch(a), m = static_cast<u8>(1 << (b & 7)); if (v & m) wr(a, v & ~m); jump(v & m); return; }
        case 0x20: { bool on = rbit(fetch()); jump(on); return; }
        case 0x30: { bool on = rbit(fetch()); jump(!on); return; }
        case 0x40: jump(cy()); return;
        case 0x50: jump(!cy()); return;
        case 0x60: jump(A == 0); return;
        case 0x70: jump(A != 0); return;
        case 0x80: jump(true); return;
        case 0x42: { u8 a = fetch(); wr(a, latch(a) | A); return; }
        case 0x52: { u8 a = fetch(); wr(a, latch(a) & A); return; }
        case 0x62: { u8 a = fetch(); wr(a, latch(a) ^ A); return; }
        case 0x43: { u8 a = fetch(), d = fetch(); wr(a, latch(a) | d); return; }
        case 0x53: { u8 a = fetch(), d = fetch(); wr(a, latch(a) & d); return; }
        case 0x63: { u8 a = fetch(), d = fetch(); wr(a, latch(a) ^ d); return; }
        case 0x72: { bool b = rbit(fetch()); cy(cy() | b); return; }
        case 0x82: { bool b = rbit(fetch()); cy(cy() & b); return; }
        case 0xA0: { bool b = rbit(fetch()); cy(cy() | !b); return; }
        case 0xB0: { bool b = rbit(fetch()); cy(cy() & !b); return; }
        case 0x92: wbit(fetch(), cy()); return;
        case 0xA2: cy(rbit(fetch())); return;
        case 0xB2: { u8 b = fetch(), a = bitbyte(b); wr(a, latch(a) ^ static_cast<u8>(1 << (b & 7))); return; }
        case 0xC2: wbit(fetch(), false); return;
        case 0xD2: wbit(fetch(), true); return;
        case 0xB3: cy(!cy()); return;
        case 0xC3: cy(false); return;
        case 0xD3: cy(true); return;
        case 0x73: pc = static_cast<u16>(A + dptr()); return;
        case 0x83: A = movc(static_cast<u16>(A + pc)); return;
        case 0x93: A = movc(static_cast<u16>(A + dptr())); return;
        case 0x90: sfr[DPH] = fetch(); sfr[DPL] = fetch(); return;
        case 0xA3: { u16 v = static_cast<u16>(dptr() + 1); sfr[DPH] = static_cast<u8>(v >> 8); sfr[DPL] = static_cast<u8>(v); return; }
        case 0xC0: push(rd(fetch())); return;
        case 0xD0: { u8 a = fetch(); wr(a, pop()); return; }
        case 0xE0: A = xr(dptr()); return;
        case 0xE2: case 0xE3: A = xr(static_cast<u16>(sfr[P2] << 8 | rn(op & 1))); return;
        case 0xF0: xw(dptr(), A); return;
        case 0xF2: case 0xF3: xw(static_cast<u16>(sfr[P2] << 8 | rn(op & 1)), A); return;
        default: bad = true; return; // A5: no such instruction
        }
    }
};
