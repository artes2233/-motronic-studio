using System;
using System.Collections.Generic;
using System.Globalization;
using System.Windows;
using System.Windows.Input;
using System.Windows.Media;
using MotronicStudio.Wpf.Models;

namespace MotronicStudio.Wpf.Controls;

public sealed class Surface3DControl : FrameworkElement
{
    private CalibrationMap? _map;
    private readonly ModelCellTrail _trail = new();
    private ModelMapTrailView? _localReadOnlyView;
    private int _selRow, _selCol, _traceRow, _traceCol;
    private double _yaw = -0.62, _pitch = 0.54, _zoom = 1.0;
    private bool _dragging;
    private bool _panning;
    private Point _lastPos;
    private Vector _pan;
    private bool _showStockWireframe = true;
    private string _traceStatus = "нет точки";
    private const string NavigationHint = "Левая кнопка: вращение · правая: панорама · колесо: масштаб";
    public bool ShowStockWireframe
    {
        get => _showStockWireframe;
        set
        {
            if (_showStockWireframe == value) return;
            _showStockWireframe = value;
            InvalidateVisual();
        }
    }

    public Surface3DControl()
    {
        ClipToBounds = true;
        Cursor = Cursors.SizeAll;
        ToolTip = NavigationHint;
    }

    public void ClearState()
    {
        _map = null;
        _localReadOnlyView = null;
        _traceRow = _traceCol = -1;
        _trail.Observe(this, 0, 0, -1, -1);
        _dragging = _panning = false;
        if (IsMouseCaptured) ReleaseMouseCapture();
        ToolTip = NavigationHint + "\nТрекинг: UNAVAILABLE · нет выбранной карты";
        InvalidateVisual();
    }

    public void UpdateState(CalibrationMap map, int selRow, int selCol, int traceRow, int traceCol,
        string traceStatus = "нет точки")
    {
        _map = map;
        _localReadOnlyView = null;
        _traceStatus = traceStatus;
        _selRow = selRow;
        _selCol = selCol;
        _traceRow = traceRow;
        _traceCol = traceCol;
        // The caller supplies model-cell indices, or invalid indices for absent input.
        _trail.Observe(map, map.Rows, map.Cols, traceRow, traceCol);
        // Invalidate the old tooltip immediately, including if the pane is currently hidden.
        ToolTip = NavigationHint + "\n" + SurfacePlotLayout.TraceLegend(_trail.Cells.Count, _traceStatus);
        InvalidateVisual();
    }

    // Used only by the standalone read-only model map window. Its history
    // arrives as already admitted cells from the same presentation scope.
    internal void UpdateLocalModelState(CalibrationMap snapshot, ModelMapTrailView view)
    {
        if (view.Head is not ModelMapPoint head) { ClearState(); return; }
        UpdateState(snapshot, -1, -1, head.Row, head.Col);
        _localReadOnlyView = view;
        ToolTip = NavigationHint + "\n" + CurrentTraceLegend();
        InvalidateVisual();
    }

    private string CurrentTraceLegend() => _localReadOnlyView is { } local
        ? $"PLANT_ONLY · текущая клетка · история: {local.Visits.Count}"
        : SurfacePlotLayout.TraceLegend(_trail.Cells.Count, _traceStatus);

    public void ResetOrbit()
    {
        _yaw = -0.62; _pitch = 0.54; _zoom = 1.0;
        _pan = new Vector();
        InvalidateVisual();
    }

