using System;
using System.Globalization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Media;
using MotronicStudio.Wpf.Models;

namespace MotronicStudio.Wpf.Controls;

/// <summary>Shared elapsed-time tools for A/B. Each run has independent statistics.</summary>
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
    private readonly TextBlock _compareSummary = new() { FontSize = 11, TextWrapping = TextWrapping.Wrap };
    public event Action? OpenARequested, ClearARequested, OpenPairRequested, SavePairRequested;
    private readonly UniformGrid _cards = new() { Columns = 4, Rows = 2 };
    private readonly TextBlock[] _labels = new TextBlock[8], _values = new TextBlock[8], _counts = new TextBlock[8];
    private readonly Button[] _buttons;
    private readonly CheckBox[] _signalChecks=new CheckBox[8];
    private bool _syncingSignals;
    private readonly WrapPanel _playbackPanel;
    private readonly Button _playbackButton,_playbackStart;
    private readonly TextBlock _playbackStatus=new(){FontSize=10.5,TextWrapping=TextWrapping.Wrap};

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
            MakeButton("Весь A", "Показать весь интервал A/B",
                () => Chart?.ShowWholeInterval()),
            MakeButton("◀ Кадр", "Предыдущий кадр на общей шкале A/B", () => Chart?.MoveCursor(-1)),
            MakeButton("Кадр ▶", "Следующий кадр на общей шкале A/B", () => Chart?.MoveCursor(1)),
            MakeButton("Начало", "Установить начало интервала на курсор", () => Chart?.SetIntervalBoundary(true)),
            MakeButton("Конец", "Установить конец интервала на курсор", () => Chart?.SetIntervalBoundary(false)),
            MakeButton("+", "Приблизить шкалу времени", () => Chart?.Zoom(1)),
            MakeButton("−", "Отдалить шкалу времени", () => Chart?.Zoom(-1)),
            MakeButton("←", "Переместить окно времени влево", () => Chart?.Pan(-1)),
            MakeButton("→", "Переместить окно времени вправо", () => Chart?.Pan(1)),
            MakeButton("Масштаб 1:1", "Показать всё время", () => Chart?.Fit()),
        };
        foreach (var b in _buttons) actions.Children.Add(b);
        body.Children.Add(actions);
        var io=new WrapPanel{Margin=new Thickness(0,0,0,4)};
        foreach(var b in new[]{
            MakeButton("Открыть A", "Импортировать сохранённый CSV/MSL как A", () => OpenARequested?.Invoke()),
            MakeButton("Закрыть импорт A", "Закрыть импорт A; показать выбранную локальную историю, если доступна", () => ClearARequested?.Invoke()),
            MakeButton("Открыть A/B", "Открыть локальный JSON сравнения", () => OpenPairRequested?.Invoke()),
            MakeButton("Сохранить A/B", "Сохранить кадры A/B и состояние анализа в локальный JSON", () => SavePairRequested?.Invoke())})
        {b.IsEnabled=true;io.Children.Add(b);}
        body.Children.Add(io);
        _playbackPanel=new WrapPanel{Margin=new Thickness(0,0,0,4),Visibility=Visibility.Collapsed};
        _playbackButton=MakeButton("▶ Просмотр записи","Воспроизвести или приостановить просмотр записи 1×",
            ()=>Chart?.TogglePlayback());
        _playbackStart=MakeButton("■ К началу записи","Остановить просмотр и выбрать первый кадр интервала",
            ()=>Chart?.PlaybackToStart());
        _playbackStatus.SetResourceReference(TextBlock.ForegroundProperty,"MutedBrush");
        _playbackStatus.Margin=new Thickness(2,3,0,3);
        _playbackPanel.Children.Add(_playbackButton);_playbackPanel.Children.Add(_playbackStart);
        _playbackPanel.Children.Add(_playbackStatus);body.Children.Add(_playbackPanel);
        var signals=new WrapPanel{Margin=new Thickness(0,0,0,4)};
        var labels=LogViewerControl.SignalLabels;
        for(int i=0;i<labels.Count;i++)
        {
            int channel=i;var cb=new CheckBox{Content=labels[i],IsChecked=i<5,Margin=new Thickness(0,0,8,2),FontSize=10};
            cb.SetResourceReference(Control.ForegroundProperty,"TextBrush");AutomationProperties.SetName(cb,"Канал "+labels[i]);
            cb.Checked+=(_,_)=>{if(!_syncingSignals)Chart?.SetSignalVisible(channel,true);};
            cb.Unchecked+=(_,_)=>{if(!_syncingSignals)Chart?.SetSignalVisible(channel,false);};
            _signalChecks[i]=cb;signals.Children.Add(cb);
        }
        body.Children.Add(signals);

        _summary.SetResourceReference(TextBlock.ForegroundProperty, "TextBrush");
        body.Children.Add(_summary);
        _compareSummary.SetResourceReference(TextBlock.ForegroundProperty,"MutedBrush");body.Children.Add(_compareSummary);
        _cursor.SetResourceReference(TextBlock.ForegroundProperty, "MutedBrush");
        _cursor.Margin = new Thickness(0, 2, 0, 4);
        body.Children.Add(_cursor);
        var caption = new TextBlock
        {
            Text = "A/B · МИН · СР · МАКС  (Δ = среднее B − A; без интерполяции)",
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
        if (e.OldValue is LogViewerControl oldChart)
        {oldChart.AnalysisChanged-=panel.Refresh;oldChart.PlaybackChanged-=panel.RefreshPlaybackAndCursor;}
        if (e.NewValue is LogViewerControl newChart)
        {newChart.AnalysisChanged+=panel.Refresh;newChart.PlaybackChanged+=panel.RefreshPlaybackAndCursor;}
        panel.Refresh();
    }

    private static string Format(double? value, int digits) =>
        value.HasValue ? value.Value.ToString("F" + digits.ToString(CultureInfo.InvariantCulture), CultureInfo.CurrentCulture) : "—";

    // Playback ticks change only the cursor/status; no repeated full A/B
    // statistical scan while holding a sample or advancing presentation.
    private void RefreshPlaybackAndCursor()
    {
        var chart=Chart;
        bool explicitRecord=chart?.AOrigin is LogViewOrigin.ImportedA or LogViewOrigin.SavedModel;
        _playbackPanel.Visibility=explicitRecord?Visibility.Visible:Visibility.Collapsed;
        _playbackButton.IsEnabled=chart?.CanPlayback==true;
        _playbackStart.IsEnabled=chart?.CanPlayback==true;
        _playbackButton.Content=chart?.IsPlaybackRunning==true?"⏸ Пауза просмотра":"▶ Просмотр записи";
        _playbackStatus.Text=chart?.PlaybackStatus??"";
        if(chart!=null&&chart.TryGetCursor(out _))
        {
            string V(TelemetryFrame f)=>$"RPM {f.Rpm:0} · Нагр. {f.LoadMs:F2} · AFR {f.Afr:F2}/{f.TargetAfr:F2} · УОЗ {f.IgnDeg:F1}° · ОЖ {f.EctC:F1}°C · ДПДЗ {f.TpsPct:F1}% · {f.Vbat:F2} В";
            _cursor.Text=$"Курсор {chart.CursorElapsed:F2} с (ближайшие кадры, без интерполяции)";
            if(chart.TryGetACursor(out var fa,out double timeA))_cursor.Text+=$"\nA {timeA:F2} с: {V(fa)}";
            else _cursor.Text+="\nA: нет сопоставимого кадра";
            if(chart.TryGetCompareCursor(out var fb,out double timeB))_cursor.Text+=$"\nB {timeB:F2} с: {V(fb)}";
            else if(chart.CompareFrameCount>0)_cursor.Text+="\nB: нет сопоставимого кадра";
        }
        else _cursor.Text="Клик — курсор; тяни по времени — интервал.";
    }
    private void Refresh()
    {
        var chart = Chart;
        bool hasFrames = chart != null && chart.FrameCount > 0;
        foreach (var button in _buttons) button.IsEnabled = hasFrames;
        if(chart!=null)
        {
            // Restoring pair presentation must also restore the visible UI
            // checkboxes, without recursively changing the chart state.
            _syncingSignals=true;
            try{for(int i=0;i<_signalChecks.Length;i++)_signalChecks[i].IsChecked=chart.IsSignalVisible(i);}
            finally{_syncingSignals=false;}
        }
        var a=chart?.AnalyzeModelA()??LogIntervalStatistics.Calculate(Array.Empty<TelemetryFrame>());
        var b=chart?.AnalyzeB()??LogIntervalStatistics.Calculate(Array.Empty<TelemetryFrame>());
        string mode=chart?.HasInterval==true?"Выделение":"Всё время";
        string aName=LogViewPresentation.Label(chart?.AOrigin??LogViewOrigin.Unavailable);
        string Summary(LogIntervalSummary v,string name)
        {
            if(v.FirstElapsed.HasValue&&v.LastElapsed.HasValue)
            {double from=v.FirstElapsed.Value,to=v.LastElapsed.Value;
            return $"{name} · {mode}: {from:F2}–{to:F2} с · Δt {to-from:F2} с · {v.SampleCount} кадров";}
            return $"{name} · {mode}: нет кадров";
        }
        _summary.Text=Summary(a,aName)+(chart==null?"":" · "+chart.AClockLabel);
        _compareSummary.Text=Summary(b,"Импорт B · не текущая модель")+(chart==null?"":" · "+chart.BClockLabel)+" · пунктир розовый; шкала общая A/B для каждого канала";
        RefreshPlaybackAndCursor();
        for(int i=0;i<a.Channels.Count&&i<_labels.Length;i++)
        {
            LogChannelSummary x=a.Channels[i],y=b.Channels[i];
            _labels[i].Text=x.Unit.Length==0?x.Name:$"{x.Name}, {x.Unit}";
            string Values(LogChannelSummary z)=>$"{Format(z.Min,z.Digits)} · {Format(z.Mean,z.Digits)} · {Format(z.Max,z.Digits)}";
            _values[i].Text="A "+Values(x)+"\nB "+Values(y);_values[i].ToolTip=_values[i].Text;
            double? delta=x.Mean.HasValue&&y.Mean.HasValue?y.Mean.Value-x.Mean.Value:null;
            _counts[i].Text=$"Δ {Format(delta,x.Digits)} · A {x.ValidCount}/{a.SampleCount} · B {y.ValidCount}/{b.SampleCount}";
            _counts[i].ToolTip=_counts[i].Text;
        }
    }
}
