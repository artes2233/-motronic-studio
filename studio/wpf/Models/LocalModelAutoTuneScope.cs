using System;
using System.Collections.Generic;
using System.Globalization;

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

    // The counter/undo slot describe actual model changes, not button presses.
    internal bool TryNoteChangedBatch(Guid runId, double[,]? before, double[,] after)
    {
        if (!CanApply(runId, true) || before == null ||
            before.GetLength(0) != after.GetLength(0) || before.GetLength(1) != after.GetLength(1)) return false;
        for (int r = 0; r < before.GetLength(0); r++)
            for (int c = 0; c < before.GetLength(1); c++)
                if (double.IsFinite(before[r, c]) && double.IsFinite(after[r, c]) && before[r, c] != after[r, c])
                {
                    NoteApplied(runId);
                    return true;
                }
        return false;
    }

    internal static bool TryParseFinite(string? text, out double value) =>
        double.TryParse(text?.Replace(',', '.'), NumberStyles.Float, CultureInfo.InvariantCulture, out value) &&
        double.IsFinite(value);

    internal static bool TryParseApplyInputs(string? hitText, string? gainText, out int hits, out double gainPercent)
    {
        gainPercent = 0;
        return int.TryParse(hitText, NumberStyles.Integer, CultureInfo.InvariantCulture, out hits) && hits >= 1 &&
            TryParseFinite(gainText, out gainPercent) && gainPercent >= 5 && gainPercent <= 100;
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

// Read-only projection of already observed local model samples and the last applied
// local package. No correction algorithm, pending estimate, external inputs or commands.
internal sealed record LocalModelAutoTuneRow(string Cell, int Hits, string BeforeText, string AfterText);

internal static class LocalModelAutoTuneRows
{
    internal static IReadOnlyList<LocalModelAutoTuneRow> Build(bool available, int[,] hits,
        double[,]? before, double[,] current)
    {
        var rows = new List<LocalModelAutoTuneRow>();
        if (!available) return rows.AsReadOnly();
        if (current.GetLength(0) != hits.GetLength(0) || current.GetLength(1) != hits.GetLength(1))
            return rows.AsReadOnly();
        bool package = before is not null && before.GetLength(0) == hits.GetLength(0) &&
            before.GetLength(1) == hits.GetLength(1);
        for (int r = 0; r < hits.GetLength(0); r++)
            for (int c = 0; c < hits.GetLength(1); c++)
            {
                int n = Math.Max(0, hits[r, c]);
                double oldValue = package ? before![r, c] : double.NaN;
                double newValue = current[r, c];
                bool changed = package && double.IsFinite(oldValue) && double.IsFinite(newValue) && oldValue != newValue;
                if (n == 0 && !changed) continue;
                rows.Add(new LocalModelAutoTuneRow($"{r + 1}:{c + 1}", n,
                    changed ? oldValue.ToString("G", CultureInfo.InvariantCulture) : "—",
                    changed ? newValue.ToString("G", CultureInfo.InvariantCulture) : "—"));
            }
        return rows.AsReadOnly();
    }
}
