#include <array>
// Closed-loop 12 MHz virtual Bosch 405 / 7951.bin coupled to M50B25 engine physics.
// Zero changes to 7951.bin and mask.bin. core58.inc: only the Timer1 divider differs from the original copy.
// Uses pure hardware pin/port I/O:
//   - ECU -> Engine: 0x6040 SPI/latch frames counted in board.frames / board.stream / board.complete[]
//   - Engine -> ECU: 60-2 crank teeth (hsi_pin(1) + external_p23) + ADC channels (c.analog[], c.mux_analog[])
//   - Diagnostics:   pure UART KW71 (5-baud 0x10 init, ID blocks, FS_LESEN 0x07, ACK 0x09)
#include <deque>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <functional>
#include <iomanip>
#include <iostream>
#include <map>
#include <cassert>
#include <memory>
#include <stdexcept>
#include <cstdio>
#include <sstream>
#include <string>
#include <vector>
#include <stdint.h> // for the emulator of the Siemens box, which is C: before its namespace
#include <stdlib.h>
#include <string.h>

using u8 = uint8_t;
using u16 = uint16_t;
using u32 = uint32_t;
using u64 = uint64_t;
using namespace std;

#include "core58.inc"

struct WireTxByte {
    u64 tick;
    u8 byte;
    u8 con;
    u16 baud;
};

static vector<WireTxByte> g_tx_wire;

static void uart_tx_wire_tap(u64 t, u16 /*ppc*/, u8 reg, u8 v, u8 con, u16 baud, bool /*busy*/, u64 /*dl*/) {
    // Pure UART TX line tap (SBUF register 0x07). Does not inspect RAM or PC.
    if (reg == 0x07) {
        g_tx_wire.push_back({t, v, con, baud});
    }
}

static vector<u8> load_file(const string& path, size_t expect) {
    ifstream f(path, ios::binary);
    if (!f) throw runtime_error("cannot open " + path);
    vector<u8> buf((istreambuf_iterator<char>(f)), istreambuf_iterator<char>());
    if (buf.size() != expect) throw runtime_error("bad size for " + path);
    return buf;
}

static string to_hex(const vector<u8>& v) {
    ostringstream os;
    for (u8 b : v) os << hex << setw(2) << setfill('0') << static_cast<unsigned>(b);
    return os.str();
}

#include "plant_m50.inc"
#include "commands.inc"
#define FRAME_V8 0
#include "frame196.inc"
#undef FRAME_V8
#undef BIT
#define FRAME_V8 1
#include "frame196.inc"
#undef FRAME_V8
#undef BIT
#include "ms40.inc"
#include "m17.inc"
#include "late_m173.inc"
#include "late_m173_reset.inc"
#if __cplusplus >= 202002L // the tools that look into the 8051 programs include this file on their own, as C++17 and without the processor of MS41
#include "openc166/sim/peripherals.hpp" // MIT, see openc166/LICENSE
#include "ms41.inc"
#endif

// Test ground truth: which calibration tables the running firmware really reads (from ROM or from the Zero Cal RAM copy).
struct MapReads {
    static inline vector<u8> owner;          // file offset -> table id
    static inline array<u32, 256> hits{};
    static void hook(unsigned a) {
        unsigned o = a >= 0x8000 ? a - 0x8000 : (a >= 0x5000 && a < 0x5ECE) ? a - 0x5000 + 0x6A00 : 0;
        if (owner[o]) hits[owner[o]]++;
    }
};
// RAM the tracker needs, the same blocks a Zero Cal R2 client reads over the K-line.
static constexpr pair<unsigned, unsigned> TrackBlocks[] = {{0xB6, 32}, {0x9E, 17}, {0x4006, 2}, {0x448F, 13}, {0x4640, 3}, {0x465A, 2}, {0x8C, 2}, {0x44DE, 14}, {0x4114, 6}};

#include "why.inc"

struct CoupledOwner {
    size_t lineSeen = 0;         // ECU bytes already reported in a FRAME
    deque<pair<u64, u8>> lineIn; // bytes on the K-line: arrival time, value
    mcs96_device c;
    Why why;
    M50B25CoupledPlant plant;
    u64 slot_cycles = 480000ULL; // 40 ms @ 12 MHz
    u64 slot_index = 0;
    double ne = 0.0, pr = 0.0, halfTooth = 0.0, crankRpm = 0.0;
    unsigned hs = 1, ri = 0;
    bool pd = false;
    function<void(mcs96_device&)> crank_cb;
    size_t tx_idx = 0;
    u8 kw71_seq = 0;
    bool kw71_open_ok = false;
    // Input port 6040 at rest. Bits found by toggling them one at a time and reading STATUS_DIGITAL:
    // 0 K-line, 3 ZWE, 4 S_FS (automatic in D), 6 S_AC (air conditioning, active high), 7 S_KO (active low).
    u8 inputs = 0xBF;

    void init(const string& rom_path, const string& mask_path) {
        auto rom = load_file(rom_path, 32768);
        auto mask = load_file(mask_path, 8192);
        copy(rom.begin(), rom.end(), c.mem.begin() + 32768);
        copy(mask.begin(), mask.end(), c.mem.begin() + 8192);
        why.find(c);
        plant.capture_maf(rom);
        plant.build.plantThrottle = true;
        c.device_reset();
        // 80C196KB async rate = XTAL / (64 * (n + 1)). Check: the factory KW71 code loads n = 19, which gives 9375 = 9600 baud class.
        c.uart_factor = 64;
        c.echo = false;
        c.mux_enabled = true;
        c.board.configure(32);
        c.external_p23 = 1;
        c.board.in0 = inputs;
        plant.apply_adc(c);
        c.serial_observer = uart_tx_wire_tap;

        // 60-2 wheel with exact fractional tooth phase (same scheme as v1.3.6 B25_COMPAT ModelCrank).
        crank_cb = [this](mcs96_device& dev) {
            if (halfTooth <= 0.0) return;
            double now = static_cast<double>(dev.cycles);
            while (ne <= now || (pd && pr <= now)) {
                if (pd && pr <= ne) { dev.external_p23 = 1; pd = false; continue; }
                if (hs <= 116 && !plant.noCrank) dev.hsi_pin(1, (hs % 2) != 0);
                if (hs == 43 && (ri % 2) == 1 && !plant.noCam) {
                    dev.external_p23 = 0;
                    pd = true;
                    pr = ne + halfTooth * 10.0 / 3.0; // the only tested position without fault 0x10
                }
                if (++hs > 120) { hs = 1; ri++; }
                ne += halfTooth;
            }
        };
        c.inject = [](mcs96_device& d, void* p) {
            (*static_cast<function<void(mcs96_device&)>*>(p))(d);
        };
        c.context = &crank_cb;
    }

    // Apply a new shaft speed; only the untravelled part of the current tooth is rescaled.
    void set_crank_speed(double rpm) {
        if (rpm < 40.0) {
            halfTooth = 0.0; hs = 1; ri = 0; pd = false;
            c.external_p23 = 1;
            return;
        }
        double updated = 6000000.0 / rpm, now = static_cast<double>(c.cycles);
        if (halfTooth <= 0.0) ne = now + updated;
        else if (ne > now) ne = now + (ne - now) * updated / halfTooth;
        halfTooth = updated;
    }

    void run_cycles(u64 dc) {
        u64 target = c.cycles + dc;
        while (c.cycles < target) tick();
    }

