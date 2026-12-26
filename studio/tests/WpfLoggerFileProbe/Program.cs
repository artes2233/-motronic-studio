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
Check(LogTimeline.RoundElapsedTicks(LogTimeline.Elapsed(a,1))==1_100_000&&
    LogTimeline.RoundElapsedTicks(LogTimeline.Elapsed(a,2))==2_200_000,
    "fractional model-clock arithmetic rounds to nearest observation tick");
var summary=LogIntervalStatistics.Calculate(a,elapsedFrom:.1,elapsedTo:.23);
Check(summary.SampleCount==2 && Near(summary.Channels[0].Mean!.Value,950),"interval uses model time");
Check(Near(summary.FirstElapsed!.Value,.11)&&Near(summary.LastElapsed!.Value,.22),"exact model endpoints");
Check(summary.First==a[1].TimestampUtc&&summary.Last==a[2].TimestampUtc,"preserve endpoint observation time even when backwards");
var fractional=LogIntervalStatistics.Calculate(a,elapsedFrom:.11,elapsedTo:.22);
Check(fractional.SampleCount==2 && Near(fractional.Channels[0].Mean!.Value,950),"shared fractional interval tolerates sub-tick floating arithmetic");
var separate=LogIntervalStatistics.Calculate(a,elapsedFrom:.1100001,elapsedTo:.22);
Check(separate.SampleCount==1&&Near(separate.Channels[0].Mean!.Value,1000),"interval epsilon remains smaller than one observation tick");

// Plot-span regression: zooming between real adjacent samples renders
// their clipped segment, while the analysis interval still has no samples.
var bridge=new[]{Frame(10,0,700),Frame(10.4,.4,900)};
var between=LogTimeline.VisibleSpan(bridge,.15,.25,f=>f.Rpm);
Check(between==(0,2),"both original endpoints bracket a narrow viewport");
Check(LogIntervalStatistics.Calculate(bridge,elapsedFrom:.15,elapsedTo:.25).SampleCount==0,
    "render span does not invent an analysis sample between frames");
var three=new[]{Frame(10,0,700),Frame(10.2,.2,800),Frame(10.4,.4,900)};
Check(LogTimeline.VisibleSpan(three,.1,.3,f=>f.Rpm)==(0,3),"extend both viewport edges when continuous");
Check(LogTimeline.VisibleSpan(three,0,.4+1e-9,f=>f.Rpm)==(0,3),"whole range retains original samples");
var missing=new[]{bridge[0],bridge[1] with{Afr=double.NaN}};
var missingSpan=LogTimeline.VisibleSpan(missing,.15,.25,f=>f.Afr);
Check(missingSpan.First==missingSpan.EndExclusive,"nonfinite endpoint cannot bridge a gap");
Check(LogTimeline.VisibleSpan(missing,.15,.25,f=>f.Rpm)==(0,2),"finite separate lane can still bridge");
var gap=new[]{Frame(10,0,700),Frame(10.6,.6,900)};
var gapSpan=LogTimeline.VisibleSpan(gap,.15,.25,f=>f.Rpm);
Check(gapSpan.First==gapSpan.EndExclusive,"long gap is not rendered as a continuous segment");
var outside=LogTimeline.VisibleSpan(bridge,.5,.8,f=>f.Rpm);
Check(outside.First==outside.EndExclusive,"outside data interval remains empty");
Check(LogTimeline.VisibleSpan(new[]{bridge[0]},0,.1,f=>f.Rpm)==(0,1),"single sample remains a marker");

// Presentation playback never interpolates frames. The selected interval
// is inclusive, and a telemetry gap holds the prior actual observation.
Check(LogTimeline.PlaybackBounds(a,.11,.22)==(1,2),"playback uses actual indices of selected elapsed interval");
Check(LogTimeline.PlaybackBounds(a,.12,.18)==(-1,-1),"no invented playback frame inside empty selection");
Check(LogTimeline.PlaybackIndexAtOrBefore(a,0,2,.05)==0&&
    LogTimeline.PlaybackIndexAtOrBefore(a,0,2,.15)==1,"playback advances only when an actual sample time is reached");
Check(LogTimeline.PlaybackIndexAtOrBefore(a,1,2,0)==-1,"playback does not invent a frame before first selected sample");
Check(LogTimeline.PlaybackIndexAtOrBefore(gap,0,1,.5)==0&&
    LogTimeline.PlaybackIndexAtOrBefore(gap,0,1,LogTimeline.Elapsed(gap,1))==1,"playback holds the last actual frame across a long gap");
