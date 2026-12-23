using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;

namespace MotronicStudio.Wpf.Models;

public sealed class SessionLogger
{
    private readonly List<TelemetryFrame> _recorded = new();
    private DateTime _startUtc;
    public bool IsRecording { get; private set; }
    public int Count => _recorded.Count;

    public void Start()
    {
        _recorded.Clear();
        _startUtc = DateTime.UtcNow;
        IsRecording = true;
    }

    public void Stop() => IsRecording = false;

    public void Record(TelemetryFrame frame)
    {
        if (IsRecording) _recorded.Add(frame);
    }

    public IReadOnlyList<TelemetryFrame> Recorded => _recorded;

    public void SaveCsv(string path)
    {
        var sb = new StringBuilder();
        sb.AppendLine("Time_s,RPM,Load_ms,Spark_deg,AFR,TargetAFR,ECT_C,TPS_pct,VBAT,Source");
        foreach (var f in _recorded)
        {
            double t = Math.Max(0, (f.TimestampUtc - _startUtc).TotalSeconds);
            sb.AppendLine(string.Join(",",
                t.ToString("F3", CultureInfo.InvariantCulture),
                f.Rpm.ToString("F0", CultureInfo.InvariantCulture),
                f.LoadMs.ToString("F3", CultureInfo.InvariantCulture),
                f.IgnDeg.ToString("F2", CultureInfo.InvariantCulture),
                f.Afr.ToString("F2", CultureInfo.InvariantCulture),
                f.TargetAfr.ToString("F2", CultureInfo.InvariantCulture),
                f.EctC.ToString("F1", CultureInfo.InvariantCulture),
                f.TpsPct.ToString("F1", CultureInfo.InvariantCulture),
                f.Vbat.ToString("F2", CultureInfo.InvariantCulture),
                f.SourceTag));
        }
        File.WriteAllText(path, sb.ToString(), Encoding.UTF8);
    }

    public void SaveMsl(string path)
    {
        var sb = new StringBuilder();
        string origin = _recorded.Count > 0 && _recorded.All(f => f.SourceTag == "MODEL") ? "MODEL" : "UNVERIFIED";
        sb.AppendLine($"\"Motronic Studio 2.0 [source={origin}]\"");
        sb.AppendLine("Time\tRPM\tLoad\tAdvance\tAFR\tTargetAFR\tCLT\tTPS\tBatteryV");
        sb.AppendLine("s\tRPM\tms\tdeg\tAFR\tAFR\tC\t%\tV");
        foreach (var f in _recorded)
        {
            double t = Math.Max(0, (f.TimestampUtc - _startUtc).TotalSeconds);
            sb.AppendLine(string.Join("\t",
                t.ToString("F3", CultureInfo.InvariantCulture),
                f.Rpm.ToString("F0", CultureInfo.InvariantCulture),
                f.LoadMs.ToString("F3", CultureInfo.InvariantCulture),
                f.IgnDeg.ToString("F2", CultureInfo.InvariantCulture),
                f.Afr.ToString("F2", CultureInfo.InvariantCulture),
                f.TargetAfr.ToString("F2", CultureInfo.InvariantCulture),
                f.EctC.ToString("F1", CultureInfo.InvariantCulture),
                f.TpsPct.ToString("F1", CultureInfo.InvariantCulture),
                f.Vbat.ToString("F2", CultureInfo.InvariantCulture)));
        }
        File.WriteAllText(path, sb.ToString(), Encoding.UTF8);
    }

    public static List<TelemetryFrame> LoadCsvOrMsl(string path)
    {
        var result = new List<TelemetryFrame>();
        var lines = File.ReadAllLines(path);
        bool isMsl = Path.GetExtension(path).Equals(".msl", StringComparison.OrdinalIgnoreCase);
        char sep = isMsl ? '\t' : ',';
        int start = isMsl ? 3 : 1;
        DateTime baseTime = DateTime.UtcNow;
        bool declaredModel = isMsl && lines.Length > 0 && lines[0].Contains("[source=MODEL]", StringComparison.Ordinal);
        double prior = -1;

        for (int i = start; i < lines.Length; i++)
        {
            string line = lines[i].Trim();
            if (line.Length == 0) continue;
            string[] p = line.Split(sep);
            if (p.Length < 9) continue;

            // Reject missing/invalid values instead of turning them into real-looking zeroes.
            var values = new double[9];
            bool valid = true;
            for (int c = 0; c < values.Length; c++)
            {
                if (!double.TryParse(p[c].Replace(',', '.'), NumberStyles.Float, CultureInfo.InvariantCulture, out values[c])
                    || !double.IsFinite(values[c]))
                { valid = false; break; }
            }
            if (!valid || values[0] < 0 || values[0] <= prior) continue;
            DateTime timestamp;
            try { timestamp = baseTime.AddSeconds(values[0]); }
            catch (ArgumentOutOfRangeException) { continue; }
            prior = values[0];
            bool model = declaredModel || (!isMsl && p.Length > 9 && p[9] == "MODEL");
            result.Add(new TelemetryFrame(
                Rpm: values[1], LoadMs: values[2], IgnDeg: values[3], Afr: values[4],
                TargetAfr: values[5], EctC: values[6], TpsPct: values[7], Vbat: values[8],
                TraceRow: 0, TraceCol: 0,
                SourceTag: model ? "IMPORTED_MODEL" : "IMPORTED",
                TimestampUtc: timestamp));
        }
        return result;
    }
}
