using System;
using System.Collections.Generic;

namespace MotronicStudio.Wpf.Models;

// Snapshot of only the current local catalog's original and edited values.
// Do not derive scales from a label, a file name or any live measurement.
internal static class LocalDiffView
{
    public static List<DiffRow> FromMaps(IEnumerable<CalibrationMap> maps)
    {
        var rows = new List<DiffRow>();
        foreach (var m in maps)
            AppendPair(rows, m, m.Stock, m.Values);
        return rows;
    }

    // Compare existing display values in two copies of the same local catalog.
    // The axes and unit captions belong to that catalog, never to a live source.
    internal static void AppendPair(List<DiffRow> rows, CalibrationMap m, double[,] a, double[,] b)
    {
        if (a.GetLength(0) != m.Rows || a.GetLength(1) != m.Cols ||
            b.GetLength(0) != m.Rows || b.GetLength(1) != m.Cols)
            throw new ArgumentException("Формы локальных снимков не совпадают.");
        var x = CurveAxisLayout.Create(m.XAxis, m.Cols, m.XAxisLabelsComplete);
        var y = CurveAxisLayout.Create(m.YAxis, m.Rows, m.YAxisLabelsComplete);
        for (int r = 0; r < m.Rows; r++)
            for (int c = 0; c < m.Cols; c++)
            {
                double before = a[r, c], after = b[r, c];
                if (before.Equals(after)) continue;
                string point = m.Is1D ? x.LabelAt(c) : $"{y.LabelAt(r)}×{x.LabelAt(c)}";
                rows.Add(new(m.Id, m.Name, r, c, point, before, after, after - before,
                    CalibrationMap.LocalRelativePercent(after, before), m.Decimals)
                { UnitCaption = m.ValueUnitCaption });
            }
    }

    public static List<DiffRow> Filter(IEnumerable<DiffRow> rows, string? query)
    {
        string[] words = (query ?? "").Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
        var shown = new List<DiffRow>();
        foreach (DiffRow row in rows)
        {
            bool match = Array.TrueForAll(words, word =>
                row.MapName.Contains(word, StringComparison.OrdinalIgnoreCase) ||
                row.MapId.Contains(word, StringComparison.OrdinalIgnoreCase) ||
                row.UnitCaption.Contains(word, StringComparison.OrdinalIgnoreCase) ||
                row.CellLabel.Contains(word, StringComparison.OrdinalIgnoreCase));
            if (match) shown.Add(row);
        }
        return shown;
    }
}
