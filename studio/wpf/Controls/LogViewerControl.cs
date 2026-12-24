using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Linq;
using System.Windows;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Threading;
using MotronicStudio.Wpf.Models;

namespace MotronicStudio.Wpf.Controls;

public sealed class LogViewerControl : FrameworkElement
{
    private IReadOnlyList<TelemetryFrame> _frames=Array.Empty<TelemetryFrame>(), _compareFrames=Array.Empty<TelemetryFrame>();
    private static double Duration(IReadOnlyList<TelemetryFrame> data)=>data.Count==0?0:LogTimeline.Elapsed(data,data.Count-1);
    private IReadOnlyList<TelemetryFrame> Primary=>_frames.Count>0&&(_compareFrames.Count==0||Duration(_frames)>=Duration(_compareFrames))?_frames:_compareFrames;
    private IReadOnlyList<TelemetryFrame>? _previousPrimary;
    private LogViewOrigin _aOrigin=LogViewOrigin.Unavailable;
    private int _cursorIndex=-1;
    // Cache each immutable import/recorded snapshot independently; live
    // local rolling samples invalidate via count/endpoints, not cursor ticks.
    private sealed class EventCache
    {
        private IReadOnlyList<TelemetryFrame>? _data;
        private int _count;
        private TelemetryFrame _first,_last;
        internal IReadOnlyList<LocalLogEvent> Events{get;private set;}=Array.Empty<LocalLogEvent>();
        internal void Update(IReadOnlyList<TelemetryFrame> data)
        {
            if(ReferenceEquals(_data,data)&&_count==data.Count&&
                (data.Count==0||(_first.Equals(data[0])&&_last.Equals(data[^1]))))return;
            _data=data;_count=data.Count;
            if(_count>0){_first=data[0];_last=data[^1];}
            Events=LogEventAnalysis.Find(data);
        }
    }
    private readonly EventCache _aEvents=new(),_bEvents=new();
    private IReadOnlyList<LocalLogEvent> PrimaryEvents=>PrimaryIsB?_bEvents.Events:_aEvents.Events;
    internal int AEventCount=>_aEvents.Events.Count;
    internal int BEventCount=>_bEvents.Events.Count;
    internal string EventLeadingSeries=>Primary.Count==0?"нет кадров":PrimaryIsB?"B · IMPORTED_LOG":
        _aOrigin switch
        {
            LogViewOrigin.ImportedA=>"A · IMPORTED_LOG",
            LogViewOrigin.SavedModel=>"A · RECORDED_PLANT_ONLY",
            LogViewOrigin.CurrentModel or LogViewOrigin.RecordingModel=>"A · PLANT_ONLY",
            _=>"A · UNAVAILABLE"
        };
    private int EventNavigationIndex(int direction)
    {
        var events=PrimaryEvents;
        if(events.Count==0||direction==0)return -1;
        if(!_cursorAnchor.HasValue)return direction>0?0:events.Count-1;
        int cursor=ActiveCursorIndex,lo=0,hi=events.Count;
        while(lo<hi)
        {
            int m=lo+(hi-lo)/2,index=events[m].SampleIndex;
            if(index<cursor||(direction>0&&index==cursor))lo=m+1;else hi=m;
        }
        return direction>0?(lo<events.Count?lo:-1):lo-1;
    }
    internal bool CanPreviousEvent=>EventNavigationIndex(-1)>=0;
    internal bool CanNextEvent=>EventNavigationIndex(1)>=0;
    private LocalLogEvent? EventAtCursor()
    {
        if(!_cursorAnchor.HasValue)return null;
        var events=PrimaryEvents;int lo=0,hi=events.Count;
        while(lo<hi){int m=lo+(hi-lo)/2;if(events[m].SampleIndex<ActiveCursorIndex)lo=m+1;else hi=m;}
        return lo<events.Count&&events[lo].SampleIndex==ActiveCursorIndex?events[lo]:null;
    }
    internal string EventStatus
    {
        get
        {
            string summary=$"Наблюдения (не DTC) · A {AEventCount} / B {BEventCount} · переход и метки: {EventLeadingSeries}";
            var marker=EventAtCursor();
            if(marker==null)return summary;
            return marker.Kind==LocalLogEventKind.Gap?
                summary+$" · разрыв {marker.DurationSeconds:F2} с · первый кадр после разрыва {marker.ElapsedSeconds:F2} с":
                summary+$" · снижение RPM {marker.BaselineRpm:F0} → {marker.MinimumRpm:F0} (мин.) · начало {marker.ElapsedSeconds:F2} с · {marker.DurationSeconds:F2} с";
        }
    }
    internal void MoveEvent(int direction)
    {
        int index=EventNavigationIndex(direction);if(index<0)return;
        ResetPlayback();SetCursor(PrimaryEvents[index].SampleIndex);FollowPlaybackCursor();
        NotifyAnalysis();
    }
    private LogTimeAnchor? _cursorAnchor,_rangeA,_rangeB,_pointerAnchor;
    private double _pointerStartX;
    private bool _selectingRange;
    private double _zoom=1;
    private double? _center;
    public event Action<int>? CursorChanged;
    internal event Action? AnalysisChanged;
    // Optional local capture comparison playback: this timer only advances
    // presentation of already present observations, never an engine/source.
    internal event Action? PlaybackChanged;
    private DispatcherTimer? _playTimer;
    private double? _playPosition;
    private long _playTick;
    private bool _playFinished;
    private IReadOnlyList<TelemetryFrame>? _playPrimary;
    private int _playAcount,_playBcount;
    private (int First,int Last) PlaybackSpan()
    {
        if(_aOrigin!=LogViewOrigin.ImportedA&&_aOrigin!=LogViewOrigin.SavedModel)return(-1,-1);
        var range=SelectedElapsed();
        return LogTimeline.PlaybackBounds(Primary,range.From,range.To);
    }
    internal bool CanPlayback=>PlaybackSpan().First>=0;
    // A discrete scrubber selects a real retained frame rather than inventing
    // a measurement anywhere between timestamps. It is a presentation feature
    // for recordings only, independent of the selected analysis interval.
    internal bool CanScrubRecorded=>(_aOrigin is LogViewOrigin.ImportedA or LogViewOrigin.SavedModel)&&Primary.Count>1;
    internal void SeekRecordedFrame(int index)
    {
        if(!CanScrubRecorded||index<0||index>=Primary.Count)return;
        ResetPlayback();
        SetCursor(index);
        FollowPlaybackCursor();
        NotifyPlayback(true);
    }
    internal bool IsPlaybackRunning=>_playTimer?.IsEnabled==true;
    internal string PlaybackStatus
    {
        get
        {
            const string prefix="Просмотр записи · не текущие измерения";
            if(_aOrigin!=LogViewOrigin.ImportedA&&_aOrigin!=LogViewOrigin.SavedModel)
                return "Просмотр записи доступен только для открытого импорта или сохранённой локальной записи";
            if(!CanPlayback)return prefix+" · нет кадров в интервале";
            if(!_playPosition.HasValue)return prefix+" · 1×";
            string state=IsPlaybackRunning?"1×":_playFinished?"завершён":"пауза";
            string gap=IsPlaybackRunning&&_playPosition.Value-CursorElapsed>0.5?
                " · разрыв: курсор на последнем кадре":"";
            return $"{prefix} · {state} · {_playPosition.Value:F2} с · кадр {CursorElapsed:F2} с{gap}";
        }
    }
    private bool SamePlaybackData()=>ReferenceEquals(_playPrimary,Primary)&&
        _playAcount==_frames.Count&&_playBcount==_compareFrames.Count;
    private void RememberPlaybackData()
    {_playPrimary=Primary;_playAcount=_frames.Count;_playBcount=_compareFrames.Count;}
    private void ResetPlayback()
    {_playTimer?.Stop();_playPosition=null;_playPrimary=null;_playFinished=false;}
    private void PausePlayback()
    {_playTimer?.Stop();}
    private void NotifyPlayback(bool graphChanged)
    {if(graphChanged)InvalidateVisual();PlaybackChanged?.Invoke();}
    private void FollowPlaybackCursor()
    {
        if(_zoom<=1)return;
        var view=Viewport();double t=CursorElapsed;
        if(t<view.From||t>view.To)_center=t;
    }
    internal void TogglePlayback()
    {
        if(IsPlaybackRunning){PausePlayback();NotifyPlayback(false);return;}
        var span=PlaybackSpan();if(span.First<0)return;
        double start=LogTimeline.Elapsed(Primary,span.First),end=LogTimeline.Elapsed(Primary,span.Last);
        bool resume=_playPosition.HasValue&&!_playFinished&&SamePlaybackData()&&
            _playPosition.Value>=start&&_playPosition.Value<end;
        double position=resume?_playPosition!.Value:
            _cursorAnchor.HasValue&&ActiveCursorIndex>=span.First&&ActiveCursorIndex<span.Last?CursorElapsed:start;
        _playPosition=position;_playFinished=position>=end;RememberPlaybackData();
        int index=LogTimeline.PlaybackIndexAtOrBefore(Primary,span.First,span.Last,position);
        if(index>=0)SetCursor(index);FollowPlaybackCursor();
        if(!_playFinished)
        {
            if(_playTimer==null)
            {
                _playTimer=new DispatcherTimer(DispatcherPriority.Background,Dispatcher)
                    {Interval=TimeSpan.FromMilliseconds(50)};
                _playTimer.Tick+=(_,_)=>{
                    long now=Stopwatch.GetTimestamp();
                    double delta=Stopwatch.GetElapsedTime(_playTick,now).TotalSeconds;
                    _playTick=now;AdvancePlaybackBy(delta);
                };
            }
            _playTick=Stopwatch.GetTimestamp();_playTimer.Start();
        }
        NotifyPlayback(true);
    }
    internal void PlaybackToStart()
    {
        ResetPlayback();var span=PlaybackSpan();
        if(span.First>=0){SetCursor(span.First);FollowPlaybackCursor();}
        NotifyPlayback(true);
    }
    // Deterministic core used by the UI timer and neutral control tests.
    // At a gap the prior actual frame remains selected until the next sample.
    internal void AdvancePlaybackBy(double seconds)
    {
        if(!IsPlaybackRunning)return;
        var span=PlaybackSpan();
        if(span.First<0||!SamePlaybackData()||!_playPosition.HasValue||
            !double.IsFinite(seconds)||seconds<0)
        {ResetPlayback();NotifyPlayback(true);return;}
        double end=LogTimeline.Elapsed(Primary,span.Last),position=_playPosition.Value;
        _playPosition=seconds>=end-position?end:position+seconds;
        int index=LogTimeline.PlaybackIndexAtOrBefore(Primary,span.First,span.Last,_playPosition.Value);
        bool moved=index>=0&&index!=ActiveCursorIndex;
        if(moved){SetCursor(index);FollowPlaybackCursor();}
        if(_playPosition.Value>=end){PausePlayback();_playFinished=true;}
        NotifyPlayback(moved);
    }
    private static readonly (string Id,string Label,Func<TelemetryFrame,double> Select,Color Color)[] Signals={
        ("rpm","RPM, об/мин",f=>f.Rpm,Color.FromRgb(56,189,248)),
        ("load_ms","Нагрузка, мс",f=>LogObservation.Combustion(f,f.LoadMs),Color.FromRgb(245,158,11)),
        ("afr","AFR",f=>LogObservation.Combustion(f,f.Afr),Color.FromRgb(16,185,129)),
        ("target_afr","Цель AFR",f=>LogObservation.Combustion(f,f.TargetAfr),Color.FromRgb(148,163,184)),
        ("ign_deg","УОЗ, °",f=>LogObservation.Combustion(f,f.IgnDeg),Color.FromRgb(192,132,252)),
        ("ect_c","ДТОЖ, °C",f=>f.EctC,Color.FromRgb(248,113,113)),
        ("tps_pct","ДПДЗ, %",f=>f.TpsPct,Color.FromRgb(34,211,238)),
        ("vbat","Бортсеть, В",f=>f.Vbat,Color.FromRgb(253,224,71))};
    private readonly bool[] _visible={true,true,true,true,true,false,false,false};
    internal static IReadOnlyList<string> SignalLabels=>Signals.Select(x=>x.Label).ToArray();
    internal bool IsSignalVisible(int i)=>_visible[i];
    internal void SetSignalVisible(int i,bool value){_visible[i]=value;InvalidateVisual();}
    internal int FrameCount=>Primary.Count;
    internal int AFrameCount=>_frames.Count;
    internal int CompareFrameCount=>_compareFrames.Count;
    internal LogViewOrigin AOrigin=>_aOrigin;
    internal bool IsImportedA=>_aOrigin==LogViewOrigin.ImportedA;
    internal bool PrimaryIsB=>_compareFrames.Count>0&&ReferenceEquals(Primary,_compareFrames);
    internal DateTime? TimeOrigin=>Primary.Count==0?null:Primary[0].TimestampUtc;
    internal bool HasInterval=>_rangeA.HasValue&&_rangeB.HasValue;
    internal int ActiveCursorIndex=>Primary.Count==0?-1:_cursorIndex>=0&&_cursorIndex<Primary.Count?_cursorIndex:Primary.Count-1;
    internal double CursorElapsed=>ActiveCursorIndex<0?0:LogTimeline.Elapsed(Primary,ActiveCursorIndex);
    private static string ClockOf(IReadOnlyList<TelemetryFrame> data)=>data.Count==0?"нет кадров":LogTimeline.HasModelClock(data)?"время модели":"время файла/наблюдения";
    internal string ClockLabel=>ClockOf(Primary);
    internal string AClockLabel=>ClockOf(_frames);
    internal string BClockLabel=>ClockOf(_compareFrames);
    internal bool TryGetCursor(out TelemetryFrame frame)
    {if(ActiveCursorIndex>=0){frame=Primary[ActiveCursorIndex];return true;}frame=default;return false;}
    // Use the exact plot selectors so unavailable combustion fields stay unavailable.
    internal string CursorReadout(int signal, string format)
    {
        if (signal < 0 || signal >= Signals.Length || !TryGetCursor(out var frame)) return "—";
        double value = Signals[signal].Select(frame);
        return double.IsFinite(value) ? value.ToString(format, CultureInfo.CurrentCulture) : "—";
    }

