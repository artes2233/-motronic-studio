using System;

namespace MotronicStudio.Wpf.Models;

// Illustrative mass/pressure/temperature state; never a calibrated sensor result.
// Rates are mean rates over the latest completed local model interval.
public readonly record struct ModelAirState(
    double MassKg, double PressurePa, double TemperatureK,
    double ThrottleInKgPerS, double BypassInKgPerS, double VentKgPerS, double CylinderKgPerS,
    double InitialMassKg, double TotalFreshInKg, double TotalVentKg, double TotalCylinderKg)
{
    public double FreshInKgPerS => ThrottleInKgPerS + BypassInKgPerS;
    public double BalanceErrorKg => MassKg - InitialMassKg -
        (TotalFreshInKg + TotalVentKg - TotalCylinderKg);
}

// Standalone informational component from the earlier pure air model.
// It does not drive torque, map selection or the local controller.
public static class ModelManifoldAir
{
    public const double AmbientPressurePa = 101325.0;
    public const double GasConstantJPerKgK = 287.05;
    public const double ManifoldVolumeM3 = .0042; // illustrative
    private const double DisplacementM3 = .002494, Gamma = 1.4;
    private const double ThermalRelaxationSeconds = .7, MaxSubstepSeconds = .005;
    private static readonly double CriticalRatio = Math.Pow(2 / (Gamma + 1), Gamma / (Gamma - 1));

    public static ModelAirState Prepare(double ambientC)
    {
        if (!Valid(ambientC, -40, 50)) throw new ArgumentOutOfRangeException(nameof(ambientC));
        double t = ambientC + 273.15;
        double mass = AmbientPressurePa * ManifoldVolumeM3 / (GasConstantJPerKgK * t);
        return new(mass, AmbientPressurePa, t, 0, 0, 0, 0, mass, 0, 0, 0);
    }

