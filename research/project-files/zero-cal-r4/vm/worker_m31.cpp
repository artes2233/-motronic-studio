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


// What the running firmware commanded during the last slot.
//   fuelWord : bytes 3..4 of the accepted 5-byte 0x6040 frame (== RAM 44D8), one per cylinder event.
//   angleRaw : RAM 00AE, the byte BMW DME31 displays as "Zuendung" = 78 - 0.75*x deg.
//   loadRaw  : RAM 00D2, DME31 "Last" = 0.05*x ms; rpmRaw : RAM 00CD, DME31 rpm = 40*x.
// These are the ECU's own digital values. They are NOT a measured injector pulse or spark edge.
struct EcuCommand {
    u32 frames = 0;      // new fuel frames in this slot
    u32 liveFrames = 0;  // of them, for cylinders with a working injector
    u16 fuelWord = 0;
    u32 deliveredCounts = 0; // sum over the slot: 0 for cut frames, start frames scaled
    u8 cmd = 0;
    bool startMode() const { return (cmd & 0x80) != 0; } // set in every frame of start state B6.2
    bool fuelCut() const { return (cmd & 0x40) != 0; }   // KB44 findings 147/181: cut while the word stays nonzero
    u8 angleRaw = 0, loadRaw = 0, rpmRaw = 0, idleTargetRaw = 0;
    double idleOpenShare = 0.35; // HSO2 high time / slot
};

// Bench model of the M50B25. Fuel and spark come ONLY from EcuCommand: no host mixture or
// ignition formula. Air, friction and heat are illustrative bench parameters, not a dyno calibration.
struct M50B25CoupledPlant {
    static constexpr double Inertia = 0.22;     // kg*m^2
    static constexpr double Eta = 0.4063;       // indicated efficiency, full load, best spark
    static constexpr double RadPerRpm = 3.14159265358979323846 / 30.0;
    static constexpr double LhvJg = 43000.0;    // J/g
    static constexpr double Stoich = 14.7;

    // Two fixed bench scales. They never adapt at run time, so a changed map changes the mixture.
    // Digital full-load value W44CE=8000 (8 ms on the DME31 scale) := 0.463 g air per cylinder.
    static inline double Inj = 1.0, Disp = 1.0; // injector flow (from ROM constant EA16) and displacement, both relative to the M50B25/7951
    static inline double AirGPerLoadCount = 0.5065 / 8000.0;
    // Fuel word 1.016 x load on the stock 7951 at warm part load := lambda 1.
    static inline double FuelGPerWord = AirGPerLoadCount / Stoich / 1.016;
    // Start-state frames carry small words (about 1300 at 82 C) and a separate mode bit. How the output
    // ASIC times them is unknown, so this gain is a bench ASSUMPTION giving a near-stoichiometric warm crank.
    static constexpr unsigned StartWordGain = 4;
    // Firmware identity measured on 7951: W44CE = MAF_TABLE[ADC0/4] * 32606 / rpm.
    static inline double LoadRpmPerMaf = 21737.0;

    double rpm = 0.0;          // the engine is started by cranking, never by assigning a speed
    double crankSeconds = 0.0; // automatic starter time left
    double ectC = 82.0;
    double iatC = 28.0;
    double vbatt = 13.8;
    double pedalPct = 0.0;
    double brakeNm = 0.0;
    double starterNm = 0.0;
    double airGs = 0.0;
    double fuelGs = 0.0;
    double afr = 0.0;
    double lambdaAfr = 14.7;   // delayed exhaust mixture seen by the narrowband sensor
    double torqueNm = 0.0;
    double tpsPct = 0.0;
    double iacPct = 30.0;
    double runSeconds = 0.0;
    double ignDeg = NAN;
    double residualJ = 0.0;
    double secondsSinceFuel = 0.0;
    double countsPerCylinder = 0.0;
    EcuCommand ecu;
    double netNm = 0.0;        // crankshaft torque after friction and pumping
    // Hardware fitted to the bench engine. The firmware is never told about it.
    double injectorScale = 1.0; // real injector flow / stock
    double mafScale = 1.0;      // reading of the fitted sensor / stock sensor at the same air flow
    bool noMaf = false, noTps = false, noEct = false, noIat = false, noLambda = false, noCam = false, noCrank = false;
    unsigned deadInjectors = 0; // bit per command index 0..5
    vector<double> mafCurve;   // stock sensor transfer (256 points), captured once from the ROM

