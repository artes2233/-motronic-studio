using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Windows;
using System.Windows.Media;
using MotronicStudio.Wpf.Models;

namespace MotronicStudio.Wpf.Controls;

internal enum EngineTrendMode { Both, Rpm, Coolant, Thermal, Metal, Radiator, Thermostat, IntakePressure, IntakeFlow, IntakeTemperature, AppliedTps }
internal enum EngineTrendWindow { Available, Seconds10, Seconds20, Seconds5, Seconds15 }
internal enum EngineTrendSeries { Rpm, Coolant, Metal, Radiator, Thermostat, IntakePressure, IntakeFresh, IntakeCylinder, IntakeVent, IntakeTemperature, AppliedTps }

// Draws only the already available local-model history supplied by MainWindow.
// View selection never reads another source or acquires/advances new frames.
public sealed class EngineTrendControl : FrameworkElement
{
    internal const int MaxHistoryPoints = 240;
    private readonly record struct SeriesPoint(double Time, double Value);
    private IReadOnlyList<EngineTrendPoint> _available = Array.Empty<EngineTrendPoint>();
    private IReadOnlyList<EngineTrendPoint> _points = Array.Empty<EngineTrendPoint>();
    internal EngineTrendMode ViewMode { get; private set; }
    internal EngineTrendWindow ViewWindow { get; private set; }
    internal int AvailablePointCount => _available.Count;
    internal int VisiblePointCount => _points.Count;
    internal int VisibleDrawableCount
    {
        get
        {
            var series = SelectedSeries();
            return _points.Count(point => series.Any(channel => Drawable(channel, Value(point, channel))));
        }
    }

    public EngineTrendControl() { ClipToBounds = true; }

    internal void UpdatePoints(IReadOnlyList<EngineTrendPoint> points, double? latestModelTime = null)
    {
        // Owner history is normally already bounded. A malformed time sequence
        // is not drawn as a continuous run; do not sort, deduplicate or invent it.
        int first = Math.Max(0, points.Count - MaxHistoryPoints);
        var tail = new List<EngineTrendPoint>(points.Count - first);
        double previous = -1;
        for (int i = first; i < points.Count; i++)
        {
            var point = points[i];
            if (!double.IsFinite(point.ModelTimeSeconds) || point.ModelTimeSeconds < 0 || point.ModelTimeSeconds <= previous ||
                (latestModelTime is double latest && (!double.IsFinite(latest) || point.ModelTimeSeconds > latest)))
            { tail.Clear(); break; }
            tail.Add(point);
            previous = point.ModelTimeSeconds;
        }
        _available = tail;
        UpdateVisible();
    }

    internal void SetView(EngineTrendMode mode, EngineTrendWindow window)
    {
        if (!Enum.IsDefined(mode) || !Enum.IsDefined(window))
            throw new ArgumentOutOfRangeException(nameof(mode));
        ViewMode = mode;
        ViewWindow = window;
        UpdateVisible();
    }

    private void UpdateVisible()
    {
        double? seconds = ViewWindow switch
        {
            EngineTrendWindow.Seconds10 => 10,
            EngineTrendWindow.Seconds20 => 20,
            EngineTrendWindow.Seconds5 => 5,
            EngineTrendWindow.Seconds15 => 15,
            _ => null
        };
        // Cut only on existing timestamps; never interpolate across the cutoff.
        _points = seconds is double length && _available.Count > 0
            ? _available.Where(p => p.ModelTimeSeconds >= _available[^1].ModelTimeSeconds - length).ToArray()
            : _available;
        InvalidateVisual();
    }

