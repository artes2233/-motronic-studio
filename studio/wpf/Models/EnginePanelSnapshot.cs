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
    double? ThermostatOpenPct);

internal sealed record EnginePanelActions(
    Action ToggleIgnition,
    Action<bool> SetStarter,
    Action ColdStart,
    Action<double> SetPedal,
    Action<double> SetBrake,
    Action<double> SetResetCoolant,
    Action<double> SetResetAmbient,
    Action ToggleAdvance);

internal readonly record struct EngineTrendPoint(double ModelTimeSeconds, double Rpm, double CoolantC);
