using System;
using System.Collections.Generic;

namespace MotronicStudio.Wpf.Models;

public sealed class CalibrationMap
{
    public required string Id { get; init; }
    public required string Group { get; init; }
    public required string Name { get; init; }
    public string Description { get; init; } = "";
    public required string Unit { get; init; }
    public required double Step { get; init; }
    public required int Decimals { get; init; }
    public required double Min { get; init; }
    public required double Max { get; init; }
    public required bool Is1D { get; init; }
    public required string XLabel { get; init; }
    public required string YLabel { get; init; }
    public required double[] XAxis { get; init; }
    public required double[] YAxis { get; init; }
    // Presentation provenance only. Demo axes are explicit; imported axes can lack labels.
    public bool XAxisLabelsComplete { get; init; } = true;
    public bool YAxisLabelsComplete { get; init; } = true;
    public string XAxisCaption => AxisCaption(XLabel, XAxisLabelsComplete);
    public string YAxisCaption => AxisCaption(YLabel, YAxisLabelsComplete);
    // The imported description is not evidence of physical scaling. Even fully
    // populated axis labels remain declarations until independently validated.
    public string ValueUnitCaption => IsBinaryBacked
        ? (string.IsNullOrWhiteSpace(Unit) ? "единицы не указаны" : Unit) + " (XDF: не подтверждено)"
        : Unit + " (демо)";
    private string AxisCaption(string label, bool complete) => !IsBinaryBacked ? label :
        complete
            ? (string.IsNullOrWhiteSpace(label) ? "ось" : label) + " (XDF: не подтверждено)"
            : (string.IsNullOrWhiteSpace(label) ? "ось" : label) + " (индексы/неполный XDF)";
    public required double[,] Stock { get; init; }
    public required double[,] Values { get; set; }

    // Binary / XDF binding (null for demo maps)
    public int? BinOffset { get; init; }
    public int Bits { get; init; } = 8;
    public bool IsSigned { get; init; }
    public bool IsLittleEndian { get; init; }
    public string Equation { get; init; } = "X";

    public int Rows => Values.GetLength(0);
    public int Cols => Values.GetLength(1);
    public string DimensionLabel => Is1D ? $"1×{Cols}" : $"{Rows}×{Cols}";
    public bool IsBinaryBacked => BinOffset.HasValue;

    public double[,] CloneValues()
    {
        var copy = new double[Rows, Cols];
        Array.Copy(Values, copy, Values.Length);
        return copy;
    }

    // Read-only overview of the numbers already visible in this local editor.
    // No decoding, interpolation, unit conversion or proof of physical scaling.
    public string LocalNumericSummary(bool xUsesCatalogValues, bool yUsesCatalogValues)
    {
        var culture = System.Globalization.CultureInfo.InvariantCulture;
        string format = $"F{Math.Clamp(Decimals, 0, 15)}";
        int finite = 0;
        double min = double.PositiveInfinity, max = double.NegativeInfinity;
        foreach (double value in Values)
        {
            if (!double.IsFinite(value)) continue;
            finite++;
            min = Math.Min(min, value);
            max = Math.Max(max, value);
        }
        string cells = finite == 0 ? "нет числовых значений" :
            min == max ? min.ToString(format, culture) :
            min.ToString(format, culture) + " … " + max.ToString(format, culture);
        string Axis(string label, double[] values, int count, bool admitted, bool complete)
        {
            if (count == 0) return "нет меток";
            if (!admitted || !complete || values.Length != count ||
                Array.Exists(values, v => !double.IsFinite(v)))
                return count == 1 ? "#1 (физ. шкала неизвестна)" :
                    $"#1 … #{count} (физ. шкала неизвестна)";
            string first = values[0].ToString("G", culture);
            string last = values[count - 1].ToString("G", culture);
            string range = count == 1 ? first : first + " … " + last;
            return (string.IsNullOrWhiteSpace(label) ? "ось" : label) + " " + range;
        }
        string origin = IsBinaryBacked ? "Локальный XDF: шкала автора не подтверждена" :
            "Локальная демо-карта: не показания ЭБУ";
        string x = Axis(XLabel, XAxis, Cols, xUsesCatalogValues, XAxisLabelsComplete);
        string y = Is1D ? "" : " · Y: " + Axis(YLabel, YAxis, Rows, yUsesCatalogValues, YAxisLabelsComplete);
        return $"{origin} · Ячейки: {cells} {ValueUnitCaption} ({finite}/{Values.Length}) · X: {x}{y}";
    }

    public bool IsCellModified(int row, int col) => !Values[row, col].Equals(Stock[row, col]);

    // Local editor comparisons use the same exact values as the undo snapshot.
    // Keep the declared precision normally, but do not turn a real edit into ±0.
    public static string FormatLocalValue(double value, int decimals) => double.IsFinite(value)
        ? value.ToString($"F{Math.Clamp(decimals, 0, 15)}", System.Globalization.CultureInfo.InvariantCulture)
        : "—";

    public static string FormatLocalDelta(double current, double stock, int decimals)
    {
        if (!double.IsFinite(current) || !double.IsFinite(stock)) return "—";
        if (current.Equals(stock)) return "0";
        double delta = current - stock;
        if (!double.IsFinite(delta)) return "—";
        var culture = System.Globalization.CultureInfo.InvariantCulture;
        string sign = delta > 0 ? "+" : "−";
        double magnitude = Math.Abs(delta);
        int digits = Math.Clamp(decimals, 0, 15);
        return sign + (Math.Round(magnitude, digits) == 0
            ? magnitude.ToString("0.###E+0", culture)
            : magnitude.ToString("F" + digits, culture));
    }

