using System;
using System.Globalization;
using System.Windows;
using System.Windows.Input;
using System.Windows.Media;
using MotronicStudio.Wpf.Models;

namespace MotronicStudio.Wpf.Controls;

public sealed class Curve2DControl : FrameworkElement
{
    private CalibrationMap? _map;
    private int _row;
    private int _activeCol;
    private int _hoverCol = -1;
    private int _dragIdx = -1;
    private bool _plotReady;
    private CurveAxisLayout? _axisLayout;
    private ModelMapTrailView? _localReadOnlyView;
    private double _vMin, _vMax;
    private const double PadL = 44, PadR = 16, PadT = 32, PadB = 26;

    public event Action<int, int, double>? PointChanged;
    public event Action? DragStarted;

    public Curve2DControl()
    {
        ClipToBounds = true;
        Cursor = Cursors.Cross;
    }

    public void ClearState()
    {
        _map = null;
        _localReadOnlyView = null;
        _hoverCol = _dragIdx = -1;
        _plotReady = false;
        _axisLayout = null;
        if (IsMouseCaptured) ReleaseMouseCapture();
        InvalidateVisual();
    }

    public void UpdateState(CalibrationMap map, int row, int activeCol)
    {
        _localReadOnlyView = null;
        int nextRow = map.Rows == 0 ? 0 : Math.Clamp(row, 0, map.Rows - 1);
        if (!ReferenceEquals(_map, map) || _row != nextRow)
        {
            _hoverCol = -1;
            _dragIdx = -1;
            _plotReady = false;
            _axisLayout = null;
            if (IsMouseCaptured) ReleaseMouseCapture();
        }
        _map = map;
        _row = nextRow;
        _activeCol = map.Cols == 0 ? 0 : Math.Clamp(activeCol, 0, map.Cols - 1);
        InvalidateVisual();
    }

    internal void UpdateLocalModelState(CalibrationMap snapshot, ModelMapTrailView view)
    {
        if (view.Head is not ModelMapPoint head) { ClearState(); return; }
        UpdateState(snapshot, head.Row, head.Col);
        _localReadOnlyView = view;
        InvalidateVisual();
    }

