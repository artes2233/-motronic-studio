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
    public event Action? SaveCsvRequested, SaveMslRequested, OpenBRequested, ClearBRequested;
    private readonly Button _closeAButton,_saveCsvButton,_saveMslButton,_clearBButton,_savePairButton;
    private readonly TextBlock _sourceAChip=new(){FontSize=10.5,TextWrapping=TextWrapping.Wrap};
    private readonly TextBlock _sourceBChip=new(){FontSize=10.5,TextWrapping=TextWrapping.Wrap};
    private readonly UniformGrid _cards = new() { Columns = 4, Rows = 2 };
    private readonly TextBlock[] _labels = new TextBlock[8], _values = new TextBlock[8], _counts = new TextBlock[8];
    private readonly Button[] _buttons;
    private readonly Button _previousEvent,_nextEvent;
    private readonly TextBlock _eventStatus=new(){FontSize=10.5,TextWrapping=TextWrapping.Wrap};
    private readonly CheckBox[] _signalChecks=new CheckBox[8];
    private bool _syncingSignals;
    private readonly WrapPanel _playbackPanel;
    private readonly Button _playbackButton,_playbackStart;
    private readonly TextBlock _playbackStatus=new(){FontSize=10.5,TextWrapping=TextWrapping.Wrap};
    private readonly Slider _recordedCursor=new(){Minimum=0,Width=150,SmallChange=1,LargeChange=1,
        TickFrequency=1,IsSnapToTickEnabled=true,IsMoveToPointEnabled=true,IsEnabled=false,
        Margin=new Thickness(4,0,4,3),VerticalAlignment=VerticalAlignment.Center};
    private readonly TextBlock _recordedCursorLabel=new(){FontSize=10.5,VerticalAlignment=VerticalAlignment.Center};
    private bool _syncingRecordedCursor;

    public LogIntervalPanel()
    {
        SetResourceReference(BackgroundProperty, "PanelBrush");
        SetResourceReference(BorderBrushProperty, "BorderBrush");
        BorderThickness = new Thickness(0, 1, 0, 0);
        Padding = new Thickness(8, 6, 8, 6);

        var body = new StackPanel();
        Child = body;
        // Persistent comparison toolbar belongs to the chart pane, not
        // the hideable local AutoTune settings column.
        var chips=new WrapPanel{Margin=new Thickness(0,0,0,4)};
        chips.Children.Add(MakeSourceChip(_sourceAChip,"Источник A"));
        chips.Children.Add(MakeSourceChip(_sourceBChip,"Источник B"));
        body.Children.Add(chips);
        var io=new WrapPanel{Margin=new Thickness(0,0,0,4)};
        var openA=MakeButton("Открыть A","Импортировать сохранённый CSV/MSL как A",()=>OpenARequested?.Invoke());
        _closeAButton=MakeButton("Закрыть импорт A","Закрыть импорт A; показать выбранную локальную историю, если доступна",()=>ClearARequested?.Invoke());
        _saveCsvButton=MakeButton("Сохранить A .csv","Сохранить видимые кадры A в локальный CSV",()=>SaveCsvRequested?.Invoke());
        _saveMslButton=MakeButton("Сохранить A .msl","Сохранить видимые кадры A в локальный MSL",()=>SaveMslRequested?.Invoke());
        var openB=MakeButton("Открыть B","Импортировать сохранённый CSV/MSL отдельно как B",()=>OpenBRequested?.Invoke());
        _clearBButton=MakeButton("Закрыть B","Очистить сравниваемый импорт B без изменения A",()=>ClearBRequested?.Invoke());
        var openPair=MakeButton("Открыть A/B","Открыть локальный JSON сравнения",()=>OpenPairRequested?.Invoke());
        _savePairButton=MakeButton("Сохранить A/B","Сохранить кадры A/B и состояние анализа в локальный JSON",()=>SavePairRequested?.Invoke());
        foreach(var button in new[]{openA,_closeAButton,_saveCsvButton,_saveMslButton,openB,_clearBButton,openPair,_savePairButton})
            io.Children.Add(button);
        openA.IsEnabled=openB.IsEnabled=openPair.IsEnabled=true;
        body.Children.Add(io);
        var actions = new WrapPanel { Margin = new Thickness(0, 0, 0, 4) };
        _buttons = new[]
        {
            MakeButton("Весь интервал A/B", "Сбросить границы статистики A/B, не меняя масштаб графика",
                () => Chart?.ShowWholeInterval()),
            MakeButton("◀ Кадр", "Предыдущий кадр на общей шкале A/B", () => Chart?.MoveCursor(-1)),
            MakeButton("Кадр ▶", "Следующий кадр на общей шкале A/B", () => Chart?.MoveCursor(1)),
            MakeButton("Начало", "Установить начало интервала на курсор", () => Chart?.SetIntervalBoundary(true)),
            MakeButton("Конец", "Установить конец интервала на курсор", () => Chart?.SetIntervalBoundary(false)),
            MakeButton("+", "Приблизить шкалу времени", () => Chart?.Zoom(1)),
            MakeButton("−", "Отдалить шкалу времени", () => Chart?.Zoom(-1)),
            MakeButton("←", "Переместить окно времени влево", () => Chart?.Pan(-1)),
            MakeButton("→", "Переместить окно времени вправо", () => Chart?.Pan(1)),
            MakeButton("Всё время на графике", "Показать всю шкалу времени, не меняя интервал анализа", () => Chart?.Fit()),
        };
        foreach (var b in _buttons) actions.Children.Add(b);
        _previousEvent=MakeButton("◀ Событие","Предыдущее наблюдение ведущей серии; интервал A/B не меняется",
            ()=>Chart?.MoveEvent(-1));
        _nextEvent=MakeButton("Событие ▶","Следующее наблюдение ведущей серии; интервал A/B не меняется",
            ()=>Chart?.MoveEvent(1));
        actions.Children.Add(_previousEvent);actions.Children.Add(_nextEvent);
        body.Children.Add(actions);
        _eventStatus.SetResourceReference(TextBlock.ForegroundProperty,"MutedBrush");
        _eventStatus.Margin=new Thickness(0,0,0,4);
        _eventStatus.ToolTip="Метки ведущей серии: янтарная — разрыв более 0,5 с; фиолетовая — наблюдаемое снижение RPM. "+
            "Иллюстративное правило: пик за 0,6 с непрерывных конечных кадров, снижение не менее 200 об/мин и 15%, "+
            "не менее трёх кадров за 0,2 с. По разрывам и отсутствующим значениям снижение не определяется. Не DTC.";
        body.Children.Add(_eventStatus);
        _playbackPanel=new WrapPanel{Margin=new Thickness(0,0,0,4),Visibility=Visibility.Collapsed};
        _playbackButton=MakeButton("▶ Просмотр записи","Воспроизвести или приостановить просмотр записи 1×",
            ()=>Chart?.TogglePlayback());
        _playbackStart=MakeButton("■ К началу записи","Остановить просмотр и выбрать первый кадр интервала",
            ()=>Chart?.PlaybackToStart());
        _playbackStatus.SetResourceReference(TextBlock.ForegroundProperty,"MutedBrush");
        _playbackStatus.Margin=new Thickness(2,3,0,3);
        _playbackPanel.Children.Add(_playbackButton);_playbackPanel.Children.Add(_playbackStart);
        _recordedCursor.ToolTip="Курсор кадров A/B. Выбирает фактический кадр ведущей записи; время видно рядом. Без интерполяции.";
        AutomationProperties.SetName(_recordedCursor,"Курсор кадров A/B");
        _recordedCursor.ValueChanged+=(_,e)=>{
            if(!_syncingRecordedCursor&&Chart?.CanScrubRecorded==true)
                Chart.SeekRecordedFrame((int)Math.Round(e.NewValue));
        };
        _recordedCursorLabel.SetResourceReference(TextBlock.ForegroundProperty,"MutedBrush");
        _recordedCursorLabel.Margin=new Thickness(0,0,6,3);
        _playbackPanel.Children.Add(_recordedCursor);_playbackPanel.Children.Add(_recordedCursorLabel);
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

    private static Border MakeSourceChip(TextBlock text,string name)
    {
        text.SetResourceReference(TextBlock.ForegroundProperty,"TextBrush");
        AutomationProperties.SetName(text,name);
        var chip=new Border{Child=text,Padding=new Thickness(7,4,7,4),
            Margin=new Thickness(0,0,5,3),BorderThickness=new Thickness(1),CornerRadius=new CornerRadius(5)};
        chip.SetResourceReference(BackgroundProperty,"Panel2Brush");
        chip.SetResourceReference(BorderBrushProperty,"BorderBrush");
        return chip;
    }
    internal string SourceAChipLabel=>_sourceAChip.Text;
    internal string SourceBChipLabel=>_sourceBChip.Text;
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
        // Programmatic cursor updates (timer, frame buttons, open/close A/B)
        // must not seek again or cancel playback.
        int frameCount=explicitRecord?(chart?.FrameCount??0):0;
        _syncingRecordedCursor=true;
        try
        {
            _recordedCursor.IsEnabled=chart?.CanScrubRecorded==true;
            _recordedCursor.Maximum=Math.Max(0,frameCount-1);
            _recordedCursor.LargeChange=Math.Max(1,frameCount/10);
            _recordedCursor.Value=frameCount>0?Math.Max(0,chart!.ActiveCursorIndex):0;
        }
        finally{_syncingRecordedCursor=false;}
        _recordedCursorLabel.Text=frameCount>0
            ? $"Кадр {chart!.ActiveCursorIndex+1}/{frameCount} · {chart.CursorElapsed:F2} с"
            : "Кадры отсутствуют";
        _previousEvent.IsEnabled=chart?.CanPreviousEvent==true;
        _nextEvent.IsEnabled=chart?.CanNextEvent==true;
        _eventStatus.Text=chart?.EventStatus??"Наблюдения (не DTC) · нет кадров";
        if(chart!=null&&chart.TryGetCursor(out _))
        {
            string V(TelemetryFrame f)=>$"RPM {f.Rpm:0} · Нагр. {LogObservation.Text(f, f.LoadMs, "F2")} · AFR {LogObservation.Text(f, f.Afr, "F2")}/{LogObservation.Text(f, f.TargetAfr, "F2")} · УОЗ {LogObservation.Text(f, f.IgnDeg, "F1", "°")} · ОЖ {f.EctC:F1}°C · ДПДЗ {f.TpsPct:F1}% · {f.Vbat:F2} В";
            _cursor.Text=$"Курсор {chart.CursorElapsed:F2} с (○ A, □ B: ближайшие кадры внутри непрерывных участков, без интерполяции)";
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
        bool hasA=chart!=null&&chart.AFrameCount>0,hasB=chart!=null&&chart.CompareFrameCount>0;
        _closeAButton.IsEnabled=chart?.IsImportedA==true;
        _saveCsvButton.IsEnabled=_saveMslButton.IsEnabled=hasA;
        _clearBButton.IsEnabled=hasB;
        _savePairButton.IsEnabled=hasFrames;
        var origin=chart?.AOrigin??LogViewOrigin.Unavailable;
        string aSource=origin switch
        {
            LogViewOrigin.CurrentModel=>"A · PLANT_ONLY · текущий MODEL",
            LogViewOrigin.RecordingModel=>"A · PLANT_ONLY · запись MODEL",
            LogViewOrigin.SavedModel=>"A · RECORDED_PLANT_ONLY",
            LogViewOrigin.ImportedA=>"A · IMPORTED_LOG",
            _=>"A · UNAVAILABLE"
        };
        _sourceAChip.Text=$"{aSource} · {chart?.AFrameCount??0} кадров";
        _sourceAChip.ToolTip=LogViewPresentation.Label(origin);
        _sourceBChip.Text=hasB?$"B · IMPORTED_LOG · {chart!.CompareFrameCount} кадров":"B · нет импорта";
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
        _summary.Text=Summary(a,aName)+(chart==null?"":" · "+chart.AClockLabel)+(origin==LogViewOrigin.ImportedA?" · "+LogObservation.ImportNote:"");
        _compareSummary.Text=Summary(b,"Импорт B · не текущая модель")+(chart==null?"":" · "+chart.BClockLabel)+" · пунктир розовый; шкала общая A/B для каждого канала"+(hasB?" · "+LogObservation.ImportNote:"");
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
