using System;
using System.Collections.Generic;
using System.Diagnostics.CodeAnalysis;

namespace MotronicStudio.Wpf.Models;

// Pure presentation layout: axis labels are existing catalog metadata, not observations.
// No values are changed and invalid axes explicitly fall back to cell indices.
internal sealed class SurfacePlotLayout
{
    public CurveAxisLayout XAxis { get; }
    public CurveAxisLayout YAxis { get; }
    private readonly double _minimum, _maximum, _origin, _span, _divisor;
    private readonly bool _constant;

    private SurfacePlotLayout(CurveAxisLayout x, CurveAxisLayout y, double minimum, double maximum,
        double origin, double span, double divisor, bool constant)
    {
        XAxis = x;
        YAxis = y;
        _minimum = minimum;
        _maximum = maximum;
        _origin = origin;
        _span = span;
        _divisor = divisor;
        _constant = constant;
    }

    public static bool TryCreate(double[]? x, int cols, bool completeX, double[]? y, int rows, bool completeY,
        double minimum, double maximum, [NotNullWhen(true)] out SurfacePlotLayout? result)
    {
        result = null;
        if (cols < 1 || rows < 1 || !double.IsFinite(minimum) || !double.IsFinite(maximum) ||
            maximum < minimum) return false;

        var axisX = CurveAxisLayout.Create(x, cols, completeX);
        var axisY = CurveAxisLayout.Create(y, rows, completeY);
        bool constant = minimum == maximum;
        double origin = minimum, span = maximum - minimum, divisor = 1;
        if (constant) span = 1; // A constant surface is represented at the center of its display range.
        else if (!double.IsFinite(span))
        {
            // Finite extreme values can produce an infinite difference. Scale both
            // endpoints before subtracting; this is not a conversion of the catalog data.
            divisor = Math.Max(Math.Abs(minimum), Math.Abs(maximum));
            origin = minimum / divisor;
            span = maximum / divisor - origin;
        }
        if (!double.IsFinite(origin) || !double.IsFinite(divisor) || divisor <= 0 ||
            !double.IsFinite(span) || span <= 0) return false;
        result = new SurfacePlotLayout(axisX, axisY, minimum, maximum, origin, span, divisor, constant);
        return true;
    }

    public double XAt(int col) => XAxis.FractionAt(col) * 2 - 1;
    public double YAt(int row) => YAxis.FractionAt(row) * 2 - 1;

    public double Normalize(double value)
    {
        if (!double.IsFinite(value) || value < _minimum || value > _maximum) return double.NaN;
        if (_constant) return 0.5;
        if (value == _minimum) return 0;
        if (value == _maximum) return 1;
        return Math.Clamp((value / _divisor - _origin) / _span, 0, 1);
    }

    // Every horizontal and vertical adjacent edge, no inferred diagonals.
    public IEnumerable<(int RowA, int ColA, int RowB, int ColB)> GridEdges()
    {
        for (int r = 0; r < YAxis.Count; r++)
            for (int c = 0; c < XAxis.Count - 1; c++)
                yield return (r, c, r, c + 1);
        for (int c = 0; c < XAxis.Count; c++)
            for (int r = 0; r < YAxis.Count - 1; r++)
                yield return (r, c, r + 1, c);
    }

    public static string DescribeAxis(CurveAxisLayout axis, string caption)
    {
        if (axis.Count == 0) return "нет ячеек";
        string range = axis.Count == 1 ? axis.LabelAt(0) : axis.LabelAt(0) + "…"+ axis.LabelAt(axis.Count - 1);
        return axis.UsesCatalogValues ? caption + " " + range :
            "индексы " + range + " (" + axis.FallbackReason + ")";
    }

    // The caller still owns proof of exact map/source identity; this method
    // only labels already accepted local cells or absence, never an ECU receipt.
    public static string TraceLegend(int localCellCount, string reason) => localCellCount > 0
        ? $"Выбор: кольцо · PLANT_ONLY · локальная модель: путь ({localCellCount})"
        : "Выбор: кольцо · Трекинг: UNAVAILABLE · " + reason;
}
