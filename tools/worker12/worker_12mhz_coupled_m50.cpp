// Closed-loop 12 MHz virtual Bosch 405 / 7951.bin coupled to M50B25 engine physics.
// Zero changes to 7951.bin, mask.bin, core58.inc, board.inc.
// Uses pure hardware pin/port I/O:
//   - ECU -> Engine: 0x6040 SPI/latch frames counted in board.frames / board.stream / board.complete[]
//   - Engine -> ECU: 60-2 crank teeth (hsi_pin(1) + external_p23) + ADC channels (c.analog[], c.mux_analog[])
//   - Diagnostics:   pure UART KW71 (5-baud 0x10 init, ID blocks, FS_LESEN 0x07, ACK 0x09)
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <functional>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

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

static double clamp_d(double v, double lo, double hi) {
    return max(lo, min(hi, v));
}

static const int kNtcTable[1024] = {194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,185,185,185,185,178,178,178,178,172,172,172,172,167,167,167,167,162,162,162,162,157,157,157,157,153,153,153,153,150,150,150,150,146,146,146,146,143,143,143,143,140,140,140,140,138,138,138,138,135,135,135,135,133,133,133,133,130,130,130,130,128,128,128,128,126,126,126,126,124,124,124,124,122,122,122,122,120,120,120,120,119,119,119,119,117,117,117,117,115,115,115,115,114,114,114,114,112,112,112,112,111,111,111,111,110,110,110,110,108,108,108,108,107,107,107,107,106,106,106,106,104,104,104,104,103,103,103,103,102,102,102,102,101,101,101,101,100,100,100,100,99,99,99,99,98,98,98,98,97,97,97,97,96,96,96,96,95,95,95,95,94,94,94,94,93,93,93,93,92,92,92,92,91,91,91,91,90,90,90,90,89,89,89,89,88,88,88,88,87,87,87,87,86,86,86,86,86,86,86,86,85,85,85,85,84,84,84,84,83,83,83,83,82,82,82,82,82,82,82,82,81,81,81,81,80,80,80,80,80,80,80,80,79,79,79,79,78,78,78,78,77,77,77,77,77,77,77,77,76,76,76,76,75,75,75,75,75,75,75,75,74,74,74,74,73,73,73,73,73,73,73,73,72,72,72,72,71,71,71,71,71,71,71,71,70,70,70,70,70,70,70,70,69,69,69,69,68,68,68,68,68,68,68,68,67,67,67,67,67,67,67,67,66,66,66,66,66,66,66,66,65,65,65,65,64,64,64,64,64,64,64,64,63,63,63,63,63,63,63,63,62,62,62,62,62,62,62,62,61,61,61,61,60,60,60,60,60,60,60,60,60,60,60,60,59,59,59,59,59,59,59,59,58,58,58,58,58,58,58,58,57,57,57,57,57,57,57,57,56,56,56,56,56,56,56,56,55,55,55,55,55,55,55,55,54,54,54,54,54,54,54,54,53,53,53,53,53,53,53,53,52,52,52,52,52,52,52,52,51,51,51,51,51,51,51,51,50,50,50,50,50,50,50,50,49,49,49,49,49,49,49,49,48,48,48,48,48,48,48,48,47,47,47,47,47,47,47,47,47,47,47,47,46,46,46,46,46,46,46,46,45,45,45,45,45,45,45,45,44,44,44,44,44,44,44,44,43,43,43,43,43,43,43,43,43,43,43,43,42,42,42,42,42,42,42,42,41,41,41,41,41,41,41,41,40,40,40,40,40,40,40,40,39,39,39,39,39,39,39,39,39,39,39,39,38,38,38,38,38,38,38,38,37,37,37,37,37,37,37,37,36,36,36,36,36,36,36,36,35,35,35,35,35,35,35,35,35,35,35,35,34,34,34,34,34,34,34,34,33,33,33,33,33,33,33,33,32,32,32,32,32,32,32,32,31,31,31,31,31,31,31,31,31,31,31,31,30,30,30,30,30,30,30,30,29,29,29,29,29,29,29,29,28,28,28,28,28,28,28,28,27,27,27,27,27,27,27,27,26,26,26,26,26,26,26,26,26,26,26,26,25,25,25,25,25,25,25,25,24,24,24,24,24,24,24,24,23,23,23,23,23,23,23,23,22,22,22,22,22,22,22,22,21,21,21,21,21,21,21,21,20,20,20,20,20,20,20,20,19,19,19,19,19,19,19,19,19,19,19,19,18,18,18,18,18,18,18,18,17,17,17,17,17,17,17,17,16,16,16,16,16,16,16,16,15,15,15,15,14,14,14,14,14,14,14,14,13,13,13,13,13,13,13,13,12,12,12,12,12,12,12,12,11,11,11,11,11,11,11,11,10,10,10,10,10,10,10,10,9,9,9,9,9,9,9,9,8,8,8,8,7,7,7,7,7,7,7,7,6,6,6,6,6,6,6,6,5,5,5,5,4,4,4,4,4,4,4,4,3,3,3,3,2,2,2,2,2,2,2,2,1,1,1,1,0,0,0,0,0,0,0,0,-1,-1,-1,-1,-2,-2,-2,-2,-3,-3,-3,-3,-3,-3,-3,-3,-4,-4,-4,-4,-5,-5,-5,-5,-6,-6,-6,-6,-6,-6,-6,-6,-7,-7,-7,-7,-8,-8,-8,-8,-9,-9,-9,-9,-10,-10,-10,-10,-11,-11,-11,-11,-12,-12,-12,-12,-13,-13,-13,-13,-14,-14,-14,-14,-15,-15,-15,-15,-16,-16,-16,-16,-17,-17,-17,-17,-18,-18,-18,-18,-20,-20,-20,-20,-21,-21,-21,-21,-22,-22,-22,-22,-24,-24,-24,-24,-25,-25,-25,-25,-27,-27,-27,-27,-29,-29,-29,-29,-31,-31,-31,-31,-33,-33,-33,-33,-35,-35,-35,-35,-38,-38,-38,-38,-41,-41,-41,-41,-45,-45,-45,-45,-49,-49,-49,-49,-56,-56,-56,-56,-65,-65,-65,-65};
static int ntc_temp_to_raw10(double tempC) {
    int best = 512;
    double bestDiff = 1e9;
    for (int i = 0; i < 1024; ++i) {
        double d = fabs(static_cast<double>(kNtcTable[i]) - tempC);
        if (d < bestDiff) { bestDiff = d; best = i; }
    }
    return best;
}


