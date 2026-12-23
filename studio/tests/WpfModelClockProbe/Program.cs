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
Console.WriteLine($"PASS {checks} pure MODEL checks; no WPF, devices, processes or ECU.");