    // The physical sensor does not change when the user edits the ECU's own MAF table.
    void capture_maf(const vector<u8>& rom) {
        mafCurve.resize(256);
        for (int i = 0; i < 256; ++i) { unsigned t = (rom[0x7DDA] << 8 | rom[0x7DDB]) + 2 - 0x8000; mafCurve[i] = rom[t + 2 * i] | (rom[t + 2 * i + 1] << 8); }
    }

    double maf_adc() const {
        // g/s -> firmware MAF counts: airPerCyl = airGs*20/rpm, load = airPerCyl/AirGPerLoadCount.
        double want = airGs * mafScale * 20.0 / AirGPerLoadCount / LoadRpmPerMaf;
        if (mafCurve.empty() || want <= mafCurve.front()) return 0.0;
        for (int i = 1; i < 256; ++i)
            if (want <= mafCurve[i]) {
                double span = mafCurve[i] - mafCurve[i - 1];
                return 4.0 * (i - 1 + (span > 0 ? (want - mafCurve[i - 1]) / span : 1.0));
            }
        return 1020.0;
    }

    // Filling curve fitted on this bench so that full-throttle net torque passes BMW's two published points
    // for the non-VANOS M50B25: 245 Nm at 4700 rpm and 141 kW at 5900 rpm. Everything between is interpolation.
    static double volumetric(double rpmNow) {
        static const double R[] = {0, 1000, 2000, 3000, 4000, 4700, 5300, 5900, 6500, 7000};
        static const double V[] = {0.766, 0.820, 0.875, 0.941, 1.028, 1.083, 1.078, 1.050, 0.963, 0.875};
        for (int i = 1; i < 10; ++i)
            if (rpmNow <= R[i]) return V[i - 1] + (V[i] - V[i - 1]) * (rpmNow - R[i - 1]) / (R[i] - R[i - 1]);
        return V[9];
    }

    static double best_spark(double rpmNow, double fill) {
        return clamp_d(12.0 + 0.0030 * rpmNow + 14.0 * (1.0 - fill), 8.0, 45.0);
    }

    static constexpr double StarterStallNm = 65.0, StarterFreeRpm = 330.0;
    void start_engine(double seconds = 6.0) { crankSeconds = seconds; stalled = false; }
    bool stalled = false; // combustion off with the ignition on: the shaft coasts down by friction

