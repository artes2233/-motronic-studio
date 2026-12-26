using System;

namespace MotronicStudio.Wpf.Models;

// Pure PLANT_ONLY three-node thermal hypothesis, adapted from the prior web
// thermalCore.ts. Coefficients are illustrative, not measured M50B25 data.
// No sensor conversion or external inputs other than local MODEL quantities.
internal readonly record struct ModelThermalState(
    double AmbientC, double MetalC, double CoolantC, double RadiatorC,
    double Thermostat, bool FanOn, double InitialStoredJ, double SuppliedJ, double RejectedJ)
{
    internal double StoredJ => ModelThermalNodes.StoredJ(MetalC, CoolantC, RadiatorC);
    internal double StoredDeltaJ => StoredJ - InitialStoredJ;
    internal double BalanceErrorJ => StoredDeltaJ - (SuppliedJ - RejectedJ);
}

internal readonly record struct ModelThermalStep(
    ModelThermalState State, double HeatRejectionW, double AmbientConductanceWPerK,
    double RadiatorFlowW);

internal static class ModelThermalNodes
{
    internal const double MetalCapacityJPerK = 32_000.0;
    internal const double CoolantCapacityJPerK = 28_000.0;
    internal const double RadiatorCapacityJPerK = 8_000.0;
    internal const double TotalCapacityJPerK = MetalCapacityJPerK + CoolantCapacityJPerK + RadiatorCapacityJPerK;
    private const double MetalShare = 0.76;
    private const double LagSeconds = 4.0;
    private const double PumpNominalRpm = 850.0;
    // Retains the previous local WPF hysteresis, not a vehicle switch specification.
    internal const double FanOnC = 95.0, FanOffC = 89.0;

    internal static double StoredJ(double metalC, double coolantC, double radiatorC) =>
        MetalCapacityJPerK * metalC + CoolantCapacityJPerK * coolantC + RadiatorCapacityJPerK * radiatorC;

    private static double TargetThermostat(double coolantC) =>
        Math.Clamp((coolantC - 80.0) / 14.0, 0.0, 1.0);

    internal static ModelThermalState Prepare(double coolantC, double ambientC)
    {
        if (!double.IsFinite(coolantC) || coolantC < -40 || coolantC > 110 ||
            !double.IsFinite(ambientC) || ambientC < -40 || ambientC > 50)
            throw new ArgumentOutOfRangeException(nameof(coolantC));
        // No independently known metal/radiator initial temperatures. Assume
        // metal at initial coolant, radiator at ambient. Thermostat begins at
        // the target for that temperature, then follows a finite time constant.
        return new ModelThermalState(ambientC, coolantC, coolantC, ambientC,
            TargetThermostat(coolantC), coolantC > FanOnC,
            StoredJ(coolantC, coolantC, ambientC), 0, 0);
    }

    // heatInputW is already the standalone MODEL heat hypothesis, not a measured
    // fuel-energy conversion. The caller supplies zero combustion heat when off.
    // All internal exchanges occur once on each side with opposite signs.
    internal static ModelThermalStep Advance(ModelThermalState previous,
        double meanRpm, double heatInputW, double dt)
    {
        if (!double.IsFinite(dt) || dt <= 0 || dt > 0.11 ||
            !double.IsFinite(meanRpm) || meanRpm < 0 ||
            !double.IsFinite(heatInputW) || heatInputW < 0)
            throw new ArgumentOutOfRangeException(nameof(dt));
        if (!Finite(previous) || previous.Thermostat < 0 || previous.Thermostat > 1)
            throw new ArgumentException("Invalid previous MODEL thermal state.", nameof(previous));

        // The WPF owner advances one 110 ms frame. Split it into two 55ms
        // or smaller intervals so the old web component's <=100ms domain is respected.
        int substeps = (int)Math.Ceiling(dt / 0.055);
        double h = dt / substeps;
        double flow = Math.Clamp(meanRpm / PumpNominalRpm, 0.0, 1.0);
        var s = previous;
        double removedJ = 0, conductanceTime = 0, radiatorWorkJ = 0;
        for (int i = 0; i < substeps; i++)
        {
            double target = TargetThermostat(s.CoolantC);
            double thermostat = s.Thermostat + (target - s.Thermostat) * (1.0 - Math.Exp(-h / LagSeconds));
            bool fan = s.FanOn ? s.CoolantC >= FanOffC : s.CoolantC > FanOnC;
            double metalCoolant = (24.0 + 100.0 * flow) * (s.MetalC - s.CoolantC) * h;
            double coolantRadiator = (1.0 + 180.0 * flow * thermostat) * (s.CoolantC - s.RadiatorC) * h;
            double metalConductance = 5.0 + 1.5 * flow;
            const double coolantConductance = 2.0;
            double radiatorConductance = 10.0 + 52.0 * flow + (fan ? 42.0 : 0.0);
            double metalOutside = metalConductance * (s.MetalC - s.AmbientC) * h;
            double coolantOutside = coolantConductance * (s.CoolantC - s.AmbientC) * h;
            double radiatorOutside = radiatorConductance * (s.RadiatorC - s.AmbientC) * h;
            double heat = heatInputW * h;
            double rejected = metalOutside + coolantOutside + radiatorOutside;
            s = s with {
                MetalC = s.MetalC + (MetalShare * heat - metalCoolant - metalOutside) / MetalCapacityJPerK,
                CoolantC = s.CoolantC + ((1.0 - MetalShare) * heat + metalCoolant - coolantRadiator - coolantOutside) / CoolantCapacityJPerK,
                RadiatorC = s.RadiatorC + (coolantRadiator - radiatorOutside) / RadiatorCapacityJPerK,
                Thermostat = thermostat, FanOn = fan,
                SuppliedJ = s.SuppliedJ + heat, RejectedJ = s.RejectedJ + rejected
            };
            removedJ += rejected;
            conductanceTime += (metalConductance + coolantConductance + radiatorConductance) * h;
            radiatorWorkJ += coolantRadiator;
        }

        double stepResidual = (s.StoredJ - previous.StoredJ) - (heatInputW * dt - removedJ);
        if (!Finite(s) || s.Thermostat < 0 || s.Thermostat > 1 ||
            !double.IsFinite(stepResidual) || Math.Abs(stepResidual) > 1e-6 ||
            !double.IsFinite(s.BalanceErrorJ) || Math.Abs(s.BalanceErrorJ) > 1e-3)
            throw new InvalidOperationException("MODEL three-node thermal balance failed; state unchanged.");
        return new ModelThermalStep(s, removedJ / dt, conductanceTime / dt, radiatorWorkJ / dt);
    }

    private static bool Finite(ModelThermalState s) =>
        double.IsFinite(s.AmbientC) && double.IsFinite(s.MetalC) && double.IsFinite(s.CoolantC) &&
        double.IsFinite(s.RadiatorC) && double.IsFinite(s.Thermostat) && double.IsFinite(s.InitialStoredJ) &&
        double.IsFinite(s.SuppliedJ) && double.IsFinite(s.RejectedJ) && double.IsFinite(s.StoredJ);
}