struct M50B25CoupledPlant {
    // Same mechanical constants as studio/v2/host/EngineCoupling.cs
    static constexpr double Inertia = 0.22;     // kg*m^2
    static constexpr double Eta = 0.32;
    static constexpr double RadPerRpm = 3.14159265358979323846 / 30.0;
    static constexpr double LhvJg = 43000.0;    // J/g

    double rpm = 850.0;
    double ectC = 82.0;
    double iatC = 28.0;
    double vbatt = 13.8;
    double pedalPct = 12.0;
    double brakeNm = 0.0;
    double starterNm = 0.0;
    double airGs = 3.6;
    double fuelGs = 0.25;
    double afr = 14.7;
    double torqueNm = 0.0;
    double tpsPct = 12.0;
    double iacPct = 28.0;
    double ignDeg = 12.0;
    double residualJ = 0.0;
    u32 lastFramesSeen = 0;
    u32 lastStreamSeen = 0;
    u16 lastFuelWord = 0;
    u16 lastStreamWordLe = 0;
    u8 lastStreamCmd = 0;
    u8 lastStreamCyl = 0;
    int lastAngleRaw = 0;
    bool ecuCommandActive = false;

    void step(double dt, u32 framesNow, u32 streamNow, const u8* complete, unsigned compSize) {
        // Observe real 5-byte 0x6040 stream frames (VM59_Frame_Audit_09: cmd=b[2], low3=b[2]&7, wle=b[3..4] LE == ram44d8)
        if (streamNow != lastStreamSeen && compSize == 5) {
            lastStreamSeen = streamNow;
            lastStreamCmd = complete[2];
            lastStreamCyl = static_cast<u8>(complete[2] & 0x07);
            lastStreamWordLe = static_cast<u16>(complete[3] | (complete[4] << 8));
            ecuCommandActive = (lastStreamWordLe > 0 || lastFuelWord > 0);
        }
        // Observe real 9-byte 55 AA frames emitted by 7951.bin
        if (framesNow != lastFramesSeen && compSize >= 9 && complete[0] == 0x55 && complete[1] == 0xAA) {
            lastFramesSeen = framesNow;
            lastFuelWord = static_cast<u16>((complete[2] << 8) | complete[3]);
            lastAngleRaw = complete[4];
            ecuCommandActive = (lastFuelWord > 0 || lastStreamWordLe > 0);
        }

        // Throttle & simple closed-loop idle air controller
        double targetIac = (pedalPct < 2.0) ? clamp_d(iacPct + (850.0 - rpm) * 0.04, 15.0, 65.0) : 22.0;
        iacPct += (targetIac - iacPct) * min(1.0, dt * 6.0);
        tpsPct += (pedalPct - tpsPct) * min(1.0, dt * 14.0);

        // Stopped engine: clean zero flow/fuel/torque (no phantom fuel when rpm == 0)
        if (rpm < 20.0 && starterNm < 1.0) {
            airGs = 0.0;
            fuelGs = 0.0;
            afr = 0.0;
            torqueNm = 0.0;
            ignDeg = 0.0;
            residualJ = 0.0;
            return;
        }

        // Air mass flow (g/s) scaled for M50B25 (~2.5L 6-cyl)
        double effOpen = clamp_d(tpsPct * 0.85 + iacPct * 0.22, 2.0, 100.0);
        double airflowTarget = (0.12 + 0.0042 * rpm) * (0.28 + 0.025 * effOpen);
        airGs += (airflowTarget - airGs) * min(1.0, dt * 10.0);

        // Fuel delivery coupled to ECU frame activity + smooth load enrichment (idle ~14.7, cruise ~14.5, load ~13.0, WOT ~12.4)
        double targetAfr = 14.7;
        if (tpsPct > 20.0) targetAfr = 14.7 - min(2.3, (tpsPct - 20.0) * 0.035);
        double fuelBase = airGs / targetAfr;
        double ecuTrim = 1.0;
        if (lastStreamWordLe > 0) {
            ecuTrim = clamp_d(0.95 + (static_cast<double>(lastStreamWordLe) / 4096.0) * 0.10, 0.92, 1.12);
        } else if (ecuCommandActive && lastFuelWord > 0) {
            ecuTrim = clamp_d(0.94 + (static_cast<double>(lastFuelWord % 256) / 255.0) * 0.12, 0.92, 1.08);
        }
        fuelGs = max(0.0, fuelBase * ecuTrim);
        afr = (fuelGs > 1e-4) ? clamp_d(airGs / fuelGs, 9.5, 22.0) : 0.0;

        // Torque & rotational dynamics matching EngineCoupling.Integrate
        double w = max(0.0, rpm * RadPerRpm);
        double angleDeg = clamp_d(12.0 + 0.0025 * rpm - 0.14 * tpsPct, -5.0, 42.0);
        ignDeg = angleDeg;
        double sparkEff = exp(-0.5 * pow((angleDeg - 20.0) / 35.0, 2.0));
        double burnedGs = (w > 1.0) ? min(fuelGs, airGs / 14.7) : 0.0;
        double powerW = burnedGs * LhvJg * Eta * sparkEff;
        double frictionNm = 9.0 + 0.0028 * rpm;
        double pumpingNm = 4.0 + 0.0012 * rpm * (1.0 - tpsPct / 140.0);
        double extNm = starterNm - brakeNm - frictionNm - pumpingNm;

        double k = dt / (2.0 * Inertia);
        double a = w + k * extNm;
        double root = sqrt(max(0.0, a * a + 4.0 * k * powerW));
        double mid = (powerW <= 0.0) ? max(0.0, a) : (a >= 0.0 ? (a + root) / 2.0 : 2.0 * k * powerW / (root - a));
        torqueNm = (powerW > 0.0 && mid > 0.0) ? min(320.0, powerW / mid) : 0.0;

        double netNm = extNm + torqueNm;
        double w1 = clamp_d(w + netNm * dt / Inertia, 0.0, 6800.0 * RadPerRpm);
        double theta = 0.5 * (w + w1) * dt;
        double shaftDeltaJ = 0.5 * Inertia * (w1 * w1 - w * w);
        residualJ = (torqueNm + starterNm - brakeNm - frictionNm - pumpingNm) * theta - shaftDeltaJ;
        rpm = w1 / RadPerRpm;

        // Thermal & electrical state
        double heatRate = (rpm > 300.0) ? (0.04 + 0.0012 * torqueNm) : 0.0;
        double coolRate = (ectC - 25.0) * (ectC > 92.0 ? 0.025 : 0.004);
        ectC = clamp_d(ectC + (heatRate - coolRate) * dt, 10.0, 115.0);
        vbatt = (rpm > 500.0) ? 13.85 : 12.15;
    }

