using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;

namespace MotronicStudio.Wpf.Models;

// Simulation elapsed is distinct from observation wall time.
internal static class LogTimeline
{
    internal static double Difference(TelemetryFrame first, TelemetryFrame last) =>
        first.ModelTimeSeconds is double a && last.ModelTimeSeconds is double b && double.IsFinite(a) && double.IsFinite(b)
            ? b-a : (last.TimestampUtc-first.TimestampUtc).TotalSeconds;
    internal static double Elapsed(IReadOnlyList<TelemetryFrame> data,int i)=>Math.Max(0,Difference(data[0],data[i]));
    internal static bool HasModelClock(IReadOnlyList<TelemetryFrame> data)=>data.Count>0&&data[0].ModelTimeSeconds is double t&&double.IsFinite(t);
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
    public bool IsRecording{get;private set;}
    public int Count=>_recorded.Count;
    public void Start(){_recorded.Clear();IsRecording=true;}
    public void Stop()=>IsRecording=false;
    public bool Record(TelemetryFrame frame)
    {
        if(!IsRecording||frame.SourceTag!="MODEL")return false;
        if(Count>=MaxFrames||(Count>0&&!(LogTimeline.Difference(_recorded[^1],frame)>0))){Stop();return false;}
        _recorded.Add(frame);if(Count>=MaxFrames)Stop();return true;
    }
    public IReadOnlyList<TelemetryFrame> Recorded=>_recorded;
    private static bool IsModelOrigin(string tag)=>tag=="MODEL"||tag=="IMPORTED_MODEL";
    private static double[] Values(IReadOnlyList<TelemetryFrame> data,int i)
    {
        var f=data[i];return new[]{LogTimeline.Elapsed(data,i),f.Rpm,f.LoadMs,f.IgnDeg,f.Afr,f.TargetAfr,f.EctC,f.TpsPct,f.Vbat};
    }
    private static string Format(double[] v,string sep)=>string.Join(sep,v.Select(n=>n.ToString("R",CultureInfo.InvariantCulture)));
    public void SaveCsv(string path)=>SaveCsv(path,_recorded);
    public static void SaveCsv(string path,IReadOnlyList<TelemetryFrame> data)
    {
        using var w=new StreamWriter(path,false,Encoding.UTF8);w.WriteLine(CsvHeader);
        for(int i=0;i<data.Count;i++)w.WriteLine(Format(Values(data,i),",")+","+(IsModelOrigin(data[i].SourceTag)?"MODEL":"UNKNOWN"));
    }
    public void SaveMsl(string path)=>SaveMsl(path,_recorded);
    public static void SaveMsl(string path,IReadOnlyList<TelemetryFrame> data)
    {
        using var w=new StreamWriter(path,false,Encoding.UTF8);w.WriteLine(data.Count>0&&data.All(f=>IsModelOrigin(f.SourceTag))?MslModelTitle:"\"Motronic Studio 2.0 [source=UNVERIFIED]\"");
        w.WriteLine(MslHeader);w.WriteLine(MslUnits);
        for(int i=0;i<data.Count;i++)w.WriteLine(Format(Values(data,i),"\t"));
    }
    private static void CheckSize(string path){if(new FileInfo(path).Length>MaxInputBytes)throw new FormatException("Файл превышает 64 МиБ.");}
    private static TelemetryFrame ParseFrame(double[] v,bool model,ref double prior,int row)
    {
        if(v==null||v.Length!=9||!v.All(double.IsFinite)||v[0]<0||v[0]<=prior)
            throw new FormatException($"Кадр {row}: нужны 9 конечных чисел и строго возрастающее время.");
        DateTime timestamp;
        try{timestamp=DateTime.UnixEpoch.AddSeconds(v[0]);}catch(ArgumentOutOfRangeException){throw new FormatException($"Кадр {row}: недопустимое время.");}
        if(prior>=0&&timestamp<=DateTime.UnixEpoch.AddSeconds(prior))throw new FormatException($"Кадр {row}: одинаковое время после округления.");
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
    public sealed record PairFile(string Schema,PairPoint[] A,PairPoint[] B);
    private static PairPoint[] ToPoints(IReadOnlyList<TelemetryFrame> data)=>Enumerable.Range(0,data.Count).Select(i=>new PairPoint(Values(data,i),IsModelOrigin(data[i].SourceTag)?"MODEL":"UNKNOWN")).ToArray();
    public static void SavePair(string path,IReadOnlyList<TelemetryFrame> a,IReadOnlyList<TelemetryFrame> b)
    {
        if(a.Count==0&&b.Count==0)throw new FormatException("Нет кадров для сохранения A/B.");
        if(a.Count>MaxFrames||b.Count>MaxFrames)throw new FormatException("Превышен лимит кадров.");
        // Serialize first: malformed data cannot truncate an existing file merely through serialization failure.
        var json=JsonSerializer.Serialize(new PairFile(PairSchema,ToPoints(a),ToPoints(b)));
        File.WriteAllText(path,json,Encoding.UTF8);
    }
    private static List<TelemetryFrame> FromPoints(PairPoint[] points)
    {
        if(points==null||points.Length>MaxFrames)throw new FormatException("Недопустимый массив кадров.");
        double prior=-1;var result=new List<TelemetryFrame>(points.Length);
        for(int i=0;i<points.Length;i++)
        {var p=points[i];if(p==null||(p.Origin!="MODEL"&&p.Origin!="UNKNOWN"))throw new FormatException($"Кадр {i+1}: неизвестное происхождение.");result.Add(ParseFrame(p.Values,p.Origin=="MODEL",ref prior,i+1));}
        return result;
    }
    public static (List<TelemetryFrame> A,List<TelemetryFrame> B) LoadPair(string path)
    {
        CheckSize(path);using var r=File.OpenRead(path);
        PairFile? pair;try{pair=JsonSerializer.Deserialize<PairFile>(r);}catch(JsonException e){throw new FormatException("Неверный формат A/B JSON.",e);}
        if(pair==null||pair.Schema!=PairSchema)throw new FormatException("Неизвестная версия формата A/B.");
        var a=FromPoints(pair.A);var b=FromPoints(pair.B);if(a.Count==0&&b.Count==0)throw new FormatException("Пустая сессия A/B.");return(a,b);
    }
}