    string track_hex() {
        vector<u8> b;
        for (auto [a, n] : TrackBlocks) b.insert(b.end(), c.mem.begin() + a, c.mem.begin() + a + n);
        return to_hex(b);
    }
    string line_out() {
        vector<u8> b;
        for (; lineSeen < g_tx_wire.size(); ++lineSeen) b.push_back(g_tx_wire[lineSeen].byte);
        return to_hex(b);
    }
    // One instruction of ECU life with the engine attached. Slots of 40 ms close by themselves, so the engine also keeps
    // living while a diagnostic exchange is in progress.
    static constexpr int Sweeps = 20; // sweep speed smoothly: a 40 ms step looks like a false missing tooth
    bool slotOpen = false;
    int sweep = 0;
    u64 slotBegin = 0, hso2High = 0, lastCycles = 0;
    u32 seenStream = 0;
    void tick() {
        EcuCommand& now = plant.ecu;
        if (!slotOpen) {
            slotOpen = true;
            plant.apply_adc(c);
            now.frames = now.liveFrames = 0;
            now.deliveredCounts = 0;
            hso2High = 0; sweep = 0;
            slotBegin = lastCycles = c.cycles;
            seenStream = c.board.stream;
        }
        if (sweep < Sweeps && c.cycles >= slotBegin + slot_cycles * sweep / Sweeps) {
            ++sweep;
            set_crank_speed(crankRpm + (plant.rpm - crankRpm) * sweep / Sweeps);
        }
        step(c);
        if (why.on) why.look();
        if (!lineIn.empty() && c.cycles >= lineIn.front().first) { c.receive(lineIn.front().second); lineIn.pop_front(); }
        if (c.ios0 & 4) hso2High += c.cycles - lastCycles;
        lastCycles = c.cycles;
        c.board.advance(c.cycles);
        if (c.board.stream != seenStream) {
            seenStream = c.board.stream;
            if (why.on) why.frame();
            now.frames++;
            now.cmd = c.board.complete[2];
            now.fuelWord = static_cast<u16>(c.board.complete[3] | (c.board.complete[4] << 8));
            bool dead = plant.deadInjectors >> (now.cmd & 7) & 1;
            if (!dead) now.liveFrames++;
            if (!now.fuelCut())
            {
                // Table 9 goes to the injector stage apart from the word (cell 4649, hundredths of a ms by the XDF). Injectors that open later than it says give less.
                double word = now.fuelWord;
                if (!plant.opening.empty() && !now.startMode()) word = max(0.0, word + (c.mem[0x4649] * 0.01 - plant.open_ms()) * 500.0);
                now.deliveredCounts += static_cast<decltype(now.deliveredCounts)>(dead ? 0.0 : word + 0.5) * (now.startMode() ? M50B25CoupledPlant::StartWordGain : 1u);
            }
        }
        if (c.cycles < slotBegin + slot_cycles) return;
        slotOpen = false;
        crankRpm = plant.rpm;
        now.angleRaw = c.mem[0x00AE];
        now.loadRaw = c.mem[0x00D2];
        now.rpmRaw = c.mem[0x00CD];
        now.idleTargetRaw = c.mem[0x00AB];
        now.idleOpenShare = static_cast<double>(hso2High) / static_cast<double>(slot_cycles);
        plant.step(0.04, now);
        slot_index++;
    }
    void run_slot() {
        try { for (u64 was = slot_index; slot_index == was;) tick(); }
        catch (exception&) { ++traps; c.device_reset(); } // unimplemented opcode: vector 2012 of this mask ROM holds FFFF, the processor ends up in a reset
    }
    unsigned traps = 0;

    bool wait_tx(u64 max_cycles) {
        u64 end = c.cycles + max_cycles + max_cycles / 2;
        while (c.cycles < end) {
            tick();
            if (tx_idx < g_tx_wire.size()) return true;
        }
        return false;
    }

    WireTxByte pop_tx() { return g_tx_wire[tx_idx++]; }

    void send_rx(u8 b) {
        // Real wire: the ECU's byte lasts 14080 clocks (11 bits at 9375), then the tester thinks a little and sends its own.
        run_cycles(20000ULL);
        c.receive(b);
    }

    bool rx_block(vector<u8>& out, u64 first_timeout = 2500000ULL) {
        out.clear();
        if (!wait_tx(first_timeout)) return false;
        u8 len = pop_tx().byte;
        out.push_back(len);
        if (len < 2 || len > 64) return false;
        send_rx(static_cast<u8>(~len & 0xFF));
        for (int i = 0; i < len - 1; ++i) {
            if (!wait_tx(1000000ULL)) return false;
            u8 b = pop_tx().byte;
            out.push_back(b);
            send_rx(static_cast<u8>(~b & 0xFF));
        }
        if (!wait_tx(1000000ULL)) return false;
        out.push_back(pop_tx().byte);
        if (out.size() >= 2) kw71_seq = out[1];
        return true;
    }

    bool send_cmd(u8 cmd) {
        u8 next_seq = static_cast<u8>((kw71_seq + 1) & 0xFF);
        u8 req[4] = {0x03, next_seq, cmd, 0x03};
        for (int i = 0; i < 4; ++i) {
            send_rx(req[i]);
            if (i < 3) {
                if (!wait_tx(1000000ULL)) return false;
                pop_tx();
            }
        }
        return true;
    }

    void kw71_open(u8 addr = 0x10) {
        tx_idx = g_tx_wire.size();
        kw71_open_ok = false;
        u8 frame[10];
        frame[0] = 0;
        for (int i = 0; i < 8; ++i) frame[i + 1] = (addr >> i) & 1;
        frame[9] = 1;
        for (int i = 0; i < 10; ++i) {
            c.board.in0 = static_cast<u8>((inputs & 0xFE) | (frame[i] ? 1 : 0)); // move only the K-line
            run_cycles(2400000ULL); // 200 ms per bit = 5 baud at 12 MHz
        }
        c.board.in0 = inputs;
        vector<u8> initb;
        for (int i = 0; i < 3; ++i) {
            if (!wait_tx(3000000ULL)) {
                cout << "KW71_ID status=UNAVAILABLE reason=INIT_TIMEOUT\n";
                return;
            }
            initb.push_back(pop_tx().byte);
        }
        send_rx(static_cast<u8>(~initb[2] & 0xFF));
        int blocks = 0;
        string ident;
        for (int i = 0; i < 8; ++i) {
            vector<u8> blk;
            if (!rx_block(blk)) break;
            blocks++;
            if (blk.size() > 4) ident += (ident.empty() ? "" : ",") + to_hex(vector<u8>(blk.begin() + 2, blk.end() - 1));
            if (blk.size() >= 4 && blk[2] == 0x09) break;
            if (!send_cmd(0x09)) break;
        }
        kw71_open_ok = (blocks >= 1);
        cout << "KW71_ID status=" << (kw71_open_ok ? "OK" : "UNAVAILABLE")
             << " init=" << to_hex(initb) << " blocks=" << blocks
             << " ident=" << ident
             << " resets=" << c.resets << " wd_resets=" << c.wd_resets << "\n";
    }

    void kw71_fs_lesen() {
        if (!kw71_open_ok) {
            cout << "KW71_FS status=UNAVAILABLE reason=NOT_IDENTIFIED\n";
            return;
        }
        if (!send_cmd(0x07)) {
            cout << "KW71_FS status=UNAVAILABLE reason=TX_ECHO_FAIL\n";
            return;
        }
        vector<u8> blk;
        if (!rx_block(blk) || blk.size() < 4) {
            cout << "KW71_FS status=UNAVAILABLE reason=NO_REPLY\n";
            return;
        }
        vector<u8> payload(blk.begin() + 3, blk.end() - 1);
        // Further records follow, one block per tester acknowledge, until the ECU answers with its own 09.
        for (int i = 0; i < 24 && blk[2] == 0xFC; ++i) {
            if (!send_cmd(0x09) || !rx_block(blk) || blk.size() < 4) {
                cout << "KW71_FS status=UNAVAILABLE reason=INCOMPLETE payload_so_far=" << to_hex(payload) << "\n";
                kw71_open_ok = false;
                return;
            }
            if (blk[2] == 0xFC) payload.insert(payload.end(), blk.begin() + 3, blk.end() - 1);
        }
        cout << "KW71_FS status=READ frame_len=" << blk.size()
             << " raw=" << to_hex(blk) << " payload=" << to_hex(payload) << "\n";
    }


    bool send_frame(const vector<u8>& req) {
        for (size_t i = 0; i < req.size(); ++i) {
            send_rx(req[i]);
            if (i + 1 < req.size()) {
                if (!wait_tx(1000000ULL)) return false;
                pop_tx();
            }
        }
        return true;
    }

