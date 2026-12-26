using System;
using System.Globalization;

namespace MotronicStudio.Wpf.Models;

// Display-only coordinate layout. This class does not modify, infer, or convert
// catalog values. An incomplete or unsuitable axis uses explicit cell indices.
internal sealed class CurveAxisLayout
{
    private readonly double[] _fractions;
    private readonly string[] _labels;
    public bool UsesCatalogValues { get; }
    public string FallbackReason { get; }

    private CurveAxisLayout(double[] fractions, string[] labels, bool usesCatalogValues, string fallbackReason)
    {
        _fractions = fractions;
        _labels = labels;
        UsesCatalogValues = usesCatalogValues;
        FallbackReason = fallbackReason;
    }

    public int Count => _fractions.Length;
    public double FractionAt(int index) => _fractions[index];
    public string LabelAt(int index) => _labels[index];

    public static CurveAxisLayout Create(double[]? labels, int count, bool labelsComplete)
    {
        count = Math.Max(0, count);
        if (count == 0) return Indexed(0, "нет ячеек");
        if (!labelsComplete) return Indexed(count, "метки оси неполны");
        if (labels == null || labels.Length != count) return Indexed(count, "размер оси не совпадает");
        for (int i = 0; i < count; i++)
            if (!double.IsFinite(labels[i])) return Indexed(count, "нечисловые метки");

        if (count == 1)
            return new CurveAxisLayout(new[] { 0.5 },
                new[] { labels[0].ToString("G", CultureInfo.InvariantCulture) }, true, "");

        double origin = labels[0], span = labels[count - 1] - origin;
        if (!double.IsFinite(span) || span == 0) return Indexed(count, "метки не образуют шкалу");
        bool increasing = span > 0;
        for (int i = 1; i < count; i++)
            if (increasing ? labels[i] <= labels[i - 1] : labels[i] >= labels[i - 1])
                return Indexed(count, "повтор/нарушение порядка меток");

        var fractions = new double[count];
        var displayLabels = new string[count];
        for (int i = 0; i < count; i++)
        {
            double u = (labels[i] - origin) / span;
            if (!double.IsFinite(u) || u < 0 || u > 1 || (i > 0 && u <= fractions[i - 1]))
                return Indexed(count, "метки неразличимы на шкале");
            fractions[i] = u;
            displayLabels[i] = labels[i].ToString("G", CultureInfo.InvariantCulture);
        }

        return new CurveAxisLayout(fractions, displayLabels, true, "");
    }

    private static CurveAxisLayout Indexed(int count, string reason)
    {
        var fractions = new double[count];
        var labels = new string[count];
        for (int i = 0; i < count; i++)
        {
            fractions[i] = count == 1 ? 0.5 : (double)i / (count - 1);
            labels[i] = "#" + (i + 1).ToString(CultureInfo.InvariantCulture);
        }
        return new CurveAxisLayout(fractions, labels, false, reason);
    }

    // The same normalized coordinates that render the points resolve the pointer.
    // Exact ties keep the first displayed point; outside / nonfinite input is invalid.
    public int Nearest(double fraction)
    {
        if (_fractions.Length == 0 || !double.IsFinite(fraction) || fraction < 0 || fraction > 1) return -1;
        int best = 0;
        double distance = Math.Abs(_fractions[0] - fraction);
        for (int i = 1; i < _fractions.Length; i++)
        {
            double candidate = Math.Abs(_fractions[i] - fraction);
            if (candidate >= distance) continue;
            distance = candidate;
            best = i;
        }
        return best;
    }
}
