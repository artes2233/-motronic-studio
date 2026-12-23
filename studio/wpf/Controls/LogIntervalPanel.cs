using System;
using System.Globalization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Media;
using MotronicStudio.Wpf.Models;

namespace MotronicStudio.Wpf.Controls;

/// <summary>Interval tools for the visible A run. Imported B never enters MODEL statistics.</summary>
public sealed class LogIntervalPanel : Border
{
    public static readonly DependencyProperty ChartProperty = DependencyProperty.Register(
        nameof(Chart), typeof(LogViewerControl), typeof(LogIntervalPanel),
        new PropertyMetadata(null, ChartChanged));

    public LogViewerControl? Chart
    {
        get => (LogViewerControl?)GetValue(ChartProperty);
        set => SetValue(ChartProperty, value);
    }

    private readonly TextBlock _summary = new() { FontSize = 11, FontWeight = FontWeights.SemiBold };
    private readonly TextBlock _cursor = new() { FontSize = 10.5, TextWrapping = TextWrapping.Wrap };
    private readonly UniformGrid _cards = new() { Columns = 4, Rows = 2 };
    private readonly TextBlock[] _labels = new TextBlock[8], _values = new TextBlock[8], _counts = new TextBlock[8];
    private readonly Button[] _buttons;

    public LogIntervalPanel()
    {
        SetResourceReference(BackgroundProperty, "PanelBrush");
        SetResourceReference(BorderBrushProperty, "BorderBrush");
        BorderThickness = new Thickness(0, 1, 0, 0);
        Padding = new Thickness(8, 6, 8, 6);

        var body = new StackPanel();
        Child = body;
        var actions = new WrapPanel { Margin = new Thickness(0, 0, 0, 4) };
        _buttons = new[]
        {
            MakeButton("Весь A", "Сбросить выделение; анализировать все отображаемые кадры MODEL A",
                () => Chart?.ShowWholeInterval()),
            MakeButton("◀ Кадр", "Предыдущий кадр в A", () => Chart?.MoveCursor(-1)),
            MakeButton("Кадр ▶", "Следующий кадр в A", () => Chart?.MoveCursor(1)),
            MakeButton("Начало", "Установить начало интервала на курсор", () => Chart?.SetIntervalBoundary(true)),
            MakeButton("Конец", "Установить конец интервала на курсор", () => Chart?.SetIntervalBoundary(false)),
        };
        foreach (var b in _buttons) actions.Children.Add(b);
        body.Children.Add(actions);

        _summary.SetResourceReference(TextBlock.ForegroundProperty, "TextBrush");
        body.Children.Add(_summary);
        _cursor.SetResourceReference(TextBlock.ForegroundProperty, "MutedBrush");
        _cursor.Margin = new Thickness(0, 2, 0, 4);
        body.Children.Add(_cursor);
        var caption = new TextBlock
        {
            Text = "МИН  ·  СР  ·  МАКС  (среднее по кадрам; без интерполяции)",
            FontSize = 10, Margin = new Thickness(0, 0, 0, 3)
        };
        caption.SetResourceReference(TextBlock.ForegroundProperty, "MutedBrush");
        body.Children.Add(caption);

        for (int i = 0; i < _labels.Length; i++)
        {
            var card = new Border
            {
                Margin = new Thickness(2), Padding = new Thickness(6, 4, 6, 4),
                BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(4)
            };
            card.SetResourceReference(BackgroundProperty, "Panel2Brush");
            card.SetResourceReference(BorderBrushProperty, "BorderBrush");
            var stack = new StackPanel();
            card.Child = stack;
            _labels[i] = new TextBlock { FontSize = 10.5, TextTrimming = TextTrimming.CharacterEllipsis };
            _labels[i].SetResourceReference(TextBlock.ForegroundProperty, "MutedBrush");
            _values[i] = new TextBlock
            {
                Text = "—", FontFamily = new FontFamily("Consolas"), FontSize = 11.5,
                FontWeight = FontWeights.SemiBold, TextTrimming = TextTrimming.CharacterEllipsis
            };
            _values[i].SetResourceReference(TextBlock.ForegroundProperty, "TextBrush");
            _counts[i] = new TextBlock { FontSize = 10, Text = "0 кадров", TextTrimming = TextTrimming.CharacterEllipsis };
            _counts[i].SetResourceReference(TextBlock.ForegroundProperty, "MutedBrush");
            stack.Children.Add(_labels[i]);
            stack.Children.Add(_values[i]);
            stack.Children.Add(_counts[i]);
            _cards.Children.Add(card);
        }
        body.Children.Add(_cards);
        Loaded += (_, _) => Refresh();
        Refresh();
    }