    void step(double dt, const EcuCommand& now) {
        ecu = now;
        if (crankSeconds > 0.0) {
            crankSeconds = rpm > 480.0 ? 0.0 : crankSeconds - dt;
            starterNm = crankSeconds > 0.0 ? max(0.0, StarterStallNm * (1.0 - rpm / StarterFreeRpm)) : 0.0;
        }
        bool cranking = crankSeconds > 0.0;
        tpsPct += (pedalPct - tpsPct) * min(1.0, dt * 14.0);
        // Idle valve: driven only by the firmware. HSO2/HSO3 are complementary; the HSO2 share rises when
        // speed is below the target in RAM AB and when the engine is cold, so it is the opening winding.
        // The share->opening line and lag are bench parameters.
        double valve = clamp_d(6.0 + 0.9 * (now.idleOpenShare * 100.0 - 20.0), 2.0, 95.0);
        iacPct += (valve - iacPct) * min(1.0, dt * 8.0);

        if (rpm < 20.0 && starterNm < 1.0 && !cranking) {
            rpm = airGs = fuelGs = afr = torqueNm = netNm = residualJ = 0.0;
            ignDeg = NAN;
            vbatt = 12.15;
            return;
        }

        // Air: throttle + idle valve restriction in series with the engine's own pumping capacity.
        double strokesPerS = rpm / 20.0; // six cylinders, four-stroke
        double ve = volumetric(rpm);
        double capacity = 0.49 * Disp * ve * strokesPerS;
        double opening = 0.6 + 0.11 * iacPct + 420.0 * pow(tpsPct / 100.0, 1.7);
        double airflowTarget = capacity * opening / sqrt(capacity * capacity + opening * opening + 1e-9);
        airGs += (airflowTarget - airGs) * min(1.0, dt * 10.0);
        double fill = capacity > 0 ? clamp_d(airGs / capacity, 0.0, 1.0) : 0.0;

        // Fuel: accepted 0x6040 word, once per cylinder event. No recent frame means no injection.
        secondsSinceFuel = now.frames > 0 ? 0.0 : secondsSinceFuel + dt;
        if (now.liveFrames > 0) countsPerCylinder = static_cast<double>(now.deliveredCounts) / now.liveFrames;
        else if (now.frames > 0) countsPerCylinder = 0.0;
        int dead = 0;
        for (int i = 0; i < 6; ++i) dead += deadInjectors >> i & 1;
        double firing = (6 - dead) / 6.0;
        bool injecting = countsPerCylinder > 0.0 && secondsSinceFuel < 0.30;
        fuelGs = injecting ? countsPerCylinder * FuelGPerWord * injectorScale * strokesPerS : 0.0;

        // Cold fuel does not all evaporate. Illustrative fraction, 1.0 for a warm engine.
        double cold = clamp_d(80.0 - ectC, 0.0, 110.0);
        double vapCrank = exp(-cold / 46.0), vapRun = 1.0 - 0.0016 * cold;
        // Cold intake walls hold fuel back for the first half-minute; the stock after-start maps expect it.
        runSeconds = rpm > 300.0 ? runSeconds + dt : 0.0;
        vapRun -= 0.45 * pow(cold / 90.0, 3.0) * exp(-runSeconds / 25.0);
        double runShare = now.startMode() ? 0.15 * clamp_d((rpm - 350.0) / 450.0, 0.0, 1.0) : 1.0;
        double vapourGs = fuelGs * (vapCrank + (vapRun - vapCrank) * runShare);
        afr = vapourGs > 1e-4 ? airGs / vapourGs : 0.0;
        double seen = afr > 0 ? clamp_d(afr / max(0.01, firing), 8.0, 30.0) : 30.0;
        lambdaAfr += (seen - lambdaAfr) * min(1.0, dt * (1.5 + rpm / 900.0));

        // Spark: ECU's own diagnostic angle byte.
        ignDeg = 78.0 - 0.75 * now.angleRaw;
        bool sparkUsable = ignDeg >= -25.0 && ignDeg <= 55.0;
        double miss = (ignDeg - best_spark(rpm, fill)) / 58.0;
        double sparkEff = sparkUsable ? clamp_d(1.0 - miss * miss, 0.0, 1.0) : 0.0;
        // Combustible window; torque peaks slightly rich, falls quickly when lean.
        double lambda = afr / Stoich;
        double mixEff = (afr < 6.6 || afr > 21.0) ? 0.0
            : lambda < 1.0 ? clamp_d(1.0 + 0.45 * (1.0 - lambda) - 2.2 * pow(1.0 - lambda, 2.0), 0.0, 1.05)
            : clamp_d(1.0 - 1.6 * pow(lambda - 1.0, 1.5), 0.0, 1.0);

        double w = max(0.0, rpm * RadPerRpm);
        double burnedGs = w > 1.0 ? min(vapourGs, airGs / Stoich) : 0.0;
        double powerW = burnedGs * LhvJg * Eta * (1.0 - 0.30 * (1.0 - fill)) * sparkEff * mixEff * firing * (stalled ? 0.0 : 1.0);
        double frictionNm = 17.0 + 0.0036 * rpm;
        if (rpm < 1.0) frictionNm = min(frictionNm, starterNm); // static, cannot drive the shaft
        double pumpingNm = 14.0 * (1.0 - fill);
        // Water brake: cannot hold the shaft at idle, reaches the requested torque by 1500 rpm.
        double brakeNow = brakeNm * clamp_d((rpm - 600.0) / 900.0, 0.0, 1.0);
        double extNm = starterNm - brakeNow - frictionNm - pumpingNm;

        double k = dt / (2.0 * Inertia);
        double a = w + k * extNm;
        double root = sqrt(max(0.0, a * a + 4.0 * k * powerW));
        double mid = (powerW <= 0.0) ? max(0.0, a) : (a >= 0.0 ? (a + root) / 2.0 : 2.0 * k * powerW / (root - a));
        torqueNm = (powerW > 0.0 && mid > 0.0) ? min(320.0, powerW / mid) : 0.0;

        netNm = torqueNm - frictionNm - pumpingNm;
        double accelNm = extNm + torqueNm;
        double w1 = clamp_d(w + accelNm * dt / Inertia, 0.0, 6800.0 * RadPerRpm);
        double theta = 0.5 * (w + w1) * dt;
        double shaftDeltaJ = 0.5 * Inertia * (w1 * w1 - w * w);
        residualJ = accelNm * theta - shaftDeltaJ;
        rpm = w1 / RadPerRpm;

        // Thermal & electrical state
        double heatRate = torqueNm > 0.0 ? 0.05 + 0.0030 * powerW / 1000.0 : 0.0;
        double coolRate = (ectC - 25.0) * (ectC > 88.0 ? 0.0008 + 0.0012 * (ectC - 88.0) : 0.0004);
        ectC = clamp_d(ectC + (heatRate - coolRate) * dt, -30.0, 125.0);
        vbatt = (rpm > 500.0) ? 13.85 : 12.15;
    }