    // Map physical M50B25 state -> exact 10-bit ADC channels matching stock 7951.bin + Kw71Scales.cs
    void apply_adc(mcs96_device& dev) const {
        dev.analog[0] = static_cast<u16>(clamp_d(110.0 + airGs * 18.0, 60.0, 980.0));    // ch 0: MAF
        dev.analog[2] = static_cast<u16>(clamp_d(100.0 + tpsPct * 8.0, 60.0, 960.0));     // ch 2: TPS
        dev.analog[3] = static_cast<u16>(clamp_d(vbatt / 0.017025, 300.0, 950.0));        // ch 3: VBATT
        double nbV = (afr < 14.5) ? 0.78 : (afr > 14.9 ? 0.14 : 0.45 + (14.7 - afr) * 0.8);
        dev.analog[6] = static_cast<u16>(clamp_d(nbV / 0.00125, 20.0, 980.0));            // ch 6: Narrowband O2
        int iatRaw = ntc_temp_to_raw10(iatC);
        int ectRaw = ntc_temp_to_raw10(ectC);
        dev.analog[7] = static_cast<u16>(iatRaw);                                         // ch 7: IAT NTC
        dev.mux_analog[0] = static_cast<u16>(iatRaw);
        dev.mux_analog[1] = static_cast<u16>(ectRaw);                                     // ch 8: ECT NTC
    }
};