    bool kw71_read_mem(u8 cmd, u16 addr, u8 size, vector<u8>& blk) {
        if (!kw71_open_ok) return false;
        u8 next_seq = static_cast<u8>((kw71_seq + 1) & 0xFF);
        vector<u8> req = {0x06, next_seq, cmd, size, static_cast<u8>(addr >> 8), static_cast<u8>(addr & 0xFF), 0x03};
        if (!send_frame(req)) return false;
        return rx_block(blk) && blk.size() >= 4;
    }

    bool kw71_read_adc(u8 ch, vector<u8>& blk) {
        if (!kw71_open_ok) return false;
        u8 next_seq = static_cast<u8>((kw71_seq + 1) & 0xFF);
        vector<u8> req = {0x04, next_seq, 0x08, ch, 0x03};
        if (!send_frame(req)) return false;
        return rx_block(blk) && blk.size() >= 5;
    }

    void kw71_ack() {
        if (!kw71_open_ok) {
            cout << "KW71_ACK status=UNAVAILABLE reason=NOT_IDENTIFIED\n";
            return;
        }
        if (!send_cmd(0x09)) {
            cout << "KW71_ACK status=UNAVAILABLE reason=TX_ECHO_FAIL\n";
            return;
        }
        vector<u8> blk;
        if (!rx_block(blk)) {
            cout << "KW71_ACK status=UNAVAILABLE reason=NO_REPLY\n";
            return;
        }
        cout << "KW71_ACK status=OK raw=" << to_hex(blk) << "\n";
    }


    struct Dme31JobDef {
        const char* id;
        const char* name;
        const char* scope;
        const char* handler; // live_uart | static_info | read_pending | mutating_off
    };

    static const Dme31JobDef* dme31_catalog(size_t& count) {
        static const Dme31JobDef kJobs[] = {
            {"01", "INITIALISIERUNG",           "INIT",      "live_uart"},
            {"02", "INFO",                      "SERVICE",   "static_info"},
            {"03", "RAM_LESEN",                 "SERVICE",   "live_uart"},
            {"04", "ROM_LESEN",                 "SERVICE",   "live_uart"},
            {"05", "ADC_LESEN",                 "SERVICE",   "live_uart"},
            {"06", "IDENT",                     "READ_ONLY", "live_uart"},
            {"07", "FS_LESEN",                  "SERVICE",   "live_uart"},
            {"08", "FS_LOESCHEN",               "MUTATING",  "live_uart"},
            {"09", "STEUERN_EV_1",              "MUTATING",  "live_uart"},
            {"10", "STEUERN_EV_2",              "MUTATING",  "live_uart"},
            {"11", "STEUERN_EV_3",              "MUTATING",  "live_uart"},
            {"12", "STEUERN_EV_4",              "MUTATING",  "live_uart"},
            {"13", "STEUERN_EV_5",              "MUTATING",  "live_uart"},
            {"14", "STEUERN_EV_6",              "MUTATING",  "live_uart"},
            {"15", "STEUERN_TEV",               "MUTATING",  "live_uart"},
            {"16", "STEUERN_LL_STELLER",        "MUTATING",  "live_uart"},
            {"17", "STEUERN_LSH",               "MUTATING",  "live_uart"},
            {"18", "STATUS_LMM_VOLT",           "READ_ONLY", "live_uart"},
            {"19", "STATUS_DKP_VOLT",           "READ_ONLY", "live_uart"},
            {"20", "STATUS_ZUENDWINKEL",        "READ_ONLY", "live_uart"},
            {"21", "STATUS_L_SONDE",            "READ_ONLY", "live_uart"},
            {"22", "STATUS_MOTORDREHZAHL",      "READ_ONLY", "live_uart"},
            {"23", "STATUS_MOTORTEMPERATUR",    "READ_ONLY", "live_uart"},
            {"24", "STATUS_AN_LUFTTEMPERATUR",  "READ_ONLY", "live_uart"},
            {"25", "STATUS_UBATT",              "READ_ONLY", "live_uart"},
            {"26", "STATUS_GESCHWINDIGKEIT",    "READ_ONLY", "live_uart"},
            {"27", "STATUS_DIGITAL",            "READ_ONLY", "live_uart"},
            {"28", "UPROG_EIN",                 "MUTATING",  "live_uart"},
            {"29", "UPROG_AUS",                 "MUTATING",  "live_uart"},
            {"30", "CO_ABGLEICH_LESEN",         "SERVICE",   "live_uart"},
            {"31", "CO_ABGLEICH_VERSTELLEN",    "MUTATING",  "live_uart"},
            {"32", "CO_ABGLEICH_PROGRAMMIEREN", "MUTATING",  "live_uart"},
            {"33", "DIAGNOSE_ENDE",             "SERVICE",   "live_uart"},
            {"34", "STATUS_LAST",               "READ_ONLY", "live_uart"},
        };
        count = sizeof(kJobs) / sizeof(kJobs[0]);
        return kJobs;
    }

    void kw71_list_jobs() const {
        size_t n = 0;
        const auto* jobs = dme31_catalog(n);
        cout << "KW71_JOBS count=" << n << "\n";
        for (size_t i = 0; i < n; ++i) {
            string mode = jobs[i].handler;
            cout << "JOB id=" << jobs[i].id
                 << " name=" << jobs[i].name
                 << " scope=" << jobs[i].scope
                 << " state=" << mode << "\n";
        }
    }

    // Actuator codes: the 7951 compares the request with its own table at 80B5..80BF (they are its fault codes);
    // the DIS file sends the same ones for jobs 09..17.
    static constexpr u8 kActuator[9] = {0x03, 0x05, 0x04, 0x21, 0x1F, 0x20, 0x24, 0x1D, 0x25};

    void read_job(const char* what, unsigned n, unsigned addr, u8 cmd) {
        vector<u8> blk;
        bool ok = n >= 1 && n <= 24 && addr <= 0xFFFF && kw71_read_mem(cmd, static_cast<u16>(addr), static_cast<u8>(n), blk);
        cout << "KW71_JOB id=" << what;
        if (!ok) { cout << " status=UNAVAILABLE reason=NO_REPLY\n"; return; }
        cout << " status=" << (blk[2] == 0x0A ? "NAK_0x0A" : "READ") << " addr=0x" << hex << setw(4) << setfill('0') << addr << dec << setfill(' ')
             << " data=" << to_hex(vector<u8>(blk.begin() + 3, blk.end() - 1)) << " raw=" << to_hex(blk) << "\n";
    }

