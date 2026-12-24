using System;

namespace MotronicStudio.Wpf.Models;

// Phase of the latest successfully calculated standalone MODEL step.
public enum ModelMotionState { Stopped, Cranking, Running, Coasting }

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

    // Fixed simulation time: UI advances once per sample, independent of wall-clock delays.
    public const int SamplePeriodMilliseconds = 110;
    public double ModelTimeSeconds => _stepCount * SamplePeriodMilliseconds / 1000.0;
    public bool Ignition { get; set; } = true;
    public bool Starter { get; set; }
    private double _pedalPct = 12, _brakeNm;
    // Constrain local MODEL inputs at the model boundary, not just its sliders.
    public const double MaximumPedalPct = 100, MaximumBrakeNm = 180;
    public double PedalPct
    {
        get => _pedalPct;
        set => _pedalPct = ValidateControl(value, MaximumPedalPct, nameof(PedalPct));
    }
    public double BrakeNm
    {
        get => _brakeNm;
        set => _brakeNm = ValidateControl(value, MaximumBrakeNm, nameof(BrakeNm));
    }

    private static double ValidateControl(double value, double maximum, string parameter)
    {
        if (!double.IsFinite(value) || value < 0 || value > maximum)
            throw new ArgumentOutOfRangeException(parameter);
        return value;
    }
    public double AmbientC { get; private set; } = 20;
    public const double MinimumInitialTemperatureC = -40;
    public const double MaximumInitialCoolantC = 110;
    public const double MaximumInitialAmbientC = 50;

    public double Rpm { get; private set; } = 850;
    private ModelThermalState _thermal = ModelThermalNodes.Prepare(82, 20);
    public double EctC => _thermal.CoolantC;
    public double IacvPct { get; private set; } = 30;
    // Illustrative effective inertia chosen to preserve the old model's response
    // scale; none of these constants is a measured or calibrated M50B25 value.
    public const double EffectiveInertiaKgM2 = 1.1;
    public const double RpmPerRadPerSecond = 60.0 / (2.0 * Math.PI);
    public const double MaximumModelRpm = 6550.0;
    private const double MinValvePct = 10.0, MaxValvePct = 95.0;

    // Moment components from the last successful MODEL step. Brake is requested
    // opposing load; constraint reaction is numerical (zero/cap speed boundary).
    public double CombustionTorqueNm { get; private set; }
    public double StarterTorqueNm { get; private set; }
    public double FrictionTorqueNm { get; private set; }
    public double BrakeTorqueNm { get; private set; }
    public double ConstraintTorqueNm { get; private set; }
    public double NetShaftTorqueNm { get; private set; }
    public double TorqueNm => CombustionTorqueNm - BrakeTorqueNm; // compatibility: not net shaft moment
    public double IdleTargetRpm { get; private set; } = 780;
    public bool IdleControlActive { get; private set; }
    public bool IacvLimited { get; private set; }
    public double ModelAirFactor { get; private set; } = .1896; // dimensionless, not MAF
    public ModelAirState ModelManifold { get; private set; } = ModelManifoldAir.Prepare(20);
    public double ThermostatOpenPct => _thermal.Thermostat * 100.0;

    // Three-node illustrative thermal ledger. The aggregate capacity is NOT a
    // coefficient for ECT alone. Internal heat exchange conserves total energy.
    public const double ModelThermalCapacityJPerK = ModelThermalNodes.TotalCapacityJPerK;
    public double ModelMetalC => _thermal.MetalC;
    public double ModelRadiatorC => _thermal.RadiatorC;
    public double ModelStoredThermalEnergyJ => _thermal.StoredJ;
    public double ModelStoredThermalDeltaJ => _thermal.StoredDeltaJ;
    public double ModelCumulativeHeatInputJ => _thermal.SuppliedJ;
    public double ModelCumulativeHeatRejectionJ => _thermal.RejectedJ;
    public double ModelThermalBalanceErrorJ => _thermal.BalanceErrorJ;
    private const double RunningBaseHeatW = 7_500.0, CombustionPowerHeatRatio = 0.55;
    public double ModelCombustionPowerW { get; private set; }
    public double ModelHeatInputW { get; private set; }
    public double ModelHeatRejectionW { get; private set; }
    public double ModelNetHeatW { get; private set; }
    // Sum of external conductances; not a coolant-to-ambient equivalent.
    public double ModelHeatConductanceWPerK { get; private set; }
    public double ModelRadiatorFlowW { get; private set; }
    public ModelMotionState MotionState { get; private set; } = ModelMotionState.Running;
    public bool FanOn => _thermal.FanOn;
    // Commands (Ignition/Starter) may change between steps. Running reports
    // the phase of the last completed MODEL observation, not a pending command.
    public bool Running => MotionState == ModelMotionState.Running;

    private double _idleIntegral;
    private double _afrFiltered = 14.7;
    private long _stepCount;

    public void SetColdStart(double coolantC = 10, double ambientC = 20)
    {
        if (!double.IsFinite(coolantC) || coolantC < MinimumInitialTemperatureC || coolantC > MaximumInitialCoolantC)
            throw new ArgumentOutOfRangeException(nameof(coolantC));
        if (!double.IsFinite(ambientC) || ambientC < MinimumInitialTemperatureC || ambientC > MaximumInitialAmbientC)
            throw new ArgumentOutOfRangeException(nameof(ambientC));
        AmbientC = ambientC;
        _thermal = ModelThermalNodes.Prepare(coolantC, ambientC);
        ModelManifold = ModelManifoldAir.Prepare(ambientC);
        Rpm = 0;
        CombustionTorqueNm = StarterTorqueNm = FrictionTorqueNm = BrakeTorqueNm =
            ConstraintTorqueNm = NetShaftTorqueNm = 0;
        ModelCombustionPowerW = ModelHeatInputW = ModelHeatRejectionW = ModelNetHeatW =
            ModelHeatConductanceWPerK = ModelRadiatorFlowW = 0;
        _idleIntegral = 0;
        _afrFiltered = 14.7;
        _stepCount = 0;
        double warm = WarmFraction(coolantC);
        IdleTargetRpm = IdleTarget(warm);
        IdleControlActive = IacvLimited = false;
        IacvPct = Math.Clamp(BaseValve(warm) + 6.0, MinValvePct, MaxValvePct);
        ModelAirFactor = AirFactor(0, IacvPct);
        MotionState = ModelMotionState.Stopped;
        Ignition = true;
        Starter = false;
        PedalPct = 0;
        BrakeNm = 0;
    }

    public TelemetryFrame Sample(CalibrationMap fuelMap, CalibrationMap afrTargetMap, CalibrationMap ignMap)
    {
        // Contract is deliberately synthetic-only. Reject missing, incompatible
        // or non-finite tables before consuming a tick or changing any state.
        ValidateSyntheticTable(fuelMap, "fuel_main", positiveValues: true);
        ValidateSyntheticTable(afrTargetMap, "afr_target", positiveValues: true);
        ValidateSyntheticTable(ignMap, "ign_main", positiveValues: false);
        if (!SameAxis(fuelMap.XAxis, afrTargetMap.XAxis) || !SameAxis(fuelMap.YAxis, afrTargetMap.YAxis) ||
            !SameAxis(fuelMap.XAxis, ignMap.XAxis) || !SameAxis(fuelMap.YAxis, ignMap.YAxis))
            throw new ArgumentException("Synthetic MODEL tables must share the same axes.");

        const double dt = SamplePeriodMilliseconds / 1000.0;
        long nextStepCount = checked(_stepCount + 1);
        double warm = WarmFraction(EctC);
        double targetIdle = IdleTarget(warm);
        double baseIac = BaseValve(warm);
        bool running = Ignition && Rpm > 350;
        double tps = PedalPct;

        // Closed-loop MODEL idle control. Bound the increment, not the accumulated
        // integral: a proportional excursion alone must never invent stored trim.
        double nextIntegral, nextIac;
        bool idleActive = running && tps < 2.5;
        if (idleActive)
        {
            double err = targetIdle - Rpm;
            double p = err * 0.035;
            nextIntegral = IntegrateIdleTrim(_idleIntegral, baseIac + p, err * dt * 0.015);
            nextIac = Math.Clamp(baseIac + p + nextIntegral, MinValvePct, MaxValvePct);
        }
        else
        {
            nextIntegral = _idleIntegral * 0.96;
            nextIac = Math.Clamp(baseIac + 6, MinValvePct, MaxValvePct);
        }
        bool valveLimited = nextIac <= MinValvePct + 1e-9 || nextIac >= MaxValvePct - 1e-9;

        // Dimensionless bounded MODEL airflow demand (not a calibrated mass sensor).
        double airFactor = AirFactor(tps, nextIac);
        double loadMs = Math.Clamp(1.25 + airFactor * 8.1, 1.2, 9.6);
        int tr = NearestIndex(fuelMap.YAxis, loadMs);
        int tc = NearestIndex(fuelMap.XAxis, Math.Max(800, Rpm));
        double targetAfr = afrTargetMap.Values[tr, tc];
        double sparkDeg = ignMap.Values[tr, tc];
        double fuelStock = Math.Max(0.1, fuelMap.Stock[tr, tc]);
        double fuelRatio = fuelMap.Values[tr, tc] / fuelStock;

        // Illustrative, synthetic mixture and combustion response.
        double coldBias = (1.0 - warm) * -1.4;
        double afrRaw = Math.Clamp(targetAfr / Math.Max(0.55, fuelRatio) + coldBias * 0.2, 10.2, 18.0);
        // No combustion observation exists while stopped or cranking. Retain
        // the filter memory; the finite nominal payload is marked invalid below.
        double nextAfr = running ? _afrFiltered + (afrRaw - _afrFiltered) * 0.22 : _afrFiltered;
        double afrEff = 1.0 - Math.Clamp(Math.Abs(nextAfr - 13.2) * 0.04, 0, 0.45);
        double sparkEff = 1.0 - Math.Clamp(Math.Abs(sparkDeg - (14 + tc * 1.9)) * 0.012, 0, 0.35);
        double combustion = running ? airFactor * 245.0 * afrEff * sparkEff : 0.0;
        double brake = BrakeNm;
        double starterMoment = Starter ? Math.Max(0, 65.0 - Rpm * 0.08) : 0.0;
        // The former rpm-proportional coast decay is expressed as an opposing
        // torque so all angular acceleration follows one dimensionally consistent law.
        double coastDrag = !Ignition && !Starter
            ? EffectiveInertiaKgM2 * (Rpm / RpmPerRadPerSecond) * 0.38
            : 0.0;
        double friction = 18.0 + Rpm / 6000.0 * 34.0 + coastDrag;
        double requestedNet = combustion + starterMoment - friction - brake;
        double rawRpm = Rpm + requestedNet / EffectiveInertiaKgM2 * dt * RpmPerRadPerSecond;
        double nextRpm = Math.Clamp(rawRpm, 0, MaximumModelRpm);
        // Numerical boundary reaction (not a production engine limitation):
        // disclose it instead of subtracting unexplained RPM at the speed cap.
        double constraintMoment = nextRpm == rawRpm ? 0 :
            (nextRpm - Rpm) * EffectiveInertiaKgM2 / (dt * RpmPerRadPerSecond) - requestedNet;
        double net = requestedNet + constraintMoment;

        // Preserve the local illustrative heat-input hypothesis from R6.
        // Three independently stored nodes account for the heat; requested
        // brake is not an independent heat source and no combustion heat is
        // added with ignition off. Thermal exchange may continue during soak.
        // Keep the explicit constant-torque speed step above. Integrate its
        // piecewise-linear speed path, including time spent on either numerical
        // boundary, rather than assuming the whole tick was spent accelerating.
        double meanRpm = MeanSpeedWithinStep(Rpm, rawRpm, nextRpm);
        double combustionPower = combustion * (meanRpm / RpmPerRadPerSecond);
        double heatInput = running ? RunningBaseHeatW + CombustionPowerHeatRatio * combustionPower : 0;
        var thermal = ModelThermalNodes.Advance(_thermal, meanRpm, heatInput, dt);
        double heatRejection = thermal.HeatRejectionW;
        double netHeat = heatInput - heatRejection;
        double conductance = thermal.AmbientConductanceWPerK;
        double nextEct = thermal.State.CoolantC;
        bool nextFan = thermal.State.FanOn;
        // Informational local air state only; it does not change the legacy
        // synthetic load, torque, idle or table calculation.
        var manifold = ModelManifoldAir.Advance(ModelManifold, meanRpm, tps,
            nextIac, AmbientC, (EctC + nextEct) * .5, dt);

        // A completed valid combustion presentation requires combustion during
        // this step and sustained rotational speed at its end. A starter-only
        // crossing of the threshold is still cranking until combustion occurs.
        bool combustionValuesValid = running && combustion > 0 && Ignition && nextRpm > 350;
        ModelMotionState phase = combustionValuesValid ? ModelMotionState.Running :
            Starter ? ModelMotionState.Cranking :
            nextRpm > 0 ? ModelMotionState.Coasting : ModelMotionState.Stopped;
        double vbat = combustionValuesValid ? 13.9 - (nextFan ? 0.25 : 0.0) : Starter ? 10.6 : 12.5;

        // All calculations above are local variables. A rejected computation
        // must not advance the model clock or leave a partial frame/state.
        if (!double.IsFinite(nextEct) || !double.IsFinite(nextRpm) || !double.IsFinite(nextAfr) ||
            !double.IsFinite(nextIntegral) || !double.IsFinite(nextIac) || !double.IsFinite(net) ||
            !double.IsFinite(constraintMoment) || !double.IsFinite(airFactor) ||
            !double.IsFinite(combustionPower) || !double.IsFinite(heatInput) ||
            !double.IsFinite(heatRejection) || !double.IsFinite(netHeat) || !double.IsFinite(conductance) ||
            !double.IsFinite(thermal.RadiatorFlowW))
            throw new InvalidOperationException("Non-finite synthetic MODEL step; state unchanged.");

        // Preserve finite nominal values for legacy local file schemas, but do not
        // claim an active operating cell or live combustion values when invalid.
        var frame = new TelemetryFrame(nextRpm, loadMs, sparkDeg, nextAfr, targetAfr, nextEct, tps, vbat,
            combustionValuesValid ? tr : -1, combustionValuesValid ? tc : -1, "MODEL", DateTime.UtcNow)
            { ModelCombustionValuesValid = combustionValuesValid };
        _stepCount = nextStepCount;
        _idleIntegral = nextIntegral;
        _afrFiltered = nextAfr;
        Rpm = nextRpm;
        _thermal = thermal.State;
        ModelManifold = manifold;
        IacvPct = nextIac;
        IdleTargetRpm = targetIdle;
        IdleControlActive = idleActive && combustionValuesValid;
        IacvLimited = valveLimited;
        ModelAirFactor = airFactor;
        ModelCombustionPowerW = combustionPower;
        ModelHeatInputW = heatInput;
        ModelHeatRejectionW = heatRejection;
        ModelNetHeatW = netHeat;
        ModelHeatConductanceWPerK = conductance;
        ModelRadiatorFlowW = thermal.RadiatorFlowW;
        MotionState = phase;
        CombustionTorqueNm = combustion;
        StarterTorqueNm = starterMoment;
        FrictionTorqueNm = friction;
        BrakeTorqueNm = brake;
        ConstraintTorqueNm = constraintMoment;
        NetShaftTorqueNm = net;
        return frame with { ModelTimeSeconds = ModelTimeSeconds };
    }

    // Mean angular speed for the already-bounded MODEL trajectory. A clipped
    // step reaches the numerical speed boundary early and then stays on it.
    // This changes neither the endpoint nor the illustrative engine controls.
    internal static double MeanSpeedWithinStep(double startRpm, double rawEndRpm, double endRpm)
    {
        if (rawEndRpm == endRpm) return (startRpm + endRpm) * 0.5;
        double travelingFraction = (endRpm - startRpm) / (rawEndRpm - startRpm);
        return endRpm + 0.5 * travelingFraction * (startRpm - endRpm);
    }

    private static double WarmFraction(double ect) => Math.Clamp((ect - 10.0) / 60.0, 0.0, 1.0);
    private static double IdleTarget(double warm) => 1150.0 * (1.0 - warm) + 780.0 * warm;
    private static double BaseValve(double warm) => 68.0 * (1.0 - warm) + 28.0 * warm;
    internal static double IntegrateIdleTrim(double trim, double unconstrainedBase, double increment)
    {
        double demand = unconstrainedBase + trim;
        // While saturated, allow recovery in the opposite direction; otherwise
        // take only the part of this increment that fits the actuator's travel.
        return trim + Math.Clamp(increment, Math.Min(0.0, MinValvePct - demand),
            Math.Max(0.0, MaxValvePct - demand));
    }

    // Inputs have already been bounded: [0,100] pedal and [10,95] valve.
    // The valve is never physically closed in this illustrative model. A second
    // lower clamp previously erased its entire 10..28.57% control range at idle.
    // This remains dimensionless model demand, not measured airflow.
    internal static double AirFactor(double pedal, double valve) =>
        pedal / 100.0 * 0.88 + valve / 100.0 * 0.28;

    private static void ValidateSyntheticTable(CalibrationMap map, string id, bool positiveValues)
    {
        ArgumentNullException.ThrowIfNull(map);
        // Named demo maps are the only supported MODEL inputs. Do not admit a
        // binary-backed or differently bound editor/ECU table.
        if (map.IsBinaryBacked || map.Is1D || map.Id != id)
            throw new ArgumentException("Expected standalone synthetic MODEL table: " + id);
        if (map.XAxis is null || map.YAxis is null || map.Values is null || map.Stock is null ||
            map.XAxis.Length == 0 || map.YAxis.Length == 0 ||
            map.Values.GetLength(0) != map.YAxis.Length || map.Values.GetLength(1) != map.XAxis.Length ||
            map.Stock.GetLength(0) != map.YAxis.Length || map.Stock.GetLength(1) != map.XAxis.Length ||
            !ValidAxis(map.XAxis) || !ValidAxis(map.YAxis) ||
            !double.IsFinite(map.Min) || !double.IsFinite(map.Max) || map.Min > map.Max ||
            Math.Abs(map.Min) > 1e6 || Math.Abs(map.Max) > 1e6)
            throw new ArgumentException("Malformed synthetic MODEL table: " + id);
        // The broad magnitude bound above is numerical only, not calibration.
        for (int i = 0; i < map.YAxis.Length; i++)
            for (int j = 0; j < map.XAxis.Length; j++)
                if (!ValidCell(map.Values[i, j], map.Min, map.Max, positiveValues) ||
                    !ValidCell(map.Stock[i, j], map.Min, map.Max, positiveValues))
                    throw new ArgumentException("Invalid synthetic MODEL cell: " + id);
    }

    private static bool ValidCell(double v, double min, double max, bool positive) =>
        double.IsFinite(v) && v >= min && v <= max && (!positive || v > 0);
    private static bool ValidAxis(double[] axis)
    {
        for (int i = 0; i < axis.Length; i++)
            if (!double.IsFinite(axis[i]) || Math.Abs(axis[i]) > 1e6 ||
                (i > 0 && axis[i] <= axis[i - 1]))
                return false;
        return true;
    }
    private static bool SameAxis(double[] a, double[] b)
    {
        if (a.Length != b.Length) return false;
        for (int i = 0; i < a.Length; i++) if (a[i] != b[i]) return false;
        return true;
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
