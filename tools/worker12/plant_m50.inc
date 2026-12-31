// The bench engine and its sensors. Shared by the programs for M3.1, for the 64 KB Bosch blocks (frame196.inc) and for Siemens MS40 (ms40.inc).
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
    static constexpr double Eta = 0.4063;       // indicated efficiency, full load, best spark
    static constexpr double RadPerRpm = 3.14159265358979323846 / 30.0;
    static constexpr double LhvJg = 43000.0;    // J/g
    static constexpr double Stoich = 14.7;

    // Two fixed bench scales. They never adapt at run time, so a changed map changes the mixture.
    // Digital full-load value W44CE=8000 (8 ms on the DME31 scale) := 0.463 g air per cylinder.
    static constexpr double AirGPerLoadCount = 0.5065 / 8000.0;
    // Fuel word 1.016 x load on the stock 7951 at warm part load := lambda 1.
    static constexpr double FuelGPerWord = AirGPerLoadCount / Stoich / 1.016;
    /// What makes one engine another. The defaults are the M50.
    struct Build { double cylinders = 6, airPerCylinder = 0.49, inertia = 0.22, friction = 17.0, frictionPerRpm = 0.0036, pumping = 14.0, starterNm = 65.0, breathing = 1.0, injectors = 1.0, sparkLater = 0.0, sparkZero = 78.0, sparkStep = -0.75, maxNm = 320.0, topRpm = 6800.0, fillLow = 1.0, fillHigh = 1.0; // the last two: filling against the 2.5 litre curve below 4200 and above 5900 rpm
        double wet = 1.0; // how much of the fuel a cold inlet keeps, against the M50 with M3.1
        bool quick = false;         // the fuel is gone two or three injections after the program stopped it, not 0.3 s later
        double walls = 0.45, wallsBend = 3.0, wallsTime = 25.0, crankTime = 0.0, runLoss = 0.0016; // what they still keep right after the start: the share at -10 degrees, how it falls with the warmth, the seconds it takes to dry, the seconds in which the start fuel is still felt at 20 degrees, the share lost for every degree below 80 while it runs
        double crankEvens = 1.0; // below 1: the film on the walls evens the start amount out, a mixture off the best by a factor f burns as f to this power
        double runNm = 0.0, coldRunNm = 0.0; // what the engine carries on top once it runs, warm and for 60 degrees of cold more: the generator refills the battery, stiff belts and pumps. Comes in over the first seconds
        double crankRuns = 0.15; // how far the start amount already burns as in a running engine at 800 rpm
        double crankKeeps = 0.0; // the share of the start amount that never burns even when warm: it lands on the walls and leaves unburnt
        double thickOil = 0.0, oilBend = 1.0; // more friction for every degree below 80, Nm; above 1: faster than the cold, the same at 20 degrees
        double idleNm = 0.0; // what the engine loses more at idle than the straight line says: generator, steering pump, poor burning; gone by 1600 rpm. Warm engine only: the cold one is fitted by thickOil

        bool plantThrottle = false; // the throttle at small openings as BMW measured it, see small_throttle
        vector<pair<double, double>> shape; // filling against that curve by speed, where the engine breathes in another way: rpm, times
        double manifold = 0.0; }; // its volume in engine displacements: the cylinders get the air later than the meter sees it, and the ECU smooths the load for that. 0 = at once, as the M50 was fitted
    /// The plain line 420 * x^1.7 was fitted at full load and gives half of the real air at small openings: the 7951 compares throttle and air meter, and after a minute of
    /// "twice too little" calls the throttle sensor broken. Its own table 33 (load by throttle and speed, F21B) is the measured engine. Where the flow no longer depends on speed
    /// it gives 24, 46 and 109 kg/h at 4, 8 and 16 %, about 9 of them past the closed throttle; the points above are solved from the same table with the engine's own capacity.
    static double small_throttle(double pct) {
        static constexpr double At[] = {0, 4, 8, 16, 32, 48, 70, 100}, More[] = {3.0, 2.46, 1.82, 1.63, 2.14, 2.28, 1.6, 1.0};
        for (int i = 1; i < 8; ++i) if (pct <= At[i]) return More[i - 1] + (More[i] - More[i - 1]) * (pct - At[i - 1]) / (At[i] - At[i - 1]);
        return 1.0;
    }
    /// One engine out of a recording of the car (SET_ENGINE), in place of the illustrative numbers. Air is what its own meter showed.
    struct Own {
        bool on = false;
        vector<pair<double, double>> valve;            // opening past the closed throttle, g/s, by the drive of the idle valve, %
        vector<pair<double, double>> throttle;         // opening of the throttle alone: %, g/s
        double leak = 0.0;                             // air that gets in behind the meter, as an opening too: the ECU does not know of it
        double sensorFrom = -100.0;                    // the lambda sensor is dead below this coolant temperature
    } own;
    double follow = 0.0; // the speed is that of a recording, not of the model: SET_RPM. With the pedal up at idle speed the model turns by itself, or the idle control would have nothing to control
    static double line(const vector<pair<double, double>>& v, double x) {
        for (size_t i = 1; i < v.size(); ++i)
            if (x <= v[i].first) return v[i - 1].second + (v[i].second - v[i - 1].second) * clamp_d((x - v[i - 1].first) / (v[i].first - v[i - 1].first), 0.0, 1.0);
        return v.empty() ? 0.0 : v.back().second;
    }
    double chargeGs = 0.0;     // air into the cylinders
    double idleGs = -1.0, idleNow = 0.0; // air past a closed throttle when the ECU's own idle valve curve is known (MS40); negative = by the bench line below
    Build build;
    // Start-state frames carry small words (about 1300 at 82 C) and a separate mode bit. How the output
    // ASIC times them is unknown, so this gain is a bench ASSUMPTION giving a near-stoichiometric warm crank.
    static constexpr unsigned StartWordGain = 4;
    // Firmware identity measured on 7951: W44CE = MAF_TABLE[ADC0/4] * 32606 / rpm.
    static constexpr double LoadRpmPerMaf = 21737.0;

    double rpm = 0.0;          // the engine is started by cranking, never by assigning a speed
    double crankSeconds = 0.0; // automatic starter time left
    double ectC = 82.0;
    double iatC = 28.0;
    double vbatt = 13.8;
    double volt = 0.0;         // what the generator holds, 0 = 13.85
    double pedalPct = 0.0;
    double brakeNm = 0.0;
    double starterNm = 0.0;
    unsigned flutter = 104729;
    double airGs = 0.0, meterGs = 0.0; // all the air, and the part the meter sees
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
    double displacement = 1.0; // relative to the 2.5 l engine
    double mafShape = 0.0;      // the same ratio grows by this much from small to full flow: a sensor with another curve
    bool noMaf = false, noTps = false, noEct = false, noIat = false, noLambda = false, noCam = false, noCrank = false, noKey = false; // noKey: the immobiliser does not let the engine start, so far only MS41 asks it
    double silent = 0.0;        // share of cylinders the ECU itself left without fuel (MS40 limits the speed cylinder by cylinder)
    unsigned deadInjectors = 0; // bit per command index 0..5
    /// How long the fitted injectors take to open, ms by volts. Empty: exactly as long as the ECU allows for. The firmware is not told, its own table 9 may be right or wrong.
    vector<pair<double, double>> opening;
    /// The same table as the ECU of a frame program (413, the V8) holds it now: those programs do not show in RAM what they allowed for, the 7951 does (4649).
    vector<pair<double, double>> ecuOpening;
    static double by_volts(const vector<pair<double, double>>& o, double vb) {
        for (size_t i = 1; i < o.size(); ++i)
            if (auto [v, ms] = o[i - 1]; vb <= o[i].first) return ms + (o[i].second - ms) * clamp_d((vb - v) / (o[i].first - v), 0.0, 1.0);
        return o.empty() ? 0.0 : o.back().second;
    }
    double open_ms() const { return by_volts(opening, vbatt); }
    double ecu_open_ms() const { return by_volts(ecuOpening, vbatt); }
    vector<double> mafCurve;   // stock sensor transfer (256 points), captured once from the ROM

    // The physical sensor does not change when the user edits the ECU's own MAF table.
    void capture_maf(const vector<u8>& rom) {
        mafCurve.resize(256);
        for (int i = 0; i < 256; ++i) { unsigned t = (rom[0x7DDA] << 8 | rom[0x7DDB]) + 2 - 0x8000; mafCurve[i] = rom[t + 2 * i] | (rom[t + 2 * i + 1] << 8); } // the header names the curve block: 400 keeps it 4 bytes lower
    }

    double maf_adc() const {
        // g/s -> firmware MAF counts: airPerCyl = airGs*20/rpm, load = airPerCyl/AirGPerLoadCount.
        double want = meterGs * mafScale * (1.0 + mafShape * (2.0 * sqrt(clamp_d(meterGs / 140.0, 0.0, 1.0)) - 1.0)) * 20.0 / AirGPerLoadCount / LoadRpmPerMaf; // the same as 4 x kg/h, on every engine
        if (mafCurve.empty() || want <= mafCurve.front()) return 0.0;
        for (int i = 1; i < 256; ++i)
            if (want <= mafCurve[i]) {
                double span = mafCurve[i] - mafCurve[i - 1];
                return 4.0 * (i - 1 + (span > 0 ? (want - mafCurve[i - 1]) / span : 1.0));
            }
        return 1020.0;
    }

    // The later engine turns its inlet camshaft with oil pressure (VANOS). The ECU only opens the valve; the shaft needs a moment.
    bool vanosFitted = false, vanosOpen = false;
    double camAdvance = 0.0;   // 0 = late, 1 = early

    // Filling curve fitted on this bench so that full-throttle net torque passes BMW's two published points
    // for the non-VANOS M50B25: 245 Nm at 4700 rpm and 141 kW at 5900 rpm. Everything between is interpolation.
    static double volumetric(double rpmNow) {
        static const double R[] = {0, 1000, 2000, 3000, 4000, 4700, 5300, 5900, 6500, 7000};
        static const double V[] = {0.766, 0.820, 0.875, 0.941, 1.028, 1.083, 1.078, 1.050, 0.963, 0.875};
        for (int i = 1; i < 10; ++i)
            if (rpmNow <= R[i]) return V[i - 1] + (V[i] - V[i - 1]) * (rpmNow - R[i - 1]) / (R[i] - R[i - 1]);
        return V[9];
    }

    // The same engine with VANOS, fitted on this bench with the factory maps to BMW's two published points of the M50B25TU: 245 Nm at 4200 rpm and 141 kW at 5900.
    // Compression is 10.5 instead of 10, so it wants its spark later: 6 degrees, an assumption. The rest between the points is an illustration.
    vector<pair<double, double>> ownFilling; // another engine: rpm, filling
    double filling(double rpmNow) const { return fillingOf(rpmNow) * (build.fillLow + (build.fillHigh - build.fillLow) * clamp_d((rpmNow - 4200.0) / 1700.0, 0.0, 1.0)) * (build.shape.empty() ? 1.0 : line(build.shape, rpmNow)); }
    double fillingOf(double rpmNow) const {
        for (size_t i = 1; i < ownFilling.size(); ++i)
            if (auto [a, x] = ownFilling[i - 1]; rpmNow <= ownFilling[i].first) return x + (ownFilling[i].second - x) * (rpmNow - a) / (ownFilling[i].first - a);
        if (!ownFilling.empty()) return ownFilling.back().second;
        if (!vanosFitted) return volumetric(rpmNow);
        static const double R[] = {0, 1000, 2000, 3000, 4200, 4700, 5300, 5900, 6500, 7000};
        static const double Early[] = {0.766, 0.825, 0.905, 0.970, 1.026, 1.022, 1.000, 0.940, 0.855, 0.770};
        static const double Late[] = {0.755, 0.790, 0.835, 0.890, 0.980, 1.030, 1.075, 1.098, 1.015, 0.930};
        for (int i = 1; i < 10; ++i)
            if (rpmNow <= R[i]) {
                double k = (rpmNow - R[i - 1]) / (R[i] - R[i - 1]), e = Early[i - 1] + (Early[i] - Early[i - 1]) * k, l = Late[i - 1] + (Late[i] - Late[i - 1]) * k;
                return l + (e - l) * camAdvance;
            }
        return Late[9] + (Early[9] - Late[9]) * camAdvance;
    }

    /// Knock, only when asked for (SET_KNOCK): NAN = fuel good enough for any spark. Otherwise the cylinders begin to knock at this distance from the best spark, minus = earlier than it,
    /// at full load, and later at a lower one. They are not equal: the most sensitive one starts four degrees before the least.
    double knockAt = NAN, charge = 0.0;
    double too_early(int cylinder, double sparkDeg) const {
        static const double Own[8] = {0.0, 1.5, -1.0, 0.5, -2.0, 2.0, 1.0, -0.5};
        if (isnan(knockAt) || isnan(sparkDeg) || rpm < 600.0) return 0.0;
        return max(0.0, sparkDeg - (best_spark(rpm, charge) - build.sparkLater + knockAt + Own[cylinder & 7] + 40.0 * max(0.0, 0.85 - charge)));
    }
    /// How many times louder than the hum this combustion is. Only some cycles knock, the more often the earlier the spark; an even noise the programs take for the engine itself.
    unsigned dice = 7919, knocked = 0;
    double knocks(int cylinder, double sparkDeg) {
        double e = too_early(cylinder, sparkDeg); if (e <= 0.0) return 1.0;
        dice = static_cast<unsigned>(dice * 48271ull % 2147483647ull); if (dice % 1000 >= min(500.0, 60.0 * e)) return 1.0;
        ++knocked; return 3.0 + 0.4 * min(5.0, e);
    }
    static double best_spark(double rpmNow, double fill) {
        return clamp_d(12.0 + 0.0030 * rpmNow + 14.0 * (1.0 - fill), 8.0, 45.0);
    }

    static constexpr double StarterFreeRpm = 330.0;
    void start_engine(double seconds = 6.0) { crankSeconds = seconds; stalled = false; }
    bool stalled = false; // combustion off with the ignition on: the shaft coasts down by friction

    void step(double dt, const EcuCommand& now) {
        ecu = now;
        if (crankSeconds > 0.0) {
            crankSeconds = rpm > 480.0 ? 0.0 : crankSeconds - dt;
            starterNm = crankSeconds > 0.0 ? max(0.0, build.starterNm * (own.on ? max(1.0, build.inertia / 0.22) : 1.0) * (1.0 - rpm / StarterFreeRpm)) : 0.0;
        }
        bool cranking = crankSeconds > 0.0;
        tpsPct += (pedalPct - tpsPct) * (follow > 0.0 ? 1.0 : min(1.0, dt * 14.0)); // a recording already has the throttle, not the pedal
        // Idle valve: driven only by the firmware. HSO2/HSO3 are complementary; the HSO2 share rises when
        // speed is below the target in RAM AB and when the engine is cold, so it is the opening winding.
        // The share->opening line and lag are bench parameters.
        double valve = clamp_d(6.0 + 0.9 * (now.idleOpenShare * 100.0 - 20.0), 2.0, 95.0);
        iacPct += (valve - iacPct) * min(1.0, dt * 8.0);

        if (rpm < 20.0 && starterNm < 1.0 && !cranking) {
            rpm = airGs = meterGs = chargeGs = fuelGs = afr = torqueNm = netNm = residualJ = 0.0;
            ignDeg = NAN;
            vbatt = 12.15;
            return;
        }

        // Air: throttle + idle valve restriction in series with the engine's own pumping capacity.
        double strokesPerS = rpm * build.cylinders / 120.0; // four-stroke
        camAdvance += ((vanosOpen ? 1.0 : 0.0) - camAdvance) * min(1.0, dt * 8.0);
        double ve = filling(rpm);
        double capacity = build.airPerCylinder * displacement * ve * strokesPerS;
        if (!own.on) idleNow += (idleGs - idleNow) * min(1.0, dt * 8.0);
        double opening = (idleGs >= 0.0 ? idleNow : build.breathing * (0.6 + 0.11 * iacPct)) + build.breathing * 420.0 * pow(tpsPct / 100.0, 1.7) * (build.plantThrottle ? small_throttle(tpsPct) : 1.0);
        if (own.on) {
            idleNow += (max(0.3, line(own.valve, now.idleOpenShare * 100.0)) - idleNow) * min(1.0, dt * 8.0);
            opening = idleNow + line(own.throttle, tpsPct);
        }
        const double seenShare = own.on ? opening / (opening + own.leak + 1e-9) : 1.0; // of all the air, what went through the meter
        if (own.on) opening += own.leak;
        double airflowTarget = capacity * opening / sqrt(capacity * capacity + opening * opening + 1e-9);
        airGs += (airflowTarget - airGs) * min(1.0, dt * (own.on ? 20.0 : 10.0));
        meterGs = airGs * seenShare;
        if (own.on) { flutter = static_cast<unsigned>(flutter * 48271ull % 2147483647ull); meterGs *= 1.0 + (flutter % 2001 / 1000.0 - 1.0) * 0.015; } // the strokes of the cylinders: the load in the recording trembles by a cell or two at a steady speed
        chargeGs += (airGs - chargeGs) * (build.manifold > 0.0 ? min(1.0, dt * rpm * ve / 120.0 / build.manifold) : 1.0);
        double fill = capacity > 0 ? clamp_d(chargeGs / capacity, 0.0, 1.0) : 0.0;
        charge = fill;

        // Fuel: accepted 0x6040 word, once per cylinder event. No recent frame means no injection.
        secondsSinceFuel = now.frames > 0 ? 0.0 : secondsSinceFuel + dt;
        if (now.liveFrames > 0) countsPerCylinder = static_cast<double>(now.deliveredCounts) / now.liveFrames;
        else if (now.frames > 0) countsPerCylinder = 0.0;
        int dead = 0;
        for (int i = 0; i < 8; ++i) dead += deadInjectors >> i & 1;
        double firing = max(0.0, 1.0 - dead / build.cylinders - silent);
        bool injecting = countsPerCylinder > 0.0 && secondsSinceFuel < (build.quick ? max(0.03, 50.0 / max(rpm, 100.0)) : 0.30);
        fuelGs = injecting ? countsPerCylinder * FuelGPerWord * build.injectors * injectorScale * strokesPerS : 0.0;

        // Cold fuel does not all evaporate. Illustrative fraction, 1.0 for a warm engine.
        double cold = clamp_d(80.0 - ectC, 0.0, 110.0);
        double vapCrank = (1.0 - build.crankKeeps) * exp(-cold * build.wet / 46.0), vapRun = 1.0 - build.runLoss * cold * build.wet;
        // Cold intake walls hold fuel back for the first half-minute; the stock after-start maps expect it.
        runSeconds = rpm > 300.0 ? runSeconds + dt : 0.0;
        vapRun -= build.walls * build.wet * pow(cold / 90.0, build.wallsBend) * exp(-runSeconds / build.wallsTime);
        double runShare = now.startMode() ? build.crankRuns * clamp_d((rpm - 350.0) / 450.0, 0.0, 1.0) : build.crankTime > 0.0 ? 1.0 - exp(-runSeconds / (build.crankTime * max(0.5, cold / 60.0))) : 1.0;
        double vapourGs = fuelGs * (vapCrank + (vapRun - vapCrank) * runShare);
        if (build.crankEvens < 1.0 && now.startMode() && chargeGs > 0.05) { const double best = chargeGs / 12.0, off = vapourGs / best; if (off > 0.25) vapourGs = best * pow(off, build.crankEvens); }
        afr = vapourGs > 1e-4 ? chargeGs / vapourGs : 0.0;
        double seen = afr > 0 ? clamp_d(afr / max(0.01, firing), 8.0, 30.0) : 30.0;
        lambdaAfr += (seen - lambdaAfr) * min(1.0, dt * (1.5 + rpm / 900.0));

        // Spark: ECU's own diagnostic angle byte.
        ignDeg = build.sparkZero + build.sparkStep * now.angleRaw;
        bool sparkUsable = ignDeg >= -25.0 && ignDeg <= 55.0;
        double miss = (ignDeg - best_spark(rpm, fill) + build.sparkLater) / 58.0;
        double sparkEff = sparkUsable ? clamp_d(1.0 - miss * miss, 0.0, 1.0) : 0.0;
        // Combustible window; torque peaks slightly rich, falls quickly when lean.
        double lambda = afr / Stoich;
        double mixEff = (afr < 6.6 || afr > 21.0) ? 0.0
            : lambda < 1.0 ? clamp_d(1.0 + 0.45 * (1.0 - lambda) - 2.2 * pow(1.0 - lambda, 2.0), 0.0, 1.05)
            : clamp_d(1.0 - 1.6 * pow(lambda - 1.0, 1.5), 0.0, 1.0);

        double w = max(0.0, rpm * RadPerRpm);
        double burnedGs = w > 1.0 ? min(vapourGs, chargeGs / Stoich) : 0.0;
        double powerW = burnedGs * LhvJg * Eta * (1.0 - 0.30 * (1.0 - fill)) * sparkEff * mixEff * firing * (stalled ? 0.0 : 1.0);
        double frictionNm = build.friction + build.frictionPerRpm * rpm + build.thickOil * cold * (build.oilBend > 1.0 ? pow(cold / 60.0, build.oilBend - 1.0) : 1.0) + build.idleNm * clamp_d((1600.0 - rpm) / 700.0, 0.0, 1.0) * clamp_d(rpm / 400.0, 0.0, 1.0) * (own.on ? clamp_d((runSeconds - 1.0) / 4.0, 0.0, 1.0) : clamp_d(1.0 - cold / 40.0, 0.0, 1.0)) /* most of it is poor burning, the starter does not feel it */;
        if (!now.startMode()) frictionNm += (build.runNm + build.coldRunNm * cold / 60.0) * clamp_d((runSeconds - 2.0) / 5.0, 0.0, 1.0);
        if (rpm < 1.0) frictionNm = min(frictionNm, starterNm); // static, cannot drive the shaft
        double pumpingNm = build.pumping * (1.0 - fill);
        // Water brake: cannot hold the shaft at idle, reaches the requested torque by 1500 rpm.
        double brakeNow = brakeNm * clamp_d((rpm - 600.0) / 900.0, 0.0, 1.0);
        double extNm = starterNm - brakeNow - frictionNm - pumpingNm;

        double k = dt / (2.0 * build.inertia);
        double a = w + k * extNm;
        double root = sqrt(max(0.0, a * a + 4.0 * k * powerW));
        double mid = (powerW <= 0.0) ? max(0.0, a) : (a >= 0.0 ? (a + root) / 2.0 : 2.0 * k * powerW / (root - a));
        torqueNm = (powerW > 0.0 && mid > 0.0) ? min(build.maxNm, powerW / mid) : 0.0;

        netNm = torqueNm - frictionNm - pumpingNm;
        double accelNm = extNm + torqueNm;
        double w1 = clamp_d(w + accelNm * dt / build.inertia, 0.0, build.topRpm * RadPerRpm);
        double theta = 0.5 * (w + w1) * dt;
        double shaftDeltaJ = 0.5 * build.inertia * (w1 * w1 - w * w);
        residualJ = accelNm * theta - shaftDeltaJ;
        rpm = follow > 0.0 && !(pedalPct < 0.3 && follow < 1000.0) ? follow : w1 / RadPerRpm;

        // Thermal & electrical state
        double heatRate = torqueNm > 0.0 ? 0.05 + 0.0030 * powerW / 1000.0 : 0.0;
        double coolRate = (ectC - 25.0) * (ectC > 88.0 ? 0.0008 + 0.0012 * (ectC - 88.0) : 0.0004);
        ectC = clamp_d(ectC + (heatRate - coolRate) * dt, -30.0, 125.0);
        vbatt = (rpm > 500.0) ? volt > 0.0 ? volt : 13.85 : 12.15;
    }

    // Map physical M50B25 state -> exact 10-bit ADC channels matching stock 7951.bin + Kw71Scales.cs
    template <class Device> void apply_adc(Device& dev) const {
        dev.analog[0] = static_cast<u16>(noMaf ? 0.0 : clamp_d(maf_adc(), 20.0, 1020.0));    // ch 0: MAF
        dev.analog[2] = static_cast<u16>(noTps ? 0.0 : clamp_d(100.0 + tpsPct * 8.0, 60.0, 960.0));     // ch 2: TPS
        dev.analog[3] = static_cast<u16>(clamp_d(vbatt / 0.017025, 300.0, 950.0));        // ch 3: VBATT
        double nbV = 0.45 + 0.37 * tanh((14.7 - lambdaAfr) * 20.0);
        dev.analog[6] = static_cast<u16>(noLambda || ectC < own.sensorFrom ? 360.0 : clamp_d(nbV / 0.00125, 20.0, 980.0)); // unplugged: 0.45 V bias            // ch 6: Narrowband O2
        int iatRaw = noIat ? 1023 : ntc_temp_to_raw10(iatC); // open circuit reads full scale
        int ectRaw = noEct ? 1023 : ntc_temp_to_raw10(ectC);
        dev.analog[7] = static_cast<u16>(iatRaw);                                         // ch 7: IAT NTC
        dev.mux_analog[0] = static_cast<u16>(iatRaw);
        dev.mux_analog[1] = static_cast<u16>(ectRaw);                                     // ch 8: ECT NTC
    }
};
