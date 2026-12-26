using System;
using System.Collections.Generic;
using System.Linq;

namespace MotronicStudio.Wpf.Models;

internal readonly record struct ModelMapPoint(int Row, int Col, double ModelSeconds);
internal readonly record struct ModelMapSegment(ModelMapPoint From, ModelMapPoint To, double Opacity);
internal readonly record struct ModelMapVisit(int Row, int Col, double Opacity);
internal sealed record ModelMapTrailView(ModelMapPoint? Head, IReadOnlyList<ModelMapSegment> Segments,
    IReadOnlyList<ModelMapVisit> Visits);
internal enum ModelMapObservation { Rejected, NewSegment, Continued, Unchanged }

// MODEL samples have only one valid map owner. Matching IDs, dimensions,
// axes or values is never proof of ownership; an imported XDF is excluded.
internal static class ModelMapOwner
{
    internal static bool Matches(CalibrationMap? expected, CalibrationMap? actual) =>
        expected is not null && actual is not null &&
        ReferenceEquals(expected, actual) && !actual.IsBinaryBacked;
}

// This editor projection has no evidence contract for VIRTUAL map observations.
// Even fresh named telemetry is not evidence of a cell in the selected map.
internal readonly record struct LocalEditorMapPoint(int Row, int Column, string Reason)
{
    internal static LocalEditorMapPoint Project(string? selectedSource, bool currentLocalFrame,
        CalibrationMap? expectedModelMap, CalibrationMap? selectedMap, int row, int column)
    {
        if (selectedSource == "VIRTUAL")
            return new(-1, -1, "VIRTUAL: нет подтверждённой текущей точки выбранной карты");
        if (selectedSource != "MODEL")
            return new(-1, -1, "выбран не локальный источник");
        if (!ModelMapOwner.Matches(expectedModelMap, selectedMap))
            return new(-1, -1, "источник не совпадает с картой");
        if (!currentLocalFrame || selectedMap is null || row < 0 || row >= selectedMap.Rows ||
            column < 0 || column >= selectedMap.Cols)
            return new(-1, -1, "нет свежей активной клетки MODEL");
        return new(row, column, "нет точки");
    }
}

// Presentation-only history of already accepted standalone MODEL cells. No
// source discovery, model execution, numeric map inference or device data.
internal sealed class ModelMapTrailPresentation
{
    public const int Capacity = 64;
    public const double MaximumGapSeconds = .5;
    public const double MaximumHistorySeconds = 5;
    private readonly List<ModelMapPoint> _points = new();
    private object? _owner;
    private Guid _run;
    private int _rows, _cols;

    public void Clear()
    {
        _points.Clear();
        _owner = null;
        _run = Guid.Empty;
        _rows = _cols = 0;
    }

    // User-requested visual reset is not a source reset: retain the last
    // observed cell, timestamp and owner so duplicates/older input are still
    // checked against the same watermark, even while the trail is hidden.
    internal bool CanClearHistory
    {
        get
        {
            if (_points.Count < 2) return false;
            var head = _points[^1];
            return _points.Any(p => p.Row != head.Row || p.Col != head.Col);
        }
    }

    internal void ClearHistoryKeepingHead()
    {
        if (_points.Count > 1) _points.RemoveRange(0, _points.Count - 1);
    }

    internal ModelMapObservation ObserveOwnedMap(CalibrationMap? expected, CalibrationMap map, Guid run,
        bool accepted, string? sourceTag, int row, int col, double? modelSeconds)
    {
        if (!ModelMapOwner.Matches(expected, map))
        {
            Clear();
            return ModelMapObservation.Rejected;
        }
        return Observe(map, run, map.Rows, map.Cols, accepted, sourceTag, row, col, modelSeconds);
    }

    internal ModelMapObservation Observe(object owner, Guid run, int rows, int cols,
        bool accepted, string? sourceTag, int row, int col, double? modelSeconds)
    {
        if (!accepted || owner == null || sourceTag != "MODEL" || run == Guid.Empty || rows < 1 || cols < 1 ||
            row < 0 || col < 0 || row >= rows || col >= cols ||
            modelSeconds is not double time || !double.IsFinite(time) || time < 0)
        {
            Clear();
            return ModelMapObservation.Rejected;
        }

        bool newSegment = _points.Count == 0 || !ReferenceEquals(_owner, owner) ||
            _run != run || rows != _rows || cols != _cols;
        if (!newSegment)
        {
            ModelMapPoint last = _points[^1];
            if (time <= last.ModelSeconds)
            {
                if (time == last.ModelSeconds && row == last.Row && col == last.Col)
                    return ModelMapObservation.Unchanged;
                Clear();
                return ModelMapObservation.Rejected;
            }
            newSegment = time - last.ModelSeconds > MaximumGapSeconds;
        }
        if (newSegment) _points.Clear();
        _owner = owner; _run = run; _rows = rows; _cols = cols;
        _points.Add(new ModelMapPoint(row, col, time));
        while (_points.Count > Capacity || (_points.Count > 1 && time - _points[0].ModelSeconds > MaximumHistorySeconds))
            _points.RemoveAt(0);
        return newSegment ? ModelMapObservation.NewSegment : ModelMapObservation.Continued;
    }

    public ModelMapTrailView View(int seconds, bool showTrail)
    {
        if (_points.Count == 0)
            return new ModelMapTrailView(null, Array.Empty<ModelMapSegment>(), Array.Empty<ModelMapVisit>());
        int duration = seconds is 1 or 3 or 5 ? seconds : 3;
        ModelMapPoint head = _points[^1];
        if (!showTrail) return new ModelMapTrailView(head, Array.Empty<ModelMapSegment>(), Array.Empty<ModelMapVisit>());

        double Fade(double sampleTime)
        {
            double remaining = Math.Clamp(1 - (head.ModelSeconds - sampleTime) / duration, 0, 1);
            return remaining * remaining;
        }

        var recent = _points.Where(p => head.ModelSeconds - p.ModelSeconds <= duration).ToArray();
        var segments = new List<ModelMapSegment>();
        var visits = new Dictionary<(int Row, int Col), ModelMapVisit>();
        for (int i = 0; i < recent.Length; i++)
        {
            var p = recent[i];
            double opacity = Fade(p.ModelSeconds);
            if (opacity > 0) visits[(p.Row, p.Col)] = new ModelMapVisit(p.Row, p.Col, opacity);
            if (i == 0 || opacity <= 0) continue;
            var previous = recent[i - 1];
            if ((previous.Row != p.Row || previous.Col != p.Col) &&
                p.ModelSeconds - previous.ModelSeconds <= MaximumGapSeconds)
                segments.Add(new ModelMapSegment(previous, p, opacity));
        }
        return new ModelMapTrailView(head, Array.AsReadOnly(segments.ToArray()), Array.AsReadOnly(visits.Values.ToArray()));
    }
}
