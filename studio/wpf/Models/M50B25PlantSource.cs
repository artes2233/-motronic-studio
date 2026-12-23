using System;

namespace MotronicStudio.Wpf.Models;

/// <summary>
/// Замкнутая интерактивная модель двигателя M50B25 (не ЭБУ-измерение).
/// Повторяет ключевую физику ApproxM50.cs + EngineCoupling.cs:
/// пуск стартером, замкнутый ХХ по РХХ, прогрев ОЖ и вентилятор,
/// реакция AFR и крутящего момента на педаль, нагрузку и правки карт.
/// </summary>
public sealed class M50B25PlantSource : ITelemetrySource
{
    public string DisplayName => "Стенд M50B25 (физика)";
    public bool IsWriteAllowed => true;

    public bool Ignition { get; set; } = true;
    public bool Starter { get; set; }
    public double PedalPct { get; set; } = 12;
    public double BrakeNm { get; set; }
    public double AmbientC { get; set; } = 20;

    public double Rpm { get; private set; } = 850;
    public double EctC { get; private set; } = 82;
    public double IacvPct { get; private set; } = 30;
    public double TorqueNm { get; private set; }
    public bool FanOn { get; private set; }
    public bool Running => Ignition && Rpm > 350;

    private double _idleIntegral;
    private double _afrFiltered = 14.7;
    private double _simTime;

    public void SetColdStart(double coolantC = 10)
    {
        EctC = coolantC;
        Rpm = 0;
        TorqueNm = 0;
        _idleIntegral = 0;
        FanOn = false;
        Ignition = true;
        Starter = false;
        PedalPct = 0;
        BrakeNm = 0;
    }

    public TelemetryFrame Sample(CalibrationMap fuelMap, CalibrationMap afrTargetMap, CalibrationMap ignMap)
    {
        const double dt = 0.08;
        _simTime += dt;

        double warm = Math.Clamp((EctC - 10.0) / 60.0, 0.0, 1.0);
        double targetIdle = 1150.0 * (1.0 - warm) + 780.0 * warm;
        double baseIac = 68.0 * (1.0 - warm) + 28.0 * warm;

        bool running = Ignition && Rpm > 350;
        double tps = Math.Clamp(PedalPct, 0, 100);

        // Closed-loop idle air control (active when throttle closed)
        if (running && tps < 2.5)
        {
            double err = targetIdle - Rpm;
            _idleIntegral = Math.Clamp(_idleIntegral + err * dt * 0.015, -20, 28);
            IacvPct = Math.Clamp(baseIac + err * 0.035 + _idleIntegral, 10, 95);
        }
        else
        {
            _idleIntegral *= 0.96;
            IacvPct = Math.Clamp(baseIac + 6, 10, 95);
        }

        // Load estimate (ms-like) from throttle + IAC
        double airFactor = Math.Clamp(tps / 100.0 * 0.88 + IacvPct / 100.0 * 0.28, 0.08, 1.15);
        double loadMs = Math.Clamp(1.25 + airFactor * 8.1, 1.2, 9.6);

        int tr = NearestIndex(fuelMap.YAxis, loadMs);
        int tc = NearestIndex(fuelMap.XAxis, Math.Max(800, Rpm));

        double targetAfr = afrTargetMap.Values[tr, tc];
        double sparkDeg = ignMap.Values[tr, tc];

        // Fuel map edit response relative to stock
        double fuelStock = Math.Max(0.1, fuelMap.Stock[tr, tc]);
        double fuelRatio = fuelMap.Values[tr, tc] / fuelStock;

        // Cold enrichment & slight natural mixture offset
        double coldBias = (1.0 - warm) * -1.4;
        double afrRaw = Math.Clamp(targetAfr / Math.Max(0.55, fuelRatio) + coldBias * 0.2, 10.2, 18.0);
        _afrFiltered += (afrRaw - _afrFiltered) * 0.22;

        // Torque model (combustion efficiency peaks near ~13.0 AFR and moderate spark)
        double afrEff = 1.0 - Math.Clamp(Math.Abs(_afrFiltered - 13.2) * 0.04, 0, 0.45);
        double sparkEff = 1.0 - Math.Clamp(Math.Abs(sparkDeg - (14 + tc * 1.9)) * 0.012, 0, 0.35);
        double combustionNm = running ? (airFactor * 245.0 * afrEff * sparkEff) : 0.0;
        double frictionNm = 18.0 + (Rpm / 6000.0) * 34.0 + BrakeNm;
        double starterNm = Starter ? Math.Max(0, 65.0 - Rpm * 0.08) : 0.0;

        TorqueNm = combustionNm - BrakeNm;
        double netNm = combustionNm + starterNm - frictionNm;

        // Rotational inertia (~0.24 kg*m^2 equivalent for snappy bench feel)
        double dRpm = (netNm / 0.24) * dt * 2.1;
        if (!Ignition && !Starter) dRpm -= (Rpm * 0.38) * dt;
        Rpm = Math.Clamp(Rpm + dRpm, 0, 6550);

        // Soft rev limiter at 6500 RPM
        if (Rpm >= 6480 && Ignition)
            Rpm -= 80;

        // Thermal balance (warmup toward thermostat ~88°C, fan cuts in >95°C)
        double heatGain = running ? (0.14 + (Rpm / 6000.0) * 0.55 + (BrakeNm / 200.0) * 0.4) : 0.0;
        double radCool = (EctC - AmbientC) * (EctC > 87 ? 0.018 : 0.0045);
        if (EctC > 95) FanOn = true;
        else if (EctC < 89) FanOn = false;
        if (FanOn) radCool += (EctC - AmbientC) * 0.025;
        EctC = Math.Clamp(EctC + (heatGain - radCool) * dt, AmbientC, 118);

        double vbat = running ? 13.9 - (FanOn ? 0.25 : 0.0) : (Starter ? 10.6 : 12.5);
        return new TelemetryFrame(Rpm, loadMs, sparkDeg, _afrFiltered, targetAfr, EctC, tps, vbat, tr, tc, "M50B25", DateTime.UtcNow);
    }

    private static int NearestIndex(double[] axis, double value)
    {
        int best = 0;
        double bd = double.MaxValue;
        for (int i = 0; i < axis.Length; i++)
        {
            double d = Math.Abs(axis[i] - value);
            if (d < bd) { bd = d; best = i; }
        }
        return best;
    }
}
