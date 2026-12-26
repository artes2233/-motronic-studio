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

// Rejected synthetic inputs must leave all public and subsequent model state intact.
double[] State(M50B25PlantSource plant) => new[] { plant.ModelTimeSeconds, plant.Rpm, plant.EctC,
    plant.IacvPct, plant.IdleTargetRpm, plant.ModelAirFactor, plant.ThermostatOpenPct,
    plant.CombustionTorqueNm, plant.StarterTorqueNm, plant.FrictionTorqueNm, plant.BrakeTorqueNm,
    plant.ConstraintTorqueNm, plant.NetShaftTorqueNm, (double)plant.MotionState,
    plant.Running ? 1.0 : 0, plant.FanOn ? 1.0 : 0, plant.IacvLimited ? 1.0 : 0,
    plant.ModelCombustionPowerW, plant.ModelHeatInputW, plant.ModelHeatRejectionW,
    plant.ModelNetHeatW, plant.ModelHeatConductanceWPerK, plant.ModelMetalC,
    plant.ModelRadiatorC, plant.ModelStoredThermalEnergyJ, plant.ModelStoredThermalDeltaJ,
    plant.ModelCumulativeHeatInputJ, plant.ModelCumulativeHeatRejectionJ,
    plant.ModelThermalBalanceErrorJ, plant.ModelRadiatorFlowW,
    plant.ModelManifold.MassKg, plant.ModelManifold.PressurePa, plant.ModelManifold.TemperatureK,
    plant.ModelManifold.ThrottleInKgPerS, plant.ModelManifold.BypassInKgPerS, plant.ModelManifold.VentKgPerS,
    plant.ModelManifold.CylinderKgPerS, plant.ModelManifold.TotalFreshInKg, plant.ModelManifold.TotalVentKg,
    plant.ModelManifold.TotalCylinderKg, plant.ModelManifold.BalanceErrorKg };
var atomic = new M50B25PlantSource();
var atomicControl = new M50B25PlantSource();
for (int i = 0; i < 5; i++) { Sample(atomic); Sample(atomicControl); }
void RejectTable(Action action, string label)
{
    var before = State(atomic);
    try { action(); throw new Exception(label + " accepted"); }
    catch (ArgumentException) { Check(true, label + " rejected"); }
    Check(before.SequenceEqual(State(atomic)), label + " leaves clock and state unchanged");
}
RejectTable(() => atomic.Sample(maps[0], maps[3], maps[2]), "different synthetic table");
var invalidShape = CalibrationMap.CreateDemoMaps(); // deliberately malformed test fixture only
invalidShape[1].Values = new double[1, 1];
RejectTable(() => atomic.Sample(maps[0], invalidShape[1], maps[2]), "mismatched synthetic shape");
var invalidAxis = CalibrationMap.CreateDemoMaps();
invalidAxis[1].XAxis[0] += 1; // new synthetic fixture does not share maps[0]'s axis
RejectTable(() => atomic.Sample(maps[0], invalidAxis[1], maps[2]), "different synthetic axis");
var invalidCell = CalibrationMap.CreateDemoMaps();
invalidCell[1].Values[0, 0] = double.NaN;
RejectTable(() => atomic.Sample(maps[0], invalidCell[1], maps[2]), "non-finite synthetic value");
var invalidStock = CalibrationMap.CreateDemoMaps();
invalidStock[0].Stock[0, 0] = double.PositiveInfinity;
RejectTable(() => atomic.Sample(invalidStock[0], maps[1], maps[2]), "non-finite synthetic baseline");
var afterReject = Sample(atomic) with { TimestampUtc = DateTime.UnixEpoch };
var unaffected = Sample(atomicControl) with { TimestampUtc = DateTime.UnixEpoch };
Check(afterReject.Equals(unaffected) && State(atomic).SequenceEqual(State(atomicControl)),
    "next valid MODEL frame identical after rejected synthetic inputs");

void VerifyShaftStep(M50B25PlantSource plant, double beforeRpm)
{
    double sum = plant.CombustionTorqueNm + plant.StarterTorqueNm - plant.FrictionTorqueNm
        - plant.BrakeTorqueNm + plant.ConstraintTorqueNm;
    double dt = M50B25PlantSource.SamplePeriodMilliseconds / 1000.0;
    double predictedChange = sum / M50B25PlantSource.EffectiveInertiaKgM2 * dt * M50B25PlantSource.RpmPerRadPerSecond;
    if (Math.Abs(plant.NetShaftTorqueNm - sum) > 1e-8 ||
        Math.Abs((plant.Rpm - beforeRpm) - predictedChange) > 1e-8)
        throw new Exception("MODEL shaft torque or RPM balance mismatch");
}
// Energy conservation is a numerical MODEL assertion, not measured engine calibration.
void VerifyThermalStep(M50B25PlantSource plant, double beforeStoredJ)
{
    double dt = M50B25PlantSource.SamplePeriodMilliseconds / 1000.0;
    double expectedNet = plant.ModelHeatInputW - plant.ModelHeatRejectionW;
    // Independently account for each node, not ECT × aggregate capacity.
    double stored = ModelThermalNodes.MetalCapacityJPerK * plant.ModelMetalC +
        ModelThermalNodes.CoolantCapacityJPerK * plant.EctC +
        ModelThermalNodes.RadiatorCapacityJPerK * plant.ModelRadiatorC;
    double storedEnergyChange = stored - beforeStoredJ;
    double cumulativeNet = plant.ModelCumulativeHeatInputJ - plant.ModelCumulativeHeatRejectionJ;
    if (!new[] { plant.ModelHeatInputW, plant.ModelHeatRejectionW, plant.ModelNetHeatW,
                 plant.ModelHeatConductanceWPerK, plant.ModelCombustionPowerW,
                 plant.ModelMetalC, plant.EctC, plant.ModelRadiatorC, plant.ModelRadiatorFlowW,
                 plant.ModelStoredThermalEnergyJ, plant.ModelStoredThermalDeltaJ,
                 plant.ModelCumulativeHeatInputJ, plant.ModelCumulativeHeatRejectionJ,
                 plant.ModelThermalBalanceErrorJ }.All(double.IsFinite) ||
        plant.ModelHeatInputW < 0 || plant.ModelCombustionPowerW < 0 || plant.ModelHeatConductanceWPerK <= 0 ||
        Math.Abs(plant.ModelNetHeatW - expectedNet) > 1e-8 ||
        Math.Abs(plant.ModelStoredThermalEnergyJ - stored) > 1e-8 ||
        Math.Abs(storedEnergyChange - expectedNet * dt) > 1e-6 ||
        Math.Abs(plant.ModelStoredThermalDeltaJ - cumulativeNet) > 1e-3 ||
        Math.Abs(plant.ModelThermalBalanceErrorJ) > 1e-3)
        throw new Exception("MODEL three-node thermal energy/heat-flow balance mismatch");
}

