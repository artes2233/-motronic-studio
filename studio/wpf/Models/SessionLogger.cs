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
        sb.AppendLine("\"Motronic Studio 2.0 (Bosch M3.1 405/7951)\"");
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

        for (int i = start; i < lines.Length; i++)
        {
            string line = lines[i].Trim();
            if (line.Length == 0) continue;
            string[] p = line.Split(sep);
            if (p.Length < 9) continue;

            double D(int idx) => double.TryParse(p[idx].Replace(',', '.'), NumberStyles.Float, CultureInfo.InvariantCulture, out double v) ? v : 0;
            double t = D(0);
            result.Add(new TelemetryFrame(
                Rpm: D(1), LoadMs: D(2), IgnDeg: D(3), Afr: D(4),
                TargetAfr: D(5), EctC: D(6), TpsPct: D(7), Vbat: D(8),
                TraceRow: 0, TraceCol: 0,
                SourceTag: p.Length > 9 ? p[9] : "LOG_B",
                TimestampUtc: baseTime.AddSeconds(t)));
        }
        return result;
    }
}
