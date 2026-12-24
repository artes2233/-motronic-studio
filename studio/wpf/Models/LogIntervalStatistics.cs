using System;
using System.Collections.Generic;

namespace MotronicStudio.Wpf.Models;

/// <summary>Read-only analysis of already displayed MODEL samples. No transport or recording I/O.</summary>
internal sealed record LogChannelSummary(string Name, string Unit, int Digits,
    int ValidCount, double? Min, double? Mean, double? Max);

internal sealed record LogIntervalSummary(DateTime? First, DateTime? Last, int SampleCount,
    int RejectedSourceCount, IReadOnlyList<LogChannelSummary> Channels, double? FirstElapsed=null, double? LastElapsed=null);

// An inactive MODEL frame still has valid RPM, temperature, throttle and voltage,
// but its finite combustion fields are legacy placeholders, not observations.
// Imported files carry values, not this in-memory phase flag: keep their legacy
// values explicitly classified as file data, never as live combustion evidence.
internal static class LogObservation
{
    internal static double Combustion(TelemetryFrame f, double value) =>
        f.SourceTag == "MODEL" && !f.ModelCombustionValuesValid ? double.NaN : value;

    internal static string Text(TelemetryFrame f, double value, string format, string unit = "")
    {
        double observed = Combustion(f, value);
        return double.IsFinite(observed) ? observed.ToString(format, System.Globalization.CultureInfo.CurrentCulture) + unit : "—";
    }

    internal const string ImportNote = "Файл не хранит признак сгорания: значения из файла, не подтверждение работы двигателя.";
}

internal static class LogIntervalStatistics
{
    private static readonly (string Name, string Unit, int Digits, Func<TelemetryFrame,double> Select)[] Channels =
    {
        ("Обороты", "об/мин", 0, f => f.Rpm),
        ("Нагрузка", "мс", 2, f => LogObservation.Combustion(f, f.LoadMs)),
        ("УОЗ", "°", 1, f => LogObservation.Combustion(f, f.IgnDeg)),
        ("AFR", "", 2, f => LogObservation.Combustion(f, f.Afr)),
        ("Цель AFR", "", 2, f => LogObservation.Combustion(f, f.TargetAfr)),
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


// Presentation observations for a single already available local/imported
// log. These are not ECU diagnostics, faults or inferred missing samples.
internal enum LocalLogEventKind { Gap,RpmDrop }
internal sealed record LocalLogEvent(LocalLogEventKind Kind,int SampleIndex,int LastIndex,
    double ElapsedSeconds,double DurationSeconds,double? BaselineRpm=null,double? MinimumRpm=null);
internal static class LogEventAnalysis
{
    // Illustrative RPM observation rule, not an engine-specific calibration.
    internal const double PeakWindowSeconds=.6,MinimumDropRpm=200,MinimumDropFraction=.15,
        MinimumLowSeconds=.2,MinimumPeakRpm=600;
    internal const int MinimumLowSamples=3;
    private const double Epsilon=1e-9;
    private static bool Accepted(TelemetryFrame f)=>LogViewPresentation.IsCurrentSample(f)||LogViewPresentation.IsImported(f);
    private static bool FiniteRpm(TelemetryFrame f)=>double.IsFinite(f.Rpm)&&f.Rpm>=0;
    private static double Threshold(double baseline)=>Math.Max(MinimumDropRpm,baseline*MinimumDropFraction);

    internal static IReadOnlyList<LocalLogEvent> Find(IReadOnlyList<TelemetryFrame> data)
    {
        if(data.Count==0)return Array.Empty<LocalLogEvent>();
        var result=new List<LocalLogEvent>();
        // Monotonic deque of preceding peaks, bounded by this existing log.
        // Each sample enters and leaves at most once; no quadratic rescanning.
        var peaks=new int[data.Count];int head=0,tail=0;
        int lowStart=-1,lowLast=-1,lowCount=0;
        double baseline=0,minimum=0;
        void ClearPeaks(){head=tail=0;}
        void AddPeak(int i)
        {
            while(tail>head&&data[peaks[tail-1]].Rpm<=data[i].Rpm)tail--;
            peaks[tail++]=i;
        }
        void FinishDrop()
        {
            if(lowStart>=0&&lowCount>=MinimumLowSamples)
            {
                double duration=LogTimeline.Difference(data[lowStart],data[lowLast]);
                if(double.IsFinite(duration)&&duration>=MinimumLowSeconds-Epsilon)
                    result.Add(new LocalLogEvent(LocalLogEventKind.RpmDrop,lowStart,lowLast,
                        LogTimeline.Elapsed(data,lowStart),duration,baseline,minimum));
            }
            lowStart=lowLast=-1;lowCount=0;
        }
        for(int i=0;i<data.Count;i++)
        {
            var current=data[i];
            if(!Accepted(current)){FinishDrop();ClearPeaks();continue;}
            bool sameOrigin=i>0&&Accepted(data[i-1])&&
                string.Equals(data[i-1].SourceTag,current.SourceTag,StringComparison.Ordinal);
            double gap=sameOrigin?LogTimeline.Difference(data[i-1],current):0;
            // A real skipped interval is a presentation gap only within one
            // origin. Do not compare clocks across an origin discontinuity or
            // treat the next observation as proof of an RPM transition.
            if(sameOrigin&&double.IsFinite(gap)&&gap>LogTimeline.MaximumContinuousGapSeconds)
            {
                FinishDrop();ClearPeaks();
                result.Add(new LocalLogEvent(LocalLogEventKind.Gap,i,i,LogTimeline.Elapsed(data,i),gap));
            }
            else if(!sameOrigin||!LogTimeline.IsContinuous(data[i-1],current))
            {FinishDrop();ClearPeaks();}
            if(!FiniteRpm(current)){FinishDrop();ClearPeaks();continue;}
            if(lowStart>=0)
            {
                if(current.Rpm<=baseline-Threshold(baseline))
                {
                    lowLast=i;lowCount++;minimum=Math.Min(minimum,current.Rpm);continue;
                }
                // Recovery ends one episode. Do not re-use an old peak to
                // repeatedly label the same low plateau.
                FinishDrop();ClearPeaks();AddPeak(i);continue;
            }
            while(head<tail&&LogTimeline.Difference(data[peaks[head]],current)>PeakWindowSeconds+Epsilon)head++;
            if(head<tail)
            {
                double peak=data[peaks[head]].Rpm;
                if(peak>=MinimumPeakRpm&&current.Rpm<=peak-Threshold(peak))
                {lowStart=lowLast=i;lowCount=1;baseline=peak;minimum=current.Rpm;continue;}
            }
            AddPeak(i);
        }
        FinishDrop();
        return result.AsReadOnly();
    }
}