// A current MODEL frame can retain finite nominal fields for old file formats,
// but only a completed valid combustion observation may expose an operating cell.
void VerifyCombustionPresentation(M50B25PlantSource plant, TelemetryFrame frame)
{
    bool active = plant.MotionState == ModelMotionState.Running;
    if (frame.ModelCombustionValuesValid != active || plant.Running != active ||
        !double.IsFinite(frame.LoadMs) || !double.IsFinite(frame.IgnDeg) ||
        !double.IsFinite(frame.Afr) || !double.IsFinite(frame.TargetAfr))
        throw new Exception("MODEL combustion presentation versus completed phase");
    if (active)
    {
        if (plant.CombustionTorqueNm <= 0 || frame.Rpm <= 350 ||
            frame.TraceRow < 0 || frame.TraceRow >= maps[0].Rows ||
            frame.TraceCol < 0 || frame.TraceCol >= maps[0].Cols)
            throw new Exception("MODEL valid combustion frame lacks its valid local map cell");
    }
    else if (frame.TraceRow != -1 || frame.TraceCol != -1 || plant.IdleControlActive)
        throw new Exception("MODEL absent combustion must never claim active trace or idle control");
}
var sequenced = new M50B25PlantSource();
sequenced.SetColdStart(25, 20);
var stationary = Sample(sequenced);
VerifyCombustionPresentation(sequenced, stationary);
Check(sequenced.MotionState == ModelMotionState.Stopped && stationary.Rpm == 0 &&
    stationary.Afr == 14.7 && !stationary.ModelCombustionValuesValid,
    "MODEL stopped frame has no combustion evidence or filter advance");

sequenced.Starter = true;
Check(sequenced.MotionState == ModelMotionState.Stopped && !sequenced.Running,
    "MODEL pending starter command does not relabel last completed step");
bool observedCranking = false, observedThresholdCrossing = false;
TelemetryFrame started = stationary;
for (int i = 0; i < 100 && !sequenced.Running; i++)
{
    started = Sample(sequenced);
    VerifyCombustionPresentation(sequenced, started);
    if (sequenced.MotionState == ModelMotionState.Cranking)
    {
        observedCranking = true;
        if (started.Rpm > 350) observedThresholdCrossing = true;
        if (started.Afr != stationary.Afr) throw new Exception("MODEL crank-only filter advanced");
    }
}
Check(observedCranking && observedThresholdCrossing && sequenced.Running &&
    started.ModelCombustionValuesValid,
    "MODEL starter-only threshold crossing stays cranking until actual combustion");
sequenced.Starter = false;
var beforeOff = Sample(sequenced);
VerifyCombustionPresentation(sequenced, beforeOff);
Check(sequenced.MotionState == ModelMotionState.Running && beforeOff.ModelCombustionValuesValid,
    "MODEL engine sustained after starter release");

sequenced.Ignition = false;
Check(sequenced.MotionState == ModelMotionState.Running && sequenced.Running,
    "MODEL pending ignition command does not relabel completed running frame");
var coast = Sample(sequenced);
VerifyCombustionPresentation(sequenced, coast);
Check(sequenced.MotionState == ModelMotionState.Coasting &&
    !coast.ModelCombustionValuesValid && Near(coast.Afr, beforeOff.Afr),
    "MODEL ignition-off next step clears combustion availability and freezes filter");
for (int i = 0; i < 1000 && sequenced.Rpm > 0; i++)
    VerifyCombustionPresentation(sequenced, Sample(sequenced));
Check(sequenced.MotionState == ModelMotionState.Stopped && sequenced.Rpm == 0,
    "MODEL shaft coasts to a completed stopped frame");
sequenced.Ignition = true;
var stoppedAgain = Sample(sequenced);
VerifyCombustionPresentation(sequenced, stoppedAgain);
Check(stoppedAgain.Rpm == 0 && !stoppedAgain.ModelCombustionValuesValid,
    "MODEL ignition request alone at zero speed does not restart engine");