Check(LogTimeline.PlaybackBounds(gap,-1,-.5)==(-1,-1)&&
    LogTimeline.PlaybackBounds(gap,double.NaN,.5)==(-1,-1),"invalid or departed interval cannot start playback");
Check(LogTimeline.PlaybackBounds(Array.Empty<TelemetryFrame>())==(-1,-1)&&
    LogTimeline.PlaybackBounds(new[]{a[0]})==(0,0),"empty and single-frame playback spans");
Check(LogTimeline.PlaybackIndexAtOrBefore(a,0,2,double.PositiveInfinity)==-1,"nonfinite playback position rejected");

// Event observations are derived only from existing local finite samples.
// They are not DTCs, and a real timestamp gap never implies a drop.
TelemetryFrame E(double seconds,double rpm)=>Frame(seconds,seconds,rpm);
var eventGap=LogEventAnalysis.Find(new[]{E(0,1000),E(.1,1000),E(.8,900),E(.9,900)});
Check(eventGap.Count==1&&eventGap[0].Kind==LocalLogEventKind.Gap&&eventGap[0].SampleIndex==2&&
    Near(eventGap[0].ElapsedSeconds,.8)&&Near(eventGap[0].DurationSeconds,.7),"real long gap points to first actual frame after it");
Check(LogEventAnalysis.Find(new[]{E(0,1000),E(.5,1000)}).Count==0,"exact adjacency threshold remains continuous");
var eventFrames=new[]{E(0,1000),E(.1,1050),E(.2,800),E(.3,790),E(.4,760),E(.5,1050),E(1.2,1050)};
var observations=LogEventAnalysis.Find(eventFrames);
Check(observations.Count==2&&observations[0].Kind==LocalLogEventKind.RpmDrop&&
    observations[0].SampleIndex==2&&observations[0].LastIndex==4&&
    Near(observations[0].DurationSeconds,.2)&&observations[0].BaselineRpm==1050&&observations[0].MinimumRpm==760&&
    observations[1].Kind==LocalLogEventKind.Gap&&observations[1].SampleIndex==6,
    "one sustained low episode and later real gap remain ordered independent observations");
Check(LogEventAnalysis.Find(new[]{E(0,1100),E(.1,750),E(.2,740),E(.3,1100)}).Count==0,
    "two-sample RPM transient is not a sustained observation");
Check(LogEventAnalysis.Find(new[]{E(0,1100),E(.1,750),E(.15,740),E(.19,730)}).Count==0,
    "three briefly low samples do not satisfy minimum duration");
var brokenDrop=LogEventAnalysis.Find(new[]{E(0,1100),E(.1,750),E(.2,740),E(.9,720),E(1,710)});
Check(brokenDrop.Count==1&&brokenDrop[0].Kind==LocalLogEventKind.Gap,
    "drop candidate cannot cross a real timestamp gap");
Check(LogEventAnalysis.Find(new[]{E(0,1100),E(.1,750),E(.2,double.NaN),E(.3,750),E(.4,740),E(.5,730)}).Count==0,
    "missing RPM clears drop candidate without inferring another event");
var mixedEventFrames=new[]{E(0,1100),E(.1,750) with{SourceTag="IMPORTED_MODEL",ModelTimeSeconds=null},
    E(.2,740) with{SourceTag="IMPORTED_MODEL",ModelTimeSeconds=null},E(.3,730) with{SourceTag="IMPORTED_MODEL",ModelTimeSeconds=null}};
Check(LogEventAnalysis.Find(mixedEventFrames).Count==0,"source change cannot create cross-origin RPM episode");
Check(LogEventAnalysis.Find(new[]{E(0,1100),E(4,700) with{SourceTag="IMPORTED_MODEL",ModelTimeSeconds=null}}).Count==0,
    "different observation origins cannot fabricate a timestamp gap");
Check(LogEventAnalysis.Find(new[]{E(0,2000),E(.1,1750),E(.2,1740),E(.3,1730)}).Count==0,
    "relative RPM threshold must also be satisfied");
