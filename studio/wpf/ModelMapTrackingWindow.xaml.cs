using System;
using System.Linq;
using System.Windows;
using MotronicStudio.Wpf.Models;

namespace MotronicStudio.Wpf;

// This window receives existing local-model presentation samples from the
// main window. It owns only a read-only map snapshot and display history.
public partial class ModelMapTrackingWindow : Window
{
    private readonly ModelMapTrailPresentation _trail = new();
    private CalibrationMap? _sourceMap;
    private CalibrationMap? _snapshot;
    private Guid _run;
    private string? _lastUnavailableReason;

    public ModelMapTrackingWindow()
    {
        InitializeComponent();
        TrailDuration.ItemsSource = new[] { 1, 3, 5 };
        TrailDuration.SelectedItem = 3;
        TrailDuration.SelectionChanged += (_, _) => RenderPresentation(false);
        ShowTrail.Checked += (_, _) => { TrailDuration.IsEnabled = true; RenderPresentation(false); };
        ShowTrail.Unchecked += (_, _) => { TrailDuration.IsEnabled = false; RenderPresentation(false); };
    }

    internal void PresentUnavailable(string reason)
    {
        if (_snapshot == null && _lastUnavailableReason == reason) return;
        _lastUnavailableReason = reason;
        _trail.Clear();
        _sourceMap = null; _snapshot = null; _run = Guid.Empty;
        MapTitle.Text = "Локальная карта недоступна";
        TrackingStatus.Text = "UNAVAILABLE · " + reason;
        ModelTable.UpdatePresentation(null, _trail.View(3, false), false);
        ModelSurface.ClearState();
        ModelCurve.ClearState();
    }

    // Context notifications may invalidate old presentation, but never append
    // the main window's previous frame. Only AcceptFrame may admit a new point.
    internal void CheckContext(CalibrationMap map, Guid run) => EnsureSnapshot(map, run);

    internal void AcceptFrame(CalibrationMap map, Guid run, TelemetryFrame frame)
    {
        if (frame.SourceTag != "MODEL" || !frame.ModelCombustionValuesValid)
        {
            PresentUnavailable("нет принятого локального шага сгорания");
            return;
        }
        if (!EnsureSnapshot(map, run)) return;
        var outcome = _trail.Observe(map, run, map.Rows, map.Cols, true, frame.SourceTag,
            frame.TraceRow, frame.TraceCol, frame.ModelTimeSeconds);
        if (outcome == ModelMapObservation.Rejected)
        {
            PresentUnavailable("локальная рабочая клетка или время не подтверждены");
            return;
        }
        if (outcome == ModelMapObservation.Unchanged) return;
        RenderPresentation(outcome == ModelMapObservation.Continued);
    }

    private bool EnsureSnapshot(CalibrationMap map, Guid run)
    {
        if (!ValidLocalMap(map) || run == Guid.Empty)
        {
            PresentUnavailable("нет совместимой локальной карты");
            return false;
        }
        if (_snapshot != null && ReferenceEquals(_sourceMap, map) && _run == run &&
            SameMapContent(map, _snapshot)) return true;

        // A different run or changed model-map values cannot reuse old points.
        // The frozen object is a display copy, not a second model or editable map.
        _sourceMap = map; _run = run;
        _lastUnavailableReason = null;
        _snapshot = CopyMap(map);
        _trail.Clear();
        MapTitle.Text = _snapshot.Name + " · " + _snapshot.ValueUnitCaption;
        RenderPresentation(false);
        return true;
    }

    private static bool ValidLocalMap(CalibrationMap m)
    {
        if (m.IsBinaryBacked || m.Rows is < 1 or > 64 || m.Cols is < 1 or > 64 ||
            m.Stock.GetLength(0) != m.Rows || m.Stock.GetLength(1) != m.Cols ||
            m.XAxis.Length != m.Cols || m.YAxis.Length != m.Rows ||
            !m.XAxis.All(double.IsFinite) || !m.YAxis.All(double.IsFinite)) return false;
        for (int r = 0; r < m.Rows; r++)
            for (int c = 0; c < m.Cols; c++)
                if (!double.IsFinite(m.Values[r, c]) || !double.IsFinite(m.Stock[r, c])) return false;
        return true;
    }

    private static bool SameMapContent(CalibrationMap a, CalibrationMap b)
    {
        if (a.Rows != b.Rows || a.Cols != b.Cols || !a.XAxis.SequenceEqual(b.XAxis) || !a.YAxis.SequenceEqual(b.YAxis)) return false;
        for (int r = 0; r < a.Rows; r++)
            for (int c = 0; c < a.Cols; c++)
                if (!a.Values[r, c].Equals(b.Values[r, c]) || !a.Stock[r, c].Equals(b.Stock[r, c])) return false;
        return true;
    }

    private static CalibrationMap CopyMap(CalibrationMap local) => new()
    {
        Id = local.Id, Group = local.Group, Name = local.Name, Description = local.Description,
        Unit = local.Unit, Step = local.Step, Decimals = local.Decimals, Min = local.Min, Max = local.Max,
        Is1D = local.Is1D, XLabel = local.XLabel, YLabel = local.YLabel,
        XAxisLabelsComplete = local.XAxisLabelsComplete, YAxisLabelsComplete = local.YAxisLabelsComplete,
        XAxis = (double[])local.XAxis.Clone(), YAxis = (double[])local.YAxis.Clone(),
        Stock = (double[,])local.Stock.Clone(), Values = local.CloneValues()
    };

    private void RenderPresentation(bool interpolate)
    {
        int duration = TrailDuration.SelectedItem is int seconds ? seconds : 3;
        var view = _trail.View(duration, ShowTrail.IsChecked == true);
        ModelTable.UpdatePresentation(_snapshot, view, interpolate);
        if (_snapshot is not CalibrationMap snapshot || view.Head is not ModelMapPoint head)
        {
            ModelSurface.ClearState();
            ModelCurve.ClearState();
            if (_snapshot != null)
                TrackingStatus.Text = "UNAVAILABLE · карта локальной модели изменена или ожидается новый принятый кадр";
            return;
        }
        ModelSurface.UpdateLocalModelState(snapshot, view);
        ModelCurve.UpdateLocalModelState(snapshot, view);
        var x = CurveAxisLayout.Create(snapshot.XAxis, snapshot.Cols, snapshot.XAxisLabelsComplete);
        var y = CurveAxisLayout.Create(snapshot.YAxis, snapshot.Rows, snapshot.YAxisLabelsComplete);
        TrackingStatus.Text = $"PLANT_ONLY · клетка R{head.Row + 1} C{head.Col + 1} · X {x.LabelAt(head.Col)} / Y {y.LabelAt(head.Row)}" +
            $" · t MODEL {head.ModelSeconds:0.000} с · посещённых клеток: {view.Visits.Count}";
    }
}