var lockedShaft = new M50B25PlantSource();
lockedShaft.SetColdStart(20, 20);
lockedShaft.BrakeNm = M50B25PlantSource.MaximumBrakeNm;
lockedShaft.Starter = true;
for (int i = 0; i < 20; i++)
{
    var locked = Sample(lockedShaft);
    VerifyCombustionPresentation(lockedShaft, locked);
    if (locked.Rpm != 0 || lockedShaft.MotionState != ModelMotionState.Cranking ||
        locked.ModelCombustionValuesValid || lockedShaft.CombustionTorqueNm != 0)
        throw new Exception("MODEL locked crank attempt fabricated a running frame");
}
Check(lockedShaft.StarterTorqueNm > 0 && lockedShaft.ConstraintTorqueNm > 0 && !lockedShaft.Running,
    "MODEL excessive opposing load prevents shaft rotation/combustion");
lockedShaft.Starter = false;
VerifyCombustionPresentation(lockedShaft, Sample(lockedShaft));
Check(lockedShaft.MotionState == ModelMotionState.Stopped,
    "MODEL blocked crank attempt ends when starter command released");

var ambientHeating = new M50B25PlantSource();
ambientHeating.SetColdStart(-20, 20);
ambientHeating.Ignition = false;
double beforeAmbientHeating = ambientHeating.EctC;
double beforeAmbientStored = ambientHeating.ModelStoredThermalEnergyJ;
Sample(ambientHeating);
VerifyThermalStep(ambientHeating, beforeAmbientStored);
Check(ambientHeating.ModelHeatInputW == 0 && ambientHeating.ModelHeatRejectionW < 0 &&
    ambientHeating.ModelNetHeatW > 0 && ambientHeating.EctC > beforeAmbientHeating,
    "MODEL warmer ambient supplies heat without combustion");

var stoppedLoaded = new M50B25PlantSource();
stoppedLoaded.SetColdStart(50, 20);
stoppedLoaded.Ignition = false;
stoppedLoaded.BrakeNm = M50B25PlantSource.MaximumBrakeNm;
double beforeStopped = stoppedLoaded.EctC;
double beforeStoppedStored = stoppedLoaded.ModelStoredThermalEnergyJ;
Sample(stoppedLoaded);
VerifyThermalStep(stoppedLoaded, beforeStoppedStored);
Check(stoppedLoaded.ModelCombustionPowerW == 0 && stoppedLoaded.ModelHeatInputW == 0 &&
    stoppedLoaded.ModelHeatRejectionW > 0 && stoppedLoaded.EctC < beforeStopped,
    "MODEL stationary opposing load cannot produce combustion heat");

var lowPower = new M50B25PlantSource { PedalPct = 12 };
var highPower = new M50B25PlantSource { PedalPct = 90 };
var loadedSameInput = new M50B25PlantSource { PedalPct = 12, BrakeNm = 100 };
foreach (var testPlant in new[] { lowPower, highPower, loadedSameInput })
{
    double beforeRpm = testPlant.Rpm;
    double beforeStored = testPlant.ModelStoredThermalEnergyJ;
    Sample(testPlant);
    VerifyShaftStep(testPlant, beforeRpm);
    VerifyThermalStep(testPlant, beforeStored);
    double power = testPlant.CombustionTorqueNm *
        (beforeRpm + testPlant.Rpm) * 0.5 / M50B25PlantSource.RpmPerRadPerSecond;
    if (Math.Abs(power - testPlant.ModelCombustionPowerW) > 1e-8)
        throw new Exception("MODEL combustion mechanical work rate mismatch");
}
Check(highPower.ModelCombustionPowerW > lowPower.ModelCombustionPowerW &&
    highPower.ModelHeatInputW > lowPower.ModelHeatInputW &&
    highPower.EctC > lowPower.EctC &&
    highPower.ModelStoredThermalDeltaJ > lowPower.ModelStoredThermalDeltaJ &&
    highPower.ModelCumulativeHeatInputJ > lowPower.ModelCumulativeHeatInputJ,
    "MODEL higher shaft power increases heat and stored energy from same initial thermal state");
Check(Near(loadedSameInput.CombustionTorqueNm, lowPower.CombustionTorqueNm) &&
    loadedSameInput.ModelCombustionPowerW < lowPower.ModelCombustionPowerW &&
    loadedSameInput.ModelHeatInputW < lowPower.ModelHeatInputW,
    "MODEL brake is not an independent injected heat source");

highPower.SetColdStart(20, 20);
Check(highPower.ModelCombustionPowerW == 0 && highPower.ModelHeatInputW == 0 &&
    highPower.ModelHeatRejectionW == 0 && highPower.ModelNetHeatW == 0 &&
    highPower.ModelHeatConductanceWPerK == 0 && highPower.ModelRadiatorFlowW == 0 &&
    highPower.ModelMetalC == 20 && highPower.ModelRadiatorC == 20 &&
    highPower.ModelStoredThermalDeltaJ == 0 && highPower.ModelCumulativeHeatInputJ == 0 &&
    highPower.ModelCumulativeHeatRejectionJ == 0 && highPower.ModelThermalBalanceErrorJ == 0 &&
    highPower.ModelTimeSeconds == 0,
    "MODEL reset clears all node history and previous-step thermal flows");

// Separate pure-node lag and passive tests: no real-world timing claim.
var equalNodes = ModelThermalNodes.Prepare(20, 20);
var equalStep = ModelThermalNodes.Advance(equalNodes, 0, 0, .11);
Check(equalStep.State == equalNodes && equalStep.HeatRejectionW == 0,
    "MODEL three-node equal temperatures and no heat sources remain in equilibrium");
var lagStart = ModelThermalNodes.Prepare(94, 20) with { Thermostat = 0 };
var lagStep = ModelThermalNodes.Advance(lagStart, 850, 0, .11);
Check(lagStep.State.Thermostat > 0 && lagStep.State.Thermostat < 0.1,
    "MODEL thermostat approaches its target with lag rather than instant opening");