    void kw71_run_job(const string& key, unsigned a = 0, unsigned b = 0) {
        size_t n = 0;
        const auto* jobs = dme31_catalog(n);
        const Dme31JobDef* j = nullptr;
        for (size_t i = 0; i < n; ++i) {
            if (key == jobs[i].id || key == jobs[i].name) { j = &jobs[i]; break; }
        }
        if (!j) {
            cout << "KW71_JOB key=" << key << " status=UNAVAILABLE reason=UNKNOWN_JOB\n";
            return;
        }
        string id = j->id;
        if (id == "01") {
            if (!kw71_open_ok) kw71_open(0x10);
            else cout << "KW71_JOB id=01 name=INITIALISIERUNG status=OK reason=ALREADY_OPEN\n";
        } else if (id == "02") {
            cout << "KW71_JOB id=02 name=INFO status=STATIC_INFO detail=DME31_PROFILE_34_JOBS\n";
        } else if (id == "06") {
            cout << "KW71_JOB id=06 name=IDENT status=" << (kw71_open_ok ? "OK" : "UNAVAILABLE")
                 << " reason=" << (kw71_open_ok ? "SESSION_IDENTIFIED" : "NOT_IDENTIFIED") << "\n";
        } else if (id == "03") {
            read_job("03 name=RAM_LESEN", b ? b : 2, b ? a : 0x00CD, 0x01);
        } else if (id == "04") {
            read_job("04 name=ROM_LESEN", b ? b : 4, b ? a : 0x8068, 0x03);
        } else if (id == "05") {
            vector<u8> blk;
            if (a < 15 && kw71_read_adc(static_cast<u8>(a), blk) && blk.size() >= 6)
                cout << "KW71_JOB id=05 name=ADC_LESEN status=READ ch=" << a << " raw10=" << (blk[3] << 8 | blk[4]) << " raw=" << to_hex(blk) << "\n";
            else
                cout << "KW71_JOB id=05 name=ADC_LESEN status=UNAVAILABLE reason=NO_REPLY\n";
        } else if (id == "07") {
            kw71_fs_lesen();
        } else if (id == "08") {
            if (!kw71_open_ok) {
                cout << "KW71_JOB id=08 name=FS_LOESCHEN status=UNAVAILABLE reason=NOT_IDENTIFIED\n";
            } else if (!send_cmd(0x05)) {
                cout << "KW71_JOB id=08 name=FS_LOESCHEN status=UNAVAILABLE reason=TX_ECHO_FAIL\n";
            } else {
                vector<u8> blk;
                if (rx_block(blk))
                    cout << "KW71_JOB id=08 name=FS_LOESCHEN status=OK raw=" << to_hex(blk) << "\n";
                else
                    cout << "KW71_JOB id=08 name=FS_LOESCHEN status=UNAVAILABLE reason=NO_REPLY\n";
            }
        } else if (id == "18" || id == "19" || id == "21" || id == "23" || id == "24" || id == "25") {
            u8 ch = (id == "18") ? 0 : (id == "19") ? 2 : (id == "25") ? 3 : (id == "21") ? 6 : (id == "24") ? 7 : 8;
            vector<u8> blk;
            if (kw71_read_adc(ch, blk)) {
                int raw10 = (blk[3] << 8) | blk[4];
                double val = (id == "18") ? raw10 * 0.003175 + 1.899
                           : (id == "19") ? raw10 * 0.005
                           : (id == "25") ? raw10 * 0.017025
                           : (id == "21") ? raw10 * 0.00125
                           : (raw10 >= 0 && raw10 < 1024 ? kNtcTable[raw10] : raw10);
                cout << fixed << setprecision(3)
                     << "KW71_JOB id=" << id << " name=" << j->name
                     << " status=READ ch=" << static_cast<unsigned>(ch)
                     << " raw10=" << raw10 << " scaled=" << val
                     << " raw=" << to_hex(blk) << "\n";
            } else {
                cout << "KW71_JOB id=" << id << " name=" << j->name << " status=UNAVAILABLE reason=NO_REPLY\n";
            }
        } else if (id == "20" || id == "22" || id == "34") {
            u16 addr = (id == "22") ? 0x00CD : (id == "34") ? 0x00D2 : 0x00AE;
            vector<u8> blk;
            if (kw71_read_mem(0x01, addr, 2, blk)) {
                int r = blk[3];
                double val = (id == "22") ? r * 40.0
                           : (id == "34") ? r * 0.05
                           : r * -0.75 + 78.0;
                cout << fixed << setprecision(2)
                     << "KW71_JOB id=" << id << " name=" << j->name
                     << " status=READ addr=0x" << hex << setw(4) << setfill('0') << addr << dec
                     << " raw8=" << r << " scaled=" << val
                     << " raw=" << to_hex(blk) << "\n";
            } else {
                cout << "KW71_JOB id=" << id << " name=" << j->name << " status=UNAVAILABLE reason=NO_REPLY\n";
            }
        } else if (id == "26") {
            vector<u8> blk;
            if (kw71_read_mem(0x01, 0x0842, 2, blk)) {
                int r = blk[3];
                double kmh = r * 1.156;
                cout << fixed << setprecision(2)
                     << "KW71_JOB id=26 name=STATUS_GESCHWINDIGKEIT status=READ addr=0x0842 raw8=" << r
                     << " scaled=" << kmh << " unit=km/h raw=" << to_hex(blk) << "\n";
            } else {
                cout << "KW71_JOB id=26 name=STATUS_GESCHWINDIGKEIT status=UNAVAILABLE reason=NO_REPLY\n";
            }
        } else if (id == "27") {
            vector<u8> b0, b1, b2;
            bool ok0 = kw71_read_mem(0x01, 0x00B6, 1, b0);
            bool ok1 = kw71_read_mem(0x01, 0x009E, 1, b1);
            bool ok2 = kw71_read_mem(0x01, 0x08CF, 1, b2);
            if (ok0 && ok1 && ok2) {
                u8 v0 = b0[3], v1 = b1[3], v2 = b2[3];
                cout << "KW71_JOB id=27 name=STATUS_DIGITAL status=READ"
                     << " b00B6=0x" << hex << setw(2) << setfill('0') << static_cast<unsigned>(v0)
                     << " b009E=0x" << setw(2) << setfill('0') << static_cast<unsigned>(v1)
                     << " b08CF=0x" << setw(2) << setfill('0') << static_cast<unsigned>(v2) << dec
                     << " S_LL=" << ((v0 & 0x02) ? 1 : 0)
                     << " S_VL=" << ((v0 & 0x01) ? 1 : 0)
                     << " S_KO=" << ((v1 & 0x80) ? 1 : 0)
                     << " S_AC=" << ((v1 & 0x40) ? 1 : 0)
                     << " S_FS=" << ((v1 & 0x10) ? 1 : 0)
                     << " S_ZWE=" << ((v1 & 0x08) ? 1 : 0)
                     << " S_TEV=" << ((v2 & 0x02) ? 1 : 0)
                     << " raw=" << to_hex(b0) << "," << to_hex(b1) << "," << to_hex(b2) << "\n";
            } else {
                cout << "KW71_JOB id=27 name=STATUS_DIGITAL status=UNAVAILABLE reason=NO_REPLY"
                     << " ok=" << ok0 << ok1 << ok2 << "\n";
            }
        } else if (id == "09" || id == "10" || id == "11" || id == "12" || id == "13" ||
                   id == "14" || id == "15" || id == "16" || id == "17") {
            if (!kw71_open_ok) {
                cout << "KW71_JOB id=" << id << " name=" << j->name << " status=UNAVAILABLE reason=NOT_IDENTIFIED\n";
            } else {
                u8 act = kActuator[stoi(id) - 9];
                u8 next_seq = static_cast<u8>((kw71_seq + 1) & 0xFF);
                vector<u8> req = {0x04, next_seq, 0x04, act, 0x03};
                if (!send_frame(req)) {
                    cout << "KW71_JOB id=" << id << " name=" << j->name << " status=UNAVAILABLE reason=TX_ECHO_FAIL\n";
                } else {
                    vector<u8> blk;
                    if (rx_block(blk, 3500000ULL)) {
                        u8 rcmd = (blk.size() >= 3) ? blk[2] : 0;
                        const char* st = (rcmd == 0x09) ? "ACK" : (rcmd == 0x0A) ? "NAK_0x0A" : "REPLY";
                        cout << "KW71_JOB id=" << id << " name=" << j->name
                             << " status=" << st << " cmd=0x04 act=0x" << hex << setw(2) << setfill('0') << static_cast<unsigned>(act)
                             << " rcmd=0x" << setw(2) << setfill('0') << static_cast<unsigned>(rcmd) << dec
                             << " raw=" << to_hex(blk) << "\n";
                    } else {
                        cout << "KW71_JOB id=" << id << " name=" << j->name
                             << " status=UNAVAILABLE reason=NO_REPLY cmd=0x04 act=" << static_cast<unsigned>(act) << "\n";
                    }
                }
            }
        } else if (id == "28") {
            if (!kw71_open_ok) {
                cout << "KW71_JOB id=28 name=UPROG_EIN status=UNAVAILABLE reason=NOT_IDENTIFIED\n";
            } else if (!send_cmd(0x0B)) {
                cout << "KW71_JOB id=28 name=UPROG_EIN status=UNAVAILABLE reason=TX_ECHO_FAIL\n";
            } else {
                vector<u8> blk;
                if (rx_block(blk)) {
                    u8 rcmd = (blk.size() >= 3) ? blk[2] : 0;
                    cout << "KW71_JOB id=28 name=UPROG_EIN status=" << (rcmd == 0x09 ? "ACK" : (rcmd == 0x0A ? "NAK_0x0A" : "REPLY"))
                         << " cmd=0x0B rcmd=0x" << hex << setw(2) << setfill('0') << static_cast<unsigned>(rcmd) << dec
                         << " raw=" << to_hex(blk) << "\n";
                } else {
                    cout << "KW71_JOB id=28 name=UPROG_EIN status=UNAVAILABLE reason=NO_REPLY cmd=0x0B\n";
                }
            }
        } else if (id == "29") {
            // DIS sends nothing here: it only tells its own adapter to drop the programming voltage.
            cout << "KW71_JOB id=29 name=UPROG_AUS status=ADAPTER_ONLY\n";
        } else if (id == "30") {
            if (!kw71_open_ok) {
                cout << "KW71_JOB id=30 name=CO_ABGLEICH_LESEN status=UNAVAILABLE reason=NOT_IDENTIFIED\n";
            } else {
                u8 next_seq = static_cast<u8>((kw71_seq + 1) & 0xFF);
                vector<u8> req = {0x04, next_seq, 0x21, 0x01, 0x03};
                if (!send_frame(req)) {
                    cout << "KW71_JOB id=30 name=CO_ABGLEICH_LESEN status=UNAVAILABLE reason=TX_ECHO_FAIL\n";
                } else {
                    vector<u8> blk;
                    if (rx_block(blk)) {
                        u8 rcmd = (blk.size() >= 3) ? blk[2] : 0;
                        cout << "KW71_JOB id=30 name=CO_ABGLEICH_LESEN status=" << (rcmd == 0x0A ? "NAK_0x0A" : "REPLY")
                             << " cmd=0x21 rcmd=0x" << hex << setw(2) << setfill('0') << static_cast<unsigned>(rcmd) << dec
                             << " raw=" << to_hex(blk) << "\n";
                    } else {
                        cout << "KW71_JOB id=30 name=CO_ABGLEICH_LESEN status=UNAVAILABLE reason=NO_REPLY cmd=0x21\n";
                    }
                }
            }
        } else if (id == "31") {
            if (!kw71_open_ok) {
                cout << "KW71_JOB id=31 name=CO_ABGLEICH_VERSTELLEN status=UNAVAILABLE reason=NOT_IDENTIFIED\n";
            } else {
                u8 next_seq = static_cast<u8>((kw71_seq + 1) & 0xFF);
                vector<u8> req = {0x06, next_seq, 0x22, 0x01, 0x00, static_cast<u8>(min(a, 254u)), 0x03}; // 128 = no correction
                if (!send_frame(req)) {
                    cout << "KW71_JOB id=31 name=CO_ABGLEICH_VERSTELLEN status=UNAVAILABLE reason=TX_ECHO_FAIL\n";
                } else {
                    vector<u8> blk;
                    if (rx_block(blk)) {
                        u8 rcmd = (blk.size() >= 3) ? blk[2] : 0;
                        cout << "KW71_JOB id=31 name=CO_ABGLEICH_VERSTELLEN status=" << (rcmd == 0x0A ? "NAK_0x0A" : rcmd == 0x09 ? "ACK" : "REPLY")
                             << " cmd=0x22 rcmd=0x" << hex << setw(2) << setfill('0') << static_cast<unsigned>(rcmd) << dec
                             << " raw=" << to_hex(blk) << "\n";
                    } else {
                        cout << "KW71_JOB id=31 name=CO_ABGLEICH_VERSTELLEN status=UNAVAILABLE reason=NO_REPLY cmd=0x22\n";
                    }
                }
            }
        } else if (id == "32") {
            if (!kw71_open_ok) {
                cout << "KW71_JOB id=32 name=CO_ABGLEICH_PROGRAMMIEREN status=UNAVAILABLE reason=NOT_IDENTIFIED\n";
            } else {
                u8 next_seq = static_cast<u8>((kw71_seq + 1) & 0xFF);
                vector<u8> req = {0x04, next_seq, 0x23, 0x01, 0x03};
                if (!send_frame(req)) {
                    cout << "KW71_JOB id=32 name=CO_ABGLEICH_PROGRAMMIEREN status=UNAVAILABLE reason=TX_ECHO_FAIL\n";
                } else {
                    vector<u8> blk;
                    if (rx_block(blk)) {
                        u8 rcmd = (blk.size() >= 3) ? blk[2] : 0;
                        cout << "KW71_JOB id=32 name=CO_ABGLEICH_PROGRAMMIEREN status=" << (rcmd == 0x0A ? "NAK_0x0A" : "REPLY")
                             << " cmd=0x23 rcmd=0x" << hex << setw(2) << setfill('0') << static_cast<unsigned>(rcmd) << dec
                             << " raw=" << to_hex(blk) << "\n";
                    } else {
                        cout << "KW71_JOB id=32 name=CO_ABGLEICH_PROGRAMMIEREN status=UNAVAILABLE reason=NO_REPLY cmd=0x23\n";
                    }
                }
            }
        } else if (id == "33") {
            if (kw71_open_ok) {
                send_cmd(0x06);
                vector<u8> blk;
                bool got = rx_block(blk, 1500000ULL);
                kw71_open_ok = false;
                cout << "KW71_JOB id=33 name=DIAGNOSE_ENDE status=OK cmd=0x06 reply="
                     << (got ? to_hex(blk) : "NONE") << "\n";
            } else {
                cout << "KW71_JOB id=33 name=DIAGNOSE_ENDE status=OK reply=NOT_OPEN\n";
            }
        } else {
            cout << "KW71_JOB id=" << j->id << " name=" << j->name
                 << " status=UNAVAILABLE reason=UNHANDLED_JOB\n";
        }
    }

