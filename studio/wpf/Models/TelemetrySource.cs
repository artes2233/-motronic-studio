using System;

namespace MotronicStudio.Wpf.Models;

public readonly record struct TelemetryFrame(
    double Rpm,
    double LoadMs,
    double IgnDeg,
    double Afr,
    double TargetAfr,
    double EctC,
    double TpsPct,
    double Vbat,
    int TraceRow,
    int TraceCol,
    string SourceTag,
    DateTime TimestampUtc)
{
    // Present only for deterministic local MODEL frames. UTC remains actual observation time.
    public double? ModelTimeSeconds { get; init; }
    // True only for a completed LOCAL MODEL step with sustained combustion.
    // Nominal finite fields may remain when false for legacy file compatibility;
    // they are not active observations, tracking coordinates or ECU data.
    public bool ModelCombustionValuesValid { get; init; }
}

/// <summary>
/// Общий интерфейс источника данных для WPF-оболочки.
/// Чтобы подключить реальный обмен из studio/v2/host/*.cs:
/// - реализуй Kw71ReadOnlySource поверх Kw71Protocol.cs / Kw71KklPort.cs;
/// - реализуй ZeroCalLiveSource поверх KlineConnection.cs / BootwinProtocol.cs / AemWideband.cs / SessionGuard.cs.
/// </summary>
public interface ITelemetrySource
{
    string DisplayName { get; }
    bool IsWriteAllowed { get; }
    TelemetryFrame Sample(CalibrationMap fuelMap, CalibrationMap afrTargetMap, CalibrationMap ignMap);
}

public sealed class DemoBenchSource : ITelemetrySource
{
    private readonly Random _rng = new();
    private double _t;

    public string DisplayName => "Стенд (демо M50B25)";
    public bool IsWriteAllowed => true;

    public TelemetryFrame Sample(CalibrationMap fuelMap, CalibrationMap afrTargetMap, CalibrationMap ignMap)
    {
        _t += 0.08;
        double rpm = Math.Clamp(2600 + Math.Sin(_t * 0.45) * 1650 + Math.Sin(_t * 1.15) * 420, 820, 6200);
        double load = Math.Clamp(4.2 + Math.Sin(_t * 0.37 + 0.8) * 3.1 + Math.Cos(_t * 0.9) * 0.9, 1.3, 9.4);

        int tr = NearestIndex(fuelMap.YAxis, load);
        int tc = NearestIndex(fuelMap.XAxis, rpm);

        double targetAfr = afrTargetMap.Values[tr, tc];
        double ign = ignMap.Values[tr, tc];
        double fuelDelta = (fuelMap.Values[tr, tc] - fuelMap.Stock[tr, tc]) / Math.Max(0.1, fuelMap.Stock[tr, tc]);
        double bias = Math.Sin(tr * 0.6 + tc * 0.5) * 0.7;
        double afr = Math.Clamp(targetAfr + bias - fuelDelta * 13.5 + (_rng.NextDouble() - 0.5) * 0.16, 11.2, 16.4);
        double ect = Math.Clamp(86 + Math.Sin(_t * 0.05) * 5, 76, 98);
        double tps = Math.Clamp((load - 1.2) / 8.4 * 92 + (_rng.NextDouble() - 0.5) * 1.5, 0, 100);
        double vbat = 13.85 + Math.Sin(_t * 0.3) * 0.15;

        return new TelemetryFrame(rpm, load, ign, afr, targetAfr, ect, tps, vbat, tr, tc, "DEMO", DateTime.UtcNow);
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