try { _ = ModelThermalNodes.Advance(equalNodes, 0, double.NaN, .11); throw new Exception("NaN thermal source accepted"); }
catch (ArgumentOutOfRangeException) { Check(equalNodes == ModelThermalNodes.Prepare(20, 20), "invalid thermal step leaves input state unchanged"); }

var passive = new M50B25PlantSource();
passive.SetColdStart(110, 20);
passive.Ignition = false;
for (int i = 0; i < 300; i++)
{
    var oldStored = passive.ModelStoredThermalEnergyJ;
    var oldRpm = passive.Rpm;
    Sample(passive);
    VerifyShaftStep(passive, oldRpm);
    VerifyThermalStep(passive, oldStored);
    if (passive.ModelStoredThermalEnergyJ >= oldStored || passive.EctC <= passive.AmbientC ||
        passive.ModelHeatInputW != 0 || passive.ModelCumulativeHeatInputJ != 0 ||
        passive.ThermostatOpenPct < 0 || passive.ThermostatOpenPct > 100)
        throw new Exception("MODEL passive total energy trend/source or thermostat bounds");
}
Check(passive.EctC < 110 && passive.ModelRadiatorC > passive.AmbientC && passive.FanOn,
    "MODEL passive heat transfers to radiator before fan release");

// Fan release on a bounded independent pure thermal run. The old single-node
// time limit is no longer applicable; do not equate this duration with a car.
var passiveNodes = ModelThermalNodes.Prepare(110, 20);
bool fanReleased = false;
int passiveLimit = (int)Math.Ceiling(3600.0 / .11);
for (int i = 0; i < passiveLimit; i++)
{
    var old = passiveNodes;
    passiveNodes = ModelThermalNodes.Advance(old, 0, 0, .11).State;
    if (passiveNodes.StoredJ > old.StoredJ || passiveNodes.SuppliedJ != 0 ||
        Math.Abs(passiveNodes.BalanceErrorJ) > 1e-3)
        throw new Exception("MODEL passive node ledger");
    if (old.FanOn && !passiveNodes.FanOn)
    {
        if (Math.Min(old.CoolantC, passiveNodes.CoolantC) >= ModelThermalNodes.FanOffC)
            throw new Exception("MODEL fan released before lower hysteresis threshold");
        fanReleased = true;
        break;
    }
}
Check(fanReleased, "MODEL passive cooling releases fan only below lower threshold");

// Actual standalone MODEL warm-up and shutdown: hot metal can continue heating
// coolant even while total thermal storage decreases and heat supply stays zero.
var soak = new M50B25PlantSource { PedalPct = 35, BrakeNm = 25 };
int heatingFrames = (int)Math.Ceiling(90_000.0 / M50B25PlantSource.SamplePeriodMilliseconds);
for (int i = 0; i < heatingFrames; i++)
{
    double beforeStored = soak.ModelStoredThermalEnergyJ;
    Sample(soak);
    VerifyThermalStep(soak, beforeStored);
}
soak.Ignition = false;
soak.PedalPct = 0;
double suppliedAtOff = soak.ModelCumulativeHeatInputJ;
for (int i = 0; i < 1000 && soak.Rpm > 0; ++i)
{
    double beforeStored = soak.ModelStoredThermalEnergyJ;
    Sample(soak);
    VerifyThermalStep(soak, beforeStored);
    if (soak.ModelHeatInputW != 0 || soak.ModelCumulativeHeatInputJ != suppliedAtOff)
        throw new Exception("MODEL supplied combustion heat after ignition off");
}
Check(soak.Rpm == 0 && soak.ModelMetalC > soak.EctC,
    "MODEL shaft stopped with retained metal heat");
double soakedFromC = soak.EctC;
double storedAtStop = soak.ModelStoredThermalEnergyJ;
for (int i = 0; i < (int)Math.Ceiling(20_000.0 / M50B25PlantSource.SamplePeriodMilliseconds); i++)
{
    double beforeStored = soak.ModelStoredThermalEnergyJ;
    Sample(soak);
    VerifyThermalStep(soak, beforeStored);
}
Check(soak.EctC > soakedFromC && soak.ModelStoredThermalEnergyJ < storedAtStop &&
    soak.ModelCumulativeHeatInputJ == suppliedAtOff && soak.ModelHeatInputW == 0,
    "MODEL residual metal heat raises coolant while total stored heat falls after shutdown");

// Demonstrate the local controller's recovery at two attainable synthetic loads.
// No claim that these are measured engine loads or a validated real-world idle target.
foreach (double brake in new[] { 15.0, 20.0 })
{
    var idle = new M50B25PlantSource { PedalPct = 0, BrakeNm = 0 };
    int segment = (int)Math.Ceiling(60_000.0 / M50B25PlantSource.SamplePeriodMilliseconds);
    void AdvanceSegment()
    {
        for (int i = 0; i < segment; i++)
        {
            double beforeRpm = idle.Rpm;
            double beforeStored = idle.ModelStoredThermalEnergyJ;
            Sample(idle);
            VerifyShaftStep(idle, beforeRpm);
            VerifyThermalStep(idle, beforeStored);
        }
    }
    AdvanceSegment();
    double beforeValve = idle.IacvPct;
    Check(idle.IdleControlActive && Math.Abs(idle.Rpm - idle.IdleTargetRpm) < 5, $"MODEL load {brake} first idle settled");
    idle.BrakeNm = brake;
    AdvanceSegment();
    Check(idle.IdleControlActive && !idle.IacvLimited && idle.IacvPct > beforeValve &&
        Math.Abs(idle.Rpm - idle.IdleTargetRpm) < 5, $"MODEL load {brake} settles with available valve travel");
    idle.BrakeNm = 0;
    AdvanceSegment();
    Check(idle.IdleControlActive && Math.Abs(idle.Rpm - idle.IdleTargetRpm) < 5 &&
        Math.Abs(idle.IacvPct - beforeValve) < 0.5, $"MODEL load {brake} A/B/A idle recovery");
}