var plateau=LogEventAnalysis.Find(new[]{E(0,2000),E(.1,1700),E(.2,1660),E(.3,1650),E(.4,1640),E(.5,1630)});
Check(plateau.Count==1&&plateau[0].Kind==LocalLogEventKind.RpmDrop&&plateau[0].SampleIndex==1&&
    plateau[0].LastIndex==5&&plateau[0].MinimumRpm==1630,"ongoing low plateau counted once with actual lowest RPM");
Check(LogEventAnalysis.Find(new[]{E(0,1100) with{SourceTag="OTHER"},E(.1,750),E(.2,740),E(.3,730)}).Count==0,
    "unaccepted sample cannot serve as RPM baseline");

var logger=new SessionLogger();var initialRun=Guid.NewGuid();
Check(!logger.Start(),"capture without a host-owned local run token is refused");
Check(logger.Start(modelRunId:initialRun),"first bound start");
Check(logger.Record(a[0],initialRun)&&logger.Record(a[1],initialRun)&&logger.Record(a[2],initialRun),"valid MODEL samples recorded through wall-clock adjustment");
Check(!logger.Start(true,initialRun)&&logger.Count==3&&logger.IsRecording,"active recording cannot be accidentally cleared");
logger.Stop();
Check(!logger.Start(modelRunId:initialRun)&&!logger.IsRecording&&logger.Count==3,"replacement denied without explicit consent");
Check(!logger.Start(false,initialRun)&&logger.Recorded[1].Rpm==900,"denied start retains old frame");
Check(logger.Start(true,initialRun)&&logger.Count==0&&logger.IsRecording,"confirmed replacement starts empty");
Check(logger.Record(a[0],initialRun),"first new sample");
Check(!logger.Record(a[0],initialRun)&&!logger.IsRecording&&logger.Count==1,"duplicate MODEL tick stops capture and retains previous sample");

// The local capture API rejects nonfinite values before append. Each of the
// eight logged channels shares the same finite-value contract as exports.
foreach(var badSignal in new[]{
    a[1] with{Rpm=double.NaN},a[1] with{LoadMs=double.PositiveInfinity},
    a[1] with{IgnDeg=double.NegativeInfinity},a[1] with{Afr=double.NaN},
    a[1] with{TargetAfr=double.PositiveInfinity},a[1] with{EctC=double.NaN},
    a[1] with{TpsPct=double.NegativeInfinity},a[1] with{Vbat=double.NaN}})
{
    Check(logger.Start(true,initialRun)&&logger.Record(a[0],initialRun),"finite capture starts before bad channel");
    Check(!logger.Record(badSignal,initialRun)&&!logger.IsRecording&&logger.Count==1&&
        logger.Recorded[0].Rpm==a[0].Rpm,"invalid logged channel rejected without damaging prior capture");
}


var run1=Guid.NewGuid();var run2=Guid.NewGuid();
var capture=new SessionLogger();
Check(capture.Start(modelRunId:run1)&&capture.RecordedModelRunId==run1,"local capture bound to host-owned MODEL history");
Check(capture.Record(a[0],run1),"valid current MODEL frame accepted");
Check(!capture.Record(a[1],run2)&&!capture.IsRecording&&capture.Count==1&&capture.RecordedModelRunId==run1,
    "wrong-run MODEL frame rejected even when model time increases; old record retained");
Check(!capture.Start(modelRunId:run2)&&capture.Count==1,"mode/reset cannot replace previous capture without confirmation");
Check(capture.Start(true,run2),"confirmed new local history allowed");
var imported=a[0] with{SourceTag="IMPORTED_MODEL",ModelTimeSeconds=null};
Check(!capture.Record(imported,run2)&&!capture.IsRecording&&capture.Count==0,
    "imported data cannot become current MODEL recording");
Check(capture.Start(true,run2),"new local capture after rejection");
Check(!capture.Record(a[0] with{ModelTimeSeconds=null},run2)&&!capture.IsRecording&&capture.Count==0,
    "local capture requires qualified simulation clock");
Check(LogViewPresentation.Select(false,true,false,false)==LogViewOrigin.ImportedA&&
    LogViewPresentation.MatchesA(LogViewOrigin.ImportedA,Array.Empty<TelemetryFrame>()),
    "empty imported A remains imported even with source unavailable");
Check(LogViewPresentation.Select(false,false,false,false)==LogViewOrigin.Unavailable&&
    !LogViewPresentation.MatchesA(LogViewOrigin.Unavailable,a),
    "unavailable current source cannot expose stale MODEL frames");