    protected override void OnRender(DrawingContext dc)
    {
        base.OnRender(dc);
        _plotReady = false;
        _axisLayout = null;
        double w = ActualWidth, h = ActualHeight;
        dc.DrawRectangle(new SolidColorBrush(Color.FromRgb(11, 15, 20)), null, new Rect(0, 0, w, h));
        if (_map == null || w < 100 || h < 80) return;

        double pw = w - PadL - PadR, ph = h - PadT - PadB;
        int cols = _map.Cols;
        if (_map.Rows < 1 || cols < 1 ||
            _map.Stock.GetLength(0) != _map.Rows || _map.Stock.GetLength(1) != cols ||
            !double.IsFinite(_map.Step)) return;

        double min = double.MaxValue, max = double.MinValue;
        for (int c = 0; c < cols; c++)
        {
            if (!double.IsFinite(_map.Values[_row, c]) || !double.IsFinite(_map.Stock[_row, c])) return;
            min = Math.Min(min, Math.Min(_map.Values[_row, c], _map.Stock[_row, c]));
            max = Math.Max(max, Math.Max(_map.Values[_row, c], _map.Stock[_row, c]));
        }
        double pad = Math.Max(0.001, Math.Max(_map.Step * 2, (max - min) * 0.18));
        _vMin = min - pad;
        _vMax = max + pad;
        _plotReady = double.IsFinite(_vMin) && double.IsFinite(_vMax) && _vMax > _vMin;
        if (!_plotReady) return;

        // Geometry, ticks and the pointer use one immutable presentation layout.
        var axisLayout = CurveAxisLayout.Create(_map.XAxis, cols, _map.XAxisLabelsComplete);
        _axisLayout = axisLayout;
        double XAt(int i) => PadL + axisLayout.FractionAt(i) * pw;
        double YAt(double v) => PadT + (1.0 - (v - _vMin) / Math.Max(0.001, _vMax - _vMin)) * ph;

        var gridPen = new Pen(new SolidColorBrush(Color.FromRgb(30, 39, 51)), 1);
        var labelBrush = new SolidColorBrush(Color.FromRgb(139, 152, 168));
        var mono = new Typeface("Consolas");
        double dpi = VisualTreeHelper.GetDpi(this).PixelsPerDip;

        int decimals = Math.Clamp(_map.Decimals, 0, 12);
        for (int i = 0; i <= 4; i++)
        {
            double y = PadT + (i / 4.0) * ph;
            dc.DrawLine(gridPen, new Point(PadL, y), new Point(PadL + pw, y));
            double val = _vMax - (i / 4.0) * (_vMax - _vMin);
            dc.DrawText(new FormattedText(val.ToString($"F{decimals}", CultureInfo.InvariantCulture),
                CultureInfo.InvariantCulture, FlowDirection.LeftToRight, mono, 10, labelBrush, dpi), new Point(4, y - 6));
        }
        // Actual rendered spacing, not number of columns, determines label collisions.
        // The inspector remains available at each point even when its tick is omitted.
        double lastRight = double.NegativeInfinity;
        for (int i = 0; i < cols; i++)
        {
            var tick = new FormattedText(axisLayout.LabelAt(i),
                CultureInfo.InvariantCulture, FlowDirection.LeftToRight, mono, 10, labelBrush, dpi)
                { MaxTextWidth = Math.Max(1, w - 6), Trimming = TextTrimming.CharacterEllipsis };
            double left = Math.Clamp(XAt(i) - tick.Width / 2, 0, Math.Max(0, w - tick.Width));
            if (left < lastRight + 5) continue;
            dc.DrawText(tick, new Point(left, h - 18));
            lastRight = left + tick.Width;
        }
        string unit = string.IsNullOrWhiteSpace(_map.Unit) ? "" : $" · {_map.ValueUnitCaption}";
        string axisCaption = axisLayout.UsesCatalogValues ? _map.XAxisCaption : $"индексы · {axisLayout.FallbackReason}";
        string valueCaption = string.IsNullOrWhiteSpace(_map.Unit) ? "" : $" · значения: {_map.ValueUnitCaption}";
        var axis = new FormattedText($"X: {axisCaption}{valueCaption}", CultureInfo.CurrentCulture, FlowDirection.LeftToRight,
            mono, 10, labelBrush, dpi) { MaxTextWidth = Math.Max(1, pw), Trimming = TextTrimming.CharacterEllipsis };
        dc.DrawText(axis, new Point(PadL, 1));

        // Read-only crosshair and inspector. Neither hover nor its textual delta changes a map.
        int inspect = _hoverCol >= 0 && _hoverCol < cols ? _hoverCol : _activeCol;
        string axisLabel = axisLayout.LabelAt(inspect);
        double current = _map.Values[_row, inspect];
        double stock = _map.Stock[_row, inspect];
        string F(double value) => value.ToString($"F{decimals}", CultureInfo.InvariantCulture);
        string hint = $"{(_localReadOnlyView != null ? "PLANT_ONLY · текущая клетка" : _hoverCol >= 0 ? "Курсор" : "Выбор")} · {(axisLayout.UsesCatalogValues ? "X" : "ячейка")} {axisLabel} · {F(current)}{unit} · исходное {F(stock)} · Δ {F(current - stock)}";
        var inspector = new FormattedText(hint, CultureInfo.CurrentCulture, FlowDirection.LeftToRight,
            mono, 10, new SolidColorBrush(Color.FromRgb(230, 237, 243)), dpi)
            { MaxTextWidth = Math.Max(1, pw), Trimming = TextTrimming.CharacterEllipsis };
        dc.DrawText(inspector, new Point(PadL, 15));
        if (_hoverCol >= 0 && _hoverCol < cols)
        {
            var crossPen = new Pen(new SolidColorBrush(Color.FromArgb(160, 184, 199, 216)), 1)
                { DashStyle = DashStyles.Dot };
            dc.DrawLine(crossPen, new Point(XAt(_hoverCol), PadT), new Point(XAt(_hoverCol), PadT + ph));
        }

        // Stock dashed line
        var stockPen = new Pen(new SolidColorBrush(Color.FromArgb(165, 148, 163, 184)), 1.5)
        {
            DashStyle = DashStyles.Dash
        };
        for (int c = 0; c < cols - 1; c++)
            dc.DrawLine(stockPen, new Point(XAt(c), YAt(_map.Stock[_row, c])), new Point(XAt(c + 1), YAt(_map.Stock[_row, c + 1])));

        // Current curve; user selection is an amber ring, not model telemetry.
        var linePen = new Pen(new SolidColorBrush(Color.FromRgb(148, 196, 246)), 2.0);
        for (int c = 0; c < cols - 1; c++)
            dc.DrawLine(linePen, new Point(XAt(c), YAt(_map.Values[_row, c])), new Point(XAt(c + 1), YAt(_map.Values[_row, c + 1])));

        if (_localReadOnlyView is { } local)
        {
            // A 2D slice shows only history actually observed on its current row.
            bool Valid(ModelMapPoint p) => p.Row == _row && p.Col >= 0 && p.Col < cols;
            foreach (var segment in local.Segments)
            {
                if (!Valid(segment.From) || !Valid(segment.To)) continue;
                var pen = new Pen(new SolidColorBrush(Color.FromArgb((byte)(35 + 200 * segment.Opacity), 255, 128, 90)),
                    1.4 + segment.Opacity) { StartLineCap = PenLineCap.Round, EndLineCap = PenLineCap.Round };
                dc.DrawLine(pen, new Point(XAt(segment.From.Col), YAt(_map.Values[_row, segment.From.Col])),
                    new Point(XAt(segment.To.Col), YAt(_map.Values[_row, segment.To.Col])));
            }
        }

        // Points
        var stroke = new Pen(new SolidColorBrush(Color.FromRgb(11, 15, 20)), 1.2);
        for (int c = 0; c < cols; c++)
        {
            bool act = c == _activeCol;
            bool mod = Math.Abs(_map.Values[_row, c] - _map.Stock[_row, c]) > 1e-4;
            var fill = mod ? Color.FromRgb(251, 191, 36) : Color.FromRgb(230, 237, 243);
            var point = new Point(XAt(c), YAt(_map.Values[_row, c]));
            dc.DrawEllipse(new SolidColorBrush(fill), stroke, point, 3.5, 3.5);
            if (act && _localReadOnlyView == null)
                dc.DrawEllipse(null, new Pen(new SolidColorBrush(Color.FromRgb(245, 158, 11)), 2), point, 7, 7);
        }
        if (_localReadOnlyView is { } model)
        {
            foreach (var visit in model.Visits)
                if (visit.Row == _row && visit.Col >= 0 && visit.Col < cols)
                    dc.DrawEllipse(new SolidColorBrush(Color.FromArgb((byte)(150 * visit.Opacity), 56, 189, 248)), null,
                        new Point(XAt(visit.Col), YAt(_map.Values[_row, visit.Col])), 5, 5);
            if (model.Head is ModelMapPoint head && head.Row == _row && head.Col >= 0 && head.Col < cols)
                dc.DrawEllipse(new SolidColorBrush(Color.FromRgb(255, 223, 82)), stroke,
                    new Point(XAt(head.Col), YAt(_map.Values[_row, head.Col])), 5.5, 5.5);
        }
    }