// After releasing a high pedal the P term alone can greatly exceed the
// modeled valve travel. A PI integrator may hold, unwind or advance by at
// most its requested increment, never jump to follow that P-term excursion.
Check(Near(M50B25PlantSource.IntegrateIdleTrim(0, -135, -9), 0) &&
    Near(M50B25PlantSource.IntegrateIdleTrim(0, 135, 9), 0),
    "saturation alone does not create a trim opposite to the rpm error");
Check(Near(M50B25PlantSource.IntegrateIdleTrim(2, 94, -0.5), 1.5) &&
    Near(M50B25PlantSource.IntegrateIdleTrim(-2, 10, 0.5), -1.5),
    "integrator can unwind a saturated command");
Check(Near(M50B25PlantSource.IntegrateIdleTrim(0, 94, 3), 1) &&
    Near(M50B25PlantSource.IntegrateIdleTrim(0, 11, -3), -1) &&
    Near(M50B25PlantSource.IntegrateIdleTrim(0, 50, 2), 2),
    "valve boundaries limit only the part of an increment that fits");
Check(M50B25PlantSource.AirFactor(0, 10) < M50B25PlantSource.AirFactor(0, 20) &&
    M50B25PlantSource.AirFactor(0, 20) < M50B25PlantSource.AirFactor(0, 28) &&
    Near(M50B25PlantSource.AirFactor(0, 95), .266) &&
    Near(M50B25PlantSource.AirFactor(100, 95), 1.146),
    "closed throttle retains low valve authority without altering upper endpoints");

// Standalone informational manifold component; no change to torque or maps.
const double airDt = .11;
void VerifyAirStep(ModelAirState before, ModelAirState after, double dt)
{
    double reconstructedPressure = after.MassKg * ModelManifoldAir.GasConstantJPerKgK *
        after.TemperatureK / ModelManifoldAir.ManifoldVolumeM3;
    double expectedMassChange = (after.FreshInKgPerS + after.VentKgPerS - after.CylinderKgPerS) * dt;
    if (!new[] { after.MassKg, after.PressurePa, after.TemperatureK, after.ThrottleInKgPerS,
                 after.BypassInKgPerS, after.CylinderKgPerS, after.VentKgPerS, after.BalanceErrorKg }.All(double.IsFinite) ||
        after.MassKg <= 0 || after.TemperatureK <= 0 || after.PressurePa <= 0 ||
        after.ThrottleInKgPerS < 0 || after.BypassInKgPerS < 0 || after.CylinderKgPerS < 0 ||
        after.VentKgPerS > 0 || Math.Abs(reconstructedPressure - after.PressurePa) > 1e-7 ||
        Math.Abs(after.MassKg - before.MassKg - expectedMassChange) > 1e-9 ||
        Math.Abs(after.BalanceErrorKg) > 1e-7)
        throw new Exception("standalone MODEL manifold mass/pressure continuity");
}
var air = ModelManifoldAir.Prepare(20);
Check(air.PressurePa == ModelManifoldAir.AmbientPressurePa &&
    ModelManifoldAir.Prepare(-40).MassKg > ModelManifoldAir.Prepare(50).MassKg,
    "MODEL initial manifold pressure equilibrium, cold density greater at equal pressure");
ModelAirState AirSegment(ModelAirState initial, double rpm, double pedal, double bypass, double coolant, int ticks = 100)
{
    for (int i = 0; i < ticks; ++i)
    {
        var next = ModelManifoldAir.Advance(initial, rpm, pedal, bypass, 20, coolant, airDt);
        VerifyAirStep(initial, next, airDt);
        initial = next;
    }
    return initial;
}
var airA = AirSegment(air, 850, 0, 30, 82);
var airB = AirSegment(airA, 850, 15, 30, 82);
var airA2 = AirSegment(airB, 850, 0, 30, 82);
Check(airA.FreshInKgPerS > 0 && airA.BypassInKgPerS > 0 && airA.ThrottleInKgPerS > 0 &&
    airA.FreshInKgPerS == airA.BypassInKgPerS + airA.ThrottleInKgPerS &&
    airA.PressurePa < ModelManifoldAir.AmbientPressurePa &&
    Math.Abs(airA.FreshInKgPerS - airA.CylinderKgPerS) < 1e-7,
    "MODEL fresh inlet counts both paths with positive stationary running intake");
Check(airB.PressurePa > airA.PressurePa && airB.FreshInKgPerS > airA.FreshInKgPerS &&
    Math.Abs(airA2.PressurePa - airA.PressurePa) < .05 &&
    Math.Abs(airA2.FreshInKgPerS - airA.FreshInKgPerS) < 1e-7,
    "MODEL fixed-rpm throttle A/B/A continuity and return");
var bypassB = AirSegment(airA2, 850, 0, 60, 82);
var bypassA = AirSegment(bypassB, 850, 0, 30, 82);
Check(bypassB.BypassInKgPerS > airA2.BypassInKgPerS &&
    bypassB.FreshInKgPerS > airA2.FreshInKgPerS &&
    Math.Abs(bypassA.PressurePa - airA2.PressurePa) < .05,
    "MODEL fixed-rpm bypass A/B/A affects fresh inlet independently");
