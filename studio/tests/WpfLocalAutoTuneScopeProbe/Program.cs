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
Console.WriteLine($"PASS WPF Local MODEL AutoTune lifecycle: {checks} neutral checks; no engine/device or adjustment calculations.");