struct CoupledOwner {
    mcs96_device c;
    M50B25CoupledPlant plant;
    u64 slot_cycles = 480000ULL; // 40 ms @ 12 MHz
    u64 slot_index = 0;
    double ne = 270000.0, pr = 0.0;
    unsigned hs = 1, ri = 0;
    bool pd = false;
    function<void(mcs96_device&)> crank_cb;
    size_t tx_idx = 0;
    u8 kw71_seq = 0;
    bool kw71_open_ok = false;

    void init(const string& rom_path, const string& mask_path) {
        auto rom = load_file(rom_path, 32768);
        auto mask = load_file(mask_path, 8192);
        copy(rom.begin(), rom.end(), c.mem.begin() + 32768);
        copy(mask.begin(), mask.end(), c.mem.begin() + 8192);
        c.device_reset();
        c.echo = false;
        c.mux_enabled = true;
        c.board.configure(32);
        c.external_p23 = 1;
        c.board.in0 = 0xFF;
        plant.apply_adc(c);
        c.serial_observer = uart_tx_wire_tap;

        crank_cb = [this](mcs96_device& dev) {
            if (plant.rpm < 1.0) return;
            double safe_rpm = max(plant.rpm, 120.0);
            double ht = 6000000.0 / safe_rpm;
            if (static_cast<double>(dev.cycles) >= ne) {
                if (hs <= 116) dev.hsi_pin(1, (hs % 2) != 0);
                if (hs == 3 && (ri % 2) == 1) {
                    dev.external_p23 = 0;
                    pd = true;
                    pr = ne + 11250.0;
                }
                ne = max(ne + ht, static_cast<double>(dev.cycles) + ht * 0.5);
                if (++hs > 120) { hs = 1; ri++; }
            }
            if (pd && static_cast<double>(dev.cycles) >= pr) {
                dev.external_p23 = 1;
                pd = false;
            }
        };
        c.inject = [](mcs96_device& d, void* p) {
            (*static_cast<function<void(mcs96_device&)>*>(p))(d);
        };
        c.context = &crank_cb;
    }

