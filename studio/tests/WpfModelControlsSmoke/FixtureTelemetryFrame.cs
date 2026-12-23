using System;

namespace MotronicStudio.Wpf.Models;

// Standalone display-only test type, verified against the production record shape at startup.
// Deliberately excludes the unrelated live-source interfaces and implementations.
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
    public double? ModelTimeSeconds { get; init; }
    public bool ModelCombustionValuesValid { get; init; }
}