    void print_state(const char* tag) {
        cout << fixed << setprecision(2)
             << tag
             << " idx=" << slot_index
             << " t=" << c.cycles
             << " rpm=" << plant.rpm
             << " tps=" << plant.tpsPct
             << " air_gs=" << plant.airGs
             << " fuel_gs=" << plant.fuelGs
             << " afr=" << plant.afr
             << " ign=" << plant.ignDeg
             << " nm=" << plant.torqueNm
             << " ect=" << plant.ectC
             << " vbatt=" << plant.vbatt
             << " ecu_frames=" << c.board.frames
             << " ecu_stream=" << c.board.stream
             << " ecu_fuel_word=" << plant.ecu.fuelWord
             << " ecu_cmd=0x" << hex << setw(2) << setfill('0') << static_cast<unsigned>(plant.ecu.cmd) << dec << setfill(' ')
             << " ecu_cyl=" << (plant.ecu.cmd & 7)
             << " ecu_wle=" << plant.ecu.fuelWord
             << " ecu_load_ms=" << plant.ecu.loadRaw * 0.05
             << " ecu_rpm=" << plant.ecu.rpmRaw * 40
             << " ecu_angle_raw=" << static_cast<unsigned>(plant.ecu.angleRaw)
             << " ecu_cut=" << int(plant.ecu.fuelCut())
             << " ecu_start=" << int(plant.ecu.startMode())
             << " lambda_afr=" << plant.lambdaAfr
             << " iac=" << plant.iacPct
             << " starter=" << int(plant.crankSeconds > 0.0)
             << " pedal=" << plant.pedalPct
             << " brake=" << plant.brakeNm
             << " vars=" << to_hex(vector<u8>(c.mem.begin() + 0xB0, c.mem.begin() + 0xE0))
             << " net=" << plant.netNm
             // Raw 10-bit inputs as wired to the ECU, then three ECU decisions: coil charge, purge duty, cylinder code.
             << " adc=" << c.analog[0] << "," << c.analog[2] << "," << c.analog[6] << "," << c.mux_analog[0] << "," << c.mux_analog[1]
             << " iat=" << plant.iatC
             << " dwell_raw=" << (c.mem[0x445A] | c.mem[0x445B] << 8)
             << " purge_raw=" << int(c.mem[0x46D0])
             << " idle_target=" << plant.ecu.idleTargetRaw * 10
             << " idle_share=" << plant.ecu.idleOpenShare * 100.0
             << " trk=" << track_hex()
             << " line=" << line_out()
             // Workshop view: session alive, idle valve drive %, purge valve register, lambda heater line, injector test pulses (count, mask, word)
             << " kw=" << int(kw71_open_ok)
             << " out=" << int(c.mem[0x86] | c.mem[0x87] << 8) / 50 << "," << int(c.mem[0x6002]) << "," << int((c.mem[0x1000] >> 6) & 1)
             << "," << c.board.tests << "," << int(c.board.test[2]) << "," << int(c.board.test[4] | c.board.test[5] << 8)
             << " res_j=" << setprecision(4) << plant.residualJ
             << " resets=" << c.resets
             << " wd_resets=" << c.wd_resets;
        if (why.on) { cout << " why=" << why.notes; why.notes.clear(); }
        cout << "\n";
    }
};