    public static ModelAirState Advance(ModelAirState old, double rpm, double pedal, double bypass,
        double ambientC, double coolantC, double dt)
    {
        // dt bound applies to the whole WPF model interval, not an external clock.
        if (!Valid(rpm, 0, 6550) || !Valid(pedal, 0, 100) || !Valid(bypass, 0, 100) ||
            !Valid(ambientC, -40, 50) || !Valid(coolantC, -40, 500) || !Valid(dt, 1e-6, .11))
            throw new ArgumentOutOfRangeException("Standalone manifold model input.");
        if (!Valid(old.MassKg, 1e-12, 1) || !Valid(old.TemperatureK, 200, 500) ||
            !Valid(old.InitialMassKg, 1e-12, 1) || !double.IsFinite(old.TotalFreshInKg) ||
            !double.IsFinite(old.TotalVentKg) || !double.IsFinite(old.TotalCylinderKg) ||
            old.TotalFreshInKg < 0 || old.TotalVentKg > 0 || old.TotalCylinderKg < 0)
            throw new ArgumentException("Invalid standalone manifold history.", nameof(old));

        double ambientK = ambientC + 273.15;
        // A colder wall can remove heat from the manifold charge just as a
        // warmer one can supply it. Coolant is only a wall-temperature proxy;
        // the illustrative weighting and relaxation time are unchanged.
        double targetK = ambientK + .22 * (coolantC - ambientC);
        double q = pedal / 100.0;
        double throttleArea = 1.6e-6 + 2.45e-3 * (.24 * q + .76 * Math.Pow(q, 2.1));
        double bypassArea = 1.4e-6 + 3.8e-5 * Math.Pow(bypass / 100, 1.15);
        double mass = old.MassKg, temperature = old.TemperatureK;
        double throttleIn = 0, bypassIn = 0, vent = 0, cyl = 0;
        int n = (int)Math.Ceiling(dt / MaxSubstepSeconds);
        double h = dt / n;

        for (int i = 0; i < n; i++)
        {
            temperature += (targetK - temperature) * (1 - Math.Exp(-h / ThermalRelaxationSeconds));
            double kgPerPa = ManifoldVolumeM3 / (GasConstantJPerKgK * temperature);

            // When stationary and already within numerical mass equality,
            // finish the tiny signed exchange exactly. This avoids a spurious
            // square-root flux from floating-point pressure round-off.
            double equalMass = AmbientPressurePa * kgPerPa;
            if (rpm == 0 && Math.Abs(mass - equalMass) <= 1e-12)
            {
                double correction = equalMass - mass;
                throttleIn += Math.Max(0, correction) * throttleArea / (throttleArea + bypassArea);
                bypassIn += Math.Max(0, correction) * bypassArea / (throttleArea + bypassArea);
                vent += Math.Min(0, correction);
                mass = equalMass;
                continue;
            }

            // Implicit mass conservation avoids clipping pressure or creating
            // air during a coarse UI tick. Both inlet paths allow reverse venting.
            var lo = 0.0;
            var hi = Math.Max(AmbientPressurePa, mass / kgPerPa);
            for (int j = 0; j < 52; j++)
            {
                double p = (lo + hi) * .5;
                double rate = (throttleArea + bypassArea) * Flux(p, ambientK, temperature) -
                    Cylinder(p, rpm, temperature);
                if (p * kgPerPa - mass - h * rate > 0) hi = p;
                else lo = p;
            }
            double pressure = (lo + hi) * .5;
            double flux = Flux(pressure, ambientK, temperature);
            double th = throttleArea * flux, bp = bypassArea * flux, cy = Cylinder(pressure, rpm, temperature);
            throttleIn += Math.Max(0, th) * h;
            bypassIn += Math.Max(0, bp) * h;
            vent += (Math.Min(0, th) + Math.Min(0, bp)) * h;
            cyl += cy * h;
            mass = pressure * kgPerPa;
        }
        var next = new ModelAirState(mass, mass * GasConstantJPerKgK * temperature / ManifoldVolumeM3,
            temperature, throttleIn / dt, bypassIn / dt, vent / dt, cyl / dt,
            old.InitialMassKg, old.TotalFreshInKg + throttleIn + bypassIn,
            old.TotalVentKg + vent, old.TotalCylinderKg + cyl);
        if (!double.IsFinite(next.BalanceErrorKg) || Math.Abs(next.BalanceErrorKg) > 1e-7 ||
            !Valid(next.PressurePa, 0, 1e6) || !Valid(next.MassKg, 1e-12, 1))
            throw new InvalidOperationException("Invalid standalone manifold result; state unchanged.");
        return next;
    }

    private static bool Valid(double value, double min, double max) =>
        double.IsFinite(value) && value >= min && value <= max;

    // Mass flux per area: positive toward manifold, negative toward atmosphere.
    private static double Flux(double p, double ambientK, double manifoldK)
    {
        if (p == AmbientPressurePa) return 0;
        double upstream = Math.Max(AmbientPressurePa, p);
        double ratio = Math.Max(CriticalRatio, Math.Min(AmbientPressurePa, p) / upstream);
        bool inward = p < AmbientPressurePa;
        double t = inward ? ambientK : manifoldK;
        double f = upstream * Math.Sqrt(Math.Max(0, 2 * Gamma / ((Gamma - 1) * GasConstantJPerKgK * t) *
            (Math.Pow(ratio, 2 / Gamma) - Math.Pow(ratio, (Gamma + 1) / Gamma))));
        return inward ? f : -f;
    }

    private static double Cylinder(double p, double rpm, double t)
    {
        // Prior illustrative cylinder-filling shape, not a measured VE curve.
        double shape = .78 + .18 * Math.Exp(-.5 * Math.Pow((rpm - 4700) / 1950, 2)) -
            .05 * Math.Pow(Math.Max(0, (rpm - 5800) / 1700), 1.4);
        double fraction = Math.Clamp(shape * (.8 + .2 * Math.Clamp(p / AmbientPressurePa, .15, 1.05)), .42, .96);
        return DisplacementM3 * rpm / 120 * p / (GasConstantJPerKgK * t) * fraction;
    }
}
