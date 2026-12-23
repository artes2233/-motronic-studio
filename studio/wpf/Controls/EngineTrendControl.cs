using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Windows;
using System.Windows.Media;
using MotronicStudio.Wpf.Models;

namespace MotronicStudio.Wpf.Controls;

internal enum EngineTrendMode { Both, Rpm, Coolant }
internal enum EngineTrendWindow { Available, Seconds10, Seconds20 }

// Draws only the already available local-model history supplied by MainWindow.
// View selection never reads another source or acquires/advances new frames.
public sealed class EngineTrendControl : FrameworkElement
{
    internal const int MaxHistoryPoints = 240;
    private IReadOnlyList<EngineTrendPoint> _available = Array.Empty<EngineTrendPoint>();
    private IReadOnlyList<EngineTrendPoint> _points = Array.Empty<EngineTrendPoint>();
    internal EngineTrendMode ViewMode { get; private set; }
    internal EngineTrendWindow ViewWindow { get; private set; }
    internal int AvailablePointCount => _available.Count;
    internal int VisiblePointCount => _points.Count;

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
            _ => null
        };
        // Cut only on existing timestamps; never interpolate across the cutoff.
        _points = seconds is double length && _available.Count > 0
            ? _available.Where(p => p.ModelTimeSeconds >= _available[^1].ModelTimeSeconds - length).ToArray()
            : _available;
        InvalidateVisual();
    }

    protected override void OnRender(DrawingContext dc)
    {
        base.OnRender(dc);
        double w = ActualWidth, h = ActualHeight;
        if (w <= 0 || h <= 0) return;
        var bg = new SolidColorBrush(Color.FromRgb(20, 35, 31));
        dc.DrawRoundedRectangle(bg, null, new Rect(0, 0, w, h), 8, 8);
        if (w < 160 || h < 90) return;

        const double left = 53, right = 51, top = 20, bottom = 28;
        double pw = w - left - right, ph = h - top - bottom;
        var rpmBrush = new SolidColorBrush(Color.FromRgb(104, 222, 196));
        var coolantBrush = new SolidColorBrush(Color.FromRgb(246, 190, 101));
        var gridPen = new Pen(new SolidColorBrush(Color.FromRgb(53, 74, 67)), 1);
        var muted = new SolidColorBrush(Color.FromRgb(184, 201, 193));
        double dpi = VisualTreeHelper.GetDpi(this).PixelsPerDip;
        FormattedText Label(string text, Brush color) => new(text, CultureInfo.CurrentCulture,
            System.Windows.FlowDirection.LeftToRight, new Typeface("Consolas"), 10, color, dpi);
        if (_points.Count < 2)
        {
            var label = Label(_points.Count == 0 ? "Нет кадров MODEL" : "Ожидание следующего кадра", muted);
            dc.DrawText(label, new Point((w - label.Width) / 2, (h - label.Height) / 2));
            return;
        }
        double start = _points[0].ModelTimeSeconds;
        double Elapsed(EngineTrendPoint p) => Math.Max(0, p.ModelTimeSeconds - start);
        double duration = Math.Max(0.001, _points.Max(Elapsed));
        bool showRpm = ViewMode is EngineTrendMode.Both or EngineTrendMode.Rpm;
        bool showCoolant = ViewMode is EngineTrendMode.Both or EngineTrendMode.Coolant;
        // Finite plotting bound is a numeric display guard, not a calibration limit.
        static bool RpmDrawable(double n) => double.IsFinite(n) && n >= 0 && n <= 1e6;
        static bool CoolantDrawable(double n) => double.IsFinite(n) && Math.Abs(n) <= 1e6;
        double maxRpm = Math.Max(7000, _points.Where(p => RpmDrawable(p.Rpm)).Select(p => p.Rpm).DefaultIfEmpty(7000).Max());
        double minCoolant = Math.Min(-20, _points.Where(p => CoolantDrawable(p.CoolantC)).Select(p => p.CoolantC).DefaultIfEmpty(-20).Min());
        double maxCoolant = Math.Max(120, _points.Where(p => CoolantDrawable(p.CoolantC)).Select(p => p.CoolantC).DefaultIfEmpty(120).Max());
        for (int i = 0; i <= 4; i++)
        {
            double fraction = i / 4.0, y = top + ph * (1 - fraction);
            dc.DrawLine(gridPen, new Point(left, y), new Point(w - right, y));
            var a = Label($"{fraction * maxRpm:0}", rpmBrush);
            var b = Label($"{minCoolant + fraction * (maxCoolant-minCoolant):0}°", coolantBrush);
            if (showRpm) dc.DrawText(a, new Point(left - a.Width - 7, y - a.Height / 2));
            if (showCoolant) dc.DrawText(b, new Point(w - right + 7, y - b.Height / 2));

            double x = left + pw * fraction;
            dc.DrawLine(gridPen, new Point(x, top), new Point(x, h - bottom));
            var time = Label($"{start + fraction * duration:0.0}с", muted);
            dc.DrawText(time, new Point(x - time.Width / 2, h - bottom + 7));
        }
        void Draw(Func<EngineTrendPoint,double> select, Func<double,bool> drawable, double min, double max, Brush brush)
        {
            var geometry = new StreamGeometry();
            using (var ctx = geometry.Open())
            {
                bool open = false;
                for (int i = 0; i < _points.Count; i++)
                {
                    double value = select(_points[i]);
                    if (!double.IsFinite(value) || !drawable(value)) { open = false; continue; }
                    double gap = i > 0 ? _points[i].ModelTimeSeconds - _points[i-1].ModelTimeSeconds : 0;
                    var xy = new Point(left + pw * Elapsed(_points[i]) / duration,
                        top + ph * (1 - Math.Clamp((value-min)/(max-min), 0, 1)));
                    if (!open || gap <= 0 || gap > 0.5) ctx.BeginFigure(xy, false, false);
                    else ctx.LineTo(xy, true, false);
                    open = true;
                }
            }
            dc.DrawGeometry(null, new Pen(brush, 2), geometry);
        }
        if (showRpm) Draw(p => p.Rpm, RpmDrawable, 0, maxRpm, rpmBrush);
        if (showCoolant) Draw(p => p.CoolantC, CoolantDrawable, minCoolant, maxCoolant, coolantBrush);
    }
}
