using System;
using System.Collections.Generic;
using System.Windows;
using System.Windows.Input;
using System.Windows.Media;
using MotronicStudio.Wpf.Models;

namespace MotronicStudio.Wpf.Controls;

public sealed class Surface3DControl : FrameworkElement
{
    private CalibrationMap? _map;
    private int _selRow, _selCol, _traceRow, _traceCol;
    private double _yaw = -0.62, _pitch = 0.54, _zoom = 1.0;
    private bool _dragging;
    private Point _lastPos;
    public bool ShowStockWireframe { get; set; } = true;

    public Surface3DControl()
    {
        ClipToBounds = true;
        Cursor = Cursors.SizeAll;
    }

    public void UpdateState(CalibrationMap map, int selRow, int selCol, int traceRow, int traceCol)
    {
        _map = map;
        _selRow = selRow;
        _selCol = selCol;
        _traceRow = traceRow;
        _traceCol = traceCol;
        InvalidateVisual();
    }

    public void ResetOrbit()
    {
        _yaw = -0.62; _pitch = 0.54; _zoom = 1.0;
        InvalidateVisual();
    }

    protected override void OnRender(DrawingContext dc)
    {
        base.OnRender(dc);
        double w = ActualWidth, h = ActualHeight;
        dc.DrawRectangle(new SolidColorBrush(Color.FromRgb(11, 15, 20)), null, new Rect(0, 0, w, h));
        if (_map == null || w < 100 || h < 80) return;

        int rows = _map.Rows, cols = _map.Cols;
        double min = double.MaxValue, max = double.MinValue;
        for (int r = 0; r < rows; r++)
            for (int c = 0; c < cols; c++)
            {
                min = Math.Min(min, Math.Min(_map.Values[r, c], _map.Stock[r, c]));
                max = Math.Max(max, Math.Max(_map.Values[r, c], _map.Stock[r, c]));
            }
        double span = Math.Max(0.001, max - min);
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
            return (new Point(w * 0.5 + x1 * scale * persp, h * 0.56 - z2 * scale * persp), y2);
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

        if (_map.Is1D)
        {
            for (int c = 0; c < cols - 1; c++)
            {
                double x0 = (double)c / (cols - 1) * 2 - 1;
                double x1 = (double)(c + 1) / (cols - 1) * 2 - 1;
                double z0 = (_map.Values[0, c] - min) / span - 0.45;
                double z1 = (_map.Values[0, c + 1] - min) / span - 0.45;
                var p1 = Proj(x0, -0.35, z0).p;
                var p2 = Proj(x1, -0.35, z1).p;
                var p3 = Proj(x1, 0.35, z1).p;
                var p4 = Proj(x0, 0.35, z0).p;
                var geo = new StreamGeometry();
                using (var ctx = geo.Open())
                {
                    ctx.BeginFigure(p1, true, true);
                    ctx.LineTo(p2, true, false);
                    ctx.LineTo(p3, true, false);
                    ctx.LineTo(p4, true, false);
                }
                double t = ((_map.Values[0, c] + _map.Values[0, c + 1]) * 0.5 - min) / span;
                dc.DrawGeometry(new SolidColorBrush(HeatColor(t)), edgePen, geo);
            }
            return;
        }

        var quads = new List<(Point[] pts, double depth, double t)>();
        for (int r = 0; r < rows - 1; r++)
        {
            for (int c = 0; c < cols - 1; c++)
            {
                var q0 = Proj((double)c / (cols - 1) * 2 - 1, (double)r / (rows - 1) * 2 - 1, (_map.Values[r, c] - min) / span - 0.45);
                var q1 = Proj((double)(c + 1) / (cols - 1) * 2 - 1, (double)r / (rows - 1) * 2 - 1, (_map.Values[r, c + 1] - min) / span - 0.45);
                var q2 = Proj((double)(c + 1) / (cols - 1) * 2 - 1, (double)(r + 1) / (rows - 1) * 2 - 1, (_map.Values[r + 1, c + 1] - min) / span - 0.45);
                var q3 = Proj((double)c / (cols - 1) * 2 - 1, (double)(r + 1) / (rows - 1) * 2 - 1, (_map.Values[r + 1, c] - min) / span - 0.45);
                double depth = (q0.depth + q1.depth + q2.depth + q3.depth) * 0.25;
                double valAvg = (_map.Values[r, c] + _map.Values[r, c + 1] + _map.Values[r + 1, c + 1] + _map.Values[r + 1, c]) * 0.25;
                quads.Add((new[] { q0.p, q1.p, q2.p, q3.p }, depth, (valAvg - min) / span));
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
            for (int r = 0; r < rows; r += 2)
                for (int c = 0; c < cols - 1; c++)
                {
                    var a = Proj((double)c / (cols - 1) * 2 - 1, (double)r / (rows - 1) * 2 - 1, (_map.Stock[r, c] - min) / span - 0.45).p;
                    var b = Proj((double)(c + 1) / (cols - 1) * 2 - 1, (double)r / (rows - 1) * 2 - 1, (_map.Stock[r, c + 1] - min) / span - 0.45).p;
                    dc.DrawLine(wirePen, a, b);
                }
        }

        // Selected & live trace markers
        var selPt = Proj((double)_selCol / (cols - 1) * 2 - 1, (double)_selRow / (rows - 1) * 2 - 1, (_map.Values[_selRow, _selCol] - min) / span - 0.45).p;
        dc.DrawEllipse(new SolidColorBrush(Color.FromRgb(245, 158, 11)), new Pen(Brushes.Black, 1.5), selPt, 5, 5);

        int tr = Math.Clamp(_traceRow, 0, rows - 1), tc = Math.Clamp(_traceCol, 0, cols - 1);
        var trPt = Proj((double)tc / (cols - 1) * 2 - 1, (double)tr / (rows - 1) * 2 - 1, (_map.Values[tr, tc] - min) / span - 0.45).p;
        dc.DrawEllipse(new SolidColorBrush(Color.FromRgb(56, 189, 248)), new Pen(Brushes.White, 1.5), trPt, 5, 5);
    }

    protected override void OnMouseLeftButtonDown(MouseButtonEventArgs e)
    {
        base.OnMouseLeftButtonDown(e);
        _dragging = true;
        _lastPos = e.GetPosition(this);
        CaptureMouse();
    }

    protected override void OnMouseMove(MouseEventArgs e)
    {
        base.OnMouseMove(e);
        if (!_dragging) return;
        var p = e.GetPosition(this);
        _yaw += (p.X - _lastPos.X) * 0.009;
        _pitch = Math.Clamp(_pitch + (p.Y - _lastPos.Y) * 0.009, 0.15, 1.38);
        _lastPos = p;
        InvalidateVisual();
    }

    protected override void OnMouseLeftButtonUp(MouseButtonEventArgs e)
    {
        base.OnMouseLeftButtonUp(e);
        _dragging = false;
        ReleaseMouseCapture();
    }

    protected override void OnMouseWheel(MouseWheelEventArgs e)
    {
        base.OnMouseWheel(e);
        _zoom = Math.Clamp(_zoom + e.Delta * 0.0008, 0.65, 1.65);
        InvalidateVisual();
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