    // Read-only local map overview. Wide maps retain their endpoints; omitted cells
    // are explicitly marked as sampled. No model tick, cursor inference or ECU I/O.
    internal static DrawingBrush? MakeProjectPreview(double[,]? values, Func<double,Color> heatColor, out string caption)
    {
        int sourceRows = values?.GetLength(0) ?? 0, sourceCols = values?.GetLength(1) ?? 0;
        if (values == null || sourceRows == 0 || sourceCols == 0)
        { caption = "Нет выбранной карты"; return null; }
        int rows = Math.Min(sourceRows, 16), cols = Math.Min(sourceCols, 48);
        static int Index(int i, int count, int full) => count <= 1 ? 0 : (int)((long)i * (full - 1) / (count - 1));
        double At(int r, int c) => values[Index(r, rows, sourceRows), Index(c, cols, sourceCols)];
        double lo = double.PositiveInfinity, hi = double.NegativeInfinity;
        for (int r = 0; r < rows; r++) for (int c = 0; c < cols; c++)
        {
            double v = At(r, c);
            if (double.IsFinite(v)) { lo = Math.Min(lo, v); hi = Math.Max(hi, v); }
        }
        bool sparse = rows != sourceRows || cols != sourceCols;
        caption = $"{sourceCols}×{sourceRows} · " + (sparse ? $"выборка {cols}×{rows}" : "все ячейки");
        if (!double.IsFinite(lo)) { caption += " · нет чисел в показанных узлах"; return null; }
        caption += lo == hi ? $" · все показанные: {lo:G5}" : $" · {lo:G5} … {hi:G5}";
        var group = new DrawingGroup();
        using (var dc = group.Open())
        {
            dc.DrawRectangle(Brushes.Black, null, new Rect(0, 0, cols, rows));
            for (int r = 0; r < rows; r++) for (int c = 0; c < cols; c++)
            {
                double v = At(r, c);
                Color color = Color.FromRgb(45, 49, 55);
                if (double.IsFinite(v))
                {
                    if (lo == hi) color = Color.FromRgb(86, 100, 110);
                    else
                    {
                        double span = hi - lo;
                        double t = double.IsFinite(span) ? (v - lo) / span
                            : (0.5 * v - 0.5 * lo) / (0.5 * hi - 0.5 * lo);
                        color = heatColor(Math.Clamp(t, 0, 1));
                    }
                }
                dc.DrawRectangle(new SolidColorBrush(color), null, new Rect(c, r, 0.97, 0.96));
            }
        }
        var brush = new DrawingBrush(group) { Stretch = Stretch.Fill };
        brush.Freeze(); return brush;
    }