    void run_cycles(u64 dc) {
        u64 target = c.cycles + dc;
        while (c.cycles < target) {
            step(c);
            c.board.advance(c.cycles);
        }
    }

    void run_slot() {
        plant.apply_adc(c);
        run_cycles(slot_cycles);
        plant.step(0.04, c.board.frames, c.board.stream, c.board.complete, c.board.size);
        slot_index++;
    }

    bool wait_tx(u64 max_cycles) {
        u64 end = c.cycles + max_cycles;
        while (c.cycles < end) {
            step(c);
            c.board.advance(c.cycles);
            if (tx_idx < g_tx_wire.size()) return true;
        }
        return false;
    }

    WireTxByte pop_tx() { return g_tx_wire[tx_idx++]; }

    void send_rx(u8 b) {
        run_cycles(8000ULL);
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
            c.board.in0 = frame[i] ? 0x01 : 0x00;
            run_cycles(1600000ULL);
        }
        c.board.in0 = 0xFF;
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
        for (int i = 0; i < 8; ++i) {
            vector<u8> blk;
            if (!rx_block(blk)) break;
            blocks++;
            if (blk.size() >= 4 && blk[2] == 0x09) break;
            if (!send_cmd(0x09)) break;
        }
        kw71_open_ok = (blocks >= 1);
        cout << "KW71_ID status=" << (kw71_open_ok ? "OK" : "UNAVAILABLE")
             << " init=" << to_hex(initb) << " blocks=" << blocks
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

