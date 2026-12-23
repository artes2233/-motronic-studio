using System;

namespace MotronicStudio.Wpf.Models;

// Presentation/lifecycle state for an already accepted local simulation sample.
// No acquisition, device access, map calculations, or calibration data lives here.
internal sealed class LocalModelAutoTuneScope
{
    internal Guid? RunId { get; private set; }
    internal bool IsCollecting { get; private set; }
    internal bool HasSamples { get; private set; }
    internal bool HasRollback { get; private set; }
    internal int AppliedBatches { get; private set; }
    internal int RolledBackBatches { get; private set; }

    internal void Begin(Guid runId)
    {
        if (runId == Guid.Empty) throw new ArgumentException("Model run must be identified.", nameof(runId));
        if (RunId != runId) EndRun();
        RunId = runId;
        IsCollecting = true;
    }

    internal void Stop() => IsCollecting = false;

    internal bool TryAcceptSample(Guid runId, bool validCurrentModelSample)
    {
        if (!IsCollecting || !validCurrentModelSample || RunId != runId) return false;
        HasSamples = true;
        return true;
    }

    internal bool CanApply(Guid runId, bool validCurrentModelFrame) =>
        RunId == runId && validCurrentModelFrame && HasSamples;

    internal void NoteApplied(Guid runId)
    {
        if (!CanApply(runId, validCurrentModelFrame: true))
            throw new InvalidOperationException("No local samples in the current model run.");
        AppliedBatches++;
        HasRollback = true;
    }

    internal bool CanRollback(Guid runId) => RunId == runId && HasRollback;

    internal void NoteRollback(Guid runId)
    {
        if (!CanRollback(runId))
            throw new InvalidOperationException("No rollback in the current model run.");
        RolledBackBatches++;
        HasRollback = false;
        ClearSamples();
    }

    // Manual collection reset is not a rollback of a prior local model change.
    internal void ClearSamples()
    {
        Stop();
        HasSamples = false;
    }

    internal void EndRun()
    {
        ClearSamples();
        RunId = null;
        HasRollback = false;
        AppliedBatches = 0;
        RolledBackBatches = 0;
    }
}
