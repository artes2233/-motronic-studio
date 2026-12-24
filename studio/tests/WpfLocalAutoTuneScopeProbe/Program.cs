using MotronicStudio.Wpf.Models;
using MotronicStudio.Wpf.Services;

var scope = new LocalModelAutoTuneScope();
var a = Guid.NewGuid();
var b = Guid.NewGuid();
int checks = 0;
void Check(bool condition, string name)
{
    if (!condition) throw new Exception(name);
    checks++;
}

Check(!scope.IsCollecting && !scope.HasSamples, "initial state is empty");
Check(!scope.TryAcceptSample(a, true) && !scope.CanApply(a, true), "no collection cannot apply");
scope.Begin(a);
Check(scope.IsCollecting && scope.RunId == a, "identified local run");
Check(!scope.TryAcceptSample(b, true), "wrong run ignored");
Check(!scope.TryAcceptSample(a, false) && !scope.HasSamples, "unavailable/off sample ignored");
Check(scope.TryAcceptSample(a, true) && scope.HasSamples, "accepted same-run sample");
Check(!scope.CanApply(b, true), "wrong run cannot apply");
Check(!scope.CanApply(a, false), "unavailable current frame cannot apply");
scope.Stop();
Check(!scope.IsCollecting && scope.CanApply(a, true), "stop leaves same-run samples for inspection");
Check(!scope.TryAcceptSample(a, true), "stopped collection ignores samples");
scope.NoteApplied(a);
Check(scope.AppliedBatches == 1 && scope.CanRollback(a), "last local batch recorded");
Check(!scope.CanRollback(b), "wrong run cannot roll back");
scope.ClearSamples();
Check(!scope.HasSamples && !scope.CanApply(a, true) && scope.CanRollback(a), "clear samples preserves current-run undo");
scope.NoteRollback(a);
Check(scope.RolledBackBatches == 1 && !scope.CanRollback(a) && !scope.HasSamples, "rollback consumed; stale samples cleared");
scope.Begin(a);
Check(scope.TryAcceptSample(a, true), "new collection allowed");
scope.NoteApplied(a);
scope.NoteApplied(a);
Check(scope.AppliedBatches == 3 && scope.CanRollback(a), "history counts batches, not cells");
scope.NoteRollback(a);
Check(scope.RolledBackBatches == 2 && !scope.CanRollback(a), "only latest local batch can be undone");
scope.Begin(a);
Check(scope.TryAcceptSample(a, true), "collect again");
scope.NoteApplied(a);
scope.EndRun();
Check(scope.RunId is null && !scope.IsCollecting && !scope.HasSamples, "end invalidates collection");
Check(!scope.CanApply(a, true) && !scope.CanRollback(a), "old run cannot apply or roll back");
Check(scope.AppliedBatches == 0 && scope.RolledBackBatches == 0, "new history has no old batch count");
scope.Begin(b);
Check(!scope.TryAcceptSample(a, true) && !scope.CanApply(b, true), "old sample excluded in next run");
Check(scope.TryAcceptSample(b, true) && scope.CanApply(b, true), "fresh valid local sample accepted");
scope.NoteApplied(b);
scope.Begin(a); // defensive identity change, even without preceding EndRun call
Check(!scope.HasSamples && !scope.CanRollback(b) && scope.AppliedBatches == 0, "identity change clears stale history");
bool emptyRejected = false;
try { scope.Begin(Guid.Empty); } catch (ArgumentException) { emptyRejected = true; }
Check(emptyRejected, "missing run identity rejected");
// Neutral presentation of local in-memory samples and an already applied package.
int[,] hits = { { 2, 0 }, { 0, 1 } };
double[,] before = { { 1, 5 }, { 3, 4 } };
double[,] current = { { 1, 6 }, { double.NaN, 4 } };
Check(LocalModelAutoTuneRows.Build(false, hits, before, current).Count == 0, "unavailable source clears table");
var observed = LocalModelAutoTuneRows.Build(true, hits, null, current);
Check(observed.Count == 2 && observed.All(x => x.BeforeText == "—" && x.AfterText == "—"), "observations never invent pending corrections");
var applied = LocalModelAutoTuneRows.Build(true, hits, before, current);
Check(applied.Count == 3 && applied.Single(x => x.Cell == "1:2") is { Hits: 0, BeforeText: "5", AfterText: "6" }, "only actual finite package difference displayed");
Check(applied.All(x => x.Cell != "2:1"), "nonfinite package difference hidden");
Check(LocalModelAutoTuneRows.Build(true, hits, new double[1,1], current).SequenceEqual(observed), "mismatched package cannot become values");
Check(LocalModelAutoTuneRows.Build(true, hits, before, new double[1,1]).Count == 0, "mismatched local model dimensions clear");
Check(LocalModelAutoTuneRows.Build(true, new int[2,2], before, current).Count == 1, "collection clear keeps factual last-package comparison");
Check(LocalModelAutoTuneRows.Build(true, new int[2,2], null, before).Count == 0, "rollback/owner reset leaves no fabricated cells");
Check(hits[0,0] == 2 && current[0,1] == 6 && before[0,1] == 5, "presentation is non-mutating");
// Exercise the same production input and undo decisions used by the Apply button.
var edits = new LocalModelAutoTuneScope();
edits.Begin(a); edits.TryAcceptSample(a, true);
double[,] start = { { 10, 20 } }, changed = { { 10, 21 } };
Check(!edits.TryNoteChangedBatch(a, null, start) && !edits.TryNoteChangedBatch(a, start, (double[,])start.Clone()) &&
      edits.AppliedBatches == 0 && !edits.CanRollback(a), "empty or unchanged first apply is not an undoable package");