    private bool TryGetAligned(IReadOnlyList<TelemetryFrame> data,out TelemetryFrame frame,out double elapsed)
    {
        frame=default;elapsed=0;if(data.Count==0||ActiveCursorIndex<0)return false;
        int i=LogTimeline.ComparableIndex(data,CursorElapsed);if(i<0)return false;
        frame=data[i];elapsed=LogTimeline.Elapsed(data,i);return true;
    }
    internal bool TryGetCompareCursor(out TelemetryFrame frame)=>TryGetAligned(_compareFrames,out frame,out _);
    internal bool TryGetACursor(out TelemetryFrame frame)=>TryGetAligned(_frames,out frame,out _);
    internal bool TryGetCompareCursor(out TelemetryFrame frame,out double elapsed)=>TryGetAligned(_compareFrames,out frame,out elapsed);
    internal bool TryGetACursor(out TelemetryFrame frame,out double elapsed)=>TryGetAligned(_frames,out frame,out elapsed);
    private static double ElapsedAtAnchor(IReadOnlyList<TelemetryFrame> data,LogTimeAnchor anchor)
    {
        if(data.Count==0)return 0;
        // An elapsed coordinate may be outside a rolling buffer after it discards samples.
        return LogTimeline.Difference(LogTimeline.Anchor(data[0]),anchor);
    }
    // A/B share elapsed coordinates, not observation timestamps. When a
    // growing A overtakes B, migrate existing anchors into the new primary
    // clock instead of discarding the user's comparison selection.
    private static LogTimeAnchor? RebaseAnchor(IReadOnlyList<TelemetryFrame> oldPrimary,
        IReadOnlyList<TelemetryFrame> newPrimary,LogTimeAnchor? anchor)
    {
        if(!anchor.HasValue||oldPrimary.Count==0||newPrimary.Count==0)return null;
        return AnchorAtElapsed(newPrimary,ElapsedAtAnchor(oldPrimary,anchor.Value));
    }
    private static LogTimeAnchor? AnchorAtElapsed(IReadOnlyList<TelemetryFrame> data,double t)
    {
        if(data.Count==0||!double.IsFinite(t))return null;
        var first=LogTimeline.Anchor(data[0]);
        if(first.ModelSeconds is double start)
        {
            double seconds=start+t;
            return double.IsFinite(seconds)?new LogTimeAnchor(seconds,first.ObservationUtc):null;
        }
        // Imported clocks have integer DateTime ticks. For a valid in-data
        // bound, clamp rounding to existing endpoint ticks (including an
        // extreme last timestamp) so a parsed pair's view cannot overflow.
        double duration=Duration(data);
        if(t>=0&&t<=duration&&!LogTimeline.HasModelClock(data[^1]))
        {
            long maxTicks=(data[^1].TimestampUtc-first.ObservationUtc).Ticks;
            if(maxTicks>=0)
            {
                long delta=Math.Clamp(LogTimeline.RoundElapsedTicks(t),0L,maxTicks);
                return new LogTimeAnchor(null,first.ObservationUtc.AddTicks(delta));
            }
        }
        try{return new LogTimeAnchor(null,first.ObservationUtc.AddTicks(LogTimeline.RoundElapsedTicks(t)));}
        catch(Exception ex)when(ex is OverflowException or ArgumentOutOfRangeException){return null;}
    }
    private void RebaseSelection(IReadOnlyList<TelemetryFrame> oldPrimary,IReadOnlyList<TelemetryFrame> newPrimary)
    {
        ResetPlayback();
        if(oldPrimary.Count==0||newPrimary.Count==0){ClearSelection();return;}
        if(_cursorAnchor.HasValue)
        {
            double elapsed=ElapsedAtAnchor(oldPrimary,_cursorAnchor.Value);
            int i=double.IsFinite(elapsed)&&elapsed>=0&&elapsed<=Duration(newPrimary)
                ?Nearest(newPrimary,elapsed):-1;
            _cursorAnchor=i>=0?LogTimeline.Anchor(newPrimary[i]):null;
            if(i<0){_cursorIndex=-1;CursorChanged?.Invoke(-1);}
        }
        _rangeA=RebaseAnchor(oldPrimary,newPrimary,_rangeA);
        _rangeB=RebaseAnchor(oldPrimary,newPrimary,_rangeB);
        if(!_rangeA.HasValue||!_rangeB.HasValue)_rangeA=_rangeB=null;
        // A drag cannot continue against the old primary's coordinate origin.
        _pointerAnchor=null;_selectingRange=false;
        if(IsMouseCaptured)ReleaseMouseCapture();
    }
    private (double? From,double? To) SelectedElapsed()
    {if(!HasInterval||Primary.Count==0)return(null,null);double a=ElapsedAtAnchor(Primary,_rangeA!.Value),b=ElapsedAtAnchor(Primary,_rangeB!.Value);return(Math.Min(a,b),Math.Max(a,b));}
    internal LogIntervalSummary AnalyzeModelA(){var range=SelectedElapsed();return LogIntervalStatistics.Calculate(_frames,allowImported:true,elapsedFrom:range.From,elapsedTo:range.To);}
    internal LogIntervalSummary AnalyzeB(){var range=SelectedElapsed();return LogIntervalStatistics.Calculate(_compareFrames,allowImported:true,elapsedFrom:range.From,elapsedTo:range.To);}
    // Local comparison presentation is captured by elapsed coordinates. A
    // rolling-buffer range outside retained samples is clipped or omitted;
    // neither the export nor the view recreates discarded observations.
    internal SessionLogger.PairViewState CapturePairView()
    {
        double duration=Duration(Primary);
        double? cursor=_cursorAnchor.HasValue&&ActiveCursorIndex>=0?Math.Clamp(CursorElapsed,0,duration):null;
        var (from,to)=SelectedElapsed();
        if(!from.HasValue||!to.HasValue||to.Value<0||from.Value>duration)from=to=null;
        else{from=Math.Clamp(from.Value,0,duration);to=Math.Clamp(to.Value,0,duration);}
        var viewport=Viewport();
        double? center=_zoom>1?(viewport.From+viewport.To)/2:null;
        return new SessionLogger.PairViewState(Signals.Where((_,i)=>_visible[i]).Select(s=>s.Id).ToArray(),
            cursor,from,to,_zoom,center);
    }
    internal void RestorePairView(SessionLogger.PairViewState? view)
    {
        // Old pair files have no view; keep the ordinary source-switch reset
        // and user's current channel preference. Only valid explicit state
        // can restore an interval, cursor or visible-channel selection.
        if(view==null||Primary.Count==0)return;
        var state=SessionLogger.ValidatePairView(view,Duration(Primary));
        var first=state.IntervalFrom.HasValue?AnchorAtElapsed(Primary,state.IntervalFrom.Value):null;
        var last=state.IntervalTo.HasValue?AnchorAtElapsed(Primary,state.IntervalTo.Value):null;
        if(state.IntervalFrom.HasValue&&(!first.HasValue||!last.HasValue))
            throw new FormatException("Не удалось восстановить интервал анализа A/B.");
        int index=state.CursorElapsed.HasValue?Nearest(Primary,state.CursorElapsed.Value):-1;
        ClearSelection();
        for(int i=0;i<Signals.Length;i++)_visible[i]=state.VisibleChannels.Contains(Signals[i].Id,StringComparer.Ordinal);
        _rangeA=first;_rangeB=last;_zoom=state.Zoom;_center=state.CenterElapsed;
        if(index>=0)SetCursor(index); // select an actual sample, never interpolate
        NotifyAnalysis();
    }
    internal void ShowWholeInterval(){ResetPlayback();_rangeA=_rangeB=null;NotifyAnalysis();}
    internal void MoveCursor(int offset){if(ActiveCursorIndex<0)return;ResetPlayback();SetCursor(Math.Clamp(ActiveCursorIndex+offset,0,Primary.Count-1));NotifyAnalysis();}
    internal void SetIntervalBoundary(bool start)
    {
        if(ActiveCursorIndex<0)return;ResetPlayback();var anchor=LogTimeline.Anchor(Primary[ActiveCursorIndex]);
        if(start){_rangeA=anchor;_rangeB??=LogTimeline.Anchor(Primary[^1]);if(LogTimeline.Compare(_rangeB.Value,anchor)<0)_rangeB=anchor;}
        else{_rangeB=anchor;_rangeA??=LogTimeline.Anchor(Primary[0]);if(LogTimeline.Compare(_rangeA.Value,anchor)>0)_rangeA=anchor;}NotifyAnalysis();
    }
    internal void Zoom(int direction){var old=Viewport();double anchor=ActiveCursorIndex>=0?CursorElapsed:(old.From+old.To)/2;_zoom=Math.Clamp(_zoom*(direction>0?2:0.5),1,64);_center=_zoom==1?null:anchor;InvalidateVisual();}
    internal void Pan(int direction){var old=Viewport();_center=(old.From+old.To)/2+direction*(old.To-old.From)/2;InvalidateVisual();}
    internal void Fit(){_zoom=1;_center=null;InvalidateVisual();}
    private void NotifyAnalysis(){InvalidateVisual();AnalysisChanged?.Invoke();}
    private void SetCursor(int idx)
    {if(idx<0||idx>=Primary.Count)return;_cursorIndex=idx;_cursorAnchor=LogTimeline.Anchor(Primary[idx]);CursorChanged?.Invoke(PrimaryIsB?-1:idx);}
    public LogViewerControl()
    {
        ClipToBounds=true;Cursor=Cursors.Cross;
        Unloaded+=(_,_)=>{ResetPlayback();NotifyPlayback(false);};
        IsVisibleChanged+=(_,_)=>{if(!IsVisible&&IsPlaybackRunning){PausePlayback();NotifyPlayback(false);}};
    }
    // Existing isolated display fixtures may use the three-argument overload;
    // the real WPF application always supplies an explicit typed source selection.
    public void UpdateFrames(IReadOnlyList<TelemetryFrame> frames,int cursorIndex=-1,IReadOnlyList<TelemetryFrame>? compareFrames=null)=>
        UpdateFramesCore(frames,cursorIndex,compareFrames,null);
    internal void UpdateFrames(IReadOnlyList<TelemetryFrame> frames,int cursorIndex,IReadOnlyList<TelemetryFrame>? compareFrames,LogViewOrigin origin)=>
        UpdateFramesCore(frames,cursorIndex,compareFrames,origin);
    private void UpdateFramesCore(IReadOnlyList<TelemetryFrame> frames,int cursorIndex,IReadOnlyList<TelemetryFrame>? compareFrames,LogViewOrigin? origin)
    {
        var previousA=_frames;var previousB=_compareFrames;var previousOrigin=_aOrigin;
        if(origin.HasValue)
        {
            bool allowed=LogViewPresentation.MatchesA(origin.Value,frames);
            _aOrigin=allowed?origin.Value:LogViewOrigin.Unavailable;
            _frames=allowed?frames:Array.Empty<TelemetryFrame>();
            if(compareFrames!=null)_compareFrames=LogViewPresentation.MatchesB(compareFrames)?compareFrames:Array.Empty<TelemetryFrame>();
            else if(!LogViewPresentation.MatchesB(_compareFrames))_compareFrames=Array.Empty<TelemetryFrame>();
        }
        else
        {
            // Compatibility overload is also conservative: no arbitrary source is
            // displayed as current MODEL and B accepts only imported provenance.
            _aOrigin=frames.Count==0?LogViewOrigin.Unavailable:
                LogViewPresentation.MatchesA(LogViewOrigin.ImportedA,frames)?LogViewOrigin.ImportedA:
                LogViewPresentation.MatchesA(LogViewOrigin.CurrentModel,frames)?LogViewOrigin.CurrentModel:LogViewOrigin.Unavailable;
            _frames=LogViewPresentation.MatchesA(_aOrigin,frames)?frames:Array.Empty<TelemetryFrame>();
            if(compareFrames!=null)_compareFrames=LogViewPresentation.MatchesB(compareFrames)?compareFrames:Array.Empty<TelemetryFrame>();
            else if(!LogViewPresentation.MatchesB(_compareFrames))_compareFrames=Array.Empty<TelemetryFrame>();
        }
        _aEvents.Update(_frames);_bEvents.Update(_compareFrames);
        var primary=Primary;
        if(_previousPrimary!=null)
        {
            bool samePair=ReferenceEquals(previousA,_frames)&&ReferenceEquals(previousB,_compareFrames)&&previousOrigin==_aOrigin;
            if(!samePair||primary.Count==0)ClearSelection();
            else if(!ReferenceEquals(_previousPrimary,primary))RebaseSelection(_previousPrimary,primary);
        }
        _previousPrimary=primary;
        if(_playPosition.HasValue&&!SamePlaybackData())ResetPlayback();
        if(cursorIndex>=0&&cursorIndex<Primary.Count){ResetPlayback();SetCursor(cursorIndex);}
        else if(_cursorAnchor.HasValue)
        {
            int lo=0,hi=Primary.Count;while(lo<hi){int m=lo+(hi-lo)/2;if(LogTimeline.Compare(LogTimeline.Anchor(Primary[m]),_cursorAnchor.Value)<0)lo=m+1;else hi=m;}
            if(lo<Primary.Count&&LogTimeline.Compare(LogTimeline.Anchor(Primary[lo]),_cursorAnchor.Value)==0)SetCursor(lo);
            else{_cursorIndex=-1;_cursorAnchor=null;CursorChanged?.Invoke(-1);}
        }
        else _cursorIndex=-1;NotifyAnalysis();
    }
    private void ClearSelection(){ResetPlayback();_cursorIndex=-1;_cursorAnchor=null;_rangeA=_rangeB=_pointerAnchor=null;_selectingRange=false;_zoom=1;_center=null;if(IsMouseCaptured)ReleaseMouseCapture();CursorChanged?.Invoke(-1);}
    public void ResetCursor(){ClearSelection();NotifyAnalysis();}
    private double SharedDuration()=>Math.Max(0.001,Math.Max(_frames.Count==0?0:LogTimeline.Elapsed(_frames,_frames.Count-1),_compareFrames.Count==0?0:LogTimeline.Elapsed(_compareFrames,_compareFrames.Count-1)));
    private (double From,double To) Viewport(){double duration=SharedDuration(),width=duration/_zoom,start=Math.Clamp((_center??(duration-width/2))-width/2,0,Math.Max(0,duration-width));return(start,start+width);}
    public void ClearCompare(){UpdateFramesCore(_frames,-1,Array.Empty<TelemetryFrame>(),_aOrigin);}
    private static int LowerBound(IReadOnlyList<TelemetryFrame> data,double t)
    {int lo=0,hi=data.Count;while(lo<hi){int m=lo+(hi-lo)/2;if(LogTimeline.Elapsed(data,m)<t)lo=m+1;else hi=m;}return lo;}
    private static int Nearest(IReadOnlyList<TelemetryFrame> data,double t)
    {if(data.Count==0)return -1;int i=LowerBound(data,t);if(i==0)return 0;if(i==data.Count)return i-1;return Math.Abs(LogTimeline.Elapsed(data,i)-t)<Math.Abs(LogTimeline.Elapsed(data,i-1)-t)?i:i-1;}
    private const double PadL=112,PadR=14,PadT=10,PadB=25;
    protected override void OnRender(DrawingContext dc)
    {
        base.OnRender(dc);double w=ActualWidth,h=ActualHeight;
        dc.DrawRectangle(new SolidColorBrush(Color.FromRgb(11,15,20)),null,new Rect(0,0,w,h));
        if(w<PadL+PadR+20||h<80)return;
        var selected=Enumerable.Range(0,Signals.Length).Where(i=>_visible[i]).ToArray();
        void Text(string value,double x,double y,Brush brush,double size=10){var f=new FormattedText(value,CultureInfo.CurrentCulture,FlowDirection.LeftToRight,new Typeface("Consolas"),size,brush,VisualTreeHelper.GetDpi(this).PixelsPerDip);dc.DrawText(f,new Point(x,y));}
        if(selected.Length==0){Text("Каналы скрыты. Выберите дорожку в списке сигналов.",10,10,Brushes.SlateGray);return;}
        bool hasFrames=Primary.Count!=0;
        var view=Viewport();double pw=w-PadL-PadR,ph=h-PadT-PadB,laneH=ph/selected.Length;
        double X(double t)=>PadL+(t-view.From)/(view.To-view.From)*pw;
        var range=SelectedElapsed();
        if(range.From.HasValue&&range.To.HasValue&&range.To.Value>=view.From&&range.From.Value<=view.To)
        {double x1=X(Math.Max(range.From.Value,view.From)),x2=X(Math.Min(range.To.Value,view.To));dc.DrawRectangle(new SolidColorBrush(Color.FromArgb(40,56,189,248)),null,new Rect(x1,PadT,Math.Max(1,x2-x1),ph));}
        // Resolve once for all lanes. Mark each real observation at its OWN
        // elapsed time; A/B may legitimately sample on different schedules.
        bool hasA=TryGetACursor(out var cursorA,out double timeA);
        bool hasB=TryGetCompareCursor(out var cursorB,out double timeB);
        var gridPen=new Pen(new SolidColorBrush(Color.FromRgb(38,46,60)),1);
        for(int lane=0;lane<selected.Length;lane++)
        {
            int signal=selected[lane];var s=Signals[signal];double top=PadT+laneH*lane,bottom=top+laneH,min=double.PositiveInfinity,max=double.NegativeInfinity;
            var aSpan=LogTimeline.VisibleSpan(_frames,view.From,view.To,s.Select);
            var bSpan=LogTimeline.VisibleSpan(_compareFrames,view.From,view.To,s.Select);
            void Scan(IReadOnlyList<TelemetryFrame> data,(int First,int EndExclusive) span)
            {
                for(int i=span.First;i<span.EndExclusive;i++)
                {double v=s.Select(data[i]);if(double.IsFinite(v)){min=Math.Min(min,v);max=Math.Max(max,v);}}
            }
            Scan(_frames,aSpan);Scan(_compareFrames,bSpan);
            dc.DrawLine(gridPen,new Point(PadL,top),new Point(w-PadR,top));dc.DrawLine(gridPen,new Point(PadL,bottom),new Point(w-PadR,bottom));
            if(laneH>=11)Text(s.Label,4,top+1,new SolidColorBrush(s.Color),9);
            if(!double.IsFinite(min)){if(laneH>=18)Text(hasFrames?"Нет значения":"Нет кадров",PadL+8,top+2,Brushes.SlateGray,9);continue;}
            if(laneH>=24)Text($"{min:G4} … {max:G4}",4,top+12,Brushes.SlateGray,9);
            double scale=Math.Max(1,Math.Max(Math.Abs(min),Math.Abs(max))),span=max/scale-min/scale;
            double Y(double v)=>top+Math.Max(0,laneH-4)*(span==0?0.5:1-(v/scale-min/scale)/span)+Math.Min(2,laneH/2);
            void Draw(IReadOnlyList<TelemetryFrame> data,bool compare,(int First,int EndExclusive) sampleSpan)
            {
                if(sampleSpan.First>=sampleSpan.EndExclusive)return;
                var brush=new SolidColorBrush(compare?Color.FromRgb(251,113,133):s.Color);
                var pen=new Pen(brush,compare?1.25:1.7);if(compare)pen.DashStyle=DashStyles.Dash;
                // Preserve first/last and extrema of every occupied horizontal pixel.
                int gFirst=-1,gLast=-1,gMin=-1,gMax=-1,bucket=int.MinValue,previous=-1;bool open=false;
                var geo=new StreamGeometry();var markers=new List<Point>();
                using(var ctx=geo.Open())
                {
                    void Emit(int p){Point pt=new(X(LogTimeline.Elapsed(data,p)),Y(s.Select(data[p])));if(!open){ctx.BeginFigure(pt,false,false);markers.Add(pt);open=true;}else ctx.LineTo(pt,true,false);}
                    void Flush()
                    {
                        if(gFirst<0)return;Emit(gFirst);
                        if(gMin!=gFirst&&gMin!=gLast&&gMax!=gFirst&&gMax!=gLast&&gMin!=gMax){Emit(Math.Min(gMin,gMax));Emit(Math.Max(gMin,gMax));}
                        else if(gMin!=gFirst&&gMin!=gLast)Emit(gMin);
                        else if(gMax!=gFirst&&gMax!=gLast)Emit(gMax);
                        if(gLast!=gFirst)Emit(gLast);gFirst=gLast=gMin=gMax=-1;
                    }
                    for(int i=sampleSpan.First;i<sampleSpan.EndExclusive;i++)
                    {
                        double t=LogTimeline.Elapsed(data,i);double v=s.Select(data[i]);
                        if(!double.IsFinite(v)){Flush();open=false;previous=-1;continue;}
                        if(previous>=0&&!LogTimeline.IsContinuous(data[previous],data[i])){Flush();open=false;}
                        int px=(int)Math.Floor(X(t));if(gFirst>=0&&px!=bucket)Flush();if(gFirst<0){gFirst=gMin=gMax=i;bucket=px;}
                        if(v<s.Select(data[gMin]))gMin=i;if(v>s.Select(data[gMax]))gMax=i;gLast=i;previous=i;
                    }
                    Flush();
                }
                dc.DrawGeometry(null,pen,geo);foreach(var pt in markers)dc.DrawEllipse(brush,null,pt,1.8,1.8);
            }
            // Off-screen neighboring endpoints are included solely to draw
            // a clipping segment across the lane. Do not change the timeline,
            // cursor, analysis range or imported/recorded frame collections.
            var laneClip=new RectangleGeometry(new Rect(PadL,top,pw,laneH));
            dc.PushClip(laneClip);
            try
            {
                Draw(_frames,false,aSpan);Draw(_compareFrames,true,bSpan);
                void Mark(TelemetryFrame frame,double elapsed,bool compare)
                {
                    if(elapsed<view.From||elapsed>view.To)return;
                    double v=s.Select(frame);if(!double.IsFinite(v))return;
                    var ink=new SolidColorBrush(compare?Color.FromRgb(251,113,133):s.Color);
                    // A ring and B square remain distinguishable when coincident.
                    var markerPen=new Pen(ink,1.5);
                    var pt=new Point(X(elapsed),Y(v));
                    if(compare)dc.DrawRectangle(null,markerPen,new Rect(pt.X-4.5,pt.Y-4.5,9,9));
                    else dc.DrawEllipse(Brushes.Black,markerPen,pt,3,3);
                }
                if(hasA)Mark(cursorA,timeA,false);
                if(hasB)Mark(cursorB,timeB,true);
            }
            finally{dc.Pop();}
        }
        // Mark only the leading actual series, matching event navigation.
        // One tick of each kind per horizontal pixel avoids overplotting a
        // dense imported file; markers are observations, not new samples.
        var gapPen=new Pen(new SolidColorBrush(Color.FromRgb(245,158,11)),1.5);
        var dropPen=new Pen(new SolidColorBrush(Color.FromRgb(192,132,252)),1.5);
        int lastGapPixel=int.MinValue,lastDropPixel=int.MinValue;
        foreach(var marker in PrimaryEvents)
        {
            double time=marker.ElapsedSeconds;if(time<view.From)continue;if(time>view.To)break;
            double px=X(time);int bucket=(int)Math.Floor(px);
            if(marker.Kind==LocalLogEventKind.Gap)
            {
                if(bucket==lastGapPixel)continue;lastGapPixel=bucket;
                dc.DrawLine(gapPen,new Point(px,PadT),new Point(px,PadT+Math.Min(10,ph)));
            }
            else
            {
                if(bucket==lastDropPixel)continue;lastDropPixel=bucket;
                dc.DrawLine(dropPen,new Point(px,PadT),new Point(px,PadT+Math.Min(14,ph)));
            }
        }
        Text("λ: нет канала",4,h-PadB+3,Brushes.SlateGray,9);
        if(!hasFrames)return; // no invented time scale for an empty session
        for(int i=0;i<=4;i++){double t=view.From+(view.To-view.From)*i/4,x=X(t);Text($"{t:F1}с",Math.Clamp(x-15,0,Math.Max(0,w-50)),h-PadB+3,Brushes.SlateGray);}
        if(ActiveCursorIndex>=0&&CursorElapsed>=view.From&&CursorElapsed<=view.To){double cx=X(CursorElapsed);dc.DrawLine(new Pen(new SolidColorBrush(Color.FromArgb(145,255,255,255)),1),new Point(cx,PadT),new Point(cx,h-PadB));}
    }
    private int PointerIndex(double x){var view=Viewport();double t=view.From+Math.Clamp((x-PadL)/Math.Max(1,ActualWidth-PadL-PadR),0,1)*(view.To-view.From);return Nearest(Primary,t);}
    protected override void OnMouseLeftButtonDown(MouseButtonEventArgs e)
    {base.OnMouseLeftButtonDown(e);int i=PointerIndex(e.GetPosition(this).X);if(i<0)return;ResetPlayback();SetCursor(i);_pointerStartX=e.GetPosition(this).X;_selectingRange=false;_pointerAnchor=CaptureMouse()&&IsMouseCaptured?LogTimeline.Anchor(Primary[i]):null;e.Handled=true;NotifyAnalysis();}
    private void UpdatePointerRange(double x)
    {if(!_pointerAnchor.HasValue||Primary.Count==0)return;if(!_selectingRange&&Math.Abs(x-_pointerStartX)<SystemParameters.MinimumHorizontalDragDistance)return;_selectingRange=true;int i=PointerIndex(x);if(i<0)return;_rangeA=_pointerAnchor;_rangeB=LogTimeline.Anchor(Primary[i]);SetCursor(i);NotifyAnalysis();}
    protected override void OnMouseMove(MouseEventArgs e){base.OnMouseMove(e);if(IsMouseCaptured&&e.LeftButton==MouseButtonState.Pressed)UpdatePointerRange(e.GetPosition(this).X);}
    protected override void OnMouseLeftButtonUp(MouseButtonEventArgs e){base.OnMouseLeftButtonUp(e);if(!_pointerAnchor.HasValue)return;UpdatePointerRange(e.GetPosition(this).X);_pointerAnchor=null;_selectingRange=false;if(IsMouseCaptured)ReleaseMouseCapture();e.Handled=true;}
    protected override void OnLostMouseCapture(MouseEventArgs e){base.OnLostMouseCapture(e);_pointerAnchor=null;_selectingRange=false;}
}
