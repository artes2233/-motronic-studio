using System;
using System.Collections.Generic;
using System.Linq;

namespace MotronicStudio.Wpf.Models;

// Presentation-only history of already accepted local model samples.
// Net shaft moment is the signed resultant model moment (including modeled load/losses),
// not measured engine brake torque or a power rating.
internal readonly record struct ModelPowerPoint(double Seconds, double Rpm, double NetMomentNm, double PowerKw);

internal sealed class LocalModelPowerHistory
{
    internal const int LiveCapacity = 240, CaptureCapacity = 4096;
    private readonly List<ModelPowerPoint> live = new(), captured = new();
    private Guid? run;
    private double? lastTime;
    internal ModelPowerPoint? Latest { get; private set; }
    internal bool IsCapturing { get; private set; }
    internal IReadOnlyList<ModelPowerPoint> Live { get; }
    internal IReadOnlyList<ModelPowerPoint> Captured { get; }
    internal bool ShowingCapture => IsCapturing || captured.Count > 0;
    internal IReadOnlyList<ModelPowerPoint> Displayed => ShowingCapture ? Captured : Live;
    internal double? PeakKw => Displayed.Count == 0 ? null : Displayed.Max(p => p.PowerKw);

    internal LocalModelPowerHistory()
    {
        Live = live.AsReadOnly();
        Captured = captured.AsReadOnly();
    }

    // Caller supplies only a frame accepted by the existing PLANT_ONLY owner.
    // The source gate and run token are rechecked here for independently testable presentation.
    internal bool TryObserve(Guid ownerRun, bool acceptedLocal, double? seconds, double rpm, double netMomentNm)
    {
        if (!acceptedLocal || ownerRun == Guid.Empty || (run.HasValue && run.Value != ownerRun) ||
            seconds is not double t || !double.IsFinite(t) || t < 0 ||
            (lastTime is double last && t <= last) || !double.IsFinite(rpm) || rpm < 0 ||
            !double.IsFinite(netMomentNm))
        {
            Suspend();
            return false;
        }
        // P = M * angular speed, in kW; retain negative power for net deceleration.
        double powerKw = netMomentNm * (rpm * (2.0 * Math.PI / 60.0)) / 1000.0;
        if (!double.IsFinite(powerKw)) { Suspend(); return false; }
        run = ownerRun; lastTime = t;
        var point = new ModelPowerPoint(t, rpm, netMomentNm, powerKw);
        Latest = point;
        live.Add(point);
        if (live.Count > LiveCapacity) live.RemoveAt(0);
        if (IsCapturing)
        {
            captured.Add(point);
            if (captured.Count >= CaptureCapacity) IsCapturing = false;
        }
        return true;
    }

    // New recording starts only after an accepted local point, and does not erase a prior
    // capture. The user clears a completed capture explicitly before starting another.
    internal bool StartCapture()
    {
        if (IsCapturing || Latest == null || captured.Count != 0) return false;
        IsCapturing = true;
        return true;
    }

    internal void StopCapture() => IsCapturing = false;

    internal bool ClearCapture()
    {
        if (IsCapturing) return false;
        captured.Clear();
        return true;
    }

    // Missing/paused/expired input clears both traces. No interpolation, stale capture
    // or replay can masquerade as a current model history.
    internal void Suspend()
    {
        IsCapturing = false;
        Latest = null;
        live.Clear();
        captured.Clear();
    }

    // Source change, failed local history or model reset: no cross-run history survives.
    internal void Reset()
    {
        Suspend();
        run = null;
        lastTime = null;
    }
}