Check(edits.TryNoteChangedBatch(a, start, changed) && edits.AppliedBatches == 1 && edits.CanRollback(a),
      "actual finite change produces a single undoable package");
Check(!edits.TryNoteChangedBatch(a, (double[,])changed.Clone(), changed) && !edits.TryNoteChangedBatch(b, start, changed) &&
      !edits.TryNoteChangedBatch(a, new double[1, 1], changed) && edits.AppliedBatches == 1 && edits.CanRollback(a),
      "no-op and invalid proposals leave the actual package available for undo");
edits.NoteRollback(a);
Check(edits.RolledBackBatches == 1 && !edits.CanRollback(a), "the one actual package is undoable once");
foreach (var (h, g) in new[] { ("", "35"), ("oops","35"), ("0","35"), ("2.5","35"), ("2147483648","35"),
                                 ("4",""), ("4","no"), ("4","NaN"), ("4","Infinity"), ("4","4.9"), ("4","100.1") })
    Check(!LocalModelAutoTuneScope.TryParseApplyInputs(h, g, out _, out _), "no silent input default or clamp: " + h + "/" + g);
foreach (var (h, g, expected) in new[] { ("1","5",5d), ("4","35,5",35.5d), ("4","35.5",35.5d), ("8","100",100d) })
    Check(LocalModelAutoTuneScope.TryParseApplyInputs(h, g, out int n, out double gain) &&
          n == int.Parse(h) && gain == expected, "valid localized inputs and closed bounds: " + h + "/" + g);
Check(!LocalModelAutoTuneScope.TryParseFinite("", out _) && !LocalModelAutoTuneScope.TryParseFinite("NaN", out _) &&
      LocalModelAutoTuneScope.TryParseFinite("-12,5", out double ect) && ect == -12.5,
      "blank or nonfinite coolant threshold must not silently enable collection; decimal comma accepted");
// Pure evidence gate used by the actual MODEL tick and the isolated WPF preview.
var quality = new LocalModelAutoTuneScope();
const double period = .11;
LocalObservationStatus Observe(double? t, bool active=true, double afr=14, double tgt=14.7,
    Guid? id=null, string source="MODEL", int r=0, double ect=80, double? min=72) =>
    quality.Observe(id ?? a, source, t, period, active, ect, min, r, 0, 1, 1, afr, tgt);
Check(Observe(0)==LocalObservationStatus.NotCollecting, "no automatic collection");
quality.Begin(a);
Check(Observe(100,id:b)==LocalObservationStatus.OtherSourceOrRun && Observe(101,source:"ARCHIVE")==LocalObservationStatus.OtherSourceOrRun,
    "other histories cannot advance clock or enter evidence");
Check(Observe(null)==LocalObservationStatus.Missing && Observe(double.NaN)==LocalObservationStatus.Missing, "missing clock");
Check(Observe(.11,active:false)==LocalObservationStatus.NoCombustion, "no combustion");
Check(Observe(.22,ect:50)==LocalObservationStatus.Cold, "explicit warm gate");
Check(Observe(.33,min:null)==LocalObservationStatus.Missing && Observe(.44,ect:double.NaN)==LocalObservationStatus.Missing, "invalid threshold / coolant");
Check(Observe(.55,r:2)==LocalObservationStatus.NoCell, "outside current map");
Check(Observe(.66,afr:double.NaN)==LocalObservationStatus.Missing && Observe(.77,tgt:double.PositiveInfinity)==LocalObservationStatus.Missing &&
      Observe(.88,tgt:0)==LocalObservationStatus.Missing && Observe(.99,afr:0)==LocalObservationStatus.Missing, "missing AFR/target never a zero observation");
