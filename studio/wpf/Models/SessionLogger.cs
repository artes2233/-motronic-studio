using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace MotronicStudio.Wpf.Models;

// Simulation elapsed is distinct from observation wall time. Use the same clock
// for cursor identity and range boundaries (wall time may duplicate or move backwards).
internal readonly record struct LogTimeAnchor(double? ModelSeconds,DateTime ObservationUtc);
internal static class LogTimeline
{
    internal static bool HasModelClock(TelemetryFrame frame)=>frame.ModelTimeSeconds is double t&&double.IsFinite(t)&&t>=0;
    internal static LogTimeAnchor Anchor(TelemetryFrame frame)=>new(HasModelClock(frame)?frame.ModelTimeSeconds:null,frame.TimestampUtc);
    internal static double Difference(LogTimeAnchor first,LogTimeAnchor last)=>
        first.ModelSeconds is double a&&last.ModelSeconds is double b?b-a:(last.ObservationUtc-first.ObservationUtc).TotalSeconds;
    internal static double Difference(TelemetryFrame first,TelemetryFrame last)=>Difference(Anchor(first),Anchor(last));
    internal static int Compare(LogTimeAnchor left,LogTimeAnchor right)=>
        left.ModelSeconds is double a&&right.ModelSeconds is double b?a.CompareTo(b):left.ObservationUtc.CompareTo(right.ObservationUtc);
    internal static double Elapsed(IReadOnlyList<TelemetryFrame> data,int i)=>Math.Max(0,Difference(data[0],data[i]));
    internal static bool HasModelClock(IReadOnlyList<TelemetryFrame> data)=>data.Count>0&&HasModelClock(data[0]);
    // File samples and restored interval bounds must use the same tick
    // rounding. Truncating AddSeconds can move an elapsed value such as
    // (10.11 - 10) one 100 ns tick before its own restored selection.
    internal static long RoundElapsedTicks(double seconds)
    {
        if(!double.IsFinite(seconds))throw new ArgumentOutOfRangeException(nameof(seconds));
        double whole=Math.Truncate(seconds);
        return checked((long)whole*TimeSpan.TicksPerSecond+
            (long)Math.Round((seconds-whole)*TimeSpan.TicksPerSecond));
    }
    internal const double MaximumContinuousGapSeconds=0.5;
    internal static bool IsContinuous(TelemetryFrame first,TelemetryFrame last)
    {
        double gap=Difference(first,last);
        return gap>0&&gap<=MaximumContinuousGapSeconds;
    }

    // A/B align elapsed time, not frame number. Only a real observation, or a
    // nearest endpoint of a continuous pair, is comparable. Never borrow either
    // edge of a visible gap to populate the other recording's cursor readout.
    internal static int ComparableIndex(IReadOnlyList<TelemetryFrame> data,double t)
    {
        if(data.Count==0||!double.IsFinite(t))return -1;
        const double epsilon=1e-9; // less than one imported timestamp tick
        int lo=0,hi=data.Count;
        while(lo<hi){int m=lo+(hi-lo)/2;if(Elapsed(data,m)<t)lo=m+1;else hi=m;}
        int right=lo,left=right-1;
        double dl=left>=0?t-Elapsed(data,left):double.PositiveInfinity;
        double dr=right<data.Count?Elapsed(data,right)-t:double.PositiveInfinity;
        int nearest=dl<=dr?left:right; // an exact tie prefers the earlier sample
        if(Math.Min(dl,dr)<=epsilon)return nearest;
        if(left<0||right>=data.Count||!IsContinuous(data[left],data[right]))return -1;
        return nearest;
    }

    // Local playback follows only existing chronological sample indices.
    // It shares the selected elapsed interval with the analysis and never
    // synthesizes a frame between observations. A gap holds its prior index.
    internal static (int First,int Last) PlaybackBounds(IReadOnlyList<TelemetryFrame> data,
        double? from=null,double? to=null)
    {
        if(data.Count==0)return(-1,-1);
        double start=from??0,end=to??Elapsed(data,data.Count-1);
        if(!double.IsFinite(start)||!double.IsFinite(end)||start>end)return(-1,-1);
        const double epsilon=1e-9;
        int lo=0,hi=data.Count;
        while(lo<hi){int m=lo+(hi-lo)/2;if(Elapsed(data,m)<start-epsilon)lo=m+1;else hi=m;}
        int first=lo;lo=0;hi=data.Count;
        while(lo<hi){int m=lo+(hi-lo)/2;if(Elapsed(data,m)<=end+epsilon)lo=m+1;else hi=m;}
        int last=lo-1;
        return first<=last?(first,last):(-1,-1);
    }
    internal static int PlaybackIndexAtOrBefore(IReadOnlyList<TelemetryFrame> data,
        int first,int last,double elapsed)
    {
        if(first<0||last<first||last>=data.Count||!double.IsFinite(elapsed))return -1;
        int lo=first,hi=last+1;
        while(lo<hi){int m=lo+(hi-lo)/2;if(Elapsed(data,m)<=elapsed)lo=m+1;else hi=m;}
        return lo>first?lo-1:-1;
    }