    public static double LocalRelativePercent(double current, double stock)
    {
        if (stock == 0 || !double.IsFinite(stock) || !double.IsFinite(current)) return double.NaN;
        double pct = (current - stock) / stock * 100;
        return double.IsFinite(pct) ? pct : double.NaN;
    }

    public int CountModified()
    {
        int n = 0;
        for (int r = 0; r < Rows; r++)
            for (int c = 0; c < Cols; c++)
                if (IsCellModified(r, c)) n++;
        return n;
    }

    public void ResetToStock()
    {
        Array.Copy(Stock, Values, Stock.Length);
    }

    public static List<CalibrationMap> CreateDemoMaps()
    {
        double[] rpm = { 800, 1000, 1250, 1500, 2000, 2500, 3000, 3600, 4200, 4800, 5600, 6400 };
        double[] load = { 1.2, 1.8, 2.5, 3.2, 4.0, 4.8, 5.6, 6.4, 7.2, 8.0, 8.8, 9.6 };
        double[] ect = { -20, -10, 0, 15, 30, 45, 60, 75, 85, 92, 100, 110 };

        double[,] Make2D(int rows, int cols, Func<int, int, double> fn, int dec)
        {
            var g = new double[rows, cols];
            for (int r = 0; r < rows; r++)
                for (int c = 0; c < cols; c++)
                    g[r, c] = Math.Round(fn(r, c), dec);
            return g;
        }

        CalibrationMap Build(string id, string grp, string name, string unit, double step, int dec,
            double min, double max, bool is1d, string xl, string yl, double[] xa, double[] ya, double[,] stock)
        {
            var vals = new double[stock.GetLength(0), stock.GetLength(1)];
            Array.Copy(stock, vals, stock.Length);
            return new CalibrationMap
            {
                Id = id, Group = grp, Name = name, Unit = unit, Step = step, Decimals = dec,
                Min = min, Max = max, Is1D = is1d, XLabel = xl, YLabel = yl, XAxis = xa, YAxis = ya,
                Stock = stock, Values = vals
            };
        }

        return new List<CalibrationMap>
        {
            Build("fuel_main", "Топливо", "Основная топливная карта (демо)", "мс", 0.1, 2, 0.5, 24.0, false, "RPM", "Нагрузка", rpm, load,
                Make2D(12, 12, (r, c) => 1.9 + r * 0.92 + Math.Sin(c * 0.42) * (0.4 + r * 0.12) + c * 0.08, 2)),
            Build("afr_target", "Топливо", "Целевой AFR (демо)", "AFR", 0.1, 1, 10.5, 16.5, false, "RPM", "Нагрузка", rpm, load,
                Make2D(12, 12, (r, c) => r >= 9 ? 12.6 - (c > 8 ? 0.2 : 0) : r >= 7 ? 13.3 - (r - 7) * 0.25 : 14.7 - Math.Max(0, r - 4) * 0.18, 1)),
            Build("ign_main", "Зажигание", "УОЗ (демо)", "°", 0.5, 1, -5, 48, false, "RPM", "Нагрузка", rpm, load,
                Make2D(12, 12, (r, c) => 11 + c * 2.15 - r * 1.15 + Math.Sin(c * 0.5) * 1.2, 1)),
            Build("warmup_fuel", "Топливо", "Пусковое обогащение (демо)", "%", 1, 0, -20, 180, true, "ДТОЖ °C", "%", ect, new[] { 0.0 },
                Make2D(1, 12, (_, c) => ect[c] >= 80 ? 0 : Math.Pow((80 - ect[c]) / 100.0, 1.35) * 115, 0)),
            Build("ign_ect", "Зажигание", "Коррекция УОЗ по ДТОЖ (демо)", "°", 0.5, 1, -12, 12, true, "ДТОЖ °C", "°", ect, new[] { 0.0 },
                Make2D(1, 12, (_, c) => ect[c] < 20 ? 3.5 : ect[c] < 70 ? 1.5 : ect[c] > 98 ? -(ect[c] - 98) * 0.4 : 0, 1)),
            Build("idle_rpm", "Холостой ход", "Уставка оборотов ХХ (демо)", "об/мин", 10, 0, 600, 1500, true, "ДТОЖ °C", "RPM", ect, new[] { 0.0 },
                Make2D(1, 12, (_, c) => ect[c] >= 75 ? 760 : 760 + (75 - ect[c]) * 4.2, 0))
        };
    }
}

public sealed record UndoSnapshot(string MapId, double[,] Values);
public sealed record DiffRow(string MapId, string MapName, int Row, int Col, string Point, double Stock, double Current, double Delta, double Pct, int Decimals)
{
    public string UnitCaption { get; init; } = "";
    public string CellLabel => $"#{Row + 1} / #{Col + 1}";
    private bool NeedsExactPair => double.IsFinite(Stock) && double.IsFinite(Current) &&
        !Stock.Equals(Current) &&
        CalibrationMap.FormatLocalValue(Stock, Decimals) == CalibrationMap.FormatLocalValue(Current, Decimals);
    public string StockDisplay => NeedsExactPair ? Stock.ToString("R", System.Globalization.CultureInfo.InvariantCulture)
        : CalibrationMap.FormatLocalValue(Stock, Decimals);
    public string CurrentDisplay => NeedsExactPair ? Current.ToString("R", System.Globalization.CultureInfo.InvariantCulture)
        : CalibrationMap.FormatLocalValue(Current, Decimals);
    public string DeltaDisplay => CalibrationMap.FormatLocalDelta(Current, Stock, Decimals);
    public string PctDisplay => double.IsFinite(Pct)
        ? Pct.ToString(Pct != 0 && Math.Round(Pct, 1) == 0 ? "0.###E+0" : "F1",
            System.Globalization.CultureInfo.InvariantCulture) + "%"
        : "—";
}
