namespace MotronicStudio.Wpf.Models;
// Value contract only. Intentionally excludes production source, transport and WPF UI.
public readonly record struct TelemetryFrame(
    double Rpm, double LoadMs, double IgnDeg, double Afr, double TargetAfr,
    double EctC, double TpsPct, double Vbat, int TraceRow, int TraceCol,
    string SourceTag, DateTime TimestampUtc);