    // Render only original samples, extending the visible span by at most
    // one adjacent endpoint at either edge when that edge lies inside a
    // continuous, finite segment. The renderer clips the connecting line;
    // these endpoints are never new samples or interpolated cursor values.
    internal static (int First,int EndExclusive) VisibleSpan(IReadOnlyList<TelemetryFrame> data,
        double from,double to,Func<TelemetryFrame,double> select)
    {
        if(data.Count==0||!double.IsFinite(from)||!double.IsFinite(to)||from>to)return(0,0);
        int Seek(double t,bool after)
        {
            int lo=0,hi=data.Count;
            while(lo<hi)
            {
                int m=lo+(hi-lo)/2;double elapsed=Elapsed(data,m);
                if(elapsed<t||(after&&elapsed==t))lo=m+1;else hi=m;
            }
            return lo;
        }
        bool CanBridge(int right)=>right>0&&right<data.Count&&
            IsContinuous(data[right-1],data[right])&&
            double.IsFinite(select(data[right-1]))&&double.IsFinite(select(data[right]));
        int first=Seek(from,false),end=Seek(to,true);
        if(CanBridge(first)&&Elapsed(data,first)>from)first--;
        if(CanBridge(end)&&Elapsed(data,end-1)<to)end++;
        return(first,end);
    }
}

// A chart's visible origin is an application-level selection, not a property
// inferred from the first sample (an imported A may legitimately be empty).
internal enum LogViewOrigin { Unavailable, CurrentModel, RecordingModel, SavedModel, ImportedA }
internal static class LogViewPresentation
{
    internal static LogViewOrigin Select(bool modelSelected,bool importedSelected,bool showRecording,bool isRecording)=>
        importedSelected?LogViewOrigin.ImportedA:
        showRecording?(isRecording&&modelSelected?LogViewOrigin.RecordingModel:LogViewOrigin.SavedModel):
        modelSelected?LogViewOrigin.CurrentModel:LogViewOrigin.Unavailable;
    internal const string VirtualUnavailable="VIRTUAL_7951_12MHZ · текущий лог UNAVAILABLE: нет квалифицированного полного потока кадров";
    // Choose exactly the user-selected archive or model list. Never use the
    // current raw source as a fallback. Entire mismatched lists are rejected
    // rather than joining selected rows from unrelated evidence.
    internal static IReadOnlyList<TelemetryFrame> SelectFrames(LogViewOrigin origin,
        IReadOnlyList<TelemetryFrame> current,IReadOnlyList<TelemetryFrame> recorded,
        IReadOnlyList<TelemetryFrame>? imported)
    {
        var candidate=origin switch
        {
            LogViewOrigin.CurrentModel=>current,
            LogViewOrigin.RecordingModel or LogViewOrigin.SavedModel=>recorded,
            LogViewOrigin.ImportedA=>imported??Array.Empty<TelemetryFrame>(),
            _=>Array.Empty<TelemetryFrame>()
        };
        return MatchesA(origin,candidate)?candidate:Array.Empty<TelemetryFrame>();
    }
    internal static bool IsImported(TelemetryFrame frame)=>(frame.SourceTag=="IMPORTED_MODEL"||frame.SourceTag=="IMPORTED")&&!frame.ModelTimeSeconds.HasValue;
    internal static bool IsCurrentSample(TelemetryFrame frame)=>frame.SourceTag=="MODEL"&&LogTimeline.HasModelClock(frame);
    internal static bool MatchesA(LogViewOrigin origin,IReadOnlyList<TelemetryFrame> data)=>origin switch
    {
        LogViewOrigin.ImportedA=>data.All(IsImported),
        LogViewOrigin.CurrentModel or LogViewOrigin.RecordingModel or LogViewOrigin.SavedModel=>data.All(IsCurrentSample),
        _=>data.Count==0
    };
    internal static bool MatchesB(IReadOnlyList<TelemetryFrame> data)=>data.All(IsImported);
    internal static string Label(LogViewOrigin origin)=>origin switch
    {
        LogViewOrigin.ImportedA=>"Импорт A · IMPORTED_LOG · не текущая модель",
        LogViewOrigin.CurrentModel=>"A · PLANT_ONLY · текущий MODEL",
        LogViewOrigin.RecordingModel=>"A · PLANT_ONLY · запись MODEL включена",
        LogViewOrigin.SavedModel=>"A · RECORDED_PLANT_ONLY · сохранённая запись MODEL, не текущий кадр",
        _=>"A · UNAVAILABLE, текущих кадров нет"
    };
}