Check(Observe(1.10,afr:12)==LocalObservationStatus.Accepted, "first fit observation");
Check(Observe(1.10)==LocalObservationStatus.OutOfOrder && Observe(.99)==LocalObservationStatus.OutOfOrder, "duplicate and stale");
Check(Observe(1.43)==LocalObservationStatus.Gap && quality.Cell(0,0)?.Count==1, "missing interval never interpolated");
Check(Observe(1.54,afr:16)==LocalObservationStatus.Accepted && quality.Cell(0,0) is { Count:2, Min:12, Mean:14, Max:16 }, "numerical evidence from accepted observations only");
var qRows=LocalModelAutoTuneRows.Build(true,new[,]{{2}},null,new double[1,1],quality,3);
Check(qRows.Count==1 && qRows[0].QualityText=="Мало отсчётов" && qRows[0].AfrText=="12.00 / 14.00 / 16.00" &&
      qRows[0].BeforeText=="—" && qRows[0].AfterText=="—", "evidence table separates stats from calibration edits");
Check(LocalModelAutoTuneRows.Build(true,new[,]{{2}},null,new double[1,1],quality,2)[0].QualityText=="Достаточно" &&
      LocalModelAutoTuneRows.Build(true,new[,]{{2}},null,new double[1,1],quality,null)[0].QualityText=="Нет порога", "exact threshold, no invented default");
Check(quality.RejectedCount==16 && quality.Count(LocalObservationStatus.Accepted)==2 && quality.AppliedBatches==0 && !quality.HasRollback,
    "counts reconcile and quality gate has no calibration side effects");
quality.Stop(); quality.Begin(a);
Check(Observe(1.54)==LocalObservationStatus.OutOfOrder && Observe(5.5)==LocalObservationStatus.Accepted, "resume ignores pause duration but not a repeated frame");
quality.Begin(b);
Check(quality.RejectedCount==0 && quality.Cell(0,0)==null && !quality.HasSamples &&
      Observe(1.1)==LocalObservationStatus.OtherSourceOrRun && Observe(.11,id:b)==LocalObservationStatus.Accepted,
    "new run resets quality; late previous run remains excluded");
quality.ClearSamples();
Check(quality.Cell(0,0)==null && quality.Count(LocalObservationStatus.Accepted)==0 && !quality.IsCollecting, "clear discards prior evidence");
// The exact readiness projection used by the real Apply button accepts
// only already counted local observations. Changing N/gain does not generate a
// new sample, even after Stop, and never claims a prediction of a correction.
var readinessScope=new LocalModelAutoTuneScope();
var readinessHits=new int[1,2];
LocalAutoTuneReadiness Ready(string n="4",string g="35",bool model=true,bool readOnly=false,bool frame=true,Guid? run=null) =>
    readinessScope.Readiness(run??a,model,readOnly,frame,n,g,readinessHits);
void Add(double t,int col,bool active=true,double ect=80,double afr=14)
{
    var q=readinessScope.Observe(a,"MODEL",t,period,active,ect,72,0,col,1,2,afr,14.7);
    if(q==LocalObservationStatus.Accepted)readinessHits[0,col]++;
}
Check(Ready().State==LocalAutoTuneReadyState.Empty&&!Ready().CanApply,"empty local readiness");
readinessScope.Begin(a);
Add(0,0,active:false);Add(.11,0,ect:30);Add(.22,0,afr:double.NaN);
Check(Ready().State==LocalAutoTuneReadyState.Empty&&!Ready().CanApply,"rejected stopped/cold/missing observations never imply ready");
Add(.33,0);Add(.44,0);Add(.55,1);
readinessScope.Stop();
Check(Ready().State==LocalAutoTuneReadyState.Insufficient&&!Ready().CanApply,"three hits split across cells cannot satisfy four per cell");
Check(Ready("2") is { State:LocalAutoTuneReadyState.Ready, EligibleCells:1, CanApply:true } &&
      Ready("1").EligibleCells==2,"changing N while stopped updates ready cells immediately");
Check(Ready("2","NaN").State==LocalAutoTuneReadyState.InvalidInputs&&!Ready("2","NaN").CanApply &&
      Ready("2","35,5").CanApply,"input validation matches action, localized decimal honored");
Check(Ready("2",frame:false) is { State:LocalAutoTuneReadyState.NoCurrentCombustion, EligibleCells:1, CanApply:false },
    "prior warm observations remain visible but stopped engine cannot apply");
Check(Ready("2",model:false).State==LocalAutoTuneReadyState.Unavailable &&
      Ready("2",readOnly:true).State==LocalAutoTuneReadyState.ReadOnly &&
      Ready("2",run:b).State==LocalAutoTuneReadyState.Empty,"source, read-only, and run guard");