    private static Button MakeButton(string label, string tooltip, Action action)
    {
        var b = new Button
        {
            Content = label, ToolTip = tooltip, Margin = new Thickness(0, 0, 4, 3),
            Padding = new Thickness(7, 3, 7, 3), FontSize = 11, IsEnabled = false
        };
        b.SetResourceReference(StyleProperty, "DarkBtn");
        AutomationProperties.SetName(b, tooltip);
        b.Click += (_, _) => action();
        return b;
    }

    private static void ChartChanged(DependencyObject d, DependencyPropertyChangedEventArgs e)
    {
        var panel = (LogIntervalPanel)d;
        if (e.OldValue is LogViewerControl oldChart) oldChart.AnalysisChanged -= panel.Refresh;
        if (e.NewValue is LogViewerControl newChart) newChart.AnalysisChanged += panel.Refresh;
        panel.Refresh();
    }

    private static string Format(double? value, int digits) =>
        value.HasValue ? value.Value.ToString("F" + digits.ToString(CultureInfo.InvariantCulture), CultureInfo.CurrentCulture) : "—";

    private void Refresh()
    {
        var chart = Chart;
        bool hasFrames = chart != null && chart.FrameCount > 0;
        foreach (var b in _buttons) b.IsEnabled = hasFrames;
        var summary = chart?.AnalyzeModelA() ?? LogIntervalStatistics.Calculate(Array.Empty<TelemetryFrame>());
        string mode = chart?.HasInterval == true ? "Выделение" : "Весь A";
        DateTime? origin = chart?.TimeOrigin;
        if (summary.First.HasValue && summary.Last.HasValue && origin.HasValue)
        {
            double from = (summary.First.Value - origin.Value).TotalSeconds;
            double to = (summary.Last.Value - origin.Value).TotalSeconds;
            _summary.Text = $"MODEL A · {mode}: {from:F2}–{to:F2} с · Δt {to-from:F2} с · {summary.SampleCount} кадров";
        }
        else _summary.Text = $"MODEL A · {mode}: нет кадров";
        if (summary.RejectedSourceCount > 0)
            _summary.Text += $" · исключено не-MODEL: {summary.RejectedSourceCount}";
        _cursor.Text = chart != null && chart.TryGetCursor(out var frame) && origin.HasValue
            && string.Equals(frame.SourceTag, "MODEL", StringComparison.Ordinal)
            ? $"MODEL A · курсор: кадр {chart.ActiveCursorIndex + 1} · {(frame.TimestampUtc-origin.Value).TotalSeconds:F2} с. Клик — курсор, тяни по времени — интервал."
            : "Клик — курсор; тяни по времени — интервал. Импорт B не входит в расчёт.";

        for (int i = 0; i < summary.Channels.Count && i < _labels.Length; i++)
        {
            LogChannelSummary c = summary.Channels[i];
            _labels[i].Text = c.Unit.Length == 0 ? c.Name : $"{c.Name}, {c.Unit}";
            _values[i].Text = $"{Format(c.Min, c.Digits)}  ·  {Format(c.Mean, c.Digits)}  ·  {Format(c.Max, c.Digits)}";
            _values[i].ToolTip = _values[i].Text;
            _counts[i].Text = $"{c.ValidCount}/{summary.SampleCount} кадров";
        }
    }
}