int main(int argc, char** argv) {
    string rom_path = "7951.bin";
    string mask_path = "mask.bin", car_path, m17, m173Board;
    bool m173Requested=false, m173Reset=false, m173ReferenceRequested=false;
    string m173Reference;
    bool selftest = false;
    bool v8 = false, ms40 = false; // 404 and 484
    unsigned knock[2] = {0, 0}; // where the program keeps the retard of each cylinder: the zone, the quick part
    unsigned meter = 0xD290; // the air meter curve of the 413; its relatives keep it a few bytes away
    for (int i = 1; i < argc; ++i) {
        string a = argv[i];
        if (a == "--selftest") selftest = true;
        else if (a == "--rom" && i + 1 < argc) rom_path = argv[++i];
        else if (a == "--mask" && i + 1 < argc) mask_path = argv[++i];
        else if (a == "--car" && i + 1 < argc) car_path = argv[++i];
        else if (a == "--v8") v8 = true;
        else if (a == "--ms40") ms40 = true;
        else if (a == "--m173-reset-prefix") m173Reset=true;
        else if (a == "--m173-reset-reference") {
            if(i+1>=argc){cerr<<"ERR late_m173_reset_reference_required\n";return 2;}
            m173Reference=argv[++i];m173ReferenceRequested=true;
            if(m173Reference.empty()){cerr<<"ERR late_m173_reset_reference_required\n";return 2;}
        }
        else if (a == "--m173-board") {
            if(i+1>=argc){cerr<<"ERR late_m173_board_required\n";return 2;}
            m173Board=argv[++i];m173Requested=true;
            if(m173Board!="660"&&m173Board!="661"){cerr<<"ERR late_m173_board_unknown\n";return 2;}
        }
        else if (a == "--m17" && i + 1 < argc) m17 = argv[++i]; // Motronic 1.3 and 1.7: what m17.inc has to know of the block
        else if (a == "--knock" && i + 2 < argc) for (unsigned& k : knock) k = static_cast<unsigned>(strtoul(argv[++i], nullptr, 16)) & 0x1FFF;
        else if (a == "--meter" && i + 1 < argc) meter = static_cast<unsigned>(strtoul(argv[++i], nullptr, 16)) & 0xFFFE;
    }

    if(m173Reset){
        if(!m173Requested||!m17.empty()||v8||ms40||selftest||!car_path.empty()){
            cerr<<"ERR late_m173_reset_explicit_profile_required\n";return 2;
        }
        return late_m173_reset::run(rom_path,mask_path,m173Board,m173Reference);
    }
    if(m173ReferenceRequested){cerr<<"ERR late_m173_reset_reference_requires_prefix_mode\n";return 2;}
    // Recognize the exact known 64 KiB M1.7.3 images before the legacy size-based
    // 80C196 dispatch. Explicit late board requests always fail closed on mismatch.
    if(ifstream f(rom_path,ios::binary|ios::ate); f && f.tellg()==65536){
        auto image=load_file(rom_path,65536);
        auto id=late_m173::identify(image);
        if(id){
            if((m173Requested&&m173Board!=id->board)||!m17.empty()||v8||ms40||selftest||!car_path.empty()){
                cerr<<"ERR late_m173_conflicting_profile\n";return 2;
            }
            return late_m173::run(image,mask_path,*id);
        }
    }
    if(m173Requested){cerr<<"ERR late_m173_unqualified_image\n";return 2;}
    if (!m17.empty()) return f17::run(rom_path, car_path, mask_path, m17);
#if __cplusplus >= 202002L
    if (ifstream f(rom_path, ios::binary | ios::ate); f && f.tellg() == 262144) return f41::run(rom_path, car_path);
#endif
    if (ifstream f(rom_path, ios::binary | ios::ate); f && f.tellg() == 65536) return ms40 ? f40::run(rom_path) : v8 ? f404::run(rom_path, meter, 0xC000, 0xEE00, knock[0], knock[1]) : f413::run(rom_path, meter, 0xD000, 0xFE00, knock[0], knock[1]); // the 80C196KB programs

    CoupledOwner owner;
    owner.init(rom_path, mask_path);

    if (selftest) {
        cout << "COUPLED_SELFTEST_START source=VIRTUAL_7951_12MHZ_COUPLED_M50B25 clock_hz=12000000\n";
        // Phase 1: Idle warmup (25 slots = 1.0s)
        owner.plant.pedalPct = 0.0;
        owner.plant.start_engine();
        for (int i = 0; i < 200; ++i) owner.run_slot();
        owner.print_state("PHASE1_IDLE");

        // Phase 2: Throttle step 45% (30 slots = 1.2s)
        owner.plant.pedalPct = 45.0;
        for (int i = 0; i < 30; ++i) owner.run_slot();
        owner.print_state("PHASE2_THROTTLE_45");

        // Phase 3: Apply brake load 35 Nm (25 slots = 1.0s)
        owner.plant.brakeNm = 35.0;
        for (int i = 0; i < 25; ++i) owner.run_slot();
        owner.print_state("PHASE3_LOAD_35NM");

        // Phase 4: Back to idle + live KW71 open / FS_LESEN / ACK on the SAME 12 MHz ECU
        owner.plant.pedalPct = 0.0;
        owner.plant.brakeNm = 0.0;
        // KB44 finding 149: stock wake is accepted only below CD=50 (2000 rpm). Let it settle first.
        for (int i = 0; i < 200; ++i) owner.run_slot();
        owner.kw71_open(0x10);
        owner.kw71_fs_lesen();
        owner.kw71_ack();
        for (int i = 0; i < 20; ++i) owner.run_slot();
        owner.print_state("PHASE4_POST_KW71");

        cout << ((owner.c.resets == 0 && owner.c.wd_resets == 0 && owner.kw71_open_ok)
            ? "COUPLED_SELFTEST_PASS\n" : "COUPLED_SELFTEST_FAIL\n");
        return (owner.c.resets == 0 && owner.c.wd_resets == 0 && owner.kw71_open_ok) ? 0 : 1;
    }

    // Interactive single-owner session loop (stdin/stdout)
    string line;
    while (getline(cin, line)) {
        istringstream iss(line);
        string cmd;
        if (!(iss >> cmd)) continue;
        if (cmd == "SLOT") {
            owner.run_slot();
            owner.print_state("FRAME");
        } else if (cmd == "RUN_SLOTS") {
            int n = 1;
            iss >> n;
            n = max(1, min(n, 500));
            for (int i = 0; i < n; ++i) owner.run_slot();
            owner.print_state("FRAME");
        } else if (cmd == "RUN_US") {
            // Fine steps for a serial line in real time: "RUN_US n [level delay_us]..." puts the K-line low or high at those moments.
            unsigned n = 1000; iss >> n; n = max(50u, min(n, 200000u));
            u64 from = owner.c.cycles, end = from + 12ULL * n; int level; unsigned at;
            while (iss >> level >> at) { while (owner.c.cycles < from + 12ULL * at) owner.tick(); owner.inputs = owner.c.board.in0 = static_cast<u8>((owner.inputs & 0xFE) | (level ? 1 : 0)); }
            while (owner.c.cycles < end) owner.tick();
            cout << "RUN rpm=" << owner.plant.rpm << " line=" << owner.line_out() << "\n";
        } else if (cmd == "KW71_HOLD") {
            // Engine life with an open DIS session: the tester keeps acknowledging, otherwise the 7951 hangs up in about 2 s.
            int n = 2;
            iss >> n;
            u64 end = owner.c.cycles + owner.slot_cycles * max(1, min(n, 50));
            while (owner.kw71_open_ok && owner.c.cycles < end) {
                vector<u8> blk;
                if (!owner.send_cmd(0x09) || !owner.rx_block(blk)) owner.kw71_open_ok = false;
            }
            while (owner.c.cycles < end) owner.run_slot();
            owner.print_state("FRAME");
        } else if (cmd == "SET_PEDAL") {
            double v = owner.plant.pedalPct;
            iss >> v;
            owner.plant.pedalPct = clamp_d(v, 0.0, 100.0);
            cout << "SET_OK pedal=" << owner.plant.pedalPct << "\n";
        } else if (cmd == "SET_LOAD") {
            double v = owner.plant.brakeNm;
            iss >> v;
            owner.plant.brakeNm = clamp_d(v, 0.0, 400.0);
            cout << "SET_OK brake_nm=" << owner.plant.brakeNm << "\n";
        } else if (cmd == "SET_COOLANT") {
            double v = owner.plant.ectC;
            iss >> v;
            owner.plant.ectC = clamp_d(v, -30.0, 110.0);
            cout << "SET_OK coolant=" << owner.plant.ectC << "\n";
        } else if (cmd == "SET_AIR") {
            double v = owner.plant.iatC;
            iss >> v;
            owner.plant.iatC = clamp_d(v, -30.0, 90.0);
            cout << "SET_OK air=" << owner.plant.iatC << "\n";
        } else if (cmd == "SET_VOLT") {
            double v = 0.0;
            iss >> v;
            owner.plant.volt = v > 0.0 ? clamp_d(v, 9.0, 16.0) : 0.0;
            cout << "SET_OK volt=" << owner.plant.volt << "\n";
        } else if (cmd == "SET_OPENING" || cmd == "SET_OPENING_ECU") { // in commands.inc, the same for every bench
            plant_command(cmd, iss, owner.plant, [](double) {});
        } else if (cmd == "SET_HARDWARE") {
            // SET_HARDWARE <injector flow ratio> <MAF reading ratio>
            double inj = 1.0, maf = 1.0;
            double shape = 0.0, litres = 0.0;
            iss >> inj >> maf >> shape >> litres;
            owner.plant.mafShape = clamp_d(shape, -0.3, 0.3);
            if (litres > 1.0) owner.plant.displacement = clamp_d(litres / 2.5, 0.6, 1.4);
            owner.plant.injectorScale = clamp_d(inj, 0.5, 2.0);
            owner.plant.mafScale = clamp_d(maf, 0.5, 2.0);
            cout << "SET_OK injectors=" << owner.plant.injectorScale << " maf=" << owner.plant.mafScale << "\n";
        } else if (cmd == "SET_RPM") {
            plant_command(cmd, iss, owner.plant, [](double) {});
        } else if (cmd == "SET_LEARNT") { // what the ECU of the car had learnt from its sensor: 4114, the share of every injection (/32768), 4116, air past the meter (its part falls with speed), 4118, a time of every injection. Signed.
            int share = 0, leak = 0, each = 0; iss >> share >> leak >> each; auto put = [&](unsigned a, int v) { owner.c.mem[a] = v & 255; owner.c.mem[a + 1] = v >> 8 & 255; };
            share = max(-6000, min(share, 6000)); put(0x4114, share); put(0x410E, share); put(0x4116, max(-32000, min(leak, 32000))); put(0x4118, max(-32000, min(each, 32000)));
            cout << "SET_OK learnt=" << share << "," << leak << "," << each << "\n";
        } else if (cmd == "SET_ENGINE") {
            // An engine measured on the car: name=value ... , lists as x:y,x:y. "off" = the illustrative one again.
            auto& e = owner.plant; string word; bool good = true;
            auto list = [](const string& t) { vector<pair<double, double>> v; istringstream q(t); double x, y; char a, b; while (q >> x >> a >> y) { if (a != ':' || (!v.empty() && x <= v.back().first)) return vector<pair<double, double>>{}; v.push_back({x, y}); if (!(q >> b)) break; } return v; };
            auto plain = [&] { e.own = {}; e.ownFilling.clear(); e.build = {}; e.build.plantThrottle = true; }; plain();
            while (iss >> word && word != "off") {
                auto at = word.find('='); string k = word.substr(0, at), t = at == string::npos ? "" : word.substr(at + 1); double v = atof(t.c_str());
                e.own.on = true;
                if (k == "leak") e.own.leak = clamp_d(v, 0.0, 6.0); else if (k == "sensor") e.own.sensorFrom = clamp_d(v, -100.0, 90.0);
                else if (k == "friction") e.build.friction = clamp_d(v, 5.0, 60.0); else if (k == "friction_rpm") e.build.frictionPerRpm = clamp_d(v, 0.0, 0.02);
                else if (k == "inertia") e.build.inertia = clamp_d(v, 0.05, 1.0); else if (k == "idle_nm") e.build.idleNm = clamp_d(v, -20.0, 60.0); else if (k == "thick_oil") e.build.thickOil = clamp_d(v, 0.0, 2.0);
                else if (k == "valve") good &= (e.own.valve = list(t)).size() > 1; else if (k == "throttle") good &= (e.own.throttle = list(t)).size() > 1; else if (k == "filling") good &= (e.ownFilling = list(t)).size() > 1;
                else good = false;
            }
            if (e.own.on && (e.own.valve.empty() || e.own.throttle.empty())) good = false;
            if (!good) plain();
            cout << (good ? "SET_OK engine=" : "ERR engine=") << e.own.on << "\n";
        } else if (cmd == "SET_MAF_CURVE") {
            // The sensor that is bolted on: 256 words, what air (firmware counts) gives every ADC step. The ECU table is not touched.
            string hex; iss >> hex;
            if (hex.size() != 1024 || hex.find_first_not_of("0123456789abcdefABCDEF") != string::npos) cout << "SET_ERR maf_curve\n";
            else {
                double top = 0;
                for (int i = 0; i < 256; ++i) owner.plant.mafCurve[i] = top = max(top, static_cast<double>(stoul(hex.substr(4 * i, 4), nullptr, 16)));
                cout << "SET_OK maf_curve\n";
            }
        } else if (cmd == "SET_FAULT") {
            string what; int on = 0;
            iss >> what >> on;
            auto& e = owner.plant;
            bool known = true;
            if (what == "maf") e.noMaf = on; else if (what == "tps") e.noTps = on;
            else if (what == "ect") e.noEct = on; else if (what == "iat") e.noIat = on;
            else if (what == "lambda") e.noLambda = on; else if (what == "cam") e.noCam = on;
            else if (what == "crank") e.noCrank = on;
            else if (what == "injector") e.deadInjectors = on ? 1u : 0u;
            else if (what == "ac") { // not a fault: air conditioning request
                owner.inputs = static_cast<u8>(on ? owner.inputs | 0x40 : owner.inputs & ~0x40);
                owner.c.board.in0 = owner.inputs;
            }
            else known = false;
            cout << (known ? "SET_OK fault=" : "ERR unknown_fault=") << what << "\n";
        } else if (cmd == "START_ENGINE") {
            owner.plant.start_engine();
            cout << "SET_OK engine=CRANKING\n";
        } else if (cmd == "SET_STARTER") {
            double v = 0.0;
            iss >> v;
            owner.plant.starterNm = clamp_d(v, 0.0, 60.0);
            cout << "SET_OK starter_nm=" << owner.plant.starterNm << "\n";
        } else if (cmd == "KW71_OPEN") {
            owner.kw71_open(0x10);
        } else if (cmd == "KW71_FS_LESEN") {
            owner.kw71_fs_lesen();
        } else if (cmd == "KW71_ACK") {
            owner.kw71_ack();
        } else if (cmd == "KW71_JOBS") {
            owner.kw71_list_jobs();
        } else if (cmd == "KW71_JOB") {
            string key, x, y; // optional: address (hex) or value, then length
            iss >> key >> x >> y;
            bool memory = key == "03" || key == "04";
            owner.kw71_run_job(key, x.empty() ? 0 : static_cast<unsigned>(strtoul(x.c_str(), nullptr, memory ? 16 : 10)),
                               y.empty() ? 0 : static_cast<unsigned>(strtoul(y.c_str(), nullptr, 10)));
        } else if (cmd == "KW71_RAW") {
            string hexstr;
            iss >> hexstr;
            vector<u8> payload;
            for (size_t i = 0; i + 1 < hexstr.size(); i += 2) {
                payload.push_back(static_cast<u8>(stoul(hexstr.substr(i, 2), nullptr, 16)));
            }
            if (!owner.kw71_open_ok || payload.empty()) {
                cout << "KW71_RAW status=UNAVAILABLE\n";
            } else {
                u8 next_seq = static_cast<u8>((owner.kw71_seq + 1) & 0xFF);
                vector<u8> req;
                req.push_back(static_cast<u8>(payload.size() + 2));
                req.push_back(next_seq);
                for (u8 b : payload) req.push_back(b);
                req.push_back(0x03);
                if (!owner.send_frame(req)) {
                    cout << "KW71_RAW tx=" << hexstr << " status=TX_ECHO_FAIL\n";
                } else {
                    vector<u8> blk;
                    if (owner.rx_block(blk, 3500000ULL))
                        cout << "KW71_RAW tx=" << hexstr << " status=REPLY raw=" << to_hex(blk) << "\n";
                    else
                        cout << "KW71_RAW tx=" << hexstr << " status=NO_REPLY\n";
                }
            }
        } else if (cmd == "READ_CAL") {
            string a, n;
            iss >> a >> n;
            unsigned long addr = strtoul(a.c_str(), nullptr, 16), len = strtoul(n.c_str(), nullptr, 10);
            if (addr < 0x6A00UL || len < 1 || len > 512 || addr + len > 0x799CUL) cout << "ERR read_range\n";
            else cout << "CAL " << to_hex(vector<u8>(owner.c.mem.begin() + 0x8000 + addr, owner.c.mem.begin() + 0x8000 + addr + len)) << "\n";
        } else if (cmd == "WRITE_CAL") {
            // WRITE_CAL <file offset hex> <expected hex> <new hex>: compare, write, read back.
            // Runs between complete CPU slots, so the firmware never sees a half-written cell.
            string a, was, now;
            iss >> a >> was >> now;
            unsigned long addr = strtoul(a.c_str(), nullptr, 16), len = now.size() / 2;
            bool hexOk = !now.empty() && now.size() % 2 == 0 && was.size() == now.size() &&
                (was + now).find_first_not_of("0123456789abcdef") == string::npos;
            if (!hexOk || addr < 0x6A00UL || len > 512 || addr + len > 0x799CUL) cout << "ERR write_format_or_range\n";
            else {
                auto at = owner.c.mem.begin() + 0x8000 + addr;
                string current = to_hex(vector<u8>(at, at + len));
                if (current != was) cout << "ERR stale_expected current=" << current << "\n";
                else {
                    for (size_t i = 0; i < len; ++i) at[i] = static_cast<u8>(stoul(now.substr(2 * i, 2), nullptr, 16));
                    cout << "WROTE " << to_hex(vector<u8>(at, at + len)) << "\n";
                }
            }
        } else if (cmd == "KSEND") {
            // KSEND <hex> <byte time> <gap>: queue bytes and return at once; the reply comes in the "line" field of later frames.
            string h; u64 byteTime = 0, gap = 0; iss >> h >> byteTime >> gap;
            if (h.empty() || h.size() % 2 || h.find_first_not_of("0123456789abcdef") != string::npos) cout << "ERR ksend_format\n";
            else {
                owner.c.echo = true;
                u64 at = max<u64>(owner.c.cycles, owner.lineIn.empty() ? 0 : owner.lineIn.back().first + gap);
                for (size_t i = 0; i < h.size(); i += 2) { at += byteTime; owner.lineIn.push_back({at, static_cast<u8>(stoul(h.substr(i, 2), nullptr, 16))}); at += gap; }
                cout << "KSENT\n";
            }
        } else if (cmd == "MAP_BODIES") {
            // MAP_BODIES <id:first:last+1 file offsets, hex>...: start recording table reads
            MapReads::owner.assign(65536, 0); string t; int n = 0;
            while (iss >> t) { unsigned id, a, b; char x, y; istringstream q(t); if (!(q >> dec >> id >> x >> hex >> a >> y >> b) || id > 255 || b > 0x8000) break; for (; a < b; ++a) MapReads::owner[a] = static_cast<u8>(id); ++n; }
            mcs96_device::read_hook = MapReads::hook;
            cout << "MAP_BODIES " << n << "\n";
        } else if (cmd == "MAP_READS") {
            cout << "MAP_READS"; for (size_t i = 1; i < MapReads::hits.size(); ++i) if (MapReads::hits[i]) cout << " " << i; cout << "\n"; MapReads::hits.fill(0);
        } else if (cmd == "WHY") { // WHY 1|0: the steps of the calculation come in the "why" field of every frame
            int v = 0; iss >> v; owner.why.on = v && owner.why.known; owner.why.notes.clear(); owner.why.open.clear(); owner.why.done.clear();
            Why::self = &owner.why; if (owner.why.on) mcs96_device::read_hook = Why::hook; else if (mcs96_device::read_hook == Why::hook) mcs96_device::read_hook = nullptr;
            cout << (owner.why.known ? "SET_OK why=" : "ERR why_program=") << v << "\n";
        } else if (cmd == "SET_INPUTS") { int v = 0; iss >> v; owner.inputs = owner.c.board.in0 = static_cast<u8>(v); cout << "SET_OK inputs=" << v << "\n";
        } else if (cmd == "KLINE") {
            // KLINE <hex or -> <byte time> <gap> <slots>: raw bytes on the single wire (times in CPU clocks), engine
            // keeps running; prints what the ECU sent. The ECU hears its own bytes, as on the real wire.
            string h; u64 byteTime = 0, gap = 0; int slots = 0;
            iss >> h >> byteTime >> gap >> slots;
            bool good = slots >= 1 && slots <= 5000 && (h == "-" || (h.size() % 2 == 0 && h.find_first_not_of("0123456789abcdef") == string::npos));
            if (!good) cout << "ERR kline_format\n";
            else {
                owner.c.echo = true;
                u64 at = owner.c.cycles;
                for (size_t i = 0; h != "-" && i < h.size(); i += 2) { at += byteTime; owner.lineIn.push_back({at, static_cast<u8>(stoul(h.substr(i, 2), nullptr, 16))}); at += gap; }
                size_t from = g_tx_wire.size();
                for (int i = 0; i < slots; ++i) owner.run_slot();
                vector<u8> out;
                for (size_t i = from; i < g_tx_wire.size(); ++i) out.push_back(g_tx_wire[i].byte);
                owner.tx_idx = g_tx_wire.size();
                cout << "KLINE " << to_hex(out) << "\n";
            }
        } else if (cmd == "POKE_ROM") {
            string addr_s, val_s;
            iss >> addr_s >> val_s;
            unsigned long addr = 0, val = 0;
            bool parsed = false;
            try {
                if (!addr_s.empty() && !val_s.empty()) {
                    addr = stoul(addr_s, nullptr, 16);
                    val = stoul(val_s, nullptr, 16);
                    parsed = true;
                }
            } catch (...) {
                parsed = false;
            }
            if (!parsed || addr < 0x6A00UL || addr > 0x799BUL || val > 0xFFUL) {
                cout << "ERR poke_out_of_cal_range addr=" << addr_s << " val=" << val_s << " allowed=0x6A00..0x799B\n";
            } else {
                u16 cpu_addr = static_cast<u16>(0x8000UL + addr);
                u8 old_v = owner.c.mem[cpu_addr];
                owner.c.mem[cpu_addr] = static_cast<u8>(val);
                cout << "POKE_OK addr=0x" << hex << uppercase << setw(4) << setfill('0') << addr
                     << " cpu=0x" << setw(4) << cpu_addr
                     << " old=0x" << setw(2) << static_cast<unsigned>(old_v)
                     << " new=0x" << setw(2) << static_cast<unsigned>(val)
                     << dec << nouppercase << "\n";
            }
        } else if (cmd == "STOP_ENGINE") {
            owner.plant.stalled = true;
            owner.plant.crankSeconds = owner.plant.starterNm = owner.plant.pedalPct = owner.plant.brakeNm = 0.0;
            cout << "SET_OK engine=STOPPED\n";
        } else if (cmd == "BYE" || cmd == "OFF") {
            cout << "BYE\n";
            break;
        } else {
            cout << "ERR unknown_cmd=" << cmd << "\n";
        }
        cout << flush;
    }
    return 0;
}
