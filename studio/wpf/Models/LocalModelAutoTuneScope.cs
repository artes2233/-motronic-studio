using System;
using System.Collections.Generic;
using System.Globalization;

namespace MotronicStudio.Wpf.Models;

// Presentation/lifecycle state for an already accepted local simulation sample.
// No acquisition, device access, map calculations, or calibration data lives here.
internal sealed class LocalModelAutoTuneScope
{
    internal Guid? RunId { get; private set; }
    private double? _previousModelTime;
    private bool _resume;
    private readonly Dictionary<(int Row, int Col), LocalAfrSummary> _afr = new();
    private readonly Dictionary<LocalObservationStatus, long> _counts = new();
    internal long Count(LocalObservationStatus status) => _counts.GetValueOrDefault(status);
    internal LocalAfrSummary? Cell(int row, int col) =>
        _afr.TryGetValue((row, col), out var summary) ? summary : null;
    internal long RejectedCount { get; private set; }

    // Pure local observation gate. A gap discards its boundary frame; the next
    // contiguous observation can qualify. Missing intervals never generate hits.
    internal LocalObservationStatus Observe(Guid runId, string? source, double? clock,
        double period, bool combustion, double ect, double? minimumEct,
        int row, int col, int rows, int cols, double afr, double target)
    {
        if (!IsCollecting) return LocalObservationStatus.NotCollecting;
        LocalObservationStatus Finish(LocalObservationStatus status)
        {
            _counts[status] = Count(status) + 1;
            if (status != LocalObservationStatus.Accepted) RejectedCount++;
            return status;
        }
        if (runId != RunId || source != "MODEL") return Finish(LocalObservationStatus.OtherSourceOrRun);
        if (clock is not double t || !double.IsFinite(t) || t < 0 || !double.IsFinite(period) || period <= 0)
            return Finish(LocalObservationStatus.Missing);
        if (_previousModelTime is double prev && t <= prev) return Finish(LocalObservationStatus.OutOfOrder);
        double? elapsed = t - _previousModelTime;
        _previousModelTime = t;
        bool resumed = _resume;
        _resume = false;
        if (!resumed && elapsed is double dt && dt > 1.5 * period) return Finish(LocalObservationStatus.Gap);
        if (!combustion) return Finish(LocalObservationStatus.NoCombustion);
        if (minimumEct is not double min || !double.IsFinite(min) || !double.IsFinite(ect))
            return Finish(LocalObservationStatus.Missing);
        if (ect < min) return Finish(LocalObservationStatus.Cold);
        if (row < 0 || row >= rows || col < 0 || col >= cols) return Finish(LocalObservationStatus.NoCell);
        if (!double.IsFinite(afr) || afr <= 0 || !double.IsFinite(target) || target <= 0 ||
            !double.IsFinite((afr - target) / target * 100.0)) return Finish(LocalObservationStatus.Missing);
        _afr[(row, col)] = Cell(row, col)?.Add(afr) ?? new LocalAfrSummary(1, afr, afr, afr);
        HasSamples = true;
        return Finish(LocalObservationStatus.Accepted);
    }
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
        if (!IsCollecting) _resume = true; // intentional pause is not a missing sample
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