readinessHits[0,0]++;
Check(Ready("2").State==LocalAutoTuneReadyState.Inconsistent&&!Ready("2").CanApply,"mismatched counts never advertised");
readinessHits[0,0]--;
Check(readinessScope.Count(LocalObservationStatus.Accepted)==3 && readinessScope.AppliedBatches==0 &&
    readinessScope.RolledBackBatches==0 && !readinessScope.HasRollback &&
    !readinessScope.IsCollecting,"readiness projection neither counts, writes, applies nor resumes");
readinessScope.NoteApplied(a);
readinessScope.ClearSamples();Array.Clear(readinessHits);
Check(Ready("1").State==LocalAutoTuneReadyState.Empty && readinessScope.CanRollback(a),
    "collection cleared but existing local undo slot retained");
readinessScope.NoteRollback(a);
Check(Ready("1").State==LocalAutoTuneReadyState.Empty&&!readinessScope.HasRollback,"undo returns to empty readiness");
readinessScope.Begin(b);
Check(Ready("1",run:b).State==LocalAutoTuneReadyState.Empty && !Ready("1",run:a).CanApply,"new run has no old readiness");

// Read-only UI reports are based on qualified MODEL evidence, not a source
// combo box, raw measurements, generated corrections or a current device.
var reportScope = new LocalModelAutoTuneScope();
var reportHits = new int[1, 1];
var reportSum = new double[1, 1];
var reportShape = new double[1, 1];
string Report(Guid id, bool local = true, string n = "2", string g = "35,5", double[,]? shape = null, double[,]? sum = null) =>
    AutoTuneQualityReport.BuildHtml(reportScope, id, local, reportHits, sum ?? reportSum, shape ?? reportShape, n, g);
void RejectReport(Action action, string description)
{
    bool rejected = false;
    try { action(); } catch (ArgumentException) { rejected = true; } catch (InvalidOperationException) { rejected = true; }
    Check(rejected, description);
}
RejectReport(() => Report(a), "empty report rejected before save");
reportScope.Begin(a);
Check(reportScope.Observe(a, "MODEL", 0, period, true, 80, 72, 0, 0, 1, 1, 12, 14.7) == LocalObservationStatus.Accepted, "report observation 1");
reportHits[0, 0]++;
Check(reportScope.Observe(a, "MODEL", period, period, true, 80, 72, 0, 0, 1, 1, 16, 14.7) == LocalObservationStatus.Accepted, "report observation 2");
reportHits[0, 0]++;
reportScope.Stop();
string html = Report(a);
Check(html.Contains("PLANT_ONLY") && html.Contains(a.ToString("D")) &&
    html.Contains("12.00 / 14.00 / 16.00") && html.Contains("n=2") && html.Contains("Ячеек по порогу N: <b>1</b>"),
    "paused current local run report presents exact observations and scope");
Check(Report(a,n:"3").Contains("Ячеек по порогу N: <b>0</b>"), "actual threshold reflected without fabricating corrections");
RejectReport(() => Report(b), "foreign run report refused");
RejectReport(() => Report(a,local:false), "another selected source cannot label model observations");
RejectReport(() => Report(a,n:"0"), "invalid hit threshold refused");
RejectReport(() => Report(a,g:"NaN"), "nonfinite gain refused");
RejectReport(() => Report(a,g:"101"), "out-of-range gain refused");
RejectReport(() => Report(a,shape:new double[2,2]), "mismatched map shape refused");
RejectReport(() => Report(a,sum:new double[2,2]), "mismatched summary shape refused");
reportSum[0,0] = double.PositiveInfinity;
RejectReport(() => Report(a), "nonfinite statistic refused");
reportSum[0,0] = 0;
reportHits[0,0]++;
RejectReport(() => Report(a), "unqualified extra sample refused");
reportHits[0,0]--;
Check(reportScope.Count(LocalObservationStatus.Accepted)==2 && !reportScope.IsCollecting &&
    reportScope.AppliedBatches==0 && reportScope.RolledBackBatches==0, "report is non-mutating");
string passport = EcuExplorerSnapshot.BuildPassportText(0, "unknown.bin", "VIRTUAL");
Check(passport.Contains("Справочная модель:") && passport.Contains("Фактическая идентичность ЭБУ/прошивки: UNAVAILABLE") &&
    passport.Contains("Выбранный режим: VIRTUAL") && passport.Contains("Выбранный BIN: unknown.bin"),
    "passport separates reference, chosen file and unknown identity");
Check(DisSymptomPlan.FormatAllPlans().Contains("Задания не запускались; результаты диагностики отсутствуют"),
    "static DIS guidance never claims diagnostics performed");

Console.WriteLine($"PASS WPF Local MODEL AutoTune lifecycle and table: {checks} neutral checks; no engine/device or adjustment calculations.");