    protected override void OnRender(DrawingContext dc)
    {
        base.OnRender(dc);
        double w = ActualWidth, h = ActualHeight;
        dc.DrawRectangle(new SolidColorBrush(Color.FromRgb(11, 15, 20)), null, new Rect(0, 0, w, h));
        if (_map == null || w < 100 || h < 80) return;

        void Unavailable(string reason)
        {
            ToolTip = NavigationHint + "\n3D недоступен: " + reason + "\nТрекинг: UNAVAILABLE · поверхность недоступна";
            var msg = new FormattedText("3D недоступен: " + reason,
                CultureInfo.CurrentCulture, FlowDirection.LeftToRight, new Typeface("Consolas"), 11,
                new SolidColorBrush(Color.FromRgb(251, 191, 36)), VisualTreeHelper.GetDpi(this).PixelsPerDip)
                { MaxTextWidth = Math.Max(1, w - 16), Trimming = TextTrimming.CharacterEllipsis };
            dc.DrawText(msg, new Point(8, 8));
        }

        int rows = _map.Rows, cols = _map.Cols;
        if (rows < 1 || cols < 1 ||
            _map.Stock.GetLength(0) != rows || _map.Stock.GetLength(1) != cols)
        { Unavailable("неверный размер поверхности"); return; }

        double min = double.MaxValue, max = double.MinValue;
        for (int r = 0; r < rows; r++)
            for (int c = 0; c < cols; c++)
            {
                if (!double.IsFinite(_map.Values[r, c]) || !double.IsFinite(_map.Stock[r, c]))
                { Unavailable("нечисловые значения"); return; }
                min = Math.Min(min, Math.Min(_map.Values[r, c], _map.Stock[r, c]));
                max = Math.Max(max, Math.Max(_map.Values[r, c], _map.Stock[r, c]));
            }
        if (!SurfacePlotLayout.TryCreate(_map.XAxis, cols, _map.XAxisLabelsComplete,
                _map.YAxis, rows, _map.YAxisLabelsComplete, min, max, out var layout))
        { Unavailable("не удалось построить нормальную шкалу"); return; }

        double cosY = Math.Cos(_yaw), sinY = Math.Sin(_yaw);
        double cosP = Math.Cos(_pitch), sinP = Math.Sin(_pitch);
        double scale = Math.Min(w, h) * 0.42 * _zoom;

        (Point p, double depth) Proj(double x, double y, double z)
        {
            double x1 = x * cosY - y * sinY;
            double y1 = x * sinY + y * cosY;
            double y2 = y1 * cosP - z * sinP;
            double z2 = y1 * sinP + z * cosP;
            double persp = 3.2 / (3.2 + y2 * 0.9);
            return (new Point(w * 0.5 + _pan.X + x1 * scale * persp, h * 0.56 + _pan.Y - z2 * scale * persp), y2);
        }

        // Base grid
        var basePen = new Pen(new SolidColorBrush(Color.FromArgb(40, 148, 163, 184)), 1);
        for (int i = 0; i <= 4; i++)
        {
            double t = -1.0 + i * 0.5;
            dc.DrawLine(basePen, Proj(t, -1, -0.45).p, Proj(t, 1, -0.45).p);
            dc.DrawLine(basePen, Proj(-1, t, -0.45).p, Proj(1, t, -0.45).p);
        }

        var edgePen = new Pen(new SolidColorBrush(Color.FromArgb(130, 11, 15, 20)), 0.8);

        (Point p, double depth) SamplePoint(int row, int col, double value) =>
            Proj(layout.XAt(col), layout.YAt(row), layout.Normalize(value) - 0.45);
        Point ValuePoint(int row, int col, double value) => SamplePoint(row, col, value).p;

        void Marker(int row, int col, Brush fill, Brush stroke, double radius)
        {
            if (row < 0 || row >= rows || col < 0 || col >= cols) return;
            dc.DrawEllipse(fill, new Pen(stroke, 1.5),
                ValuePoint(row, col, _map.Values[row, col]), radius, radius);
        }

        void DrawMarkers()
        {
            if (_localReadOnlyView is { } local)
            {
                bool ValidCell(int row, int col) => row >= 0 && row < rows && col >= 0 && col < cols;
                foreach (var segment in local.Segments)
                {
                    int ar = segment.From.Row, ac = segment.From.Col, br = segment.To.Row, bc = segment.To.Col;
                    if (!ValidCell(ar, ac) || !ValidCell(br, bc)) continue;
                    var pen = new Pen(new SolidColorBrush(Color.FromArgb((byte)(35 + 200 * segment.Opacity), 255, 128, 90)),
                        1.4 + segment.Opacity) { StartLineCap = PenLineCap.Round, EndLineCap = PenLineCap.Round };
                    dc.DrawLine(pen, ValuePoint(ar, ac, _map.Values[ar, ac]), ValuePoint(br, bc, _map.Values[br, bc]));
                }
                foreach (var visit in local.Visits)
                    Marker(visit.Row, visit.Col, new SolidColorBrush(Color.FromArgb((byte)(150 * visit.Opacity), 56, 189, 248)),
                        Brushes.Transparent, 2);
                if (local.Head is ModelMapPoint head)
                    Marker(head.Row, head.Col, new SolidColorBrush(Color.FromRgb(255, 223, 82)), Brushes.White, 5);
                DrawLegend();
                return;
            }
            // Consecutive observed cells only, never inferred intermediate measurements.
            var cells = _trail.Cells;
            bool Valid((int Row, int Col) cell) =>
                cell.Row >= 0 && cell.Row < rows && cell.Col >= 0 && cell.Col < cols;
            for (int i = 1; i < cells.Count; i++)
            {
                var a = cells[i - 1]; var b = cells[i];
                if (!Valid(a) || !Valid(b)) continue;
                var pen = new Pen(new SolidColorBrush(Color.FromArgb(
                    (byte)(40 + 135 * i / Math.Max(1, cells.Count - 1)), 56, 189, 248)), 1.8)
                    { DashStyle = DashStyles.Dash, StartLineCap = PenLineCap.Round, EndLineCap = PenLineCap.Round };
                dc.DrawLine(pen, ValuePoint(a.Row, a.Col, _map.Values[a.Row, a.Col]),
                    ValuePoint(b.Row, b.Col, _map.Values[b.Row, b.Col]));
            }
            foreach (var cell in cells)
                Marker(cell.Row, cell.Col, new SolidColorBrush(Color.FromArgb(110, 56, 189, 248)),
                    Brushes.Transparent, 2);
            // Hollow selection ring remains visible when it coincides with the model point.
            Marker(_selRow, _selCol, Brushes.Transparent,
                new SolidColorBrush(Color.FromRgb(245, 158, 11)), 8);
            Marker(_traceRow, _traceCol, new SolidColorBrush(Color.FromRgb(56, 189, 248)), Brushes.White, 4);
            DrawLegend();
        }

        var labelBrush = new SolidColorBrush(Color.FromRgb(184, 199, 216));
        var font = new Typeface("Consolas");
        var dpi = VisualTreeHelper.GetDpi(this).PixelsPerDip;
        string title = string.IsNullOrWhiteSpace(_map.Unit) ? _map.Name : $"{_map.Name} [{_map.ValueUnitCaption}]";
        var caption = new FormattedText(title, CultureInfo.CurrentCulture, FlowDirection.LeftToRight,
            font, 11, labelBrush, dpi) { MaxTextWidth = Math.Max(1, w - 16), Trimming = TextTrimming.CharacterEllipsis };
        string axisText = "X: " + SurfacePlotLayout.DescribeAxis(layout.XAxis, _map.XAxisCaption) +
            " · Y: " + SurfacePlotLayout.DescribeAxis(layout.YAxis, _map.YAxisCaption);
        var axisCaption = new FormattedText(axisText, CultureInfo.CurrentCulture, FlowDirection.LeftToRight,
            font, 10, labelBrush, dpi) { MaxTextWidth = Math.Max(1, w - 16), Trimming = TextTrimming.CharacterEllipsis };
        void DrawLegend()
        {
            var background = new SolidColorBrush(Color.FromArgb(230, 11, 15, 20));
            dc.DrawRoundedRectangle(background, null, new Rect(3, 2, Math.Max(1, w - 6), 31), 3, 3);
            dc.DrawText(caption, new Point(8, 5));
            dc.DrawText(axisCaption, new Point(8, 18));

            var text = CurrentTraceLegend();
            ToolTip = NavigationHint + "\n" + axisText + "\n" + text;
            var legend = new FormattedText(text, CultureInfo.CurrentCulture, FlowDirection.LeftToRight,
                font, 10, labelBrush, dpi)
                { MaxTextWidth = Math.Max(1, w - 16), Trimming = TextTrimming.CharacterEllipsis };
            dc.DrawRoundedRectangle(background, null, new Rect(3, h - 20, Math.Max(1, w - 6), 17), 3, 3);
            dc.DrawText(legend, new Point(8, h - 18));
        }

        if (rows == 1 || cols == 1)
        {
            // Degenerate surfaces are real one-dimensional profiles, not empty plots.
            int count = Math.Max(rows, cols);
            var profilePen = new Pen(new SolidColorBrush(Color.FromRgb(245, 158, 11)), 2);
            var stockPen = new Pen(new SolidColorBrush(Color.FromArgb(160, 184, 199, 216)), 1.5)
                { DashStyle = DashStyles.Dash };
            bool showStock = ShowStockWireframe && _map.CountModified() > 0;
            (int row, int col) At(int i) => rows == 1 ? (0, i) : (i, 0);
            for (int i = 0; i < count; i++)
            {
                var (r, c) = At(i);
                var p = ValuePoint(r, c, _map.Values[r, c]);
                dc.DrawEllipse(profilePen.Brush, null, p, 2.5, 2.5);
                if (count == 1 && showStock)
                    dc.DrawEllipse(null, stockPen, ValuePoint(r, c, _map.Stock[r, c]), 4, 4);
                if (i == 0) continue;
                var (pr, pc) = At(i - 1);
                dc.DrawLine(profilePen, ValuePoint(pr, pc, _map.Values[pr, pc]), p);
                if (showStock)
                    dc.DrawLine(stockPen, ValuePoint(pr, pc, _map.Stock[pr, pc]),
                        ValuePoint(r, c, _map.Stock[r, c]));
            }
            DrawMarkers();
            return;
        }

        var quads = new List<(Point[] pts, double depth, double t)>();
        for (int r = 0; r < rows - 1; r++)
        {
            for (int c = 0; c < cols - 1; c++)
            {
                var q0 = SamplePoint(r, c, _map.Values[r, c]);
                var q1 = SamplePoint(r, c + 1, _map.Values[r, c + 1]);
                var q2 = SamplePoint(r + 1, c + 1, _map.Values[r + 1, c + 1]);
                var q3 = SamplePoint(r + 1, c, _map.Values[r + 1, c]);
                double depth = (q0.depth + q1.depth + q2.depth + q3.depth) * 0.25;
                // Normalize before averaging; adding four finite catalog values can overflow.
                double colorLevel = (layout.Normalize(_map.Values[r, c]) + layout.Normalize(_map.Values[r, c + 1]) +
                    layout.Normalize(_map.Values[r + 1, c + 1]) + layout.Normalize(_map.Values[r + 1, c])) * 0.25;
                quads.Add((new[] { q0.p, q1.p, q2.p, q3.p }, depth, colorLevel));
            }
        }
        quads.Sort((a, b) => b.depth.CompareTo(a.depth));

        foreach (var q in quads)
        {
            var geo = new StreamGeometry();
            using (var ctx = geo.Open())
            {
                ctx.BeginFigure(q.pts[0], true, true);
                ctx.LineTo(q.pts[1], true, false);
                ctx.LineTo(q.pts[2], true, false);
                ctx.LineTo(q.pts[3], true, false);
            }
            dc.DrawGeometry(new SolidColorBrush(HeatColor(q.t)), edgePen, geo);
        }

        if (ShowStockWireframe && _map.CountModified() > 0)
        {
            var wirePen = new Pen(new SolidColorBrush(Color.FromArgb(90, 255, 255, 255)), 1);
            foreach (var edge in layout.GridEdges())
            {
                var a = ValuePoint(edge.RowA, edge.ColA, _map.Stock[edge.RowA, edge.ColA]);
                var b = ValuePoint(edge.RowB, edge.ColB, _map.Stock[edge.RowB, edge.ColB]);
                dc.DrawLine(wirePen, a, b);
            }
        }

        DrawMarkers();
    }