Check(LogViewPresentation.Select(false,false,true,true)==LogViewOrigin.SavedModel,
    "unavailable selected source cannot label retained capture as recording");
Check(LogViewPresentation.MatchesA(LogViewOrigin.SavedModel,a)&&LogViewPresentation.MatchesA(LogViewOrigin.CurrentModel,a),
    "local saved/current provenance only for qualified MODEL samples");
Check(!LogViewPresentation.MatchesA(LogViewOrigin.CurrentModel,new[]{imported})&&
    !LogViewPresentation.MatchesA(LogViewOrigin.ImportedA,a)&&
    !LogViewPresentation.MatchesB(a)&&LogViewPresentation.MatchesB(new[]{imported}),
    "A/B provenance cannot be promoted by view selection");
var foreignVirtual=a[1] with{SourceTag="VIRTUAL_7951_12MHZ"};
var contaminated=new[]{a[0],foreignVirtual,a[2]};
var archive=new[]{imported};
Check(LogViewPresentation.SelectFrames(LogViewOrigin.CurrentModel,contaminated,b,archive).Count==0,
    "foreign frame invalidates selected live MODEL buffer; no cherry-picking across sources");
Check(LogViewPresentation.SelectFrames(LogViewOrigin.Unavailable,a,b,archive).Count==0&&
    LogViewPresentation.VirtualUnavailable.Contains("UNAVAILABLE"),
    "unavailable live selection never falls through to model or either archive");
Check(ReferenceEquals(LogViewPresentation.SelectFrames(LogViewOrigin.CurrentModel,a,b,archive),a)&&
    ReferenceEquals(LogViewPresentation.SelectFrames(LogViewOrigin.SavedModel,contaminated,b,archive),b)&&
    ReferenceEquals(LogViewPresentation.SelectFrames(LogViewOrigin.RecordingModel,contaminated,b,archive),b)&&
    ReferenceEquals(LogViewPresentation.SelectFrames(LogViewOrigin.ImportedA,contaminated,b,archive),archive),
    "selected evidence remains independent even when a different buffer is contaminated");
Check(LogViewPresentation.SelectFrames(LogViewOrigin.ImportedA,a,b,new[]{foreignVirtual}).Count==0&&
    LogViewPresentation.SelectFrames(LogViewOrigin.SavedModel,a,contaminated,archive).Count==0,
    "foreign observations cannot be promoted into an archive or recorded model");
Check(LogViewPresentation.SelectFrames(LogViewOrigin.ImportedA,a,b,null).Count==0,
    "missing selected import does not fall back to model");

