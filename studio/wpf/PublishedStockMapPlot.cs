using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Media;
using MotronicStudio.Wpf.Models;

namespace MotronicStudio.Wpf;

// Only presentation of the already-published immutable RAW table.
internal readonly record struct PublishedStockMapRange(byte Minimum, byte Maximum)
{
    internal static PublishedStockMapRange Of(PublishedStockMapTable table) =>
        new(table.Cells.Min(), table.Cells.Max());
    internal bool HasSpread => Maximum > Minimum;
    internal double HeightFraction(double value) => HasSpread
        ? Math.Clamp((value - Minimum) / (Maximum - Minimum), 0, 1) : .5;
    internal Color Paint(double value) =>
        LocalMapHeat.Fill(HasSpread ? HeightFraction(value) : double.NaN);
    internal Brush Fill(double value) => MakeBrush(Paint(value));
    internal Brush Ink(double value) => LocalMapHeat.Ink(Paint(value));
    internal Brush Legend()
    {
        if (!HasSpread) return Fill(Minimum);
        var gradient = new LinearGradientBrush { StartPoint = new Point(0, .5), EndPoint = new Point(1, .5) };
        for (int n = 0; n <= 5; ++n)
            gradient.GradientStops.Add(new GradientStop(LocalMapHeat.Fill(n / 5.0), n / 5.0));
        gradient.Freeze();
        return gradient;
    }
    private static Brush MakeBrush(Color color)
    {
        var brush = new SolidColorBrush(color);
        brush.Freeze();
        return brush;
    }
}

// An independent read-only plot. No CalibrationMap, edit/trail state or
// sampling source. Geometry is spaced by node order, not physical axes.
internal sealed class PublishedStockMapPlot : FrameworkElement
{
    internal PublishedStockMapTable? Table { get; private set; }
    internal int SelectedRow { get; private set; } = -1;
    internal int SelectedColumn { get; private set; } = -1;
    private bool _rowCurve;
    internal string PlotKind => Table is null ? "NONE" : Table.IsCurve ? "CURVE_RAW" :
        _rowCurve ? "ROW_CURVE_RAW" : "SURFACE_RAW";

    internal IReadOnlyList<byte> CurveValues => Table is not { } t ? Array.Empty<byte>() :
        t.IsCurve ? t.Cells : _rowCurve && SelectedRow >= 0
            ? Array.AsReadOnly(Enumerable.Range(0, t.Columns).Select(c => t.Cell(SelectedRow, c)).ToArray())
            : Array.Empty<byte>();

    internal PublishedStockMapPlot()
    {
        Height = 185;
        Focusable = false;
        AutomationProperties.SetName(this, "Справочный график RAW по порядку узлов");
        ToolTip = "Статический график опубликованных ячеек RAW, только визуальные линии между узлами. Не физические оси и не трекинг.";
    }

    internal void Present(PublishedStockMapTable? table, int row = -1, int column = -1, bool rowCurve = false)
    {
        Table = table;
        _rowCurve = rowCurve && table is { IsCurve: false };
        if (table is null || row < 0 || column < 0 || row >= table.Rows || column >= table.Columns)
            SelectedRow = SelectedColumn = -1;
        else { SelectedRow = row; SelectedColumn = column; }
        InvalidateVisual();
    }

    protected override void OnRender(DrawingContext dc)
    {
        base.OnRender(dc);
        double w = ActualWidth, h = ActualHeight;
        if (w < 10 || h < 10) return;
        dc.DrawRectangle(new SolidColorBrush(Color.FromRgb(11, 15, 20)), null, new Rect(0, 0, w, h));
        if (Table is not { } table)
        {
            Label(dc, "Нет выбранной таблицы", 12, 10);
            return;
        }
        if (w < 170 || h < 80) return;
        var scale = PublishedStockMapRange.Of(table);
        Label(dc, table.IsCurve
            ? "Кривая 1D · RAW · порядок узлов"
            : _rowCurve ? SelectedRow >= 0
                ? $"Кривая 2D · строка {SelectedRow + 1} (узел RAW {table.RowNodes[SelectedRow]}) · ось 2 RAW"
                : "Кривая 2D · выберите числовую ячейку"
                : "Поверхность 3D · RAW · порядок узлов", 12, 5, true);
        Label(dc, $"min {scale.Minimum} · max {scale.Maximum} RAW", 12, h - 18);
        if (table.IsCurve || _rowCurve)
        {
            var values = CurveValues;
            if (values.Count > 0)
                Curve(dc, values, table.IsCurve ? table.RowNodes : table.ColumnNodes,
                    table.IsCurve ? SelectedRow : SelectedColumn, scale, w, h);
        }
        else Surface(dc, table, scale, w, h);
    }