    // Map physical M50B25 state -> exact 10-bit ADC channels matching stock 7951.bin + Kw71Scales.cs
    void apply_adc(mcs96_device& dev) const {
        dev.analog[0] = static_cast<u16>(noMaf ? 0.0 : clamp_d(maf_adc(), 20.0, 1020.0));    // ch 0: MAF
        dev.analog[2] = static_cast<u16>(noTps ? 0.0 : clamp_d(100.0 + tpsPct * 8.0, 60.0, 960.0));     // ch 2: TPS
        dev.analog[3] = static_cast<u16>(clamp_d(vbatt / 0.017025, 300.0, 950.0));        // ch 3: VBATT
        double nbV = 0.45 + 0.37 * tanh((14.7 - lambdaAfr) * 5.0);
        dev.analog[6] = static_cast<u16>(noLambda ? 360.0 : clamp_d(nbV / 0.00125, 20.0, 980.0)); // unplugged: 0.45 V bias            // ch 6: Narrowband O2
        int iatRaw = noIat ? 1023 : ntc_temp_to_raw10(iatC); // open circuit reads full scale
        int ectRaw = noEct ? 1023 : ntc_temp_to_raw10(ectC);
        dev.analog[7] = static_cast<u16>(iatRaw);                                         // ch 7: IAT NTC
        dev.mux_analog[0] = static_cast<u16>(iatRaw);
        dev.mux_analog[1] = static_cast<u16>(ectRaw);                                     // ch 8: ECT NTC
    }
};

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
static constexpr pair<unsigned, unsigned> TrackBlocks[] = {{0xB6, 32}, {0x9E, 14}, {0x4006, 2}, {0x448F, 13}, {0x4642, 1}, {0x465A, 1}, {0x8C, 2}};