public sealed class SessionLogger
{
    public const int MaxFrames = 60000;
    private const long MaxInputBytes = 64L*1024*1024;
    private const string CsvHeader="Time_s,RPM,Load_ms,Spark_deg,AFR,TargetAFR,ECT_C,TPS_pct,VBAT,Source";
    private const string CsvLegacyHeader="Time_s,RPM,Load_ms,Spark_deg,AFR,TargetAFR,ECT_C,TPS_pct,VBAT";
    private const string MslHeader="Time\tRPM\tLoad\tAdvance\tAFR\tTargetAFR\tCLT\tTPS\tBatteryV";
    private const string MslUnits="s\tRPM\tms\tdeg\tAFR\tAFR\tC\t%\tV";
    private const string PairSchema="motronic-studio-model-log-pair/v1";
    private const string MslModelTitle="\"Motronic Studio 2.0 [source=MODEL]\"";
    private readonly List<TelemetryFrame> _recorded=new();
    private readonly IReadOnlyList<TelemetryFrame> _recordedView;
    public SessionLogger()=>_recordedView=_recorded.AsReadOnly();
    public bool IsRecording{get;private set;}
    public int Count=>_recorded.Count;
    // Run token identifies only a local MODEL history owned by this application.
    // It is deliberately not an ECU identity or a transport/session credential.
    public Guid? RecordedModelRunId{get;private set;}
    // The service itself enforces confirmation, not just its current WPF caller.
    public bool Start(bool replaceExisting=false,Guid? modelRunId=null)
    {
        if(IsRecording||(!replaceExisting&&Count>0)||!modelRunId.HasValue||modelRunId==Guid.Empty)return false;
        _recorded.Clear();RecordedModelRunId=modelRunId;IsRecording=true;return true;
    }
    public void Stop()=>IsRecording=false;
    public bool Record(TelemetryFrame frame,Guid? modelRunId=null)
    {
        if(!IsRecording)return false;
        if(!modelRunId.HasValue||RecordedModelRunId!=modelRunId||!LogViewPresentation.IsCurrentSample(frame)||
            !HasFiniteSignals(frame))
        {Stop();return false;}
        bool badClock=frame.ModelTimeSeconds.HasValue&&!LogTimeline.HasModelClock(frame);
        if(Count>0)
            badClock|=LogTimeline.HasModelClock(_recorded[0])!=LogTimeline.HasModelClock(frame)||!(LogTimeline.Difference(_recorded[^1],frame)>0);
        if(Count>=MaxFrames||badClock){Stop();return false;}
        _recorded.Add(frame);if(Count>=MaxFrames)Stop();return true;
    }
    // A captured MODEL frame must be exportable. Reject it before append
    // if any of the eight stored channels is non-finite; keep earlier data.
    private static bool HasFiniteSignals(TelemetryFrame f)=>
        double.IsFinite(f.Rpm)&&double.IsFinite(f.LoadMs)&&double.IsFinite(f.IgnDeg)&&
        double.IsFinite(f.Afr)&&double.IsFinite(f.TargetAfr)&&double.IsFinite(f.EctC)&&
        double.IsFinite(f.TpsPct)&&double.IsFinite(f.Vbat);
    public IReadOnlyList<TelemetryFrame> Recorded=>_recordedView;
    private static bool IsModelOrigin(string tag)=>tag=="MODEL"||tag=="IMPORTED_MODEL";
    private static double[] Values(IReadOnlyList<TelemetryFrame> data,int i)
    {
        var f=data[i];return new[]{LogTimeline.Elapsed(data,i),f.Rpm,f.LoadMs,f.IgnDeg,f.Afr,f.TargetAfr,f.EctC,f.TpsPct,f.Vbat};
    }
    private static string Format(double[] v,string sep)=>string.Join(sep,v.Select(n=>n.ToString("R",CultureInfo.InvariantCulture)));
    public void SaveCsv(string path)=>SaveCsv(path,_recorded);
    public static void SaveCsv(string path,IReadOnlyList<TelemetryFrame> data)
    {
        var points=ValidateExport(data,false);
        AtomicWrite(path,stream=>
        {
            using var w=new StreamWriter(stream,Encoding.UTF8,4096,leaveOpen:true);
            w.WriteLine(CsvHeader);foreach(var point in points)w.WriteLine(Format(point.Values,",")+","+point.Origin);
        });
    }
    public void SaveMsl(string path)=>SaveMsl(path,_recorded);
    public static void SaveMsl(string path,IReadOnlyList<TelemetryFrame> data)
    {
        var points=ValidateExport(data,false);
        // MSL has only one provenance title in this schema. Refuse mixed origins
        // rather than losing per-frame provenance; CSV and A/B JSON preserve it.
        if(points.Any(p=>p.Origin=="MODEL")&&points.Any(p=>p.Origin!="MODEL"))
            throw new FormatException("MSL не сохраняет смешанное происхождение кадров. Выберите CSV или A/B JSON.");
        AtomicWrite(path,stream=>
        {
            using var w=new StreamWriter(stream,Encoding.UTF8,4096,leaveOpen:true);
            w.WriteLine(points.All(p=>p.Origin=="MODEL")?MslModelTitle:"\"Motronic Studio 2.0 [source=UNVERIFIED]\"");
            w.WriteLine(MslHeader);w.WriteLine(MslUnits);
            foreach(var point in points)w.WriteLine(Format(point.Values,"\t"));
        });
    }
    // Validate and finish writing a sibling temporary file before replacing the
    // selected output. A malformed frame or failed write cannot truncate an old log.
    private static void AtomicWrite(string path,Action<Stream> write)
    {
        string destination=Path.GetFullPath(path);
        string directory=Path.GetDirectoryName(destination)??throw new IOException("Не определена папка для сохранения.");
        string temporary=Path.Combine(directory,$".motronic-log-{Guid.NewGuid():N}.tmp");
        bool created=false;
        try
        {
            using(var stream=new FileStream(temporary,FileMode.CreateNew,FileAccess.Write,FileShare.None))
            {created=true;write(stream);stream.Flush(true);}
            File.Move(temporary,destination,overwrite:true);created=false;
        }
        finally{if(created){try{File.Delete(temporary);}catch(IOException){}catch(UnauthorizedAccessException){}}}
    }
    private static void CheckSize(string path){if(new FileInfo(path).Length>MaxInputBytes)throw new FormatException("Файл превышает 64 МиБ.");}
    private static DateTime ParseElapsedTimestamp(double seconds,int row)
    {
        try{return DateTime.UnixEpoch.AddTicks(LogTimeline.RoundElapsedTicks(seconds));}
        catch(Exception ex)when(ex is OverflowException or ArgumentOutOfRangeException)
        {throw new FormatException($"Кадр {row}: недопустимое время.",ex);}
    }
    private static TelemetryFrame ParseFrame(double[] v,bool model,ref double prior,int row)
    {
        if(v==null||v.Length!=9||!v.All(double.IsFinite)||v[0]<0||v[0]<=prior)
            throw new FormatException($"Кадр {row}: нужны 9 конечных чисел и строго возрастающее время.");
        DateTime timestamp=ParseElapsedTimestamp(v[0],row);
        if(prior>=0&&timestamp<=ParseElapsedTimestamp(prior,row))throw new FormatException($"Кадр {row}: одинаковое время после округления.");
        prior=v[0];return new TelemetryFrame(v[1],v[2],v[3],v[4],v[5],v[6],v[7],v[8],0,0,model?"IMPORTED_MODEL":"IMPORTED",timestamp);
    }
    public static List<TelemetryFrame> LoadCsvOrMsl(string path)
    {
        CheckSize(path);using var r=new StreamReader(path,Encoding.UTF8,detectEncodingFromByteOrderMarks:true);
        bool msl=Path.GetExtension(path).Equals(".msl",StringComparison.OrdinalIgnoreCase);
        if(!msl&&!Path.GetExtension(path).Equals(".csv",StringComparison.OrdinalIgnoreCase))throw new FormatException("Поддерживаются только CSV/MSL Motronic Studio.");
        var title=r.ReadLine();bool sourceColumn=!msl&&title==CsvHeader,modelTitle=msl&&title==MslModelTitle;int row=1;
        if(msl)
        {
            if(title!=MslModelTitle&&title!="\"Motronic Studio 2.0 [source=UNVERIFIED]\""&&title!="\"Motronic Studio 2.0\"")throw new FormatException("Неизвестный заголовок MSL.");
            if(r.ReadLine()!=MslHeader||r.ReadLine()!=MslUnits)throw new FormatException("Не совпадают названия или единицы MSL.");row=3;
        }
        else if(!sourceColumn&&title!=CsvLegacyHeader)throw new FormatException("Не совпадают порядок, имена или единицы CSV.");
        var result=new List<TelemetryFrame>();double prior=-1;string? line;
        while((line=r.ReadLine())!=null)
        {
            row++;if(string.IsNullOrWhiteSpace(line))continue;
            if(result.Count>=MaxFrames)throw new FormatException($"Превышен лимит {MaxFrames} кадров.");
            var parts=line.Split(msl?'\t':',');if(parts.Length!=(sourceColumn?10:9))throw new FormatException($"Строка {row}: число полей не соответствует схеме.");
            var v=new double[9];for(int i=0;i<v.Length;i++)if(!double.TryParse(parts[i],NumberStyles.Float,CultureInfo.InvariantCulture,out v[i]))throw new FormatException($"Строка {row}, колонка {i+1}: недопустимое число.");
            result.Add(ParseFrame(v,modelTitle||(sourceColumn&&IsModelOrigin(parts[9])),ref prior,row));
        }
        if(result.Count==0)throw new FormatException("Файл не содержит кадров.");return result;
    }
    public sealed record PairPoint(double[] Values,string Origin);
    // Optional local analysis presentation. The frame schema and each point's
    // original import classification remain unchanged. Stable channel IDs are
    // independent of localized captions; no stored view can acquire new data.
    public sealed record PairViewState(string[] VisibleChannels,double? CursorElapsed,
        double? IntervalFrom,double? IntervalTo,double Zoom,double? CenterElapsed);
    public sealed record PairFile(string Schema,PairPoint[] A,PairPoint[] B,
        [property:JsonIgnore(Condition=JsonIgnoreCondition.WhenWritingNull)] PairViewState? View=null);
    private static readonly string[] KnownPairChannels={"rpm","load_ms","afr","target_afr","ign_deg","ect_c","tps_pct","vbat"};
    internal static double PairDuration(IReadOnlyList<TelemetryFrame> a,IReadOnlyList<TelemetryFrame> b)=>
        Math.Max(a.Count==0?0:LogTimeline.Elapsed(a,a.Count-1),b.Count==0?0:LogTimeline.Elapsed(b,b.Count-1));
    // The imported file clock rounds to DateTime ticks (100 ns). Permit only
    // that sub-microsecond boundary difference on reopen, then normalize.
    internal static PairViewState ValidatePairView(PairViewState view,double duration)
    {
        if(!double.IsFinite(duration)||duration<0)throw new FormatException("Некорректная шкала анализа A/B.");
        if(view.VisibleChannels is null||view.VisibleChannels.Length>KnownPairChannels.Length||
            view.VisibleChannels.Any(id=>!KnownPairChannels.Contains(id,StringComparer.Ordinal))||
            view.VisibleChannels.Distinct(StringComparer.Ordinal).Count()!=view.VisibleChannels.Length)
            throw new FormatException("Неизвестные или повторяющиеся каналы анализа A/B.");
        if(!double.IsFinite(view.Zoom)||view.Zoom<1||view.Zoom>64)
            throw new FormatException("Недопустимый масштаб анализа A/B.");
        if(view.IntervalFrom.HasValue!=view.IntervalTo.HasValue||
            (view.IntervalFrom.HasValue&&view.IntervalFrom.Value>view.IntervalTo!.Value))
            throw new FormatException("Недопустимый интервал анализа A/B.");
        static double? Bound(double? value,double maximum)
        {
            if(!value.HasValue)return null;
            double v=value.Value;
            if(!double.IsFinite(v)||v<0||v-maximum>1e-7)
                throw new FormatException("Координата анализа A/B вне диапазона.");
            return Math.Min(v,maximum);
        }
        var cursor=Bound(view.CursorElapsed,duration);
        var from=Bound(view.IntervalFrom,duration);var to=Bound(view.IntervalTo,duration);
        var center=Bound(view.CenterElapsed,Math.Max(.001,duration));
        return new PairViewState(view.VisibleChannels.ToArray(),cursor,from,to,view.Zoom,view.Zoom==1?null:center);
    }
    private static PairPoint[] ValidateExport(IReadOnlyList<TelemetryFrame> data,bool allowEmpty)
    {
        if((!allowEmpty&&data.Count==0)||data.Count>MaxFrames)throw new FormatException("Недопустимое число кадров для сохранения.");
        var points=new PairPoint[data.Count];double prior=-1;
        bool modelClock=LogTimeline.HasModelClock(data);
        for(int i=0;i<data.Count;i++)
        {
            var frame=data[i];
            // Local exports obey the same provenance boundary as the chart
            // and recorder. A foreign/qualified snapshot cannot be serialized
            // as an unidentified local observation (or as MODEL by tag alone).
            if(!LogViewPresentation.IsCurrentSample(frame)&&!LogViewPresentation.IsImported(frame))
                throw new FormatException($"Кадр {i+1}: не локальный MODEL и не импорт; отдельный именованный источник не сохраняется в лог A/B.");
            if((frame.ModelTimeSeconds.HasValue&&!LogTimeline.HasModelClock(frame))||LogTimeline.HasModelClock(frame)!=modelClock)
                throw new FormatException($"Кадр {i+1}: недопустимые или смешанные часы времени.");
            // Identical validation and precision as the import parser; this data can be opened again.
            double[] values=Values(data,i);bool model=IsModelOrigin(frame.SourceTag);
            _=ParseFrame(values,model,ref prior,i+1);
            points[i]=new PairPoint(values,model?"MODEL":"UNKNOWN");
        }
        return points;
    }
    public static void SavePair(string path,IReadOnlyList<TelemetryFrame> a,IReadOnlyList<TelemetryFrame> b,PairViewState? view=null)
    {
        if(a.Count==0&&b.Count==0)throw new FormatException("Нет кадров для сохранения A/B.");
        if(a.Count>MaxFrames||b.Count>MaxFrames)throw new FormatException("Превышен лимит кадров.");
        var pa=ValidateExport(a,true);var pb=ValidateExport(b,true);
        var validatedView=view==null?null:ValidatePairView(view,PairDuration(a,b));
        var pair=new PairFile(PairSchema,pa,pb,validatedView);
        AtomicWrite(path,stream=>JsonSerializer.Serialize(stream,pair));
    }
    private static List<TelemetryFrame> FromPoints(PairPoint[] points)
    {
        if(points==null||points.Length>MaxFrames)throw new FormatException("Недопустимый массив кадров.");
        double prior=-1;var result=new List<TelemetryFrame>(points.Length);
        for(int i=0;i<points.Length;i++)
        {var p=points[i];if(p==null||(p.Origin!="MODEL"&&p.Origin!="UNKNOWN"))throw new FormatException($"Кадр {i+1}: неизвестное происхождение.");result.Add(ParseFrame(p.Values,p.Origin=="MODEL",ref prior,i+1));}
        return result;
    }
    // Keep the existing data-only API for callers and v1 files without View.
    public static (List<TelemetryFrame> A,List<TelemetryFrame> B) LoadPair(string path)
    {
        var pair=LoadPairWithView(path);return(pair.A,pair.B);
    }
    public static (List<TelemetryFrame> A,List<TelemetryFrame> B,PairViewState? View) LoadPairWithView(string path)
    {
        CheckSize(path);using var r=File.OpenRead(path);
        PairFile? pair;try{pair=JsonSerializer.Deserialize<PairFile>(r);}catch(JsonException e){throw new FormatException("Неверный формат A/B JSON.",e);}
        if(pair==null||pair.Schema!=PairSchema)throw new FormatException("Неизвестная версия формата A/B.");
        var a=FromPoints(pair.A);var b=FromPoints(pair.B);if(a.Count==0&&b.Count==0)throw new FormatException("Пустая сессия A/B.");
        // Validate the entire optional presentation before returning any frames;
        // malformed state cannot partially replace the user's current pair.
        var view=pair.View==null?null:ValidatePairView(pair.View,PairDuration(a,b));
        return(a,b,view);
    }
}