    private void Curve(DrawingContext dc, IReadOnlyList<byte> values, IReadOnlyList<byte> nodes,
        int selectedIndex, PublishedStockMapRange s, double w, double h)
    {
        double x0 = 56, x1 = w - 28, y0 = 29, y1 = h - 35;
        var grid = new Pen(new SolidColorBrush(Color.FromRgb(43, 57, 72)), 1);
        dc.DrawRectangle(null, grid, new Rect(x0, y0, x1 - x0, y1 - y0));
        for (int i = 1; i < 4; ++i)
        {
            double py = y0 + (y1 - y0) * i / 4;
            dc.DrawLine(grid, new Point(x0, py), new Point(x1, py));
        }
        Point At(int r) => new(x0 + (x1 - x0) * r / Math.Max(1, values.Count - 1),
            y1 - (y1 - y0) * s.HeightFraction(values[r]));
        var line = new Pen(new SolidColorBrush(Color.FromRgb(131, 196, 239)), 2);
        for (int r = 0; r < values.Count; ++r)
        {
            Point p = At(r);
            if (r > 0) dc.DrawLine(line, At(r - 1), p);
            dc.DrawEllipse(s.Fill(values[r]), grid, p, 3.5, 3.5);
        }
        Label(dc, s.Maximum.ToString(CultureInfo.InvariantCulture), 7, y0 - 6);
        Label(dc, s.Minimum.ToString(CultureInfo.InvariantCulture), 7, y1 - 6);
        Label(dc, nodes[0].ToString(CultureInfo.InvariantCulture), x0, y1 + 3);
        if (values.Count > 1) Label(dc, nodes[^1].ToString(CultureInfo.InvariantCulture), x1 - 21, y1 + 3);
        if (selectedIndex >= 0 && selectedIndex < values.Count) Selection(dc, At(selectedIndex));
    }

    private void Surface(DrawingContext dc, PublishedStockMapTable t, PublishedStockMapRange s, double w, double h)
    {
        double wide = Math.Min(490, (w - 50) / 1.2), tall = h - 50;
        Point At(int row, int column)
        {
            double u = column / (double)Math.Max(1, t.Columns - 1) - .5;
            double v = row / (double)Math.Max(1, t.Rows - 1) - .5;
            return new Point(w / 2 + wide * (.68 * u - .52 * v),
                28 + tall * (.68 + .23 * u + .23 * v - .52 * s.HeightFraction(t.Cell(row, column))));
        }
        var edge = new Pen(new SolidColorBrush(Color.FromRgb(24, 34, 45)), .9);
        // Far-to-near painter order. Facets merely connect published nodes.
        for (int d = 0; d < t.Rows + t.Columns - 3; ++d)
            for (int r = 0; r + 1 < t.Rows; ++r)
            {
                int c = d - r;
                if (c < 0 || c + 1 >= t.Columns) continue;
                var shape = new StreamGeometry();
                using (var context = shape.Open())
                {
                    context.BeginFigure(At(r, c), true, true);
                    context.PolyLineTo(new[] { At(r, c + 1), At(r + 1, c + 1), At(r + 1, c) }, true, false);
                }
                double average = (t.Cell(r, c) + t.Cell(r + 1, c) + t.Cell(r, c + 1) + t.Cell(r + 1, c + 1)) / 4.0;
                dc.DrawGeometry(s.Fill(average), edge, shape);
            }
        Label(dc, "ось 1", w / 2 - wide * .31 - 30, h - 36);
        Label(dc, "ось 2", w / 2 + wide * .31, h - 36);
        if (SelectedRow >= 0) Selection(dc, At(SelectedRow, SelectedColumn));
    }

    private static void Selection(DrawingContext dc, Point p)
    {
        dc.DrawEllipse(null, new Pen(Brushes.Black, 3.5), p, 6.5, 6.5);
        dc.DrawEllipse(null, new Pen(new SolidColorBrush(Color.FromRgb(255, 223, 82)), 2), p, 6.5, 6.5);
    }

    private void Label(DrawingContext dc, string text, double x, double y, bool heading = false)
    {
        var ink = new SolidColorBrush(Color.FromRgb(198, 213, 230));
        var f = new FormattedText(text, CultureInfo.InvariantCulture, FlowDirection.LeftToRight,
            new Typeface("Segoe UI"), heading ? 12 : 10, ink, VisualTreeHelper.GetDpi(this).PixelsPerDip);
        dc.DrawText(f, new Point(x, y));
    }
}