// Bench probes: which RAM cells and calibration bytes the program touches, and from where.
struct Probe {
    static inline mcs96_device* c = nullptr; static inline bool on = false;
    static inline array<u32, 65536> rd{}, wr{}; static inline array<u16, 65536> rpc{}, wpc{};
    static void read(unsigned a) { if (MapReads::owner.size()) MapReads::hook(a); if (on) { rd[a & 65535]++; rpc[a & 65535] = c->PPC; } }
    static void write(unsigned a, unsigned) { if (on) { wr[a & 65535]++; wpc[a & 65535] = c->PPC; } }
};
struct CoupledOwner {
    size_t lineSeen = 0;         // ECU bytes already reported in a FRAME
    deque<pair<u64, u8>> lineIn; // bytes on the K-line: arrival time, value
    mcs96_device c;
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
        plant.capture_maf(rom);
        { double k = rom[0x6A16] | rom[0x6A17] << 8; auto& P = plant; P.Inj = 43478.0 / k; P.AirGPerLoadCount *= P.Inj; P.FuelGPerWord *= P.Inj; P.LoadRpmPerMaf = k / 2.0; }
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
    u16 trail[24]{}; int trailAt = 0;
    void tick() {
        EcuCommand& now = plant.ecu;
        c.min_sp = min(c.min_sp, unsigned(c.mem[0x18] | c.mem[0x19] << 8) ? unsigned(c.mem[0x18] | c.mem[0x19] << 8) : 0xffffu);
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
        if (c.PC != c.PPC) { trail[trailAt] = c.PC; trailAt = (trailAt + 1) % 24; }
        step(c);
        if (!lineIn.empty() && c.cycles >= lineIn.front().first) { c.receive(lineIn.front().second); lineIn.pop_front(); }
        if (c.ios0 & 4) hso2High += c.cycles - lastCycles;
        lastCycles = c.cycles;
        c.board.advance(c.cycles);
        if (c.board.stream != seenStream) {
            seenStream = c.board.stream;
            now.frames++;
            now.cmd = c.board.complete[2];
            now.fuelWord = static_cast<u16>(c.board.complete[3] | (c.board.complete[4] << 8));
            bool dead = plant.deadInjectors >> (now.cmd & 7) & 1;
            if (!dead) now.liveFrames++;
            if (!now.fuelCut())
                now.deliveredCounts += (dead ? 0u : now.fuelWord) * (now.startMode() ? M50B25CoupledPlant::StartWordGain : 1u);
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
    void run_slot() { try { for (u64 was = slot_index; slot_index == was;) tick(); } catch (exception&) { // unimplemented opcode: the vector 2012 of this mask ROM holds FFFF, the processor ends up in a reset
        ++traps; c.device_reset(); run_slot(); } }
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
        kw71_open_ok = false; c.echo = false; // the tester modelled here answers byte by byte and expects no echo (KLINE turns it on)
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
        else if (a == "--b20") M50B25CoupledPlant::Disp = 0.8;
        else if (a == "--rom" && i + 1 < argc) rom_path = argv[++i];
        else if (a == "--mask" && i + 1 < argc) mask_path = argv[++i];
    }

    CoupledOwner owner; Probe::c = &owner.c; mcs96_device::read_hook = Probe::read; mcs96_device::write_hook = Probe::write;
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
        } else if (cmd == "SET_HARDWARE") {
            // SET_HARDWARE <injector flow ratio> <MAF reading ratio>
            double inj = 1.0, maf = 1.0;
            iss >> inj >> maf;
            owner.plant.injectorScale = clamp_d(inj, 0.5, 2.0);
            owner.plant.mafScale = clamp_d(maf, 0.5, 2.0);
            cout << "SET_OK injectors=" << owner.plant.injectorScale << " maf=" << owner.plant.mafScale << "\n";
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
            
            cout << "MAP_BODIES " << n << "\n";
        } else if (cmd == "MAP_READS") {
            cout << "MAP_READS"; for (size_t i = 1; i < MapReads::hits.size(); ++i) if (MapReads::hits[i]) cout << " " << i; cout << "\n"; MapReads::hits.fill(0);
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
        } else if (cmd == "UART") { // UART: receive overruns and longest wait before a received byte was picked up (CPU clocks), lowest stack pointer; then reset
            auto& u = owner.c; cout << "UART overruns=" << u.overruns << " late=" << u.rx_late << " min_sp=" << hex << u.min_sp << dec << "\n"; u.overruns = 0; u.rx_late = 0; u.min_sp = 0xffff;
        } else if (cmd == "KSEQ") { // KSEQ <slots> <t:hh>...  end-of-byte times from now
            int slots; iss >> slots; string w; owner.c.echo = true; u64 at0 = owner.c.cycles; size_t from = g_tx_wire.size();
            while (iss >> w) { auto p = w.find(':'); owner.lineIn.push_back({at0 + stoull(w.substr(0, p)), static_cast<u8>(stoul(w.substr(p + 1), nullptr, 16))}); }
            for (int i = 0; i < slots; ++i) owner.run_slot();
            cout << "KSEQ"; for (size_t i = from; i < g_tx_wire.size(); ++i) cout << " " << (long long)(g_tx_wire[i].tick - at0) << ":" << int(g_tx_wire[i].byte); cout << "\n"; owner.tx_idx = g_tx_wire.size();
        } else if (cmd == "PEEK") { // PEEK <address hex> <length>
            string a; int n = 1; iss >> a >> n; unsigned x = strtoul(a.c_str(), nullptr, 16);
            cout << "MEM " << to_hex(vector<u8>(owner.c.mem.begin() + x, owner.c.mem.begin() + x + n)) << "\n";
        } else if (cmd == "POKE") { // POKE <address hex> <hex>
            string a, h; iss >> a >> h; unsigned x = strtoul(a.c_str(), nullptr, 16);
            for (size_t i = 0; i + 1 < h.size(); i += 2) owner.c.mem[x + i / 2] = static_cast<u8>(stoul(h.substr(i, 2), nullptr, 16));
            cout << "OK\n";
        } else if (cmd == "IGNITION") { int v = 1; iss >> v; owner.c.p2low = v ? 0 : 0x10; cout << "SET_OK ignition=" << v << "\n";
        } else if (cmd == "RAM_4K") { owner.c.mirror = 0x0FFF; cout << "SET_OK ram=4096\n";
        } else if (cmd == "RESET") { owner.c.device_reset(); cout << "OK\n";
        } else if (cmd == "PROBE") { int v = 0; iss >> v; Probe::on = v; if (v) { Probe::rd.fill(0); Probe::wr.fill(0); } cout << "OK\n";
        } else if (cmd == "PROBED") { // PROBED <r|w> <from hex> <to hex>: address:count:last pc
            string k, a, b; iss >> k >> a >> b; auto& n = k == "w" ? Probe::wr : Probe::rd; auto& p = k == "w" ? Probe::wpc : Probe::rpc;
            cout << "P" << hex; for (unsigned i = strtoul(a.c_str(), nullptr, 16), e = strtoul(b.c_str(), nullptr, 16); i < e; ++i) if (n[i]) cout << " " << i << ":" << n[i] << ":" << p[i]; cout << dec << "\n";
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
