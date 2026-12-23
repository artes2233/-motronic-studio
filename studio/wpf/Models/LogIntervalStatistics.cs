using System;
using System.Collections.Generic;

namespace MotronicStudio.Wpf.Models;

/// <summary>Read-only analysis of already displayed MODEL samples. No transport or recording I/O.</summary>
internal sealed record LogChannelSummary(string Name, string Unit, int Digits,
    int ValidCount, double? Min, double? Mean, double? Max);

internal sealed record LogIntervalSummary(DateTime? First, DateTime? Last, int SampleCount,
    int RejectedSourceCount, IReadOnlyList<LogChannelSummary> Channels, double? FirstElapsed=null, double? LastElapsed=null);

internal static class LogIntervalStatistics
{
    private static readonly (string Name, string Unit, int Digits, Func<TelemetryFrame,double> Select)[] Channels =
    {
        ("Обороты", "об/мин", 0, f => f.Rpm),
        ("Нагрузка", "мс", 2, f => f.LoadMs),
        ("УОЗ", "°", 1, f => f.IgnDeg),
        ("AFR", "", 2, f => f.Afr),
        ("Цель AFR", "", 2, f => f.TargetAfr),
        ("ДТОЖ", "°C", 1, f => f.EctC),
        ("ДПДЗ", "%", 1, f => f.TpsPct),
        ("Бортсеть", "В", 2, f => f.Vbat),
    };

    // Inclusive timestamps. A reversed drag is normalized; no interpolation or filling gaps.
    internal static LogIntervalSummary Calculate(IReadOnlyList<TelemetryFrame> frames,
        DateTime? boundA = null, DateTime? boundB = null, bool allowImported = false, double? elapsedFrom = null, double? elapsedTo = null)
    {
        if (boundA.HasValue && boundB.HasValue && boundA.Value > boundB.Value)
            (boundA, boundB) = (boundB, boundA);
        var counts = new int[Channels.Length];
        var minima = new double[Channels.Length];
        var means = new double[Channels.Length];
        var maxima = new double[Channels.Length];
        DateTime? first = null, last = null;
        double? firstElapsed=null,lastElapsed=null;
        int samples = 0, rejected = 0;
        for(int i=0;i<frames.Count;i++)
        {
            var frame=frames[i];double elapsed=LogTimeline.Elapsed(frames,i);
            // Rebased A/B anchors may span model-double and DateTime tick
            // clocks; absorb only sub-tick arithmetic noise (1 ns < 100 ns).
            const double boundaryEpsilon=1e-9;
            if((elapsedFrom.HasValue&&elapsed<elapsedFrom.Value-boundaryEpsilon)||(elapsedTo.HasValue&&elapsed>elapsedTo.Value+boundaryEpsilon))continue;
            DateTime timestamp = frame.TimestampUtc;
            if ((boundA.HasValue && timestamp < boundA.Value) ||
                (boundB.HasValue && timestamp > boundB.Value)) continue;
            if (!string.Equals(frame.SourceTag, "MODEL", StringComparison.Ordinal) && !(allowImported && LogViewPresentation.IsImported(frame)))
            {
                rejected++;
                continue;
            }
            samples++;
            // Preserve original observation timestamps of the chronological log endpoints,
            // but do not use an adjustable wall clock to select MODEL interval bounds.
            if (!firstElapsed.HasValue || elapsed < firstElapsed.Value) { first=timestamp; firstElapsed=elapsed; }
            if (!lastElapsed.HasValue || elapsed > lastElapsed.Value) { last=timestamp; lastElapsed=elapsed; }
            for (int j = 0; j < Channels.Length; j++)
            {
                double value = Channels[j].Select(frame);
                if (!double.IsFinite(value)) continue;
                int count = ++counts[j];
                if (count == 1)
                    minima[j] = means[j] = maxima[j] = value;
                else
                {
                    minima[j] = Math.Min(minima[j], value);
                    maxima[j] = Math.Max(maxima[j], value);
                    // Sample arithmetic mean; weighted convex update avoids overflowing a raw sum.
                    means[j] = means[j] * ((count - 1.0) / count) + value / count;
                }
            }
        }
        var result = new LogChannelSummary[Channels.Length];
        for (int j = 0; j < Channels.Length; j++)
        {
            var c = Channels[j];
            result[j] = new(c.Name, c.Unit, c.Digits, counts[j],
                counts[j] == 0 ? null : minima[j],
                counts[j] == 0 ? null : means[j],
                counts[j] == 0 ? null : maxima[j]);
        }
        return new(first,last,samples,rejected,result,firstElapsed,lastElapsed);
    }
}
