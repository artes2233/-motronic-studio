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
    private DateTime? _cursorTimestamp;
    private DateTime? _rangeA, _rangeB;
    private DateTime? _pointerAnchor;
    private double _pointerStartX;
    private bool _selectingRange;
    public event Action<int>? CursorChanged;
    internal event Action? AnalysisChanged;

    internal int FrameCount => _frames.Count;
    internal DateTime? TimeOrigin => _frames.Count == 0 ? null : _frames[0].TimestampUtc;
    internal bool HasInterval => _rangeA.HasValue && _rangeB.HasValue;
    internal int ActiveCursorIndex => _frames.Count == 0 ? -1 :
        _cursorIndex >= 0 && _cursorIndex < _frames.Count ? _cursorIndex : _frames.Count - 1;
    internal bool TryGetCursor(out TelemetryFrame frame)
    {
        int idx = ActiveCursorIndex;
        if (idx >= 0) { frame = _frames[idx]; return true; }
        frame = default!;
        return false;
    }

    internal LogIntervalSummary AnalyzeModelA() =>
        LogIntervalStatistics.Calculate(_frames, _rangeA, _rangeB);

    internal void ShowWholeInterval()
    {
        _rangeA = _rangeB = null;
        NotifyAnalysis();
    }

    internal void MoveCursor(int offset)
    {
        if (ActiveCursorIndex < 0) return;
        SetCursor(Math.Clamp(ActiveCursorIndex + offset, 0, _frames.Count - 1));
        NotifyAnalysis();
    }

    internal void SetIntervalBoundary(bool start)
    {
        int idx = ActiveCursorIndex;
        if (idx < 0) return;
        DateTime timestamp = _frames[idx].TimestampUtc;
        if (start)
        {
            _rangeA = timestamp;
            _rangeB ??= _frames[^1].TimestampUtc;
            if (_rangeB.Value < timestamp) _rangeB = timestamp;
        }
        else
        {
            _rangeB = timestamp;
            _rangeA ??= _frames[0].TimestampUtc;
            if (_rangeA.Value > timestamp) _rangeA = timestamp;
        }
        NotifyAnalysis();
    }

    private void NotifyAnalysis()
    {
        InvalidateVisual();
        AnalysisChanged?.Invoke();
    }

    private void SetCursor(int idx)
    {
        if (idx < 0 || idx >= _frames.Count) return;
        _cursorIndex = idx;
        _cursorTimestamp = _frames[idx].TimestampUtc;
        CursorChanged?.Invoke(idx);
    }

    public LogViewerControl()
    {
        ClipToBounds = true;
        Cursor = Cursors.Cross;
    }

    public void UpdateFrames(IReadOnlyList<TelemetryFrame> frames, int cursorIndex = -1, IReadOnlyList<TelemetryFrame>? compareFrames = null)
    {
        _frames = frames;
        if (compareFrames != null) _compareFrames = compareFrames;
        if (cursorIndex >= 0 && cursorIndex < _frames.Count) SetCursor(cursorIndex);
        else if (_cursorTimestamp.HasValue)
        {
            // The rolling view discards its oldest samples. Do not silently move
            // a pinned cursor onto a different sample when its original frame vanishes.
            int found = -1;
            for (int i = 0; i < _frames.Count; i++)
                if (_frames[i].TimestampUtc == _cursorTimestamp.Value) { found = i; break; }
            if (found >= 0) SetCursor(found);
            else
            {
                _cursorIndex = -1;
                _cursorTimestamp = null;
                CursorChanged?.Invoke(-1);
            }
        }
        else _cursorIndex = -1;
        NotifyAnalysis();
    }

    public void ResetCursor()
    {
        _cursorIndex = -1;
        _cursorTimestamp = null;
        _rangeA = _rangeB = _pointerAnchor = null;
        _selectingRange = false;
        if (IsMouseCaptured) ReleaseMouseCapture();
        NotifyAnalysis();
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
        if ((_frames.Count == 0 && _compareFrames.Count == 0) || w < 100 || h < 80) return;

        const double padL = 40, padR = 14, padT = 16, padB = 22;
        double pw = w - padL - padR, ph = h - padT - padB;
        double duration = SharedDuration();
        if (HasInterval && TimeOrigin.HasValue && _frames.Count > 0)
        {
            DateTime a = _rangeA!.Value, b = _rangeB!.Value;
            DateTime from = a <= b ? a : b, to = a <= b ? b : a;
            DateTime first = TimeOrigin.Value, last = _frames[^1].TimestampUtc;
            if (last >= first && from <= last && to >= first)
            {
                double x1 = padL + Math.Clamp((from - first).TotalSeconds / duration, 0, 1) * pw;
                double x2 = padL + Math.Clamp((to - first).TotalSeconds / duration, 0, 1) * pw;
                double lastX = padL + Math.Clamp((last - first).TotalSeconds / duration, 0, 1) * pw;
                x1 = Math.Min(x1, lastX); x2 = Math.Min(x2, lastX);
                double width = Math.Min(Math.Max(1, x2 - x1), w - padR - x1);
                if (width > 0) dc.DrawRectangle(new SolidColorBrush(Color.FromArgb(42, 56, 189, 248)), null, new Rect(x1, padT, width, ph));
            }
        }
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

    private int PointerIndex(double x)
    {
        if (_frames.Count == 0) return -1;
        double requested = Math.Clamp((x - 40) / Math.Max(1, ActualWidth - 54), 0, 1) * SharedDuration();
        int idx = 0;
        double best = double.MaxValue;
        for (int i = 0; i < _frames.Count; i++)
        {
            double delta = Math.Abs(Elapsed(_frames, i) - requested);
            if (delta < best) { best = delta; idx = i; }
        }
        return idx;
    }

    protected override void OnMouseLeftButtonDown(MouseButtonEventArgs e)
    {
        base.OnMouseLeftButtonDown(e);
        int idx = PointerIndex(e.GetPosition(this).X);
        if (idx < 0) return;
        SetCursor(idx);
        _pointerStartX = e.GetPosition(this).X;
        _selectingRange = false;
        if (CaptureMouse() && IsMouseCaptured)
            _pointerAnchor = _frames[idx].TimestampUtc;
        else _pointerAnchor = null;
        e.Handled = true;
        NotifyAnalysis();
    }

    private void UpdatePointerRange(double x)
    {
        if (!_pointerAnchor.HasValue || _frames.Count == 0) return;
        if (!_selectingRange && Math.Abs(x - _pointerStartX) < SystemParameters.MinimumHorizontalDragDistance) return;
        _selectingRange = true;
        int idx = PointerIndex(x);
        if (idx < 0) return;
        _rangeA = _pointerAnchor;
        _rangeB = _frames[idx].TimestampUtc;
        SetCursor(idx);
        NotifyAnalysis();
    }

    protected override void OnMouseMove(MouseEventArgs e)
    {
        base.OnMouseMove(e);
        if (IsMouseCaptured && e.LeftButton == MouseButtonState.Pressed)
            UpdatePointerRange(e.GetPosition(this).X);
    }

    protected override void OnMouseLeftButtonUp(MouseButtonEventArgs e)
    {
        base.OnMouseLeftButtonUp(e);
        if (!_pointerAnchor.HasValue) return;
        UpdatePointerRange(e.GetPosition(this).X);
        _pointerAnchor = null;
        _selectingRange = false;
        if (IsMouseCaptured) ReleaseMouseCapture();
        e.Handled = true;
    }

    protected override void OnLostMouseCapture(MouseEventArgs e)
    {
        base.OnLostMouseCapture(e);
        _pointerAnchor = null;
        _selectingRange = false;
    }
}