string root=Path.Combine(Path.GetTempPath(),"motronic-logger-probe-"+Guid.NewGuid().ToString("N"));
Directory.CreateDirectory(root);
string csv=Path.Combine(root,"a.csv"),msl=Path.Combine(root,"a.msl"),pair=Path.Combine(root,"pair.json");
try
{
    // A recording rejected on its second (nonfinite) sample can still be
    // saved and opened in every supported local format.
    logger.SaveCsv(csv);logger.SaveMsl(msl);SessionLogger.SavePair(pair,logger.Recorded,Array.Empty<TelemetryFrame>());
    Check(SessionLogger.LoadCsvOrMsl(csv).Count==1&&SessionLogger.LoadCsvOrMsl(msl).Count==1&&
        SessionLogger.LoadPair(pair).A.Count==1,"last valid capture remains exportable after reject");
    // Mirrors both WPF export routes: capture the exact selected A and pass it
    // through the shared strict exporter; no hidden/raw source or model fallback.
    var selectedA=LogViewPresentation.SelectFrames(LogViewOrigin.CurrentModel,a,b,archive).ToArray();
    SessionLogger.SaveCsv(csv,selectedA);
    var csvBeforeUnavailable=File.ReadAllText(csv);
    Fails(()=>SessionLogger.SaveCsv(csv,LogViewPresentation.SelectFrames(LogViewOrigin.Unavailable,contaminated,b,archive)),
        "unavailable live selection creates no CSV");
    Check(File.ReadAllText(csv)==csvBeforeUnavailable,"failed unavailable export leaves existing file untouched");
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
    Check((ab.A[1].TimestampUtc-ab.A[0].TimestampUtc).Ticks==1_100_000&&
        (ab.A[2].TimestampUtc-ab.A[0].TimestampUtc).Ticks==2_200_000,
        "serialized fractional model elapsed retains nearest exact imported ticks");
    var roundtripInterval=LogIntervalStatistics.Calculate(ab.A,allowImported:true,
        elapsedFrom:LogTimeline.Elapsed(a,1),elapsedTo:LogTimeline.Elapsed(a,2));
    Check(roundtripInterval.SampleCount==2&&Near(roundtripInterval.Channels[0].Mean!.Value,950),
        "same saved elapsed interval includes both original endpoint samples");

    // Real imported pair: A has a cursor sample 0.1 s after B stops
    // recording and 0.1 s before it resumes. Neither B edge is comparable.
    string gapFile=Path.Combine(root,"cursor-gap.json");
    try
    {
        SessionLogger.SavePair(gapFile,new[]{Frame(0,0),Frame(.2,.2),Frame(.9,.9),Frame(1.2,1.2)},
            new[]{Frame(0,0),Frame(.1,.1),Frame(1,1),Frame(1.2,1.2)});
        var importedGap=SessionLogger.LoadPair(gapFile);
        Check(importedGap.B.All(LogViewPresentation.IsImported),"comparison uses actual imported frames");
        Check(LogTimeline.ComparableIndex(importedGap.B,LogTimeline.Elapsed(importedGap.A,1))<0&&
            LogTimeline.ComparableIndex(importedGap.B,LogTimeline.Elapsed(importedGap.A,2))<0,
            "comparison never borrows either gap edge even within half a second");
        Check(LogTimeline.ComparableIndex(importedGap.B,.1)==1&&LogTimeline.ComparableIndex(importedGap.B,1)==2,
            "both exact observations bordering the gap remain available");
        Check(LogTimeline.ComparableIndex(importedGap.B,.04)==0&&LogTimeline.ComparableIndex(importedGap.B,.08)==1,
            "continuous spans select nearest original observation without interpolation");
        Check(LogTimeline.ComparableIndex(importedGap.B,.05)==0,"equal-distance tie selects earlier observation");
        Check(LogTimeline.ComparableIndex(importedGap.B,-.01)<0&&LogTimeline.ComparableIndex(importedGap.B,1.21)<0&&
            LogTimeline.ComparableIndex(importedGap.B,double.NaN)<0&&LogTimeline.ComparableIndex(Array.Empty<TelemetryFrame>(),0)<0,
            "out-of-range, missing and invalid cursor times remain unavailable");
    }
    finally{if(File.Exists(gapFile))File.Delete(gapFile);}

    // Backward-compatible optional A/B analysis presentation.
    string legacyPair=File.ReadAllText(pair);
    var oldFormat=SessionLogger.LoadPairWithView(pair);
    Check(!legacyPair.Contains("\"View\"")&&oldFormat.View==null&&oldFormat.A.Count==3&&oldFormat.B.Count==1,
        "v1 data-only pair remains compatible without optional state");
    var state=new SessionLogger.PairViewState(new[]{"afr","rpm"},.11,.11,.22,2,.165);
    SessionLogger.SavePair(pair,a,b,state);
    var reopened=SessionLogger.LoadPairWithView(pair);var restored=reopened.View;
    Check(restored!=null&&restored.VisibleChannels.SequenceEqual(state.VisibleChannels)&&
        Near(restored.CursorElapsed!.Value,.11)&&Near(restored.IntervalFrom!.Value,.11)&&
        Near(restored.IntervalTo!.Value,.22)&&Near(restored.Zoom,2)&&Near(restored.CenterElapsed!.Value,.165),
        "optional pair channel/cursor/range/viewport roundtrip");
    Check(reopened.A.All(f=>f.SourceTag=="IMPORTED_MODEL")&&reopened.B.All(f=>f.SourceTag=="IMPORTED_MODEL")&&
        reopened.A.Count==3&&reopened.B.Count==1,"saved presentation does not promote imported frames or alter data");
    Check(SessionLogger.LoadPair(pair).A.Count==3,"earlier data-only API accepts a pair with valid optional state");
    string preservedView=File.ReadAllText(pair);
    foreach(var badView in new[]{
        state with{VisibleChannels=new[]{"unknown"}},state with{VisibleChannels=new[]{"rpm","rpm"}},
        state with{CursorElapsed=double.NaN},state with{CursorElapsed=1},
        state with{IntervalFrom=-1},state with{IntervalTo=null},state with{IntervalFrom=.2,IntervalTo=.1},
        state with{Zoom=0},state with{CenterElapsed=1}})
        Fails(()=>SessionLogger.SavePair(pair,a,b,badView),"invalid optional view accepted by save");
    Check(File.ReadAllText(pair)==preservedView,"bad optional view cannot replace the valid prior file");
    string badViewPath=Path.Combine(root,"invalid-view.json");
    foreach(string payload in new[]{
        "{}","[]",
        "{\"VisibleChannels\":[\"unknown\"],\"Zoom\":1}",
        "{\"VisibleChannels\":[\"rpm\",\"rpm\"],\"Zoom\":1}",
        "{\"VisibleChannels\":[\"rpm\"],\"CursorElapsed\":-1,\"Zoom\":1}",
        "{\"VisibleChannels\":[\"rpm\"],\"IntervalFrom\":0,\"Zoom\":1}",
        "{\"VisibleChannels\":[\"rpm\"],\"Zoom\":100}",
        "{\"VisibleChannels\":[\"rpm\"],\"CenterElapsed\":5,\"Zoom\":2}"})
    {
        File.WriteAllText(badViewPath,legacyPair.TrimEnd()[..^1]+",\"View\":"+payload+"}");
        Fails(()=>SessionLogger.LoadPairWithView(badViewPath),"malformed optional view accepted by open");
    }
    // All channels hidden and a B-only single frame are legitimate states.
    var emptyMask=new SessionLogger.PairViewState(Array.Empty<string>(),0,0,0,2,.0005);
    SessionLogger.SavePair(pair,Array.Empty<TelemetryFrame>(),b,emptyMask);
    var bOnly=SessionLogger.LoadPairWithView(pair);
    Check(bOnly.A.Count==0&&bOnly.B.Count==1&&bOnly.View is { } bView&&bView.VisibleChannels.Length==0&&
        bView.CursorElapsed==0&&bView.IntervalFrom==0&&bView.IntervalTo==0,
        "B-only pair persists intentional empty signal mask and single-sample selection");
    SessionLogger.SavePair(pair,a,b,state);

    // Invalid save must not replace any previous user-selected output.
    var bad=new[]{a[0],a[1] with{Afr=double.NaN}};
    string oldCsv=File.ReadAllText(csv),oldMsl=File.ReadAllText(msl),oldPair=File.ReadAllText(pair);
    Fails(()=>SessionLogger.SaveCsv(csv,bad),"invalid CSV export accepted");
    Fails(()=>SessionLogger.SaveMsl(msl,bad),"invalid MSL export accepted");
    Fails(()=>SessionLogger.SavePair(pair,a,bad),"invalid B accepted into pair");
    Fails(()=>SessionLogger.SaveCsv(csv,new[]{a[0],a[1] with{ModelTimeSeconds=null}}),"mixed clocks accepted");
    Fails(()=>SessionLogger.SaveMsl(msl,new[]{a[0],a[0]}),"duplicate tick exported");
    var mixedOrigins=new[]{csvA[0],csvA[1] with{SourceTag="IMPORTED"}};
    Fails(()=>SessionLogger.SaveMsl(msl,mixedOrigins),"mixed provenance silently downlabelled by MSL");
    Check(File.ReadAllText(csv)==oldCsv&&File.ReadAllText(msl)==oldMsl&&File.ReadAllText(pair)==oldPair,"invalid exports preserve previous bytes");
    // A named or foreign frame is not a local log row merely because it
    // has eight finite numbers. Test each actual export entry point, including
    // B, and preserve the previous file on all rejection paths.
    foreach(var forbidden in new[]{
        a[0] with{SourceTag="VIRTUAL_7951_12MHZ"},
        a[0] with{SourceTag="HW_KW71",ModelTimeSeconds=null},
        a[0] with{SourceTag="QUALIFIED_NAMED",ModelTimeSeconds=null},
        a[0] with{SourceTag="UNAVAILABLE",ModelTimeSeconds=null},
        a[0] with{SourceTag="MODEL",ModelTimeSeconds=null},
        a[0] with{SourceTag="IMPORTED_MODEL"},
        a[0] with{SourceTag="IMPORTED"}})
    {
        string desc=forbidden.SourceTag+"/"+forbidden.ModelTimeSeconds.HasValue;
        Fails(()=>SessionLogger.SaveCsv(csv,new[]{forbidden}),"foreign or inconsistent frame entered local CSV: "+desc);
        Fails(()=>SessionLogger.SaveMsl(msl,new[]{forbidden}),"foreign or inconsistent frame entered local MSL: "+desc);
        Fails(()=>SessionLogger.SavePair(pair,new[]{forbidden},b),"foreign or inconsistent frame entered A: "+desc);
        Fails(()=>SessionLogger.SavePair(pair,a,new[]{forbidden}),"foreign or inconsistent frame entered B: "+desc);
    }
    Check(File.ReadAllText(csv)==oldCsv&&File.ReadAllText(msl)==oldMsl&&File.ReadAllText(pair)==oldPair,"foreign and inconsistent provenance never replace output bytes");
    // Genuine legacy file rows remain import-only, even after re-export.
    var importedUnknown=csvA.Select(f=>f with{SourceTag="IMPORTED"}).ToArray();
    SessionLogger.SavePair(pair,csvA,importedUnknown);
    var importedAgain=SessionLogger.LoadPair(pair);
    Check(importedAgain.A.All(LogViewPresentation.IsImported)&&importedAgain.A.All(f=>f.SourceTag=="IMPORTED_MODEL")&&
        importedAgain.B.All(f=>f.SourceTag=="IMPORTED"),"re-export preserves independent imported origins without promoting either");
    SessionLogger.SaveCsv(csv,importedUnknown);
    SessionLogger.SaveMsl(msl,importedUnknown);
    Check(SessionLogger.LoadCsvOrMsl(csv).All(f=>f.SourceTag=="IMPORTED")&&
        SessionLogger.LoadCsvOrMsl(msl).All(f=>f.SourceTag=="IMPORTED"),"unknown file values remain explicitly imported on CSV/MSL reopen");
    // Restore neutral fixture files for the subsequent invalid-input tests.
    File.WriteAllText(csv,oldCsv);File.WriteAllText(msl,oldMsl);File.WriteAllText(pair,oldPair);
    Check(!Directory.EnumerateFiles(root,".motronic-log-*.tmp").Any(),"no stray temporary files");

    string invalid=Path.Combine(root,"invalid.csv");
    const string header="Time_s,RPM,Load_ms,Spark_deg,AFR,TargetAFR,ECT_C,TPS_pct,VBAT,Source";
    foreach(var content in new[]{
        header.Replace("RPM,Load_ms","Load_ms,RPM")+"\n0,800,2,10,14.7,14.8,22,5,12,MODEL",
        header+"\n0,800,2,10,14.7,14.8,22,5,12,MODEL\n0,900,2,10,14.7,14.8,22,5,12,MODEL",
        header+"\n0,800,2,10,NaN,14.8,22,5,12,MODEL",
        header+"\n0,800,2,10,14.7,14.8,22,5,12",
        header+"\n0,800,2,10,14.7,14.8,22,5,12,MODEL\n.1,900,2,10,Infinity,14.8,22,5,12,MODEL",
        header+"\n.00000001,800,2,10,14.7,14.8,22,5,12,MODEL\n.00000002,900,2,10,14.7,14.8,22,5,12,MODEL",
        header+"\n1e30,800,2,10,14.7,14.8,22,5,12,MODEL"})
    {File.WriteAllText(invalid,content);Fails(()=>SessionLogger.LoadCsvOrMsl(invalid),"invalid CSV accepted");}
    var badMsl=Path.Combine(root,"invalid.msl");
    File.WriteAllText(badMsl,oldMsl.Replace("\ts\t", "\twrong\t").Replace("s\tRPM\tms\tdeg","s\tRPM\tkg/h\tdeg"));
    Fails(()=>SessionLogger.LoadCsvOrMsl(badMsl),"MSL unit mismatch accepted");
}
finally
{
    foreach(string name in new[]{"a.csv","a.msl","pair.json","invalid.csv","invalid.msl","invalid-view.json"})
    {string path=Path.Combine(root,name);if(File.Exists(path))File.Delete(path);}
    // Deliberately non-recursive; this isolated test folder contains only named files.
    Directory.Delete(root);
}
Console.WriteLine($"WpfLoggerFileProbe: PASS ({assertions} assertions)");
