using System;

namespace MotronicStudio.Wpf.Models;

// Presentation only: the owner supplies values of an already existing local MODEL.
// No runtime, source transport, diagnostic session or second plant lives here.
internal sealed record EnginePanelSnapshot(
    bool IsModelSource,
    bool Advancing,
    bool Ignition,
    bool Starter,
    bool EngineRunning,
    double? PedalPct,
    double? BrakeNm,
    double? AmbientC,
    double? PendingCoolantC,
    double? PendingAmbientC,
    TelemetryFrame? Frame,
    double? IacvPct,
    double? TorqueNm,
    bool? FanOn)
{
    // Selector context is not a live connection. Only the MODEL frame below may provide values.
    internal string? SelectedSourceMode { get; init; }
    internal EngineCockpitObservation? Observation { get; init; }
}

// A typed report from one completed step of the local model. The model clock
// binds these results to its matching telemetry frame; null values stay unavailable.
internal enum EngineCockpitPhase { Unknown, Stopped, Cranking, Running, Coasting }
internal sealed record EngineCockpitObservation(
    double ModelTimeSeconds,
    EngineCockpitPhase Phase,
    double? IdleTargetRpm,
    bool IdleControlActive,
    bool IacvLimited,
    double? CombustionTorqueNm,
    double? StarterTorqueNm,
    double? FrictionTorqueNm,
    double? BrakeTorqueNm,
    double? ConstraintTorqueNm,
    double? NetShaftTorqueNm,
    double? ThermostatOpenPct)
{
    internal EngineManifoldObservation? Manifold { get; init; }
}

// These are already calculated local-model quantities in SI units, not sensor values.
internal sealed record EngineManifoldObservation(double PressurePa, double TemperatureK,
    double FreshInKgPerS, double CylinderKgPerS, double VentKgPerS, double MassKg)
{
    internal bool IsValid => double.IsFinite(PressurePa) && PressurePa >= 0 &&
        double.IsFinite(TemperatureK) && TemperatureK > 0 &&
        double.IsFinite(FreshInKgPerS) && FreshInKgPerS >= 0 &&
        double.IsFinite(CylinderKgPerS) && CylinderKgPerS >= 0 &&
        double.IsFinite(VentKgPerS) && VentKgPerS <= 0 &&
        double.IsFinite(MassKg) && MassKg > 0 &&
        double.IsFinite(FreshInKgPerS * 1000) && double.IsFinite(CylinderKgPerS * 1000) &&
        double.IsFinite(VentKgPerS * 1000) && double.IsFinite(MassKg * 1000);
}

internal sealed record EnginePanelActions(
    Action ToggleIgnition,
    Action<bool> SetStarter,
    Action ColdStart,
    Action<double> SetPedal,
    Action<double> SetBrake,
    Action<double> SetResetCoolant,
    Action<double> SetResetAmbient,
    Action ToggleAdvance);

// Local visual projection of one accepted completed step. Optional thermal
// nodes stay null if they were not captured at that exact model timestamp.
internal readonly record struct EngineTrendPoint(double ModelTimeSeconds, double Rpm, double CoolantC)
{
    internal double? MetalC { get; init; }
    internal double? RadiatorC { get; init; }
    internal double? ThermostatOpenPct { get; init; }
    // Applied TPS comes from the accepted model frame, never the current slider.
    internal double? AppliedTpsPct { get; init; }
    // Optional same-step intake observation; no history is reconstructed from current state.
    internal EngineManifoldObservation? Manifold { get; init; }
}

// Display vocabulary only. Selecting a mode is not evidence of a frame.
// Existing MODEL/other internal tags remain unchanged for compatibility.
internal static class FrameEvidencePresentation
{
    internal static string SelectedCategory(string? mode) => mode switch
    {
        "MODEL" => "PLANT_ONLY",
        "VIRTUAL" => "VIRTUAL_7951_12MHZ",
        "KW71" => "HW_KW71",
        "ZEROCAL" => "ZERO_CAL_UI",
        _ => "UNKNOWN"
    };

    // No qualified virtual/hardware producer is connected to this presentation.
    // Even an erroneous positive availability flag for an external selection is unavailable.
    internal static string ActualCategory(string? mode, bool acceptedLocalFrame) =>
        mode == "MODEL" && acceptedLocalFrame ? "PLANT_ONLY" : "UNAVAILABLE";

    internal static string Describe(string? mode, bool acceptedLocalFrame, bool advancing)
    {
        var actual = ActualCategory(mode, acceptedLocalFrame);
        string state = actual == "PLANT_ONLY"
            ? (advancing ? "последний принятый кадр" : "пауза, последний кадр")
            : (mode == "MODEL" && !advancing ? "пауза, нет кадра" : "нет подтверждённого кадра");
        return $"Выбран {SelectedCategory(mode)} · кадр {actual} · {state}";
    }
}