    protected override void OnMouseLeftButtonDown(MouseButtonEventArgs e)
    {
        base.OnMouseLeftButtonDown(e);
        if (_panning) return;
        _dragging = CaptureMouse();
        _lastPos = e.GetPosition(this);
        e.Handled = _dragging;
    }

    protected override void OnMouseMove(MouseEventArgs e)
    {
        base.OnMouseMove(e);
        if (!_dragging && !_panning) return;
        var p = e.GetPosition(this);
        if (_panning)
        {
            _pan.X = Math.Clamp(_pan.X + p.X - _lastPos.X, -ActualWidth, ActualWidth);
            _pan.Y = Math.Clamp(_pan.Y + p.Y - _lastPos.Y, -ActualHeight, ActualHeight);
        }
        else
        {
            _yaw += (p.X - _lastPos.X) * 0.009;
            _pitch = Math.Clamp(_pitch + (p.Y - _lastPos.Y) * 0.009, 0.15, 1.38);
        }
        _lastPos = p;
        InvalidateVisual();
    }

    protected override void OnMouseLeftButtonUp(MouseButtonEventArgs e)
    {
        base.OnMouseLeftButtonUp(e);
        if (!_dragging) return;
        _dragging = false;
        ReleaseMouseCapture();
        e.Handled = true;
    }

