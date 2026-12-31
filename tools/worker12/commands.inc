// What the app can do to the engine itself. The same on the benches of all 64 KB programs.
template <class Size> static bool plant_command(const string& cmd, istringstream& s, M50B25CoupledPlant& p, Size size) {
    double v = 0;
    if (cmd == "SET_PEDAL") { s >> v; p.pedalPct = clamp_d(v, 0, 100); cout << "SET_OK pedal=" << p.pedalPct << "\n"; }
    else if (cmd == "SET_LOAD") { s >> v; p.brakeNm = clamp_d(v, 0, 600); cout << "SET_OK brake_nm=" << p.brakeNm << "\n"; }
    else if (cmd == "SET_COOLANT") { s >> v; p.ectC = clamp_d(v, -30, 110); cout << "SET_OK coolant=" << p.ectC << "\n"; }
    else if (cmd == "SET_AIR") { s >> v; p.iatC = clamp_d(v, -30, 90); cout << "SET_OK air=" << p.iatC << "\n"; }
    else if (cmd == "SET_VOLT") { s >> v; p.volt = v > 0 ? clamp_d(v, 9, 16) : 0; cout << "SET_OK volt=" << p.volt << "\n"; }
    else if (cmd == "SET_RPM") { s >> v; p.follow = v > 0 ? clamp_d(v, 0, 7500) : 0; cout << "SET_OK rpm=" << p.follow << "\n"; } // the shaft turns as in a recording or on a dyno; 0 = by its own torque
    else if (cmd == "START_ENGINE") { p.start_engine(); cout << "SET_OK engine=CRANKING\n"; }
    else if (cmd == "STOP_ENGINE") { p.stalled = true; p.crankSeconds = p.starterNm = p.pedalPct = p.brakeNm = 0; cout << "SET_OK engine=STOPPED\n"; }
    else if (cmd == "SET_OPENING" || cmd == "SET_OPENING_ECU") { // pairs: volts, ms; the injectors of the engine, or what the ECU's table says of them (frame programs)
        vector<pair<double, double>> o; double ms = 0;
        while (s >> v >> ms) if (o.empty() || v > o.back().first) o.push_back({v, clamp_d(ms, 0, 5)});
        (cmd == "SET_OPENING" ? p.opening : p.ecuOpening) = o; cout << "SET_OK " << (cmd == "SET_OPENING" ? "opening=" : "ecu_opening=") << o.size() << "\n";
    }
    else if (cmd == "SET_HARDWARE") {
        double inj = 1, maf = 1, shape = 0, litres = 0; s >> inj >> maf >> shape >> litres;
        p.mafShape = clamp_d(shape, -0.3, 0.3); if (litres > 1) size(litres);
        p.injectorScale = clamp_d(inj, 0.5, 2); p.mafScale = clamp_d(maf, 0.5, 2); cout << "SET_OK injectors=" << p.injectorScale << " maf=" << p.mafScale << "\n";
    }
    else if (cmd == "SET_KNOCK") { // degrees from the best spark where knock begins, or off
        string w; s >> w; char* end = nullptr; double d = strtod(w.c_str(), &end);
        if (w == "off") p.knockAt = NAN; else if (end != w.c_str() && *end == 0) p.knockAt = clamp_d(d, -30, 30); else { cout << "SET_ERR knock\n"; return true; }
        cout << "SET_OK knock=" << w << "\n";
    }
    else if (cmd == "SET_FAULT") {
        string w; int on = 0; s >> w >> on; bool known = true;
        if (w == "maf") p.noMaf = on; else if (w == "tps") p.noTps = on; else if (w == "ect") p.noEct = on; else if (w == "iat") p.noIat = on; else if (w == "lambda") p.noLambda = on;
        else if (w == "cam") p.noCam = on; else if (w == "crank") p.noCrank = on; else if (w == "ews") p.noKey = on; else if (w == "injector") p.deadInjectors = on ? 1u : 0u; else known = false;
        cout << (known ? "SET_OK fault=" : "ERR unknown_fault=") << w << "\n";
    }
    else return false;
    return true;
}
