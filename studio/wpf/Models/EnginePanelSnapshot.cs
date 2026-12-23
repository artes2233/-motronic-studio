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
    bool? FanOn);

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
