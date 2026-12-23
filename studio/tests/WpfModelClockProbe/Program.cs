using MotronicStudio.Wpf.Models;

var maps = CalibrationMap.CreateDemoMaps(); // synthetic data only
int checks = 0;
void Check(bool ok, string label)
{
    if (!ok) throw new Exception(label);
    ++checks;
    Console.WriteLine("PASS " + label);
}
bool Near(double a, double b) => Math.Abs(a - b) < 1e-10;
TelemetryFrame Sample(M50B25PlantSource plant) => plant.Sample(maps[0], maps[1], maps[2]);

var p = new M50B25PlantSource();
Check(p.ModelTimeSeconds == 0, "initial elapsed zero");
var a = Sample(p);
var b = Sample(p);
Check(a.SourceTag == "MODEL" && b.SourceTag == "MODEL", "source explicit");
Check(a.ModelTimeSeconds is double t1 && Near(t1, .11), "first step elapsed");
Check(b.ModelTimeSeconds is double t2 && Near(t2, .22), "second step elapsed");
Check(a.TimestampUtc.Kind == DateTimeKind.Utc, "observation timestamp separate and UTC");
var pausedAt = p.ModelTimeSeconds;
Check(Near(p.ModelTimeSeconds, pausedAt), "without another step elapsed is frozen");

p.SetColdStart(-20, 20);
Check(p.ModelTimeSeconds == 0 && p.Rpm == 0 && p.TorqueNm == 0 && p.EctC == -20 && p.AmbientC == 20, "cold reset separates initial temperatures and time");
var cold = Sample(p);
Check(cold.EctC > -20 && cold.EctC < -19.9, "coolant approaches warmer air continuously, no clamp");
Check(cold.ModelTimeSeconds is double t3 && Near(t3, .11), "first new run restarts elapsed");

p.SetColdStart(110, 20);
var hot = Sample(p);
Check(hot.EctC > 100 && hot.EctC < 110 && p.FanOn, "hot model cooling continuous");
p.SetColdStart(5, -15);
var cool = Sample(p);
Check(cool.EctC < 5 && cool.EctC > 4.9, "cold ambient independent of coolant");

p.PedalPct = 95;
p.BrakeNm = 120;
for (int i = 0; i < 25; ++i) Sample(p);
p.SetColdStart(10, 0);
var fresh = new M50B25PlantSource();
fresh.SetColdStart(10, 0);
Check(p.PedalPct == 0 && p.BrakeNm == 0 && p.Ignition && !p.Starter && Near(p.IacvPct, fresh.IacvPct), "reset clears controls and valve state");
var recycled = Sample(p);
var initial = Sample(fresh);
Check(Near(recycled.Afr, initial.Afr) && Near(recycled.Rpm, initial.Rpm) && Near(recycled.EctC, initial.EctC) && recycled.ModelTimeSeconds == initial.ModelTimeSeconds, "reset removes prior filter/time state");
try { p.SetColdStart(double.NaN, 20); throw new Exception("NaN accepted"); }
catch (ArgumentOutOfRangeException) { Check(true, "reject invalid temperature"); }
Check(Near(p.ModelTimeSeconds, .11), "invalid reset leaves model unchanged");
p.PedalPct = M50B25PlantSource.MaximumPedalPct;
p.BrakeNm = M50B25PlantSource.MaximumBrakeNm;
Check(p.PedalPct == 100 && p.BrakeNm == 180, "valid local input endpoints");
void RejectControl(Action action, string label)
{
    try { action(); throw new Exception(label + " accepted"); }
    catch (ArgumentOutOfRangeException) { Check(true, label + " rejected"); }
}
foreach (double invalid in new[] { double.NaN, double.NegativeInfinity, double.PositiveInfinity, -1.0, 101.0 })
    RejectControl(() => p.PedalPct = invalid, "pedal " + invalid);
foreach (double invalid in new[] { double.NaN, double.NegativeInfinity, double.PositiveInfinity, -1.0, 181.0 })
    RejectControl(() => p.BrakeNm = invalid, "brake " + invalid);
