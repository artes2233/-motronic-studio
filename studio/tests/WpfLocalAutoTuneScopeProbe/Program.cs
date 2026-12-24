using MotronicStudio.Wpf.Models;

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
Console.WriteLine($"PASS WPF Local MODEL AutoTune lifecycle and table: {checks} neutral checks; no engine/device or adjustment calculations.");
