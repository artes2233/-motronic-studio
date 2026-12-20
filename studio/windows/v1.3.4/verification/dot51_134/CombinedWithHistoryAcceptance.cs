using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Threading;

namespace MotronicNative {
internal static class MergedAcceptance {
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
 static string CapturePlot(StreamReview r,string p){
  using(var bit=new Bitmap(960,330))
  using(var canvas=Graphics.FromImage(bit))
  using(var font=new Font("DejaVu Sans",9)){
   canvas.Clear(Color.White);ReviewPlot.Draw(canvas,font,960,330,r.View,r.Selected,Enumerable.Repeat(true,8).ToArray());
   bit.Save(p,ImageFormat.Png);
  }
  return Data.Sha(File.ReadAllBytes(p));
 }
 static string MarkAddresses(MapHighlight f){return String.Join("/",f.Cells.Select(c=>c.Native.Address).Distinct().OrderBy(x=>x).Select(x=>x.ToString("X4")));}
 static void MainProof(string dir,string outp,R3Inputs input,Stock stock,MapBodyIndex index,F425Archive f425){
  var stand=new ContinuousStand(Guid.NewGuid().ToString("N"),input.Selectors,input.Ntc,true,true,82);
  var stream=new StreamReview();
  var overlays=new MapReadOverlay();
  var readRoute=MapTrackRoute.LiveF0FC;
  var ar=MapTrackRoute.ArchiveF425;
  var liveMap=stock.Maps[26];var archMap=stock.Maps[57];
  var fLive=index.Get(0xf0fc);var fArc=index.Get(0xf425);
  var liveFrames=new SortedDictionary<long,MapHighlight>();var draws=new SortedSet<long>();
  long selectedArchiveAtCount=-1,switchBackAtCount=-1;
  bool started=false,wake=false,pressed=false,released=false,checkedPause=false,checkedId=false,checkedGap=false,checkedEpoch2=false,arcActive=false,returnedAfterArchive=false;
  ReviewKey frozen=null;int baseCount=0,steps=0,oldTick=0;
  string bookmark=Path.Combine(outp,"bookmark_same_run.csv"), earlier=Path.Combine(outp,"bookmark_one_step_back.csv");
  string held=Path.Combine(outp,"held_before.png"),observed=Path.Combine(outp,"held_after_new_points.png");
  using(var p=new TestPipe(dir,stand,false)){
   bool ok=stand.Execute(p,Path.Combine(outp,"capture"),CancellationToken.None,(t,host)=>{
    var s=host.Snapshot();
    if(!wake&&t>=320000){host.RequestDiagnostic(true);wake=true;}
    if(!started&&s.Points.Any(z=>z.Native.Channel==Session.Channels[0]&&z.Native.Raw==0)){checkedId=s.Identity=="5040021620";host.StartCranking();started=true;}
    if(t>=68000000&&!pressed){host.SetPedal(26);pressed=true;}
    if(t>=88000000&&!released){host.SetPedal(0);released=true;}
    stream.Update(s);

    if(frozen==null&&s.Count>=6&&stream.LiveMapKey!=null){
     frozen=stream.Key;baseCount=s.Count;stream.Pause();
     Need(stream.Kind==ReviewViewKind.LiveHistory&&stream.LiveMapKey==null&&stream.Key.Matches(frozen),"Pause must keep bookmark, not live key");
     CapturePlot(stream,held);
    }
    if(!checkedPause&&frozen!=null&&s.Count>=baseCount+3){
     Need(stream.Key.Matches(frozen)&&stream.View.Points.Length==baseCount&&stream.Buffer.Points.Length>=baseCount+3&&stream.LiveFeedStatus=="Запись продолжается",
      "Recording must continue without moving chart or cursor");
     Need(CapturePlot(stream,observed)==Data.Sha(File.ReadAllBytes(held)),"Paused display changed while recording continued");
     Need(Session.Channels.Count(c=>stream.At(c)!=null)==1,"Only the exact channel lives at this cursor");
     stream.Step(-1);Need(stream.Key.Tick<frozen.Tick,"Step back must go to a real earlier point");
     stream.Step(1);Need(stream.Key.Matches(frozen),"Step forward restores the same point");
     stream.Current();var key=stream.LiveMapKey;
     Need(key!=null&&key.Tick==s.Points.Last().Native.Response&&key.Run==s.Id,"Return must follow the active live buffer");
     stream.Save(bookmark);
     var test=new StreamReview();test.Load(bookmark,input);
     Need(test.Archive&&test.LiveMapKey==null&&test.Key.Matches(key)&&test.Selected.Native.Raw==stream.Selected.Native.Raw,"Confirmed archive reopening is a bookmark, never current");
     test.Step(-1);var atEarlier=test.Key;test.Save(earlier);steps++;
     test.Step(1);Need(test.Key.Matches(key),"Forward after reopen");
     test.Load(earlier,input);Need(test.Key.Matches(atEarlier)&&test.LiveMapKey==null,"Earlier bookmark reopened exactly");
     Console.WriteLine("PASS_PAUSE tick={0} current_at_pause={1} recorded={2} reopened={3} earlier={4}",frozen.Tick,baseCount,s.Count,key.Tick,atEarlier.Tick);
     oldTick=(int)key.Tick;checkedPause=true;
    }
    if(s.Valid&&s.Epoch>0){
     var active=MapTraceKey.ForRoute(readRoute,s.Id,s.Epoch);
     foreach(var fr in s.TableReads){
      var h=MapTrackGate.Verify(stock,liveMap,fLive,readRoute,active,fr,s.ModelTick);
      Need(h!=null,"A fresh emitted lookup must not be rejected by valid common geometry");
      if(!liveFrames.ContainsKey(h.Native.Id))liveFrames.Add(h.Native.Id,h);
     }
    }
    if(!arcActive&&selectedArchiveAtCount<0&&checkedPause&&draws.Count>=2&&s.Valid){
     // Select archived M13 (independent run) while DME31 and the stock host continue.
     stream.Load(bookmark,input);selectedArchiveAtCount=s.Count;arcActive=true;
     var history=MotronicArchive.Archive.Open(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"data","DOT51"));
     Need(history.Batches.Count==5&&history.Batches[2].Code.Active&&history.Batches[2].Code.Latched&&history.Batches[2].Code.Tick==36598704,
      "Independent archive DOT51 reopens with virtual diagnostics still active");
     Need(host.Snapshot().Id==s.Id&&host.Snapshot().Valid,"Opening DOT51 didn't change active engine or DME31 session");
     Console.WriteLine("PASS_DOT51_WHILE_VM run="+s.Id+" records=5 before="+s.Count);
     var selected=stream.Key;
     Need(stream.Archive&&stream.LiveMapKey==null&&selected.Run==s.Id&&selected.Tick==oldTick,"Archive file belonging to same run must still not be used as live source");
     var first=f425.Frames[0];var second=f425.Frames[1];
     var keyArc=MapTraceKey.ForRoute(ar,f425.RunId,0);
     var keyLive=MapTraceKey.ForRoute(readRoute,s.Id,s.Epoch);
     Need(overlays.ApplyArchive(stock,archMap,fArc,ar,f425,first.First)==MapTrackStatus.ArchiveRead&&
      MarkAddresses(overlays.Current)=="F482/F48E"&&overlays.Visible(keyLive,s.HostNs)==null,"F425 case 1 independent of live frames");
     Need(overlays.ApplyArchive(stock,archMap,fArc,ar,f425,second.First)==MapTrackStatus.ArchiveRead&&
      MarkAddresses(overlays.Current)=="F482/F483/F48E/F48F"&&overlays.Visible(keyArc,s.HostNs)!=null,"F425 case 2 exact");
     Need(overlays.ApplyArchive(stock,liveMap,fLive,ar,f425,second.First)==MapTrackStatus.NoNewRead&&overlays.Current==null,"F425 cannot paint F0FC");
     Need(overlays.ApplyArchive(stock,archMap,fArc,ar,f425,second.First)==MapTrackStatus.ArchiveRead,"Re-select pinned archive");
     Console.WriteLine("PASS_ARCHIVE_WHILE_VM record_count="+s.Count+" f425_2_then_4 archived_cursor="+selected.Tick);
    } else if(arcActive){
     Need(stream.Archive&&stream.LiveMapKey==null&&stream.Key.Tick==oldTick,"Live update must not move imported CSV");
     if(s.Count>=selectedArchiveAtCount+3&&s.Valid){
      arcActive=false;switchBackAtCount=s.Count;var archiveKey=MapTraceKey.ForRoute(ar,f425.RunId,0);
      overlays.InvalidateIfDifferent(MapTraceKey.ForRoute(readRoute,s.Id,s.Epoch));
      Need(overlays.Current==null&&overlays.Visible(archiveKey,s.HostNs)==null,"F425 fade cleared when source changes");
      stream.Return(s);
      Need(stream.LiveMapKey!=null&&stream.LiveMapKey.Run==s.Id&&stream.LiveMapKey.Tick==s.Points.Last().Native.Response,"Back to actual same-running VM");
      Console.WriteLine("PASS_BACK_TO_SAME_VM record_count="+s.Count+" cursor="+stream.Key.Tick);
     }
    } else {
     var status=overlays.ApplyLive(s,stock,liveMap,fLive,readRoute);
     if(status==MapTrackStatus.LiveRead){
      draws.Add(overlays.Current.Native.Id);
      if(switchBackAtCount>=0&&s.Count>=switchBackAtCount)returnedAfterArchive=true;
     }
     if(!s.Valid)Need(overlays.Current==null,"Trace must clear in invalid/gap state");
    }
    if(s.Epoch==1&&s.Count>=127&&!s.Valid){
     Need(!stream.Archive&&stream.LiveMapKey==null&&stream.Selected==null&&overlays.Current==null,"No current values in actual epoch gap");
     checkedGap=true;
    }
    if(s.Epoch==2&&s.Valid&&s.Count>=128){
     Need(stream.LiveMapKey!=null&&stream.Key.Epoch==2&&Session.Channels.Count(ch=>stream.At(ch)!=null)==1,"New epoch has only its exact value");
     checkedEpoch2=true;
    }
   });
   var end=stand.Snapshot();
   Need(ok&&end.Stopped&&!end.Failed&&end.Epoch==2&&end.Count>=128&&started&&checkedId&&checkedPause&&selectedArchiveAtCount>=0&&switchBackAtCount>selectedArchiveAtCount&&returnedAfterArchive&&checkedGap&&checkedEpoch2&&steps==1,"Completeness of a single live merge pass: "+end.Status+" / "+p.ObservationFailure);
   stream.Update(end);Need(stream.Selected==null&&stream.LiveMapKey==null&&stream.LiveFeedStatus.StartsWith("Запись завершена"),"No value at power-off");
   var legacy=new StreamReview();legacy.Load(Path.Combine(outp,"capture","live.csv"),input);
   Need(legacy.Archive&&legacy.Legacy&&legacy.Key==null&&legacy.LiveMapKey==null&&legacy.Selected!=null,"Older CSV playable but source unproved");
   var wrong=File.ReadAllText(bookmark).Replace(end.Id,new string('a',32));var wrongPath=Path.Combine(outp,"rejected_bookmark.csv");
   File.WriteAllText(wrongPath,wrong,Data.Utf8);
   bool rejects=false;try{legacy.Load(wrongPath,input);}catch(InvalidDataException){rejects=true;}
   File.Delete(wrongPath);
   Need(rejects&&legacy.Legacy&&legacy.Buffer.Id==end.Id,"Refuse tampered wrong-run bookmark without replacing current viewed source");
   File.WriteAllLines(Path.Combine(outp,"live_F0FC.csv"),new[]{"run_id,epoch,lookup_id,call_tick,return_tick,q8,operand_ordinal,pc,raw_address,tick,raw_value,row,column,visible_before_close"}.Concat(
    liveFrames.Values.SelectMany(g=>g.Cells.Select(c=>String.Join(",",new object[]{g.Native.Key.Run,g.Native.Key.Epoch,g.Native.Id,g.Native.First,g.Native.Last,g.Native.Q,c.Native.NativeOrdinal,c.Native.PC.ToString("X4"),c.Native.Address.ToString("X4"),c.Native.Tick,c.Native.Raw,c.Row,c.Col,draws.Contains(g.Native.Id)?1:0})))),Data.Utf8);
   Console.WriteLine("PASS_FRESH_MERGED run="+stand.Id+" points="+end.Count+" epochs="+end.Epoch+" native_F0FC_lookups="+liveFrames.Count+" active_f0fc="+draws.Count+" reads="+liveFrames.Values.Sum(x=>x.Cells.Length)+" close="+end.ClosingTick);
  }
 }
 static void FaultProof(string dir,string outp,R3Inputs input,Stock stock,MapBodyIndex index){
  var stand=new ContinuousStand(Guid.NewGuid().ToString("N"),input.Selectors,input.Ntc,true,false,82);
  var view=new StreamReview();var history=new StreamReview();var overlays=new MapReadOverlay();
  var route=MapTrackRoute.LiveF0FC;var map=stock.Maps[26];var body=index.Get(0xf0fc);
  bool saw=false;
  using(var p=new TestPipe(dir,stand,true)){
   bool success=stand.Execute(p,Path.Combine(outp,"fault"),CancellationToken.None,(t,r)=>{
    if(t>=320000)r.RequestDiagnostic(true);
    var s=r.Snapshot();view.Update(s);history.Update(s);
    if(!saw&&view.LiveMapKey!=null){saw=true;history.Pause();}
   });
   var final=stand.Snapshot();view.Update(final);history.Update(final);
   Need(saw&&!success&&final.Failed&&final.Count==1&&view.Selected==null&&view.LiveMapKey==null&&view.LiveFeedStatus.StartsWith("UNKNOWN"),"Partial frame must leave no live value");
   Need(history.Selected!=null&&history.Kind==ReviewViewKind.LiveHistory&&history.LiveMapKey==null&&history.LiveFeedStatus.StartsWith("UNKNOWN"),"Historical pause is explicitly not current after failure");
   Need(overlays.ApplyLive(final,stock,map,body,route)==MapTrackStatus.NoNewRead&&overlays.Current==null&&!File.Exists(Path.Combine(outp,"fault/live.csv")),"No live overlay, no completed recording after a rejected frame");
   Console.WriteLine("PASS_PARTIAL_REFUSAL run="+stand.Id+" real_dropped="+p.MissingByte+" confirmed_prefix="+final.Count+" current=NONE archive_not_promoted");
  }
 }
 static int Main(string[] a){
  try{
   Need(a.Length==3,"arguments: ROOT WORKER_ROOT PROOF");
   string r=Path.GetFullPath(a[0]),worker=Path.GetFullPath(a[1]),outp=Path.GetFullPath(a[2]);Directory.CreateDirectory(outp);
   var i=R3Inputs.Open(r,"demo",false);var stock=new Catalog(Path.Combine(r,"data/catalog.json")).Open(Path.Combine(r,"data/7951-stock.bin"));
   var idx=MapBodyIndex.Open(r);Need(idx.VerifyB25(stock)&&stock.Scalars.Count==51,"exact 99 maps and 51 structural literals");
   var f425=F425Archive.Open(r,idx);
   var sample=new StreamReview();sample.Load(Path.Combine(r,"examples/Review_tick_34501812.csv"),i);
   Need(sample.Key.Tick==34501812&&sample.Selected.Native.Raw==22&&sample.Archive&&sample.LiveMapKey==null,"Main's shipped archive exact cursor");
   sample.Step(-1);Need(sample.Key.Tick==32752008,"Main's previous exact cursor");
   FaultProof(worker,outp,i,stock,idx);
   MainProof(worker,outp,i,stock,idx,f425);
   Console.WriteLine("PASS_STUDIO_134_TRACKER_REVIEW_AND_ARCHIVE_LINUX_HEADLESS; graphical Windows NOT_RUN");
   return 0;
  }catch(Exception x){Console.Error.WriteLine(x);return 1;}
 }
}
}