Check(p.PedalPct == 100 && p.BrakeNm == 180 && Near(p.ModelTimeSeconds, .11),
    "invalid control leaves previous values and model clock intact");

// 10-minute deterministic pure MODEL regression. Use existing, unmodified synthetic
// demo inputs only. No wall time pacing, calibration changes, ECU or external sources.
var count = (int)Math.Ceiling(600_000.0 / M50B25PlantSource.SamplePeriodMilliseconds);
List<(TelemetryFrame Frame, double Torque, double Valve, bool Running, bool Fan)> Scenario(M50B25PlantSource plant)
{
    plant.SetColdStart(0, 10);
    var frames = new List<(TelemetryFrame, double, double, bool, bool)>(count);
    double prior = 0;
    for (int i = 0; i < count; i++)
    {
        double t = plant.ModelTimeSeconds;
        if (i == 1700)
        {
            // The owner implements pause by not calling Sample. This verifies only
            // the pure state/time contract; UI timer and starter hold have separate checks.
            var frozenRpm = plant.Rpm;
            if (!Near(t, prior) || plant.ModelTimeSeconds != t || plant.Rpm != frozenRpm)
                throw new Exception("state advanced without a model step");
        }
        plant.Ignition = t < 540;
        plant.Starter = t < 3;
        plant.PedalPct = t >= 120 && t < 180 ? 35 : t >= 240 && t < 300 ? 45 : 0;
        plant.BrakeNm = t >= 120 && t < 180 ? 25 : t >= 240 && t < 300 ? 40 : 0;
        var f = Sample(plant);
        if (f.SourceTag != "MODEL" || f.ModelTimeSeconds is not double elapsed ||
            !Near(elapsed - prior, .11) || !Near(elapsed, (i + 1) * .11))
            throw new Exception("model clock/source at frame " + i);
        // Verify every presented signal and internal displayed state is finite.
        if (!new[] { f.Rpm, f.LoadMs, f.IgnDeg, f.Afr, f.TargetAfr, f.EctC, f.TpsPct, f.Vbat,
                     elapsed, plant.TorqueNm, plant.IacvPct }.All(double.IsFinite))
            throw new Exception("non-finite model signal at frame " + i);
        if (f.Rpm < 0 || f.Rpm > 6550 || plant.IacvPct < 0 || plant.IacvPct > 100 ||
            elapsed <= prior || f.TpsPct != plant.PedalPct)
            throw new Exception("model bounds/order at frame " + i);
        // TimestampUtc is deliberately not a deterministic simulation result.
        frames.Add((f with { TimestampUtc = DateTime.UnixEpoch }, plant.TorqueNm,
            plant.IacvPct, plant.Running, plant.FanOn));
        prior = elapsed;
    }
    return frames;
}

var run1 = Scenario(p);
Check(run1.Count == count && run1.Last().Frame.ModelTimeSeconds >= 600, "full 600s MODEL clock");
Check(run1.Any(x => x.Running), "synthetic start reached a running state");
Check(run1.Any(x => x.Frame.TpsPct == 0) && run1.Any(x => x.Frame.TpsPct == 35) &&
    run1.Any(x => x.Frame.TpsPct == 45), "both locally defined pedal phases occurred");
Check(!run1.Last().Running && run1.Last().Frame.Rpm == 0 && !p.Ignition && !p.Starter,
    "model stops by end of scenario");
var run2 = Scenario(p);
Check(run1.SequenceEqual(run2), "reset and repeat: all simulated frames identical (excluding wall UTC)");
Check(run1.First().Frame.ModelTimeSeconds == run2.First().Frame.ModelTimeSeconds, "new run timestamp starts at first step");
Console.WriteLine($"MODEL scenario: {count} x {M50B25PlantSource.SamplePeriodMilliseconds} ms = {p.ModelTimeSeconds:F3} simulated seconds");
Console.WriteLine($"PASS {checks} pure MODEL checks; no WPF, devices, processes or ECU.");
