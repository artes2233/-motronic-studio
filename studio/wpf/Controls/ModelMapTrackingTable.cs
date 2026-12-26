using System;
using System.Globalization;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Animation;
using MotronicStudio.Wpf.Models;

namespace MotronicStudio.Wpf.Controls;

// Read-only table of the explicitly supplied local model map snapshot.
// The crosshair's animation changes pixels only, never the map or sample history.
public sealed class ModelMapTrackingTable : FrameworkElement
{
    private static readonly Brush BackgroundBrush = new SolidColorBrush(Color.FromRgb(12, 18, 25));
    private static readonly Brush HeaderBrush = new SolidColorBrush(Color.FromRgb(28, 39, 52));
    private static readonly Brush CellBrush = new SolidColorBrush(Color.FromRgb(21, 30, 41));
    private static readonly Brush TextBrush = new SolidColorBrush(Color.FromRgb(230, 237, 243));
    private static readonly Brush MutedBrush = new SolidColorBrush(Color.FromRgb(160, 180, 199));
    private static readonly Brush HeadBrush = new SolidColorBrush(Color.FromRgb(255, 223, 82));
    private static readonly Pen GridPen = new(new SolidColorBrush(Color.FromRgb(48, 61, 76)), .7);
    private static readonly Pen HeadPen = new(HeadBrush, 1.8);
    private static readonly Typeface Mono = new("Consolas");

    private static readonly DependencyProperty HeadRowProperty = DependencyProperty.Register(
        "HeadRow", typeof(double), typeof(ModelMapTrackingTable),
        new FrameworkPropertyMetadata(-1d, FrameworkPropertyMetadataOptions.AffectsRender));
    private static readonly DependencyProperty HeadColProperty = DependencyProperty.Register(
        "HeadCol", typeof(double), typeof(ModelMapTrackingTable),
        new FrameworkPropertyMetadata(-1d, FrameworkPropertyMetadataOptions.AffectsRender));

    private CalibrationMap? _snapshot;
    private ModelMapTrailView _view = EmptyView();
    private static ModelMapTrailView EmptyView() => new(null, Array.Empty<ModelMapSegment>(), Array.Empty<ModelMapVisit>());

    public ModelMapTrackingTable()
    {
        ClipToBounds = true;
        Focusable = false;
        IsHitTestVisible = false;
    }

    internal void UpdatePresentation(CalibrationMap? snapshot, ModelMapTrailView view, bool interpolate)
    {
        var previous = _view.Head;
        bool sameSnapshot = ReferenceEquals(_snapshot, snapshot);
        _snapshot = snapshot;
        _view = view;
        BeginAnimation(HeadRowProperty, null);
        BeginAnimation(HeadColProperty, null);
        SetValue(HeadRowProperty, (double)(view.Head?.Row ?? -1));
        SetValue(HeadColProperty, (double)(view.Head?.Col ?? -1));
        if (IsLoaded && interpolate && sameSnapshot && previous is ModelMapPoint from &&
            view.Head is ModelMapPoint to && (from.Row != to.Row || from.Col != to.Col))
        {
            var duration = new Duration(TimeSpan.FromMilliseconds(85));
            // Only a segment between the last two admitted cell centers is animated.
            // The observed-cell outline stays on the actual latest sample.
            BeginAnimation(HeadRowProperty, new DoubleAnimation(from.Row, to.Row, duration) { FillBehavior = FillBehavior.Stop });
            BeginAnimation(HeadColProperty, new DoubleAnimation(from.Col, to.Col, duration) { FillBehavior = FillBehavior.Stop });
        }
        InvalidateVisual();
    }