    private EngineTrendSeries[] SelectedSeries() => ViewMode switch
    {
        EngineTrendMode.Rpm => new[] { EngineTrendSeries.Rpm },
        EngineTrendMode.Coolant => new[] { EngineTrendSeries.Coolant },
        EngineTrendMode.Thermal => new[] { EngineTrendSeries.Coolant, EngineTrendSeries.Metal, EngineTrendSeries.Radiator },
        EngineTrendMode.Metal => new[] { EngineTrendSeries.Metal },
        EngineTrendMode.Radiator => new[] { EngineTrendSeries.Radiator },
        EngineTrendMode.Thermostat => new[] { EngineTrendSeries.Thermostat },
        EngineTrendMode.IntakePressure => new[] { EngineTrendSeries.IntakePressure },
        EngineTrendMode.IntakeTemperature => new[] { EngineTrendSeries.Coolant, EngineTrendSeries.IntakeTemperature },
        EngineTrendMode.AppliedTps => new[] { EngineTrendSeries.AppliedTps },
        EngineTrendMode.IntakeFlow => new[] { EngineTrendSeries.IntakeFresh, EngineTrendSeries.IntakeCylinder, EngineTrendSeries.IntakeVent },
        _ => new[] { EngineTrendSeries.Rpm, EngineTrendSeries.Coolant }
    };

    private static double? Value(EngineTrendPoint point, EngineTrendSeries series) => series switch
    {
        EngineTrendSeries.Rpm => point.Rpm,
        EngineTrendSeries.Coolant => point.CoolantC,
        EngineTrendSeries.Metal => point.MetalC,
        EngineTrendSeries.Radiator => point.RadiatorC,
        EngineTrendSeries.Thermostat => point.ThermostatOpenPct,
        EngineTrendSeries.AppliedTps => point.AppliedTpsPct,
        EngineTrendSeries.IntakeTemperature when point.Manifold is { IsValid: true } air => air.TemperatureK - 273.15,
        EngineTrendSeries.IntakePressure when point.Manifold is { IsValid: true } air => air.PressurePa / 1000,
        EngineTrendSeries.IntakeFresh when point.Manifold is { IsValid: true } air => air.FreshInKgPerS * 1000,
        EngineTrendSeries.IntakeCylinder when point.Manifold is { IsValid: true } air => air.CylinderKgPerS * 1000,
        EngineTrendSeries.IntakeVent when point.Manifold is { IsValid: true } air => air.VentKgPerS * 1000,
        _ => null
    };

    private static bool Temperature(EngineTrendSeries series) => series is
        EngineTrendSeries.Coolant or EngineTrendSeries.Metal or EngineTrendSeries.Radiator or EngineTrendSeries.IntakeTemperature;

    private static bool IntakeFlow(EngineTrendSeries series) => series is
        EngineTrendSeries.IntakeFresh or EngineTrendSeries.IntakeCylinder or EngineTrendSeries.IntakeVent;

    // Finite plotting bounds are numeric display guards, not calibration limits.
    private static bool Drawable(EngineTrendSeries series, double? candidate) =>
        candidate is double value && double.IsFinite(value) && (series switch
        {
            EngineTrendSeries.Rpm => value >= 0 && value <= 1e6,
            EngineTrendSeries.Thermostat or EngineTrendSeries.AppliedTps => value >= 0 && value <= 100,
            EngineTrendSeries.IntakePressure or EngineTrendSeries.IntakeFresh or EngineTrendSeries.IntakeCylinder => value >= 0 && value <= 1e6,
            EngineTrendSeries.IntakeVent => value <= 0 && value >= -1e6,
            _ => Temperature(series) && Math.Abs(value) <= 1e6
        });

    internal bool HasVisibleValues(EngineTrendSeries series) =>
        _points.Any(point => Drawable(series, Value(point, series)));

    // Renderer and test share this exact split: no line may bridge absent
    // channel values, invalid numbers or a gap in accepted model history.
    private List<List<SeriesPoint>> SplitSeries(EngineTrendSeries series)
    {
        var runs = new List<List<SeriesPoint>>();
        List<SeriesPoint>? run = null;
        foreach (var point in _points)
        {
            var value = Value(point, series);
            if (!Drawable(series, value)) { run = null; continue; }
            double gap = run is { Count: > 0 } ? point.ModelTimeSeconds - run[^1].Time : 0;
            if (run == null || gap <= 0 || gap > 0.5)
            {
                run = new List<SeriesPoint>();
                runs.Add(run);
            }
            run.Add(new SeriesPoint(point.ModelTimeSeconds, value!.Value));
        }
        return runs;
    }

