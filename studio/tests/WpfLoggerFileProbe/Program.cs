using MotronicStudio.Wpf.Models;

int assertions=0;
void Check(bool yes,string message) { if(!yes)throw new Exception(message); assertions++; }
void Fails(Action action,string message)
{
    try { action(); }
    catch(FormatException) { assertions++; return; }
    throw new Exception(message);
}
bool Near(double a,double b)=>Math.Abs(a-b)<1e-6;
DateTime epoch=DateTime.UnixEpoch.AddDays(1);
TelemetryFrame Frame(double t,double wall,double rpm=850,double afr=14.7)=>
    new(rpm,2.0,10.0,afr,14.8,22.0,5.0,12.0,0,0,"MODEL",epoch.AddSeconds(wall)){ModelTimeSeconds=t};
var a=new[]{Frame(10,100,800),Frame(10.11,100,900),Frame(10.22,99,1000)};
var b=new[]{Frame(4,45,700)};
Check(LogTimeline.Compare(LogTimeline.Anchor(a[0]),LogTimeline.Anchor(a[1]))<0,"duplicate wall time does not collapse MODEL anchors");
Check(LogTimeline.Compare(LogTimeline.Anchor(a[1]),LogTimeline.Anchor(a[2]))<0,"backwards wall time does not reverse MODEL anchors");
Check(Near(LogTimeline.Elapsed(a,2),.22),"elapsed uses simulation clock");
var summary=LogIntervalStatistics.Calculate(a,elapsedFrom:.1,elapsedTo:.23);
Check(summary.SampleCount==2 && Near(summary.Channels[0].Mean!.Value,950),"interval uses model time");
Check(Near(summary.FirstElapsed!.Value,.11)&&Near(summary.LastElapsed!.Value,.22),"exact model endpoints");
Check(summary.First==a[1].TimestampUtc&&summary.Last==a[2].TimestampUtc,"preserve endpoint observation time even when backwards");

var logger=new SessionLogger();
Check(logger.Start(),"first start");
Check(logger.Record(a[0])&&logger.Record(a[1])&&logger.Record(a[2]),"valid MODEL samples recorded through wall-clock adjustment");
Check(!logger.Start(true)&&logger.Count==3&&logger.IsRecording,"active recording cannot be accidentally cleared");
logger.Stop();
Check(!logger.Start()&&!logger.IsRecording&&logger.Count==3,"replacement denied without explicit consent");
Check(!logger.Start(false)&&logger.Recorded[1].Rpm==900,"denied start retains old frame");
Check(logger.Start(true)&&logger.Count==0&&logger.IsRecording,"confirmed replacement starts empty");
Check(logger.Record(a[0]),"first new sample");
Check(!logger.Record(a[0])&&!logger.IsRecording&&logger.Count==1,"duplicate MODEL tick stops capture and retains previous sample");

string root=Path.Combine(Path.GetTempPath(),"motronic-logger-probe-"+Guid.NewGuid().ToString("N"));
Directory.CreateDirectory(root);
string csv=Path.Combine(root,"a.csv"),msl=Path.Combine(root,"a.msl"),pair=Path.Combine(root,"pair.json");
try
{
    SessionLogger.SaveCsv(csv,a);
    SessionLogger.SaveMsl(msl,a);
    SessionLogger.SavePair(pair,a,b);
    var csvA=SessionLogger.LoadCsvOrMsl(csv);
    var mslA=SessionLogger.LoadCsvOrMsl(msl);
    var ab=SessionLogger.LoadPair(pair);
    foreach(var loaded in new[]{csvA,mslA,ab.A})
    {
        Check(loaded.Count==3&&loaded.All(f=>f.SourceTag=="IMPORTED_MODEL"),"reopened A remains imported, never live MODEL");
        Check(Near(LogTimeline.Elapsed(loaded,1),.11)&&Near(LogTimeline.Elapsed(loaded,2),.22),"model timing roundtrip despite wall regression");
        for(int i=0;i<a.Length;i++)
        {
            var before=a[i];var after=loaded[i];
            Check(Near(before.Rpm,after.Rpm)&&Near(before.LoadMs,after.LoadMs)&&Near(before.IgnDeg,after.IgnDeg)
                &&Near(before.Afr,after.Afr)&&Near(before.TargetAfr,after.TargetAfr)&&Near(before.EctC,after.EctC)
                &&Near(before.TpsPct,after.TpsPct)&&Near(before.Vbat,after.Vbat),"all eight channels roundtrip");
        }
    }
    Check(ab.B.Count==1&&Near(ab.B[0].Rpm,700)&&ab.B[0].SourceTag=="IMPORTED_MODEL","single frame B retained and imported");

    // Invalid save must not replace any previous user-selected output.
    var bad=new[]{a[0],a[1] with{Afr=double.NaN}};
    string oldCsv=File.ReadAllText(csv),oldMsl=File.ReadAllText(msl),oldPair=File.ReadAllText(pair);
    Fails(()=>SessionLogger.SaveCsv(csv,bad),"invalid CSV export accepted");
    Fails(()=>SessionLogger.SaveMsl(msl,bad),"invalid MSL export accepted");
    Fails(()=>SessionLogger.SavePair(pair,a,bad),"invalid B accepted into pair");
    Fails(()=>SessionLogger.SaveCsv(csv,new[]{a[0],a[1] with{ModelTimeSeconds=null}}),"mixed clocks accepted");
    Fails(()=>SessionLogger.SaveMsl(msl,new[]{a[0],a[0]}),"duplicate tick exported");
    Check(File.ReadAllText(csv)==oldCsv&&File.ReadAllText(msl)==oldMsl&&File.ReadAllText(pair)==oldPair,"invalid exports preserve previous bytes");
    Check(!Directory.EnumerateFiles(root,".motronic-log-*.tmp").Any(),"no stray temporary files");

    string invalid=Path.Combine(root,"invalid.csv");
    const string header="Time_s,RPM,Load_ms,Spark_deg,AFR,TargetAFR,ECT_C,TPS_pct,VBAT,Source";
    foreach(var content in new[]{
        header.Replace("RPM,Load_ms","Load_ms,RPM")+"\n0,800,2,10,14.7,14.8,22,5,12,MODEL",
        header+"\n0,800,2,10,14.7,14.8,22,5,12,MODEL\n0,900,2,10,14.7,14.8,22,5,12,MODEL",
        header+"\n0,800,2,10,NaN,14.8,22,5,12,MODEL",
        header+"\n0,800,2,10,14.7,14.8,22,5,12",
        header+"\n0,800,2,10,14.7,14.8,22,5,12,MODEL\n.1,900,2,10,Infinity,14.8,22,5,12,MODEL"})
    {File.WriteAllText(invalid,content);Fails(()=>SessionLogger.LoadCsvOrMsl(invalid),"invalid CSV accepted");}
    var badMsl=Path.Combine(root,"invalid.msl");
    File.WriteAllText(badMsl,oldMsl.Replace("\ts\t", "\twrong\t").Replace("s\tRPM\tms\tdeg","s\tRPM\tkg/h\tdeg"));
    Fails(()=>SessionLogger.LoadCsvOrMsl(badMsl),"MSL unit mismatch accepted");
}
finally
{
    foreach(string name in new[]{"a.csv","a.msl","pair.json","invalid.csv","invalid.msl"})
    {string path=Path.Combine(root,name);if(File.Exists(path))File.Delete(path);}
    // Deliberately non-recursive; this isolated test folder contains only named files.
    Directory.Delete(root);
}
Console.WriteLine($"WpfLoggerFileProbe: PASS ({assertions} assertions)");
