using System;
using System.Collections.Generic;
using System.Windows;
using System.Windows.Input;
using System.Windows.Media;
using MotronicStudio.Wpf.Models;

namespace MotronicStudio.Wpf.Controls;

public sealed class LogViewerControl : FrameworkElement
{
    private IReadOnlyList<TelemetryFrame> _frames = Array.Empty<TelemetryFrame>();
    private IReadOnlyList<TelemetryFrame> _compareFrames = Array.Empty<TelemetryFrame>();
    private int _cursorIndex = -1;
    public event Action<int>? CursorChanged;

    public LogViewerControl()
    {
        ClipToBounds = true;
        Cursor = Cursors.Cross;
    }

    public void UpdateFrames(IReadOnlyList<TelemetryFrame> frames, int cursorIndex = -1, IReadOnlyList<TelemetryFrame>? compareFrames = null)
    {
        _frames = frames;
        if (compareFrames != null) _compareFrames = compareFrames;
        if (cursorIndex >= 0) _cursorIndex = cursorIndex;
        if (_cursorIndex >= _frames.Count) _cursorIndex = -1;
        InvalidateVisual();
    }

    public void ResetCursor()
    {
        _cursorIndex = -1;
        InvalidateVisual();
    }

    private static double Elapsed(IReadOnlyList<TelemetryFrame> data, int i) =>
        Math.Max(0, (data[i].TimestampUtc - data[0].TimestampUtc).TotalSeconds);

    private double SharedDuration() => Math.Max(0.001, Math.Max(
        _frames.Count > 0 ? Elapsed(_frames, _frames.Count - 1) : 0,
        _compareFrames.Count > 0 ? Elapsed(_compareFrames, _compareFrames.Count - 1) : 0));

    public void ClearCompare()
    {
        _compareFrames = Array.Empty<TelemetryFrame>();
        InvalidateVisual();
    }

    protected override void OnRender(DrawingContext dc)
    {
        base.OnRender(dc);
        double w = ActualWidth, h = ActualHeight;
        dc.DrawRectangle(new SolidColorBrush(Color.FromRgb(11, 15, 20)), null, new Rect(0, 0, w, h));
        if ((_frames.Count < 2 && _compareFrames.Count < 2) || w < 100 || h < 80) return;

        const double padL = 40, padR = 14, padT = 16, padB = 22;
        double pw = w - padL - padR, ph = h - padT - padB;
        double duration = SharedDuration();
        var gridPen = new Pen(new SolidColorBrush(Color.FromRgb(27, 36, 48)), 1);
        for (int i = 0; i <= 5; i++)
        {
            double y = padT + (i / 5.0) * ph;
            dc.DrawLine(gridPen, new Point(padL, y), new Point(w - padR, y));
        }

        void DrawSeries(IReadOnlyList<TelemetryFrame> data, Func<TelemetryFrame, double> sel, double min, double max, Color col, double thick, bool dashed = false)
        {
            if (data.Count < 2) return;
            var pen = new Pen(new SolidColorBrush(col), thick);
            if (dashed) pen.DashStyle = DashStyles.Dash;
            var geo = new StreamGeometry();
            using (var ctx = geo.Open())
            {
                bool open = false;
                for (int i = 0; i < data.Count; i++)
                {
                    double value = sel(data[i]);
                    if (!double.IsFinite(value)) { open = false; continue; }
                    double elapsed = Elapsed(data, i);
                    double x = padL + elapsed / duration * pw;
                    double y = padT + (1.0 - Math.Clamp((value - min) / (max - min), 0, 1)) * ph;
                    double gap = i > 0 ? (data[i].TimestampUtc - data[i - 1].TimestampUtc).TotalSeconds : 0;
                    // A stopped/model-paused stream is a real gap, not measured interpolation.
                    if (!open || gap <= 0 || gap > 0.5)
                        ctx.BeginFigure(new Point(x, y), false, false);
                    else ctx.LineTo(new Point(x, y), true, false);
                    open = true;
                }
            }
            dc.DrawGeometry(null, pen, geo);
        }

        // Run A (live/current)
        DrawSeries(_frames, f => f.Rpm, 600, 6600, Color.FromRgb(56, 189, 248), 2.0);
        DrawSeries(_frames, f => f.LoadMs, 0.5, 10.0, Color.FromRgb(245, 158, 11), 1.4);
        DrawSeries(_frames, f => f.TargetAfr, 11.0, 16.5, Color.FromRgb(148, 163, 184), 1.3, true);
        DrawSeries(_frames, f => f.Afr, 11.0, 16.5, Color.FromRgb(16, 185, 129), 2.0);
        DrawSeries(_frames, f => f.IgnDeg, 0, 45, Color.FromRgb(192, 132, 252), 1.3);

        // Run B overlay (A/B compare)
        if (_compareFrames.Count >= 2)
        {
            DrawSeries(_compareFrames, f => f.Rpm, 600, 6600, Color.FromArgb(145, 56, 189, 248), 1.4, true);
            DrawSeries(_compareFrames, f => f.Afr, 11.0, 16.5, Color.FromArgb(165, 251, 113, 133), 1.6, true);
        }

        // Both recordings use the same elapsed-time axis and have independent start times.
        for (int i = 0; i <= 4; i++)
        {
            double x = padL + pw * i / 4.0;
            var label = new FormattedText($"{duration * i / 4.0:F1}с",
                System.Globalization.CultureInfo.CurrentCulture, FlowDirection.LeftToRight,
                new Typeface("Consolas"), 10, Brushes.SlateGray, VisualTreeHelper.GetDpi(this).PixelsPerDip);
            dc.DrawText(label, new Point(Math.Clamp(x - label.Width / 2, 0, Math.Max(0, w - label.Width)), h - padB + 3));
        }
        if (_frames.Count > 0)
        {
            int idx = _cursorIndex >= 0 && _cursorIndex < _frames.Count ? _cursorIndex : _frames.Count - 1;
            double cx = padL + Elapsed(_frames, idx) / duration * pw;
            dc.DrawLine(new Pen(new SolidColorBrush(Color.FromArgb(140, 255, 255, 255)), 1), new Point(cx, padT), new Point(cx, padT + ph));
        }
    }

    protected override void OnMouseLeftButtonDown(MouseButtonEventArgs e)
    {
        base.OnMouseLeftButtonDown(e);
        if (_frames.Count < 2) return;
        double t = Math.Clamp((e.GetPosition(this).X - 40) / Math.Max(1, ActualWidth - 54), 0, 1);
        double requested = t * SharedDuration();
        _cursorIndex = 0;
        double best = double.MaxValue;
        for (int i = 0; i < _frames.Count; i++)
        {
            double delta = Math.Abs(Elapsed(_frames, i) - requested);
            if (delta < best) { best = delta; _cursorIndex = i; }
        }
        CursorChanged?.Invoke(_cursorIndex);
        InvalidateVisual();
    }
}
