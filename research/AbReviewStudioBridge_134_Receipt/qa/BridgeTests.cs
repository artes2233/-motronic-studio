using System;
using System.IO;
using System.Linq;
using System.Threading;
using System.Diagnostics;
using MotronicAB;
namespace MotronicNative {
internal static class BridgeTests {
 sealed class TestPipe : IStandPipe,IStandWorkerFault {
  readonly Process p;readonly Thread thread;
  readonly bool shorten;
  int received;
  public string ObservationFailure{get;private set;}
  public uint ProcessId{get{return (uint)p.Id;}}
  internal string MissingByte;
  internal TestPipe(string folder,ContinuousStand host,bool drop){
   shorten=drop;
   var start=new ProcessStartInfo("/usr/bin/timeout","45s /bin/bash observed_worker_guard.sh"){
    WorkingDirectory=folder,UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardInput=true,RedirectStandardError=true};
   p=Process.Start(start);
   thread=new Thread(()=>{
    try{
     var data=new byte[217];int n,total=0;var framing=new NativeObserverFramer(host.FeedNativeError,true);
     while((n=p.StandardError.BaseStream.Read(data,0,data.Length))>0){total+=n;Need(total<=262144,"stderr cap");framing.Push(data,n);}
    }catch(Exception e){ObservationFailure=e.Message;Stop();}
   }){IsBackground=true};thread.Start();
  }
  public string ReadLine(){
   var x=p.StandardOutput.ReadLine();
   if(shorten&&x!=null&&x.StartsWith("RX ",StringComparison.Ordinal)&&++received==39){
    Need(x.EndsWith(" 3",StringComparison.Ordinal),"The dropped native byte must be the second frame terminator");
    MissingByte=x;ObservationFailure="QA: missing second native frame terminator";return null;
   }
   return x;
  }
  public void Send(string s){p.StandardInput.WriteLine(s);p.StandardInput.Flush();}
  public uint Join(){Need(p.WaitForExit(3000)&&thread.Join(2000),"native worker exit");return (uint)p.ExitCode;}
  public void Stop(){try{p.StandardInput.Close();}catch(IOException){}try{if(!p.HasExited&&!p.WaitForExit(500))p.Kill();}catch(InvalidOperationException){}}
  public void Dispose(){Stop();p.WaitForExit(1600);thread.Join(1200);p.Dispose();}
 }
 static void Need(bool x,string code){if(!x)throw new InvalidDataException(code);}
 static int passed;
 static void Check(bool value,string label){
  Need(value,label);Console.WriteLine("PASS "+(++passed)+" "+label);
 }
 static void Reject(Action action,string label){
  try{action();}catch(InvalidDataException e){Check(true,label+" | "+e.Message);return;}
  throw new Exception("Accepted "+label);
 }
 // Test transport only. ReviewCsv has different metadata from the 1.2 fixtures.
 static string Pack(Run run,string dir){
  var points=run.Points.Values.OrderBy(s=>s.Slot).Select(s=>new StandReadPoint(
   new Point{Epoch=s.Epoch,Slot=s.Slot,Sequence=s.Sequence,Request=s.Request,Response=s.Response,
    Raw=s.Raw,Channel=Session.Channels.Single(c=>c.Job==s.Job),Display=s.Display,Value=(double)s.Value},
    s.Slot+1,0)).ToArray();
  var snapshot=new StandSnapshot{Id=run.Id,Count=points.Length,Points=points,Stopped=true};
  string path=Path.Combine(dir,run.Role+".csv");
  ReviewCsv.Write(path,snapshot,new ReviewKey(StreamReview.Origin,run.Rom,run.Mask,run.Id,1,points[32].Native.Response));
  return path;
 }
 static bool Exact(Run x,Run y){
  return x.Id==y.Id&&x.Count==y.Count&&x.Points.All(k=>{
   var p=k.Value;var q=y.Points[k.Key];
   return p.Id==q.Id&&p.Slot==q.Slot&&p.Epoch==q.Epoch&&p.Sequence==q.Sequence&&p.Job==q.Job&&
    p.Response==q.Response&&p.Request==q.Request&&p.Raw==q.Raw&&p.Encoding==q.Encoding&&p.Display==q.Display&&p.Unit==q.Unit;
  });
 }
 static void Main(string[] args){
  var profile=R3Inputs.Open(args[0],"demo",false);
  var dir=args[1];
  var a=Run.Read("samples",true);var b=Run.Read("samples",false);
  Check(a.Pedals=="0 → 26 → 0"&&b.Pedals=="0","verified 1.2 MANUAL / CONTROL");
  var pa=Pack(a,dir);var pb=Pack(b,dir);
  var review=new StreamReview();
  Reject(()=>new AbReviewStudioBridge(review,profile),"no archive");
  review.Load(Path.Combine(args[0],"examples","Review_tick_34501812.csv"),profile);
  using(var first=new AbReviewStudioBridge(review,profile)){
   first.SelectB(pb);Check(first.Bookmark.Tick==34501812,"original 1.3.4 bookmark");
  }
  review.Load(pa,profile);
  var key=review.Key;var original=review.Buffer;
  ReceiptTests.Test(review,profile,dir);
  string bad=Path.Combine(dir,"bad.csv");
  var bytes=File.ReadAllBytes(pb);
  using(var bridge=new AbReviewStudioBridge(review,profile)){
   var savedA=bridge.A;
   Reject(()=>bridge.SelectB(pb,new string('0',64)),"external SHA");
   Check(bridge.B==null&&bridge.A==savedA&&review.Buffer==original&&review.Key.Matches(key),"external rejection atomic");
   bridge.SelectB(pb,Data.Sha(bytes));
   Check(Exact(a,bridge.A)&&Exact(b,bridge.B),"234 exact rows, request and response ticks, RAW, units, epochs");
   Check(bridge.Bookmark.Tick==85165730&&bridge.BBookmark.Tick==85144252&&bridge.Bookmark.Run!=bridge.BBookmark.Run,"independent bookmarks");
   Console.WriteLine("A="+bridge.A.Id+" B="+bridge.B.Id);
   Check(bridge.Result.Rows.Count==234&&bridge.Result.Rows.All(p=>p.Diff==null),"no implicit alignment");
   bridge.Stage(22,54,22,54);
   var rpm=bridge.Result.Rows.Single(p=>p.Stage=="S1"&&p.Offset==10);
   Check(rpm.Diff==3960&&rpm.RawDiff==99&&rpm.A.Response==85165730&&rpm.B.Response==85144252,"explicit S2 range / 3960 rpm");
   var savedB=bridge.B;var result=bridge.Result;var csv=bridge.Export();
   File.WriteAllText(Path.Combine(dir,"S2.csv"),csv);
   Action unchanged=()=>Check(review.Buffer==original&&review.Key.Matches(key)&&review.Paused&&bridge.A==savedA&&bridge.B==savedB&&bridge.Result==result&&csv==bridge.Export(),"A/B and journal unchanged");
   File.WriteAllBytes(bad,bytes.Take(bytes.Length-5).ToArray());
   Reject(()=>bridge.SelectB(bad),"partial line");unchanged();
   int end=Array.LastIndexOf(bytes,(byte)10,bytes.Length-2);
   File.WriteAllBytes(bad,bytes.Take(end+1).ToArray());
   Reject(()=>bridge.SelectB(bad),"missing full row");unchanged();
   var lines=File.ReadAllLines(pb);
   for(int i=1;i<lines.Length;i++){
    var x=lines[i];lines[i]=x.Substring(0,x.Length-1)+(x.EndsWith("0")?"1":"0");
   }
   File.WriteAllLines(bad,lines);
   Reject(()=>bridge.SelectB(bad),"session SHA");unchanged();
   Reject(()=>bridge.SelectB(pa),"same run");unchanged();
   review.Step(1);
  }
  Check(review.Key.Matches(key)&&review.Index==32&&review.Paused&&review.LiveMapKey==null,"restored exact journal cursor");
  using(var reverse=new AbReviewStudioBridge(review,profile)){
   review.Load(pb,profile);
  }
  Check(review.Key.Run==b.Id,"replacement journal not overwritten");
  using(var reverse=new AbReviewStudioBridge(review,profile)){
   reverse.SelectB(pa);Check(Exact(b,reverse.A)&&Exact(a,reverse.B),"reversed roles");
  }
  review.Load(pa,profile);original=review.Buffer;
  var stand=new ContinuousStand(Guid.NewGuid().ToString("N"),profile.Selectors,profile.Ntc,true,false,82);
  AbReviewStudioBridge active=null;int before=0,during=0,after=0;bool wake=false;
  using(var pipe=new TestPipe(dir,stand,false)){
   var ok=stand.Execute(pipe,Path.Combine(dir,"capture"),CancellationToken.None,(t,host)=>{
    if(!wake&&t>=320000){host.RequestDiagnostic(true);wake=true;}
    var s=host.Snapshot();review.Update(s);
    if(before==0&&s.Count>=3){
     before=s.Count;active=new AbReviewStudioBridge(review,profile);active.SelectB(pb);active.Stage(22,54,22,54);
    }else if(active!=null&&s.Count>=before+3){
     var keep=active.A;
     Reject(()=>active.SelectB(bad),"reject bad SHA while recording");
     Check(active.A==keep&&active.B.Id==b.Id&&review.Key.Matches(key),"active session not replaced on failure");
     during=s.Count;Need(!s.Stopped&&!s.Failed&&review.Key.Matches(key),"recording suspended");
     active.Dispose();active=null;
    }else if(during>0&&after==0&&s.Count>=during+2){
     after=s.Count;Need(review.Key.Matches(key)&&!s.Stopped,"cursor changed");host.Stop();
    }
   });
   Check(ok&&during>=before+3&&after>=during+2&&review.Key.Matches(key),
    "Linux virtual 405 "+stand.Snapshot().Id+" before="+before+" during="+during+" after="+after+" cursor="+review.Key.Tick+" "+stand.Snapshot().Status);
  }
  using(var final=new AbReviewStudioBridge(review,profile)){
   Reject(()=>final.SelectB(Path.Combine(dir,"capture","live.csv")),"legacy without session SHA");
   Check(final.B==null&&review.Buffer==original&&key.Matches(review.Key),"legacy rejection atomic");
  }
 }
}
}
