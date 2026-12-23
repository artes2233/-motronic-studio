using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Windows;
using System.Windows.Media;
using MotronicStudio.Wpf.Models;

namespace MotronicStudio.Wpf.Controls;

// Draws only the already available model history supplied by MainWindow.
public sealed class EngineTrendControl : FrameworkElement
{
    private IReadOnlyList<EngineTrendPoint> _points = Array.Empty<EngineTrendPoint>();

    public EngineTrendControl() { ClipToBounds = true; }

    internal void UpdatePoints(IReadOnlyList<EngineTrendPoint> points)
    {
        _points = points;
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
        DateTime start = _points[0].TimestampUtc;
        double Elapsed(EngineTrendPoint p) => Math.Max(0, (p.TimestampUtc - start).TotalSeconds);
        double duration = Math.Max(0.001, _points.Max(Elapsed));
        double maxRpm = Math.Max(7000, _points.Where(p => double.IsFinite(p.Rpm)).Select(p => p.Rpm).DefaultIfEmpty(7000).Max());
        double minCoolant = Math.Min(-20, _points.Where(p => double.IsFinite(p.CoolantC)).Select(p => p.CoolantC).DefaultIfEmpty(-20).Min());
        double maxCoolant = Math.Max(120, _points.Where(p => double.IsFinite(p.CoolantC)).Select(p => p.CoolantC).DefaultIfEmpty(120).Max());
        for (int i = 0; i <= 4; i++)
        {
            double fraction = i / 4.0, y = top + ph * (1 - fraction);
            dc.DrawLine(gridPen, new Point(left, y), new Point(w - right, y));
            var a = Label($"{fraction * maxRpm:0}", rpmBrush);
            var b = Label($"{minCoolant + fraction * (maxCoolant-minCoolant):0}°", coolantBrush);
            dc.DrawText(a, new Point(left - a.Width - 7, y - a.Height / 2));
            dc.DrawText(b, new Point(w - right + 7, y - b.Height / 2));

            double x = left + pw * fraction;
            dc.DrawLine(gridPen, new Point(x, top), new Point(x, h - bottom));
            var time = Label($"{fraction * duration:0.0}с", muted);
            dc.DrawText(time, new Point(x - time.Width / 2, h - bottom + 7));
        }
        void Draw(Func<EngineTrendPoint,double> select, double min, double max, Brush brush)
        {
            var geometry = new StreamGeometry();
            using (var ctx = geometry.Open())
            {
                bool open = false;
                for (int i = 0; i < _points.Count; i++)
                {
                    double value = select(_points[i]);
                    if (!double.IsFinite(value)) { open = false; continue; }
                    double gap = i > 0 ? (_points[i].TimestampUtc - _points[i-1].TimestampUtc).TotalSeconds : 0;
                    var xy = new Point(left + pw * Elapsed(_points[i]) / duration,
                        top + ph * (1 - Math.Clamp((value-min)/(max-min), 0, 1)));
                    if (!open || gap <= 0 || gap > 0.5) ctx.BeginFigure(xy, false, false);
                    else ctx.LineTo(xy, true, false);
                    open = true;
                }
            }
            dc.DrawGeometry(null, new Pen(brush, 2), geometry);
        }
        Draw(p => p.Rpm, 0, maxRpm, rpmBrush);
        Draw(p => p.CoolantC, minCoolant, maxCoolant, coolantBrush);
    }
}