var stoppedHot = AirSegment(air, 0, 0, 30, 110, 1);
Check(stoppedHot.VentKgPerS < 0 && stoppedHot.FreshInKgPerS == 0 &&
    stoppedHot.CylinderKgPerS == 0 && stoppedHot.MassKg < air.MassKg &&
    stoppedHot.TemperatureK > air.TemperatureK && stoppedHot.TemperatureK < 20 + 273.15 + .22 * 90,
    "MODEL stationary heating vents mass with continuous temperature; not fresh airflow");
var stoppedEquilibrium = AirSegment(stoppedHot, 0, 0, 30, 110, 1000);
Check(Math.Abs(stoppedEquilibrium.PressurePa - ModelManifoldAir.AmbientPressurePa) < .001 &&
    Math.Abs(stoppedEquilibrium.VentKgPerS) < 1e-9 && stoppedEquilibrium.FreshInKgPerS < 1e-9 &&
    stoppedEquilibrium.TotalVentKg < 0 && stoppedEquilibrium.CylinderKgPerS == 0,
    "MODEL stationary manifold settles to ambient pressure without phantom fresh air");
var stoppedCool = AirSegment(stoppedEquilibrium, 0, 0, 30, 20, 1);
var stoppedColdEquilibrium = AirSegment(stoppedCool, 0, 0, 30, 20, 1000);
Check(stoppedCool.FreshInKgPerS > 0 && stoppedCool.VentKgPerS == 0 && stoppedCool.CylinderKgPerS == 0 &&
    Math.Abs(stoppedColdEquilibrium.MassKg - air.MassKg) < 1e-10 &&
    Math.Abs(stoppedColdEquilibrium.PressurePa - ModelManifoldAir.AmbientPressurePa) < .001,
    "MODEL stationary cooling draws fresh mass back and returns to original equilibrium");
// Cold-soaked engine moved into warmer air: a stopped crank cannot pump
// cylinders, but cooling the trapped charge draws mass from the atmosphere.
var wallEqual = AirSegment(air, 0, 0, 30, 20, 100);
var wallCold1 = AirSegment(wallEqual, 0, 0, 30, -20, 1);
var wallHot1 = AirSegment(wallEqual, 0, 0, 30, 60, 1);
var wallCold = AirSegment(wallCold1, 0, 0, 30, -20, 99);
var wallReturn = AirSegment(wallCold, 0, 0, 30, 20, 100);
Check(wallCold1.TemperatureK < wallEqual.TemperatureK &&
    Math.Abs((wallHot1.TemperatureK - wallEqual.TemperatureK) -
        (wallEqual.TemperatureK - wallCold1.TemperatureK)) < 1e-9 &&
    wallCold1.MassKg > wallEqual.MassKg && wallCold1.FreshInKgPerS > 0 &&
    wallCold1.VentKgPerS == 0 && wallCold1.CylinderKgPerS == 0,
    "MODEL colder walls cool charge and draw mass without cylinder pumping");
Check(wallCold.TemperatureK > 253.15 && wallCold.TemperatureK < wallEqual.TemperatureK &&
    Math.Abs(wallReturn.TemperatureK - wallEqual.TemperatureK) < 1e-4 &&
    Math.Abs(wallReturn.MassKg - wallEqual.MassKg) < 1e-8 &&
    Math.Abs(wallReturn.PressurePa - wallEqual.PressurePa) < .01 &&
    wallReturn.TotalVentKg < wallCold.TotalVentKg && wallReturn.TotalCylinderKg == 0,
    "MODEL stationary ambient/cold-wall/ambient A/B/A closes with return vent");
var coldWallPlant = new M50B25PlantSource();
coldWallPlant.SetColdStart(-20, 20);
coldWallPlant.Ignition = false;
var coldFrame = Sample(coldWallPlant);
Check(coldFrame.SourceTag == "MODEL" && coldFrame.Rpm == 0 && !coldWallPlant.Running &&
    coldWallPlant.ModelManifold.TemperatureK < 293.15 &&
    coldWallPlant.ModelManifold.FreshInKgPerS > 0 &&
    coldWallPlant.ModelManifold.CylinderKgPerS == 0 && coldWallPlant.ModelHeatInputW == 0,
    "MODEL Sample exposes cold-soak intake without fictitious combustion");
var oneInterval = ModelManifoldAir.Advance(air, 2500, 30, 40, 20, 82, .11);
var splitInterval = air;
for (int i = 0; i < 22; i++)
    splitInterval = ModelManifoldAir.Advance(splitInterval, 2500, 30, 40, 20, 82, .005);
Check(Math.Abs(oneInterval.MassKg - splitInterval.MassKg) < 1e-12 &&
    Math.Abs(oneInterval.TemperatureK - splitInterval.TemperatureK) < 1e-8 &&
    Math.Abs(oneInterval.TotalFreshInKg - splitInterval.TotalFreshInKg) < 1e-12,
    "MODEL 110 ms integration equals twenty-two bounded substeps");
RejectControl(() => ModelManifoldAir.Advance(air, 850, 0, 30, 20, 82, .12), "manifold excessive dt");
var resetAirPlant = new M50B25PlantSource();
var resetAirBefore = resetAirPlant.ModelManifold;
Sample(resetAirPlant);
VerifyAirStep(resetAirBefore, resetAirPlant.ModelManifold, airDt);
Check(resetAirPlant.ModelManifold != resetAirBefore, "MODEL successful sample advances local manifold");
resetAirPlant.SetColdStart(110, -40);
Check(resetAirPlant.ModelManifold.Equals(ModelManifoldAir.Prepare(-40)),
    "MODEL reset restores manifold equilibrium and clears mass totals");