    protected override void OnMouseRightButtonDown(MouseButtonEventArgs e)
    {
        base.OnMouseRightButtonDown(e);
        if (_dragging) return;
        _panning = CaptureMouse();
        _lastPos = e.GetPosition(this);
        e.Handled = _panning;
    }

    protected override void OnMouseRightButtonUp(MouseButtonEventArgs e)
    {
        base.OnMouseRightButtonUp(e);
        if (!_panning) return;
        _panning = false;
        ReleaseMouseCapture();
        e.Handled = true;
    }

    protected override void OnLostMouseCapture(MouseEventArgs e)
    {
        base.OnLostMouseCapture(e);
        _dragging = _panning = false;
    }

    protected override void OnMouseWheel(MouseWheelEventArgs e)
    {
        base.OnMouseWheel(e);
        _zoom = Math.Clamp(_zoom + e.Delta * 0.0008, 0.65, 1.65);
        InvalidateVisual();
        e.Handled = true;
    }

    public static Color HeatColor(double t)
    {
        t = Math.Clamp(t, 0, 1);
        (double pos, byte r, byte g, byte b)[] stops =
        {
            (0.00, 24, 52, 102),
            (0.33, 20, 96, 128),
            (0.60, 34, 118, 76),
            (0.82, 168, 108, 22),
            (1.00, 168, 42, 48)
        };
        for (int i = 0; i < stops.Length - 1; i++)
        {
            if (t >= stops[i].pos && t <= stops[i + 1].pos)
            {
                double k = (t - stops[i].pos) / (stops[i + 1].pos - stops[i].pos);
                return Color.FromRgb(
                    (byte)(stops[i].r + (stops[i + 1].r - stops[i].r) * k),
                    (byte)(stops[i].g + (stops[i + 1].g - stops[i].g) * k),
                    (byte)(stops[i].b + (stops[i + 1].b - stops[i].b) * k));
            }
        }
        return Color.FromRgb(24, 52, 102);
    }
}


// Display-only history of explicitly received model cells. No calibration values or
// ECU measurements are produced here. A change of owner or missing cell ends the trail.
internal sealed class ModelCellTrail
{
    public const int Capacity = 24;
    private object? _owner;
    private int _rows, _cols;
    private readonly List<(int Row, int Col)> _cells = new();
    public IReadOnlyList<(int Row, int Col)> Cells => _cells;

    public void Observe(object owner, int rows, int cols, int row, int col)
    {
        if (!ReferenceEquals(owner, _owner) || rows != _rows || cols != _cols)
        {
            _owner = owner;
            _rows = rows;
            _cols = cols;
            _cells.Clear();
        }
        if (row < 0 || col < 0 || row >= rows || col >= cols)
        {
            _cells.Clear();
            return;
        }
        var next = (Row: row, Col: col);
        if (_cells.Count != 0 && _cells[_cells.Count - 1] == next) return;
        if (_cells.Count >= Capacity) _cells.RemoveAt(0);
        _cells.Add(next);
    }
}