    internal int VisibleRunCount(EngineTrendSeries series) => SplitSeries(series).Count;

    protected override void OnRender(DrawingContext dc)
    {
        base.OnRender(dc);
        double w = ActualWidth, h = ActualHeight;
        if (w <= 0 || h <= 0) return;
        var bg = new SolidColorBrush(Color.FromRgb(11, 15, 20));
        dc.DrawRoundedRectangle(bg, null, new Rect(0, 0, w, h), 8, 8);
        if (w < 160 || h < 90) return;

        const double left = 53, right = 58, top = 20, bottom = 28;
        double pw = w - left - right, ph = h - top - bottom;
        var rpmBrush = new SolidColorBrush(Color.FromRgb(85, 194, 216));
        var coolantBrush = new SolidColorBrush(Color.FromRgb(246, 190, 101));
        var metalBrush = new SolidColorBrush(Color.FromRgb(255, 133, 149));
        var radiatorBrush = new SolidColorBrush(Color.FromRgb(143, 191, 255));
        var thermostatBrush = new SolidColorBrush(Color.FromRgb(196, 181, 253));
        var pressureBrush = new SolidColorBrush(Color.FromRgb(82, 210, 158));
        var gridPen = new Pen(new SolidColorBrush(Color.FromRgb(56, 71, 84)), 1);
        var muted = new SolidColorBrush(Color.FromRgb(169, 184, 199));
        double dpi = VisualTreeHelper.GetDpi(this).PixelsPerDip;
        FormattedText Label(string text, Brush color) => new(text, CultureInfo.CurrentCulture,
            System.Windows.FlowDirection.LeftToRight, new Typeface("Consolas"), 10, color, dpi);
        if (_points.Count < 2 || VisibleDrawableCount == 0)
        {
            string message = _points.Count == 0 ? "Нет кадров MODEL" :
                VisibleDrawableCount == 0 ? "Нет значений выбранного ряда" : "Ожидание следующего кадра";
            var label = Label(message, muted);
            dc.DrawText(label, new Point(Math.Max(2, (w - label.Width) / 2), (h - label.Height) / 2));
            return;
        }

        double start = _points[0].ModelTimeSeconds;
        double duration = Math.Max(0.001, _points[^1].ModelTimeSeconds - start);
        var selected = SelectedSeries();
        bool showRpm = selected.Contains(EngineTrendSeries.Rpm);
        bool showTemperature = selected.Any(Temperature);
        bool showPercent = selected.Contains(EngineTrendSeries.Thermostat) || selected.Contains(EngineTrendSeries.AppliedTps);
        bool showPressure = selected.Contains(EngineTrendSeries.IntakePressure);
        bool showFlow = selected.Any(IntakeFlow);
        double maxRpm = Math.Max(7000, _points.Where(p => Drawable(EngineTrendSeries.Rpm, p.Rpm)).Select(p => p.Rpm).DefaultIfEmpty(7000).Max());
        double minTemp = -20, maxTemp = 120;
        double maxPressure = 110, minFlow = -5, maxFlow = 5;
        foreach (var point in _points)
            foreach (var series in selected)
            {
                var value = Value(point, series);
                if (Temperature(series) && Drawable(series, value))
                {
                    minTemp = Math.Min(minTemp, value!.Value);
                    maxTemp = Math.Max(maxTemp, value.Value);
                }
                else if (series == EngineTrendSeries.IntakePressure && Drawable(series, value))
                    maxPressure = Math.Max(maxPressure, value!.Value);
                else if (IntakeFlow(series) && Drawable(series, value))
                {
                    minFlow = Math.Min(minFlow, value!.Value);
                    maxFlow = Math.Max(maxFlow, value.Value);
                }
            }
        // All thermal nodes share °C; thermostat, pressure and signed flow each
        // have their own scale. Flow includes zero and keeps vent negative.
        for (int i = 0; i <= 4; i++)
        {
            double fraction = i / 4.0, y = top + ph * (1 - fraction);
            dc.DrawLine(gridPen, new Point(left, y), new Point(w - right, y));
            var rpm = Label($"{fraction * maxRpm:0}", rpmBrush);
            if (showRpm) dc.DrawText(rpm, new Point(left - rpm.Width - 7, y - rpm.Height / 2));
            if (showTemperature || showPercent || showPressure || showFlow)
            {
                var axis = showPercent ? Label($"{100 * fraction:0}%", selected.Contains(EngineTrendSeries.AppliedTps) ? rpmBrush : thermostatBrush) :
                    showPressure ? Label($"{fraction * maxPressure:0.#} кПа", pressureBrush) :
                    showFlow ? Label($"{minFlow + fraction * (maxFlow-minFlow):0.#} г/с", muted) :
                    Label($"{minTemp + fraction * (maxTemp-minTemp):0}°C", muted);
                dc.DrawText(axis, new Point(w - right + 7, y - axis.Height / 2));
            }
            double x = left + pw * fraction;
            dc.DrawLine(gridPen, new Point(x, top), new Point(x, h - bottom));
            var time = Label($"{start + fraction * duration:0.0} с", muted);
            dc.DrawText(time, new Point(x - time.Width / 2, h - bottom + 7));
        }

        Brush BrushFor(EngineTrendSeries series) => series switch
        {
            EngineTrendSeries.Rpm => rpmBrush,
            EngineTrendSeries.Coolant => coolantBrush,
            EngineTrendSeries.Metal => metalBrush,
            EngineTrendSeries.Radiator => radiatorBrush,
            EngineTrendSeries.IntakePressure or EngineTrendSeries.IntakeTemperature => pressureBrush,
            EngineTrendSeries.AppliedTps => rpmBrush,
            EngineTrendSeries.IntakeFresh => rpmBrush,
            EngineTrendSeries.IntakeCylinder => thermostatBrush,
            EngineTrendSeries.IntakeVent => metalBrush,
            _ => thermostatBrush
        };
        Point Position(SeriesPoint point, double min, double max) =>
            new(left + pw * (point.Time - start) / duration,
                top + ph * (1 - Math.Clamp((point.Value - min) / (max - min), 0, 1)));

        foreach (var series in selected)
        {
            (double min, double max) = series switch
            {
                EngineTrendSeries.Rpm => (0, maxRpm),
                EngineTrendSeries.Thermostat or EngineTrendSeries.AppliedTps => (0, 100),
                EngineTrendSeries.IntakePressure => (0, maxPressure),
                _ when IntakeFlow(series) => (minFlow, maxFlow),
                _ => (minTemp, maxTemp)
            };
            var brush = BrushFor(series);
            var pen = new Pen(brush, 2) { DashStyle = series switch
            {
                EngineTrendSeries.Metal or EngineTrendSeries.IntakeCylinder or EngineTrendSeries.IntakeTemperature => DashStyles.Dash,
                EngineTrendSeries.Radiator or EngineTrendSeries.IntakeVent => DashStyles.DashDot,
                _ => DashStyles.Solid
            }};
            foreach (var run in SplitSeries(series))
            {
                var first = Position(run[0], min, max);
                if (run.Count == 1)
                {
                    // A discrete accepted point is actual local data, not an
                    // interpolated link over the missing interval.
                    dc.DrawEllipse(brush, null, first, 2.2, 2.2);
                    continue;
                }
                var geometry = new StreamGeometry();
                using (var ctx = geometry.Open())
                {
                    ctx.BeginFigure(first, false, false);
                    for (int i = 1; i < run.Count; i++) ctx.LineTo(Position(run[i], min, max), true, false);
                }
                dc.DrawGeometry(null, pen, geometry);
            }
        }
    }
}