// Independently integrate the existing constant-torque shaft trajectory
// for the completed tick. The numerical boundary is held for the remainder;
// do not use the implementation helper as the expected-power/air-flow oracle.
double IndependentMeanSpeed(M50B25PlantSource plant, double oldRpm)
{
    const double dt = M50B25PlantSource.SamplePeriodMilliseconds / 1000.0;
    double acceleration = (plant.CombustionTorqueNm + plant.StarterTorqueNm -
        plant.FrictionTorqueNm - plant.BrakeTorqueNm) /
        M50B25PlantSource.EffectiveInertiaKgM2 * M50B25PlantSource.RpmPerRadPerSecond;
    double travel = acceleration == 0 ? dt : Math.Min(dt, (plant.Rpm - oldRpm) / acceleration);
    if (travel < 0) throw new Exception("nonphysical MODEL travel duration");
    double integrated = oldRpm * travel + 0.5 * acceleration * travel * travel +
        plant.Rpm * (dt - travel);
    return integrated / dt;
}

// Actual standalone MODEL stopping event, not a fake directly injected RPM.
var stopping = new M50B25PlantSource { Ignition = false, PedalPct = 0, BrakeNm = 30 };
bool testedStop = false;
for (int i = 0; i < 200 && stopping.Rpm > 0; i++)
{
    double oldRpm = stopping.Rpm, oldEct = stopping.EctC;
    var oldManifold = stopping.ModelManifold;
    Sample(stopping);
    if (stopping.Rpm != 0 || stopping.ConstraintTorqueNm <= 0) continue;
    double mean = IndependentMeanSpeed(stopping, oldRpm);
    var expected = ModelManifoldAir.Advance(oldManifold, mean, stopping.PedalPct,
        stopping.IacvPct, stopping.AmbientC, (oldEct + stopping.EctC) * .5, airDt);
    var oldApproximation = ModelManifoldAir.Advance(oldManifold, oldRpm * .5, stopping.PedalPct,
        stopping.IacvPct, stopping.AmbientC, (oldEct + stopping.EctC) * .5, airDt);
    Console.WriteLine($"MODEL crossing zero: rpm={oldRpm:F6}→0; mean old={oldRpm * .5:F6}, corrected={mean:F6}; " +
        $"cylinder old={oldApproximation.CylinderKgPerS * 1000:F9}, " +
        $"expected={expected.CylinderKgPerS * 1000:F9}, actual={stopping.ModelManifold.CylinderKgPerS * 1000:F9} g/s");
    Check(mean < oldRpm * .5 && expected.CylinderKgPerS < oldApproximation.CylinderKgPerS &&
        Math.Abs(stopping.ModelManifold.CylinderKgPerS - expected.CylinderKgPerS) < 1e-12 &&
        Math.Abs(stopping.ModelManifold.MassKg - expected.MassKg) < 1e-12,
        "MODEL boundary stop uses integrated speed, not motion through the whole tick");
    Sample(stopping);
    Check(stopping.Rpm == 0 && stopping.ModelManifold.CylinderKgPerS == 0 &&
        stopping.ModelCombustionPowerW == 0, "MODEL next stationary step has no cylinder pumping or shaft combustion power");
    testedStop = true;
}
Check(testedStop, "MODEL reached a partially moving stopping tick");

// Actual standalone MODEL crossing of the numerical speed ceiling.
var ceiling = new M50B25PlantSource { PedalPct = 100 };
bool testedCeiling = false;
for (int i = 0; i < 600 && ceiling.Rpm < M50B25PlantSource.MaximumModelRpm; i++)
{
    double oldRpm = ceiling.Rpm;
    Sample(ceiling);
    if (ceiling.Rpm != M50B25PlantSource.MaximumModelRpm || ceiling.ConstraintTorqueNm >= 0) continue;
    double mean = IndependentMeanSpeed(ceiling, oldRpm);
    double oldMean = (oldRpm + ceiling.Rpm) * .5;
    double expectedPower = ceiling.CombustionTorqueNm * mean / M50B25PlantSource.RpmPerRadPerSecond;
    double oldPower = ceiling.CombustionTorqueNm * oldMean / M50B25PlantSource.RpmPerRadPerSecond;
    Console.WriteLine($"MODEL crossing ceiling: rpm={oldRpm:F6}→{ceiling.Rpm:F6}; mean old={oldMean:F6}, corrected={mean:F6}; " +
        $"old={oldPower:F6}, expected={expectedPower:F6}, actual={ceiling.ModelCombustionPowerW:F6} W");
    Check(mean > oldMean && mean < ceiling.Rpm && expectedPower > oldPower &&
        Math.Abs(ceiling.ModelCombustionPowerW - expectedPower) < 1e-8,
        "MODEL boundary ceiling integrates dwell for combustion power");
    double cappedRpm = ceiling.Rpm;
    Sample(ceiling);
    Check(ceiling.Rpm == cappedRpm &&
        Math.Abs(ceiling.ModelCombustionPowerW - ceiling.CombustionTorqueNm * cappedRpm /
            M50B25PlantSource.RpmPerRadPerSecond) < 1e-8,
        "MODEL full capped step integrates constant speed");
    testedCeiling = true;
}
Check(testedCeiling, "MODEL reached a partially moving capped tick");

