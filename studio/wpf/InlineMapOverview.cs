using System;
using System.Windows;
using System.Windows.Media;
using System.Windows.Controls;
using MotronicStudio.Wpf.Controls;
using MotronicStudio.Wpf.Models;

namespace MotronicStudio.Wpf;

// Render the same object edited by the table. No independent file/state reader,
// trace synthesis, transport, model, scale conversion, or bidirectional bindings.
internal static class InlineMapOverview
{
    internal static void Show(Border band, Border host, TextBlock caption, CalibrationMap? map, int row, int col)
    {
        if (map is null || map.Rows == 0 || map.Cols == 0)
        {
            host.Child = null;
            band.Visibility = Visibility.Collapsed;
            caption.Text = "";
            return;
        }

        band.Visibility = Visibility.Visible;
        bool vector = map.Is1D || map.Rows == 1;
        caption.Text = $"{(vector ? "Кривая" : "Поверхность")} · {map.DimensionLabel} · локальная карта, не телеметрия";
        if (vector)
        {
            var plot = host.Child as Curve2DControl;
            if (plot is null) host.Child = plot = new Curve2DControl();
            plot.UpdateState(map, row, col);
        }
        else
        {
            var plot = host.Child as Surface3DControl;
            if (plot is null) host.Child = plot = new Surface3DControl();
            plot.UpdateState(map, row, col, -1, -1, "обзор карты без live-трекинга");
        }
    }
}

internal static class LocalMapHeat
{
    // Fixed visual stops only. Numeric min/max, units and cell selection remain the editor's.
    private static readonly Color[] Stops = {
        Color.FromRgb(58,128,194), Color.FromRgb(73,184,188), Color.FromRgb(133,202,127),
        Color.FromRgb(234,215,101), Color.FromRgb(241,156,68), Color.FromRgb(213,76,66)
    };

    internal static Color Fill(double t)
    {
        if (!double.IsFinite(t)) return Color.FromRgb(52,65,78);
        double s = Math.Clamp(t, 0, 1) * (Stops.Length - 1);
        int i = Math.Min((int)s, Stops.Length - 2);
        double f = s - i;
        Color a = Stops[i], b = Stops[i+1];
        byte Mix(byte u, byte v) => (byte)Math.Round(u + (v-u) * f);
        return Color.FromRgb(Mix(a.R,b.R), Mix(a.G,b.G), Mix(a.B,b.B));
    }

    internal static Brush Ink(Color fill)
    {
        static double Linear(byte c) {
            double s = c / 255.0;
            return s <= .04045 ? s / 12.92 : Math.Pow((s + .055) / 1.055, 2.4);
        }
        double y = .2126 * Linear(fill.R) + .7152 * Linear(fill.G) + .0722 * Linear(fill.B);
        return (y + .05) / .05 >= 1.05 / (y + .05) ? Brushes.Black : Brushes.White;
    }
}