    protected override void OnRender(DrawingContext dc)
    {
        base.OnRender(dc);
        double w = ActualWidth, h = ActualHeight;
        if (!double.IsFinite(w) || !double.IsFinite(h) || w <= 0 || h <= 0) return;
        dc.DrawRectangle(BackgroundBrush, null, new Rect(0, 0, w, h));
        if (_snapshot is not CalibrationMap snapshot || snapshot.Rows < 1 || snapshot.Cols < 1 || w < 150 || h < 100) return;

        int rows = snapshot.Rows, cols = snapshot.Cols;
        double left = 68, top = 30, cellW = (w - left - 4) / cols, cellH = (h - top - 4) / rows;
        if (cellW < 1 || cellH < 1) return;
        var xAxis = CurveAxisLayout.Create(snapshot.XAxis, cols, snapshot.XAxisLabelsComplete);
        var yAxis = CurveAxisLayout.Create(snapshot.YAxis, rows, snapshot.YAxisLabelsComplete);
        double dpi = VisualTreeHelper.GetDpi(this).PixelsPerDip;
        double font = Math.Clamp(Math.Min(cellH * .42, cellW * .30), 9, 12);

        void Label(string value, Rect area, Brush brush, double em)
        {
            var text = new FormattedText(value, CultureInfo.InvariantCulture, FlowDirection.LeftToRight,
                Mono, em, brush, dpi)
            {
                MaxTextWidth = Math.Max(1, area.Width - 4),
                Trimming = TextTrimming.CharacterEllipsis
            };
            dc.DrawText(text, new Point(area.X + Math.Max(2, (area.Width - text.Width) / 2),
                area.Y + Math.Max(0, (area.Height - text.Height) / 2)));
        }

        Rect Cell(int r, int c) => new(left + c * cellW, top + r * cellH, cellW, cellH);
        Point Center(double r, double c) => new(left + (c + .5) * cellW, top + (r + .5) * cellH);
        bool Inside(int r, int c) => r >= 0 && c >= 0 && r < rows && c < cols;

        var corner = new Rect(0, 0, left, top);
        dc.DrawRectangle(HeaderBrush, GridPen, corner);
        Label("Y / X", corner, MutedBrush, 10);
        for (int c = 0; c < cols; c++)
        {
            var rect = new Rect(left + c * cellW, 0, cellW, top);
            dc.DrawRectangle(HeaderBrush, GridPen, rect);
            Label(xAxis.LabelAt(c), rect, MutedBrush, font);
        }
        for (int r = 0; r < rows; r++)
        {
            var rect = new Rect(0, top + r * cellH, left, cellH);
            dc.DrawRectangle(HeaderBrush, GridPen, rect);
            Label(yAxis.LabelAt(r), rect, MutedBrush, font);
            for (int c = 0; c < cols; c++)
            {
                var cell = Cell(r, c);
                dc.DrawRectangle(CellBrush, GridPen, cell);
                Label(snapshot.Values[r, c].ToString($"F{Math.Clamp(snapshot.Decimals, 0, 12)}", CultureInfo.InvariantCulture),
                    cell, TextBrush, font);
            }
        }

        dc.PushClip(new RectangleGeometry(new Rect(left, top, cols * cellW, rows * cellH)));
        foreach (var visit in _view.Visits)
        {
            if (!Inside(visit.Row, visit.Col)) continue;
            dc.DrawRectangle(new SolidColorBrush(Color.FromArgb((byte)(70 * visit.Opacity), 56, 189, 248)),
                null, Cell(visit.Row, visit.Col));
        }
        foreach (var segment in _view.Segments)
        {
            if (!Inside(segment.From.Row, segment.From.Col) || !Inside(segment.To.Row, segment.To.Col)) continue;
            var pen = new Pen(new SolidColorBrush(Color.FromArgb((byte)(35 + 200 * segment.Opacity), 255, 128, 90)),
                1.4 + 1.6 * segment.Opacity) { StartLineCap = PenLineCap.Round, EndLineCap = PenLineCap.Round };
            dc.DrawLine(pen, Center(segment.From.Row, segment.From.Col), Center(segment.To.Row, segment.To.Col));
        }
        if (_view.Head is ModelMapPoint head && Inside(head.Row, head.Col))
        {
            var observed = Cell(head.Row, head.Col);
            dc.DrawRectangle(null, HeadPen, observed);
            var moving = Center((double)GetValue(HeadRowProperty), (double)GetValue(HeadColProperty));
            double radius = Math.Clamp(Math.Min(cellW, cellH) * .22, 3, 6);
            dc.DrawEllipse(HeadBrush, new Pen(BackgroundBrush, 1.5), moving, radius, radius);
            dc.DrawLine(HeadPen, new Point(moving.X - radius - 4, moving.Y), new Point(moving.X + radius + 4, moving.Y));
            dc.DrawLine(HeadPen, new Point(moving.X, moving.Y - radius - 4), new Point(moving.X, moving.Y + radius + 4));
        }
        dc.Pop();
    }
}