    // The hover inspector only exists inside the rendered chart area.
    private int ColumnAt(Point p)
    {
        if (!_plotReady || _map == null || _axisLayout == null || _map.Cols < 1 ||
            p.X < PadL || p.X > ActualWidth - PadR || p.Y < PadT || p.Y > ActualHeight - PadB)
            return -1;
        double pw = Math.Max(1, ActualWidth - PadL - PadR);
        return _axisLayout.Nearest(Math.Clamp((p.X - PadL) / pw, 0, 1));
    }

    protected override void OnMouseLeftButtonDown(MouseButtonEventArgs e)
    {
        base.OnMouseLeftButtonDown(e);
        if (_localReadOnlyView != null) return;
        var p = e.GetPosition(this);
        int col = ColumnAt(p);
        // Do not start the existing drag on axes, labels, or an unavailable chart.
        if (col < 0 || !CaptureMouse()) return;
        _dragIdx = col;
        DragStarted?.Invoke();
        ApplyDrag(p.Y);
    }

    protected override void OnMouseMove(MouseEventArgs e)
    {
        base.OnMouseMove(e);
        if (_localReadOnlyView != null) return;
        var p = e.GetPosition(this);
        if (_dragIdx >= 0 && e.LeftButton == MouseButtonState.Pressed)
            ApplyDrag(p.Y);
        else
        {
            int col = ColumnAt(p);
            if (col == _hoverCol) return;
            _hoverCol = col;
            InvalidateVisual();
        }
    }

    protected override void OnMouseLeftButtonUp(MouseButtonEventArgs e)
    {
        base.OnMouseLeftButtonUp(e);
        _dragIdx = -1;
        if (IsMouseCaptured) ReleaseMouseCapture();
    }

    protected override void OnMouseLeave(MouseEventArgs e)
    {
        base.OnMouseLeave(e);
        _hoverCol = -1;
        InvalidateVisual();
    }

    protected override void OnLostMouseCapture(MouseEventArgs e)
    {
        base.OnLostMouseCapture(e);
        _dragIdx = -1;
    }

    private void ApplyDrag(double y)
    {
        if (_localReadOnlyView != null || _map == null || _dragIdx < 0) return;
        double ph = Math.Max(1, ActualHeight - PadT - PadB);
        double t = Math.Clamp(1.0 - (y - PadT) / ph, 0, 1);
        double val = Math.Clamp(_vMin + t * (_vMax - _vMin), _map.Min, _map.Max);
        PointChanged?.Invoke(_row, _dragIdx, Math.Round(val, _map.Decimals));
    }
}