// 10-minute deterministic pure MODEL regression. Use existing, unmodified synthetic
// demo inputs only. No wall time pacing, calibration changes, ECU or external sources.
var count = (int)Math.Ceiling(600_000.0 / M50B25PlantSource.SamplePeriodMilliseconds);
List<(TelemetryFrame Frame, double Torque, double Valve, bool Running, bool Fan, ModelMotionState Phase,
    double IdleTarget, double AirFactor, double Thermostat, double Combustion, double StarterMoment,
    double Friction, double Brake, double Constraint, double Net,
    double Power, double HeatInput, double HeatRejection, double NetHeat, double Conductance,
    double Metal, double Radiator, double StoredDelta, double Supplied, double Rejected,
    double ThermalError, double RadiatorFlow, ModelAirState Air)> Scenario(M50B25PlantSource plant)
{
    plant.SetColdStart(0, 10);
    var frames = new List<(TelemetryFrame, double, double, bool, bool, ModelMotionState,
        double, double, double, double, double, double, double, double, double,
        double, double, double, double, double,
        double, double, double, double, double, double, double, ModelAirState)>(count);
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
        double beforeRpm = plant.Rpm;
        double beforeStored = plant.ModelStoredThermalEnergyJ;
        var beforeAir = plant.ModelManifold;
        var f = Sample(plant);
        VerifyAirStep(beforeAir, plant.ModelManifold, airDt);
        VerifyShaftStep(plant, beforeRpm);
        VerifyThermalStep(plant, beforeStored);
        if (!plant.Ignition && plant.ModelHeatInputW != 0)
            throw new Exception("MODEL combustion heat after ignition off");
        VerifyCombustionPresentation(plant, f);
        if (f.SourceTag != "MODEL" || f.ModelTimeSeconds is not double elapsed ||
            !Near(elapsed - prior, .11) || !Near(elapsed, (i + 1) * .11))
            throw new Exception("model clock/source at frame " + i);
        // Verify every presented signal and internal displayed state is finite.
        if (!new[] { f.Rpm, f.LoadMs, f.IgnDeg, f.Afr, f.TargetAfr, f.EctC, f.TpsPct, f.Vbat,
                     elapsed, plant.TorqueNm, plant.IacvPct, plant.IdleTargetRpm, plant.ModelAirFactor,
                     plant.ThermostatOpenPct, plant.CombustionTorqueNm, plant.StarterTorqueNm,
                     plant.FrictionTorqueNm, plant.BrakeTorqueNm, plant.ConstraintTorqueNm,
                     plant.NetShaftTorqueNm }.All(double.IsFinite))
            throw new Exception("non-finite model signal at frame " + i);
        if (f.Rpm < 0 || f.Rpm > M50B25PlantSource.MaximumModelRpm || plant.IacvPct < 0 || plant.IacvPct > 100 ||
            plant.ModelAirFactor < M50B25PlantSource.AirFactor(0, 10) ||
            plant.ModelAirFactor > M50B25PlantSource.AirFactor(100, 95) ||
            plant.ThermostatOpenPct < 0 || plant.ThermostatOpenPct > 100 ||
            elapsed <= prior || f.TpsPct != plant.PedalPct)
            throw new Exception("model bounds/order at frame " + i);
        // TimestampUtc is deliberately not a deterministic simulation result.
        frames.Add((f with { TimestampUtc = DateTime.UnixEpoch }, plant.TorqueNm,
            plant.IacvPct, plant.Running, plant.FanOn, plant.MotionState, plant.IdleTargetRpm,
            plant.ModelAirFactor, plant.ThermostatOpenPct, plant.CombustionTorqueNm,
            plant.StarterTorqueNm, plant.FrictionTorqueNm, plant.BrakeTorqueNm,
            plant.ConstraintTorqueNm, plant.NetShaftTorqueNm, plant.ModelCombustionPowerW,
            plant.ModelHeatInputW, plant.ModelHeatRejectionW, plant.ModelNetHeatW, plant.ModelHeatConductanceWPerK,
            plant.ModelMetalC, plant.ModelRadiatorC, plant.ModelStoredThermalDeltaJ, plant.ModelCumulativeHeatInputJ,
            plant.ModelCumulativeHeatRejectionJ, plant.ModelThermalBalanceErrorJ, plant.ModelRadiatorFlowW, plant.ModelManifold));
        prior = elapsed;
    }
    return frames;
}

var run1 = Scenario(p);
Check(run1.Count == count && run1.Last().Frame.ModelTimeSeconds >= 600, "full 600s MODEL clock");
Check(run1.Any(x => x.Running), "synthetic start reached a running state");
Check(Enum.GetValues<ModelMotionState>().All(phase => run1.Any(x => x.Phase == phase)), "four MODEL motion phases occurred");
Check(run1.Any(x => x.Constraint < 0) && run1.Any(x => x.Constraint > 0), "numerical speed boundaries have explicit reaction moments");
Check(run1.Any(x => x.Frame.TpsPct == 0) && run1.Any(x => x.Frame.TpsPct == 35) &&
    run1.Any(x => x.Frame.TpsPct == 45), "both locally defined pedal phases occurred");
Check(!run1.Last().Running && run1.Last().Frame.Rpm == 0 && !p.Ignition && !p.Starter,
    "model stops by end of scenario");
var run2 = Scenario(p);
Check(run1.SequenceEqual(run2), "reset and repeat: all simulated frames identical (excluding wall UTC)");
Check(run1.First().Frame.ModelTimeSeconds == run2.First().Frame.ModelTimeSeconds, "new run timestamp starts at first step");
Console.WriteLine($"MODEL scenario: {count} x {M50B25PlantSource.SamplePeriodMilliseconds} ms = {p.ModelTimeSeconds:F3} simulated seconds");
Console.WriteLine($"PASS {checks} pure MODEL checks; no WPF, devices, processes or ECU.");