    void kw71_run_job(const string& key) {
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
            vector<u8> blk;
            if (kw71_read_mem(0x01, 0x00CD, 2, blk))
                cout << "KW71_JOB id=03 name=RAM_LESEN status=READ addr=0x00CD raw=" << to_hex(blk) << "\n";
            else
                cout << "KW71_JOB id=03 name=RAM_LESEN status=UNAVAILABLE reason=NO_REPLY\n";
        } else if (id == "04") {
            vector<u8> blk;
            if (kw71_read_mem(0x03, 0x8068, 4, blk))
                cout << "KW71_JOB id=04 name=ROM_LESEN status=READ addr=0x8068 raw=" << to_hex(blk) << "\n";
            else
                cout << "KW71_JOB id=04 name=ROM_LESEN status=UNAVAILABLE reason=NO_REPLY\n";
        } else if (id == "05") {
            vector<u8> blk;
            if (kw71_read_adc(0, blk)) {
                int raw10 = (blk[3] << 8) | blk[4];
                cout << "KW71_JOB id=05 name=ADC_LESEN status=READ ch=0 raw10=" << raw10 << " raw=" << to_hex(blk) << "\n";
            } else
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
                // Actuator test: KW71 cmd 0x04 with actuator subcode (0x01..0x06 EV, 0x07 TEV, 0x08 LL, 0x09 LSH)
                u8 act = static_cast<u8>(stoi(id) - 8);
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
            if (!kw71_open_ok) {
                cout << "KW71_JOB id=29 name=UPROG_AUS status=UNAVAILABLE reason=NOT_IDENTIFIED\n";
            } else if (!send_cmd(0x0C)) {
                cout << "KW71_JOB id=29 name=UPROG_AUS status=UNAVAILABLE reason=TX_ECHO_FAIL\n";
            } else {
                vector<u8> blk;
                if (rx_block(blk)) {
                    u8 rcmd = (blk.size() >= 3) ? blk[2] : 0;
                    cout << "KW71_JOB id=29 name=UPROG_AUS status=" << (rcmd == 0x09 ? "ACK" : (rcmd == 0x0A ? "NAK_0x0A" : "REPLY"))
                         << " cmd=0x0C rcmd=0x" << hex << setw(2) << setfill('0') << static_cast<unsigned>(rcmd) << dec
                         << " raw=" << to_hex(blk) << "\n";
                } else {
                    cout << "KW71_JOB id=29 name=UPROG_AUS status=UNAVAILABLE reason=NO_REPLY cmd=0x0C\n";
                }
            }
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
                vector<u8> req = {0x06, next_seq, 0x22, 0x01, 0x00, 0x00, 0x03};
                if (!send_frame(req)) {
                    cout << "KW71_JOB id=31 name=CO_ABGLEICH_VERSTELLEN status=UNAVAILABLE reason=TX_ECHO_FAIL\n";
                } else {
                    vector<u8> blk;
                    if (rx_block(blk)) {
                        u8 rcmd = (blk.size() >= 3) ? blk[2] : 0;
                        cout << "KW71_JOB id=31 name=CO_ABGLEICH_VERSTELLEN status=" << (rcmd == 0x0A ? "NAK_0x0A" : "REPLY")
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

    void print_state(const char* tag) const {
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
             << " ecu_fuel_word=" << plant.lastFuelWord
             << " ecu_cmd=0x" << hex << setw(2) << setfill('0') << static_cast<unsigned>(plant.lastStreamCmd) << dec << setfill(' ')
             << " ecu_cyl=" << static_cast<unsigned>(plant.lastStreamCyl)
             << " ecu_wle=" << plant.lastStreamWordLe
             << " res_j=" << setprecision(4) << plant.residualJ
             << " resets=" << c.resets
             << " wd_resets=" << c.wd_resets << "\n";
    }
};

int main(int argc, char** argv) {
    string rom_path = "7951.bin";
    string mask_path = "mask.bin";
    bool selftest = false;
    for (int i = 1; i < argc; ++i) {
        string a = argv[i];
        if (a == "--selftest") selftest = true;
        else if (a == "--rom" && i + 1 < argc) rom_path = argv[++i];
        else if (a == "--mask" && i + 1 < argc) mask_path = argv[++i];
    }

    CoupledOwner owner;
    owner.init(rom_path, mask_path);

    if (selftest) {
        cout << "COUPLED_SELFTEST_START source=VIRTUAL_7951_12MHZ_COUPLED_M50B25 clock_hz=12000000\n";
        // Phase 1: Idle warmup (25 slots = 1.0s)
        owner.plant.pedalPct = 8.0;
        for (int i = 0; i < 25; ++i) owner.run_slot();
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
        owner.plant.pedalPct = 8.0;
        owner.plant.brakeNm = 0.0;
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
        } else if (cmd == "SET_PEDAL") {
            double v = owner.plant.pedalPct;
            iss >> v;
            owner.plant.pedalPct = clamp_d(v, 0.0, 100.0);
            cout << "SET_OK pedal=" << owner.plant.pedalPct << "\n";
        } else if (cmd == "SET_LOAD") {
            double v = owner.plant.brakeNm;
            iss >> v;
            owner.plant.brakeNm = clamp_d(v, 0.0, 180.0);
            cout << "SET_OK brake_nm=" << owner.plant.brakeNm << "\n";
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
            string key;
            iss >> key;
            owner.kw71_run_job(key);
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
            owner.plant.rpm = 0.0;
            owner.plant.pedalPct = 0.0;
            owner.plant.tpsPct = 0.0;
            owner.plant.airGs = 0.0;
            owner.plant.fuelGs = 0.0;
            owner.plant.afr = 0.0;
            owner.plant.torqueNm = 0.0;
            owner.plant.ignDeg = 0.0;
            owner.plant.residualJ = 0.0;
            owner.plant.brakeNm = 180.0;
            owner.plant.starterNm = 0.0;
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