    // Read-only readiness shown before the existing local action. This is a
    // count of qualified observations, never a predicted correction or a write.
    internal LocalAutoTuneReadiness Readiness(Guid runId, bool modelSelected, bool readOnly,
        bool validCurrentFrame, string? hitText, string? gainText, int[,] hits)
    {
        if (!modelSelected) return new(LocalAutoTuneReadyState.Unavailable, 0);
        if (readOnly) return new(LocalAutoTuneReadyState.ReadOnly, 0);
        if (!TryParseApplyInputs(hitText, gainText, out int minHits, out _))
            return new(LocalAutoTuneReadyState.InvalidInputs, 0);
        if (RunId != runId || !HasSamples) return new(LocalAutoTuneReadyState.Empty, 0);
        int eligible = 0;
        long total = 0;
        for (int r = 0; r < hits.GetLength(0); r++)
            for (int c = 0; c < hits.GetLength(1); c++)
            {
                int n = hits[r, c];
                long accepted = Cell(r, c)?.Count ?? 0;
                if (n < 0 || accepted != n)
                    return new(LocalAutoTuneReadyState.Inconsistent, 0);
                total += n;
                if (n >= minHits) eligible++;
            }
        if (total != Count(LocalObservationStatus.Accepted))
            return new(LocalAutoTuneReadyState.Inconsistent, 0);
        if (!validCurrentFrame) return new(LocalAutoTuneReadyState.NoCurrentCombustion, eligible);
        return new(eligible == 0 ? LocalAutoTuneReadyState.Insufficient : LocalAutoTuneReadyState.Ready, eligible);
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
        _previousModelTime = null;
        _afr.Clear();
        _counts.Clear();
        RejectedCount = 0;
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

internal enum LocalAutoTuneReadyState { Unavailable, ReadOnly, InvalidInputs, Empty, Inconsistent, NoCurrentCombustion, Insufficient, Ready }

internal readonly record struct LocalAutoTuneReadiness(LocalAutoTuneReadyState State, int EligibleCells)
{
    internal bool CanApply => State == LocalAutoTuneReadyState.Ready;
    internal string Label => State switch
    {
        LocalAutoTuneReadyState.Unavailable => "UNAVAILABLE · нет локального источника MODEL.",
        LocalAutoTuneReadyState.ReadOnly => "Только просмотр: локальные поправки недоступны.",
        LocalAutoTuneReadyState.InvalidInputs => "Нужны целое N ≥ 1 и шаг 5–100 %.",
        LocalAutoTuneReadyState.Empty => "Нет принятых отсчётов текущего сеанса.",
        LocalAutoTuneReadyState.Inconsistent => "Неполная статистика: очистите локальный сбор.",
        LocalAutoTuneReadyState.NoCurrentCombustion => $"Ячеек по порогу N: {EligibleCells}. Нет текущего кадра сгорания MODEL.",
        LocalAutoTuneReadyState.Insufficient => "Ячеек по порогу N: 0. Продолжите сбор или измените порог.",
        LocalAutoTuneReadyState.Ready => $"Ячеек по порогу N: {EligibleCells}. Это не прогноз поправок.",
        _ => "Нет данных."
    };
}

// Read-only projection of already observed local model samples and the last applied
// local package. No correction algorithm, pending estimate, external inputs or commands.
internal enum LocalObservationStatus { NotCollecting, Accepted, OtherSourceOrRun, Missing, OutOfOrder, Gap, NoCombustion, Cold, NoCell }

internal sealed record LocalAfrSummary(long Count, double Min, double Mean, double Max)
{
    internal LocalAfrSummary Add(double afr) => new(Count + 1, Math.Min(Min, afr),
        Mean + (afr - Mean) / (Count + 1), Math.Max(Max, afr));
}

internal sealed record LocalModelAutoTuneRow(string Cell, int Hits, string BeforeText, string AfterText)
{
    public string QualityText { get; init; } = "—";
    public string AfrText { get; init; } = "—";
}

internal static class LocalModelAutoTuneRows
{
    internal static IReadOnlyList<LocalModelAutoTuneRow> Build(bool available, int[,] hits,
        double[,]? before, double[,] current, LocalModelAutoTuneScope? evidence = null, int? minimumHits = null)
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
                var cellRow = new LocalModelAutoTuneRow($"{r + 1}:{c + 1}", n,
                    changed ? oldValue.ToString("G", CultureInfo.InvariantCulture) : "—",
                    changed ? newValue.ToString("G", CultureInfo.InvariantCulture) : "—");
                var measured = evidence?.Cell(r, c);
                if (measured != null && measured.Count == n)
                    cellRow = cellRow with {
                        QualityText = minimumHits is int limit && limit > 0 ? (n >= limit ? "Достаточно" : "Мало отсчётов") : "Нет порога",
                        AfrText = FormattableString.Invariant($"{measured.Min:F2} / {measured.Mean:F2} / {measured.Max:F2}")
                    };
                rows.Add(cellRow);
            }
        return rows.AsReadOnly();
    }
}
