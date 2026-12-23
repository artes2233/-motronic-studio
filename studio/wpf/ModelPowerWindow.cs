using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;
using MotronicStudio.Wpf.Models;

namespace MotronicStudio.Wpf;

// Native non-modal read-only view. It does not own an engine, sample loop or timer.
internal sealed class ModelPowerWindow : Window
{
    private readonly LocalModelPowerHistory history;
    private readonly Func<bool> canStartNow;
    private readonly TextBlock status = new() { TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 5, 0, 6) };
    private readonly TextBlock rpm = new(), torque = new(), power = new(), peak = new();
    private readonly TextBlock traceLabel = new() { TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 8, 0, 4) };
    private readonly Button start, stop, clear;
    private readonly PowerPlot plot = new();
    private bool fresh;
    private string reason = "ожидание принятого локального кадра";

    internal ModelPowerWindow(LocalModelPowerHistory history, Func<bool> canStartNow)
    {
        this.history = history;
        this.canStartNow = canStartNow;
        Title = "Motronic Studio · Модельная мощность";
        Width = 870; Height = 600; MinWidth = 460; MinHeight = 460;
        ShowInTaskbar = false; WindowStartupLocation = WindowStartupLocation.CenterOwner;
        UseLayoutRounding = true;
        SetResourceReference(BackgroundProperty, "BgBrush");
        SetResourceReference(ForegroundProperty, "TextBrush");

        var root = new Grid { Margin = new Thickness(14) };
        root.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        root.RowDefinitions.Add(new RowDefinition { Height = new GridLength(1, GridUnitType.Star) });
        var head = new StackPanel();
        head.Children.Add(new TextBlock { Text = "МОДЕЛЬНАЯ МОЩНОСТЬ · PLANT_ONLY", FontSize = 19, FontWeight = FontWeights.SemiBold });
        head.Children.Add(new TextBlock
        {
            Text = "Расчёт P = M × ω по результирующему моменту локальной модели. Включает модельные потери, нагрузку и ограничения; не мощность двигателя на стенде и не показания ЭБУ. Запись очищается при паузе, потере кадра, смене источника или сбросе модели.",
            TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 4, 0, 0)
        });
        status.SetResourceReference(ForegroundProperty, "MutedBrush");
        AutomationProperties.SetName(status, "Доступность модельной мощности");
        head.Children.Add(status);
        var cards = new WrapPanel { Margin = new Thickness(0, 0, 0, 4) };
        void Card(string label, TextBlock value)
        {
            var box = new StackPanel { Width = 185, Margin = new Thickness(0, 2, 6, 2) };
            var caption = new TextBlock { Text = label, TextWrapping = TextWrapping.Wrap, FontSize = 11 };
            caption.SetResourceReference(ForegroundProperty, "MutedBrush");
            value.FontSize = 21; value.FontWeight = FontWeights.SemiBold;
            value.Text = "—"; AutomationProperties.SetName(value, label);
            box.Children.Add(caption); box.Children.Add(value);
            var panel = new Border { Child = box, Padding = new Thickness(8, 4, 4, 4), Margin = new Thickness(0, 0, 5, 4), CornerRadius = new CornerRadius(4) };
            panel.SetResourceReference(Border.BackgroundProperty, "Panel2Brush");
            cards.Children.Add(panel);
        }
        Card("Обороты, об/мин", rpm);
        Card("Результирующий момент, Н·м", torque);
        Card("Расчётная мощность, кВт", power);
        Card("Максимум трассы, кВт", peak);
        head.Children.Add(cards);
        var actions = new WrapPanel();
        Button ActionButton(string text, string name)
        {
            var b = new Button { Content = text, Padding = new Thickness(8, 4, 8, 4), Margin = new Thickness(0, 0, 6, 4) };
            b.SetResourceReference(FrameworkElement.StyleProperty, "DarkBtn");
            AutomationProperties.SetName(b, name);
            actions.Children.Add(b);
            return b;
        }
        start = ActionButton("Начать запись MODEL", "Начать запись модельной мощности");
        stop = ActionButton("Стоп записи", "Остановить запись модельной мощности");
        clear = ActionButton("Очистить запись", "Очистить запись модельной мощности");
        head.Children.Add(actions);
        head.Children.Add(traceLabel);
        root.Children.Add(head);
        Grid.SetRow(plot, 1); root.Children.Add(plot);
        AutomationProperties.SetName(plot, "Трасса расчётной мощности MODEL, кВт от времени");
        Content = root;

        start.Click += (_, _) => { if (fresh && canStartNow()) history.StartCapture(); RenderState(); };
        stop.Click += (_, _) => { history.StopCapture(); RenderState(); };
        clear.Click += (_, _) => { history.ClearCapture(); RenderState(); };
        RenderState();
    }

    internal void Present(bool currentAccepted, string unavailableReason)
    {
        fresh = currentAccepted && history.Latest.HasValue;
        reason = unavailableReason;
        RenderState();
    }

    private void RenderState()
    {
        var latest = fresh ? history.Latest : null;
        string Number(double value, string unit) => value.ToString("0.0", CultureInfo.CurrentCulture) + " " + unit;
        rpm.Text = latest is ModelPowerPoint p ? Number(p.Rpm, "об/мин") : "—";
        torque.Text = latest is ModelPowerPoint m ? Number(m.NetMomentNm, "Н·м") : "—";
        power.Text = latest is ModelPowerPoint k ? Number(k.PowerKw, "кВт") : "—";
        peak.Text = history.PeakKw is double max ? Number(max, "кВт") : "—";
        status.Text = latest.HasValue ? "PLANT_ONLY · принят текущий локальный кадр" : "UNAVAILABLE · " + reason;
        start.IsEnabled = latest.HasValue && canStartNow() && !history.IsCapturing && history.Captured.Count == 0;
        stop.IsEnabled = history.IsCapturing;
        clear.IsEnabled = !history.IsCapturing && history.Captured.Count > 0;
        traceLabel.Text = history.ShowingCapture
            ? (history.IsCapturing ? "Запись локальной модели" : "Запись остановлена · та же локальная история") +
                $" · {history.Captured.Count}/{LocalModelPowerHistory.CaptureCapacity} кадров"
            : $"Последние локальные кадры · {history.Live.Count}/{LocalModelPowerHistory.LiveCapacity}";
        plot.SetPoints(history.Displayed);
    }

    // This plot receives only the existing presentation history, never a model/source.
    private sealed class PowerPlot : FrameworkElement
    {
        private ModelPowerPoint[] points = Array.Empty<ModelPowerPoint>();
        internal void SetPoints(IReadOnlyList<ModelPowerPoint> view)
        {
            points = view.ToArray();
            InvalidateVisual();
        }

        protected override void OnRender(DrawingContext dc)
        {
            base.OnRender(dc);
            double width = ActualWidth, height = ActualHeight;
            if (width <= 0 || height <= 0) return;
            Brush Resource(string key, Brush fallback) => TryFindResource(key) as Brush ?? fallback;
            var fill = Resource("PanelBrush", Brushes.White);
            var ink = Resource("TextBrush", Brushes.Black);
            var muted = Resource("MutedBrush", Brushes.Gray);
            var line = Resource("SkyBrush", Brushes.DeepSkyBlue);
            dc.DrawRectangle(fill, null, new Rect(0, 0, width, height));
            void Label(string text, double x, double y, Brush color)
            {
                var ft = new FormattedText(text, CultureInfo.CurrentCulture, FlowDirection.LeftToRight,
                    new Typeface("Segoe UI"), 11, color, VisualTreeHelper.GetDpi(this).PixelsPerDip);
                dc.DrawText(ft, new Point(x, y));
            }
            double left = 72, top = 24, right = width - 16, bottom = height - 30;
            if (right <= left || bottom <= top) { Label("Увеличьте окно", 8, 8, muted); return; }
            dc.DrawRectangle(null, new Pen(muted, .7), new Rect(left, top, right-left, bottom-top));
            Label("кВт", 8, 4, ink); Label("Время от первой точки, с", left, bottom + 10, ink);
            if (points.Length == 0) { Label("Нет принятых точек MODEL", left+8, top+12, muted); return; }
            double t0 = points[0].Seconds, span = Math.Max(.01, points[^1].Seconds - t0);
            double lo = Math.Min(0, points.Min(p => p.PowerKw)), hi = Math.Max(0, points.Max(p => p.PowerKw));
            if (hi == lo) { hi = .5; lo = -.5; }
            // Finite normal model samples are bounded by the local calculation. Normalized
            // arithmetic keeps exceptionally large test values from overflowing the plot.
            double scale = Math.Max(Math.Abs(hi), Math.Abs(lo));
            double normalizedLow = lo / scale, normalizedSpan = hi / scale - normalizedLow;
            Point Position(ModelPowerPoint p) => new(left + (right-left) * ((p.Seconds-t0)/span),
                bottom - (bottom-top) * (p.PowerKw/scale - normalizedLow)/normalizedSpan);
            double y0 = bottom - (bottom-top) * (-normalizedLow)/normalizedSpan;
            dc.DrawLine(new Pen(muted, .7), new Point(left,y0), new Point(right,y0));
            Label(hi.ToString("0.0",CultureInfo.CurrentCulture), 8, top, ink);
            Label(lo.ToString("0.0",CultureInfo.CurrentCulture), 8, bottom-14, ink);
            Label("0", left, bottom+1, muted);
            Label(span.ToString("0.0",CultureInfo.CurrentCulture), Math.Max(left,right-52), bottom+1, muted);
            var geometry = new StreamGeometry();
            using (var ctx = geometry.Open())
            {
                ctx.BeginFigure(Position(points[0]), false, false);
                for (int i = 1; i < points.Length; i++) ctx.LineTo(Position(points[i]), true, false);
            }
            geometry.Freeze();
            dc.DrawGeometry(null, new Pen(line, 1.6), geometry);
            dc.DrawEllipse(line, null, Position(points[^1]), 3, 3);
        }
    }
}
