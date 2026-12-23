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
    private int _dragIdx = -1;
    private double _vMin, _vMax;
    private const double PadL = 44, PadR = 16, PadT = 14, PadB = 26;

    public event Action<int, int, double>? PointChanged;
    public event Action? DragStarted;

    public Curve2DControl()
    {
        ClipToBounds = true;
        Cursor = Cursors.Cross;
    }

    public void UpdateState(CalibrationMap map, int row, int activeCol)
    {
        _map = map;
        _row = Math.Clamp(row, 0, map.Rows - 1);
        _activeCol = Math.Clamp(activeCol, 0, map.Cols - 1);
        InvalidateVisual();
    }

    protected override void OnRender(DrawingContext dc)
    {
        base.OnRender(dc);
        double w = ActualWidth, h = ActualHeight;
        dc.DrawRectangle(new SolidColorBrush(Color.FromRgb(11, 15, 20)), null, new Rect(0, 0, w, h));
        if (_map == null || w < 100 || h < 80) return;

        double pw = w - PadL - PadR, ph = h - PadT - PadB;
        int cols = _map.Cols;

        double min = double.MaxValue, max = double.MinValue;
        for (int c = 0; c < cols; c++)
        {
            min = Math.Min(min, Math.Min(_map.Values[_row, c], _map.Stock[_row, c]));
            max = Math.Max(max, Math.Max(_map.Values[_row, c], _map.Stock[_row, c]));
        }
        double pad = Math.Max(_map.Step * 2, (max - min) * 0.18);
        _vMin = min - pad;
        _vMax = max + pad;

        double XAt(int i) => PadL + (cols <= 1 ? 0 : (double)i / (cols - 1)) * pw;
        double YAt(double v) => PadT + (1.0 - (v - _vMin) / Math.Max(0.001, _vMax - _vMin)) * ph;

        var gridPen = new Pen(new SolidColorBrush(Color.FromRgb(30, 39, 51)), 1);
        var labelBrush = new SolidColorBrush(Color.FromRgb(139, 152, 168));
        var mono = new Typeface("Consolas");

        for (int i = 0; i <= 4; i++)
        {
            double y = PadT + (i / 4.0) * ph;
            dc.DrawLine(gridPen, new Point(PadL, y), new Point(PadL + pw, y));
            double val = _vMax - (i / 4.0) * (_vMax - _vMin);
            dc.DrawText(new FormattedText(val.ToString($"F{_map.Decimals}", CultureInfo.InvariantCulture),
                CultureInfo.InvariantCulture, FlowDirection.LeftToRight, mono, 10, labelBrush, 1.0), new Point(4, y - 6));
        }
        for (int i = 0; i < cols; i += 2)
        {
            dc.DrawText(new FormattedText(_map.XAxis[i].ToString("0", CultureInfo.InvariantCulture),
                CultureInfo.InvariantCulture, FlowDirection.LeftToRight, mono, 10, labelBrush, 1.0), new Point(XAt(i) - 10, h - 18));
        }

        // Stock dashed line
        var stockPen = new Pen(new SolidColorBrush(Color.FromArgb(165, 148, 163, 184)), 1.5)
        {
            DashStyle = DashStyles.Dash
        };
        for (int c = 0; c < cols - 1; c++)
            dc.DrawLine(stockPen, new Point(XAt(c), YAt(_map.Stock[_row, c])), new Point(XAt(c + 1), YAt(_map.Stock[_row, c + 1])));

        // Active amber line
        var linePen = new Pen(new SolidColorBrush(Color.FromRgb(245, 158, 11)), 2.0);
        for (int c = 0; c < cols - 1; c++)
            dc.DrawLine(linePen, new Point(XAt(c), YAt(_map.Values[_row, c])), new Point(XAt(c + 1), YAt(_map.Values[_row, c + 1])));

        // Points
        var stroke = new Pen(new SolidColorBrush(Color.FromRgb(11, 15, 20)), 1.2);
        for (int c = 0; c < cols; c++)
        {
            bool act = c == _activeCol;
            bool mod = Math.Abs(_map.Values[_row, c] - _map.Stock[_row, c]) > 1e-4;
            var fill = act ? Color.FromRgb(56, 189, 248) : mod ? Color.FromRgb(251, 191, 36) : Color.FromRgb(230, 237, 243);
            dc.DrawEllipse(new SolidColorBrush(fill), stroke, new Point(XAt(c), YAt(_map.Values[_row, c])), act ? 5.5 : 4.0, act ? 5.5 : 4.0);
        }
    }

    protected override void OnMouseLeftButtonDown(MouseButtonEventArgs e)
    {
        if (_map == null) return;
        base.OnMouseLeftButtonDown(e);
        var p = e.GetPosition(this);
        double pw = Math.Max(1, ActualWidth - PadL - PadR);
        _dragIdx = Math.Clamp((int)Math.Round(((p.X - PadL) / pw) * (_map.Cols - 1)), 0, _map.Cols - 1);
        DragStarted?.Invoke();
        CaptureMouse();
        ApplyDrag(p.Y);
    }

    protected override void OnMouseMove(MouseEventArgs e)
    {
        base.OnMouseMove(e);
        if (_dragIdx >= 0 && e.LeftButton == MouseButtonState.Pressed)
            ApplyDrag(e.GetPosition(this).Y);
    }

    protected override void OnMouseLeftButtonUp(MouseButtonEventArgs e)
    {
        base.OnMouseLeftButtonUp(e);
        _dragIdx = -1;
        ReleaseMouseCapture();
    }

    private void ApplyDrag(double y)
    {
        if (_map == null || _dragIdx < 0) return;
        double ph = Math.Max(1, ActualHeight - PadT - PadB);
        double t = Math.Clamp(1.0 - (y - PadT) / ph, 0, 1);
        double val = Math.Clamp(_vMin + t * (_vMax - _vMin), _map.Min, _map.Max);
        PointChanged?.Invoke(_row, _dragIdx, Math.Round(val, _map.Decimals));
    }
}
