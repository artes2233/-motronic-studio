using System;
using System.IO;
using System.Linq;
using System.Drawing;
using System.Windows.Forms;
namespace MotronicNative {
internal sealed partial class Studio {
 internal void CheckMonitor(string stockPath,int[] ntc){
  var index=mapReadIndex;var run=new MapMonitor(Stock,index);
  int n=0;
  foreach(var m in index.Entries)for(int a=m.Start;a<m.End;a++){
   var h=run.Decode(("H "+m.Id+" 1 9000000 14076 "+a+" "+Stock.Bytes[a-32768]).Split(' '));
   if(h.Row*m.GridCols+h.Col!=a-m.Start)throw new Exception("cell mapping");n++;
  }
  Check135(n==1565,"all 99 map bodies decode to 1565 grid cells");
  bool bad=false;try{run.Decode("H 27 1 9000000 14076 61692 1".Split(' '));}catch(InvalidDataException){bad=true;}
  Check135(bad,"F0FC header rejected");
  bad=false;try{run.Decode("H 27 1 9000000 14076 61726 127".Split(' '));}catch(InvalidDataException){bad=true;}
  Check135(bad,"mismatched body byte rejected");
  using(var w=new MonitorWindow(Stock,index,null,null)){
   w.Session=run;w.Show();w.Text="Карты VM   •   Проверка интерфейса   /   синтетические данные";
   for(long slot=0;slot<15000;slot++){
    long t=slot*320000;
    var hits=(slot<25?new BodyHit[0]:new[]{1,7,27,99}.Select(i=>{
     var m=index.Entries[i-1];int addr=m.Start+(int)(slot%(m.End-m.Start));
     return run.Decode(("H "+i+" 2 "+(t+(i==27?800:10+i))+" 14076 "+addr+" "+Stock.Bytes[addr-32768]).Split(' '));
    }).ToArray());
    run.Publish(new ReadBlock{Slot=slot,End=t+320000,Steps=slot+1,Hits=hits,Ram=new int[]{22,38,7,27,22,8,76,2},Rpm=880,Ect=83,Intake=20,Load=11});
   }
   var v=run.View();
   Check135(v.Block.End==4800000000L&&v.Rates[27]==50&&v.History.Count==200&&v.Totals[27]==29950,"600 synthetic seconds beyond 32-bit ticks, bounded history and frequency");
   w.Render();Check135(w.Chosen==27&&w.CursorHit!=null,"automatic cursor on most recent map");
   using(var im=new Bitmap(w.Width,w.Height)){w.DrawToBitmap(im,new Rectangle(0,0,w.Width,w.Height));im.Save("MapFixture.png",System.Drawing.Imaging.ImageFormat.Png);}
   w.Pin(7);Check135(w.Chosen==7&&w.CursorHit.Id==7,"manual map lock");
   bad=false;try{run.Publish(v.Block);}catch(InvalidDataException){bad=true;}
   Check135(bad,"duplicate window rejected");
   for(long i=15000;i<15025;i++)run.Publish(new ReadBlock{Slot=i,End=(i+1)*320000,Steps=i+1,Hits=new BodyHit[0],Ram=new int[8]});
   w.Render();Check135(run.View().Rates.Sum()==0&&w.CursorHit==null,"quiet second clears active list and cursor");
   System.Threading.Thread.Sleep(900);Check135(run.View().Block==null,"host timeout blanks RAM");
   run.End("off");w.Render();Check135(run.View().Done&&run.View().Block==null,"power off blanks live values");
   w.Close();
  }
  Console.WriteLine("MONITOR_UI_OK");
  string work=Path.Combine(Path.GetTempPath(),"MonitorPipe_"+Guid.NewGuid().ToString("N"));
  Directory.CreateDirectory(work);
  try{
   File.Copy("TestPipe.exe",Path.Combine(work,"MotronicStockR3Worker.exe"));
   File.Copy(stockPath,Path.Combine(work,"7951.bin"));
   File.WriteAllText(Path.Combine(work,"mask.bin"),"no mask");
   File.WriteAllText(Path.Combine(work,"boot.csv"),"no boot");
   var sandbox=new R3SandboxProfile();
   try{
    using(var pipe=new IsolatedWorker(work,System.Threading.CancellationToken.None,sandbox.Name)){
     var test=new MapMonitor(Stock,index);uint id=pipe.ProcessId;
     var task=System.Threading.Tasks.Task.Factory.StartNew(()=>test.Pump(pipe,ntc,System.Threading.CancellationToken.None));
     var clock=System.Diagnostics.Stopwatch.StartNew();
     while(!task.IsCompleted&&clock.ElapsedMilliseconds<70000){
      var current=test.View().Block;
      if(current!=null&&current.Slot>=1249){test.Stop=true;break;}
      if(current!=null&&current.Slot>500&&current.Slot<600)test.Pedal=12;else test.Pedal=0;
      System.Threading.Thread.Sleep(35);
     }
     test.Stop=true;
     Check135(task.Wait(6000)&&test.View().State=="Питание выключено"&&pipe.IsolationConfirmed&&id==pipe.ProcessId&&clock.ElapsedMilliseconds>=49900&&clock.ElapsedMilliseconds<70000,"50 s synthetic pipe in one Windows AppContainer with confirmed shutdown");
     Check135(test.View().Totals.Sum()>3000&&test.View().Block==null,"synthetic operand events and cleared RAM after stop");
    }
   }finally{Check135(sandbox.Cleanup(),"test profile removed");}
  }finally{Directory.Delete(work,true);}
  Console.WriteLine("TOTAL_CHECKS="+assertions+" FIRMWARE_RUNS=0");
 }
 static int assertions;
 static void Check135(bool ok,string label){
  if(!ok)throw new Exception(label);
  Console.WriteLine("PASS "+label);assertions++;
 }
 static StandSnapshot Replay(StandSnapshot input,int n){
  var rows=input.Points.Take(n).Select(r=>new StandReadPoint(r.Native,r.WireLine,r.HostNs,input.Id)).ToArray();
  var last=rows.Last();
  return new StandSnapshot{Id=input.Id,Count=n,Points=rows,Epoch=(int)last.Native.Epoch,
   HostNs=last.HostNs,ModelTick=last.Native.Response,Valid=true,DesiredDiagnostic=true,
   Model=new StandFrame{ModelTick=last.Native.Response-1,Pedal=15,Rpm=4848}};
 }
 internal void CheckSession(string fixture,string stock){
  timer.Stop();trackerUi.Stop();pedalAnimation.Stop();
  var profile=Data.Obj(Data.Json().DeserializeObject(File.ReadAllText(Path.Combine(fixture,"normal_dme31.json"))));
  var args=new R3Inputs{Ntc=Data.Arr(profile["ntc"]).Select(Data.Int).ToArray(),Selectors=new int[8]};
  int pos;bool legacy;
  var raw=ReviewCsv.Read(Path.Combine(fixture,"replay.csv"),args,out pos,out legacy);
  Check135(raw.Id=="45db05c30d0b41d6bd682aefae80f5f6","pinned capture ID");
  Check135(legacy&&raw.Stopped&&raw.Count==142&&raw.Epoch==2,"142 archived replies, two epochs");
  LoadBin(stock);
  Check135(VisibleMaps==99&&VisibleConstants==51&&trackerStockMatch,"pinned B25 geometry and catalog");
  SelectMap("F0FC");SetMode("grid");
  Attach(Path.Combine(fixture,"examples","A.events.jsonl"),true);
  AttachReference(Path.Combine(fixture,"examples","B.events.jsonl"));
  BindSession(raw.Id);
  Check135(Feed==null&&Reference==null&&Trend.Reference==null,"old A/B detached");
  var first=Replay(raw,30);UpdateTrackSnapshot(first,true);
  Check135(Trend.Stand==first&&Metric(0)!="—"&&!Metric(0).Contains("4848"),"DME31, never model RPM");
  var s=Replay(raw,31);
  var line=File.ReadAllText(Path.Combine(fixture,"lookup.txt")).Trim();
  var frame=LiveF0FCReader.Parse(line,s.Id,s.Epoch,s.ModelTick,s.HostNs);
  s.TableReads=new[]{frame};
  UpdateTrackSnapshot(s,true);
  Check135(trackStatus==MapTrackStatus.LiveRead&&mapReads.Current.Native.Id==7&&
   sessionDetails.Text.Contains("69075")&&sessionDetails.Text.Contains("70196042"),"F0FC and DME31 retain distinct ticks");
  Check135(sessionDetails.Text.Contains("15 %")&&!HasCsv,"applied model pedal, no premature CSV");
  Check135(sessionDetails.Visible&&!advicePanel.Visible&&tail.Panel1.Width>=410&&tileValues.All(x=>x.Width>=58),"compact layout and details visible");
  Text="Motronic Studio 1.3.6  •  Тест интерфейса  •  архив DME31 и тестовые входы";
  using(var im=new Bitmap(Width,Height)){
   DrawToBitmap(im,new Rectangle(0,0,Width,Height));
   im.Save("SessionFixture.png",System.Drawing.Imaging.ImageFormat.Png);
  }
  unified.Toggle();ClearLiveTracker();UpdateTrackSnapshot(Replay(raw,36),true);
  Check135(unified.Held&&Trend.Stand.Count==31&&unified.Latest.Count==36&&mapReads.Current==null,"pause freezes display, capture advances");
  unified.Toggle();UpdateTrackSnapshot(Replay(raw,36),true);
  Check135(!unified.Held&&Trend.Stand.Count==36&&Metric(0)=="1360","resume jumps to current data");
  var mixed=Replay(raw,37);mixed.Id=Guid.NewGuid().ToString("N");UpdateTrackSnapshot(mixed,true);
  Check135(Trend.Stand==null&&Metric(0)=="—","foreign session rejected");
  mixed=Replay(raw,37);var row=mixed.Points[2];
  mixed.Points[2]=new StandReadPoint(row.Native,row.WireLine,row.HostNs,"wrong");
  UpdateTrackSnapshot(mixed,true);Check135(!unified.Fresh,"foreign row rejected");
  UpdateTrackSnapshot(raw,true);Check135(!unified.Fresh,"import cannot drive live controls");
  var future=Replay(raw,38);future.HostNs--;UpdateTrackSnapshot(future,true);
  Check135(!unified.Fresh,"future receipt rejected");
  var partial=Replay(raw,38);partial.Count++;UpdateTrackSnapshot(partial,true);
  Check135(!unified.Fresh,"incomplete snapshot rejected");
  var gap=Replay(raw,38);gap.Points[5]=gap.Points[6];UpdateTrackSnapshot(gap,true);
  Check135(!unified.Fresh,"duplicate slot rejected");
  var aged=Replay(raw,38);aged.HostNs+=UnifiedSession.MaxAgeNs;UpdateTrackSnapshot(aged,true);
  Check135(!unified.Fresh&&Metric(0)=="—","expiry at exact boundary");
  var b=Replay(raw,128);UpdateTrackSnapshot(b,true);
  Check135(unified.Fresh&&Metric(0)=="840"&&Metric(1)=="—"&&Metric(3)=="—","epoch two hides old lambda and coolant");
  UpdateTrackSnapshot(s,true);Check135(!unified.Fresh,"epoch regression rejected");
  var end=Replay(raw,142);UpdateTrackSnapshot(end,true);unified.Toggle();
  end=Replay(raw,142);end.Failed=true;UpdateTrackSnapshot(end,true);
  Check135(!unified.Held&&Metric(0)=="—"&&!HasCsv&&mapReads.Current==null,"fault clears data even on pause");
  end=Replay(raw,142);end.Stopped=true;UpdateTrackSnapshot(end,false);
  Check135(Trend.Stand==null&&Metric(0)=="—"&&!HasCsv,"no CSV without verified worker completion");
  BindSession(raw.Id);UpdateTrackSnapshot(first,true);
  var off=Replay(raw,31);off.DesiredDiagnostic=false;UpdateTrackSnapshot(off,true);
  Check135(Metric(0)=="—"&&Trend.Stand==null,"disconnect clears logger immediately");
  UpdateTrackSnapshot(first,true);
  var wrong=Replay(raw,31);
  wrong.TableReads=new[]{LiveF0FCReader.Parse(line,"wrong",1,wrong.ModelTick,wrong.HostNs)};
  UpdateTrackSnapshot(wrong,true);Check135(unified.Fresh&&mapReads.Current==null,"foreign map rejected independently");
  Attach(Path.Combine(fixture,"examples","A.events.jsonl"),true);
  Check135(!unified.Bound&&advicePanel.Visible&&!sessionDetails.Visible&&!Trend.StandMode&&Trend.Stand==null&&Feed.Archive&&HasCsv,"separate R3 archive restored");
  Console.WriteLine("ARCHIVED_UI_CHECKS="+assertions+" VM_LAUNCHES=0");
  CheckMonitor(stock,args.Ntc);
 }
}
internal static class SessionChecks {
 [STAThread] static int Main(string[] args){
  try{
   Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
   string fixture=Path.GetFullPath("tests/fixtures");
   using(var w=new Studio(fixture)){w.Show();w.CheckSession(fixture,args[0]);w.Close();}
   return 0;
  }catch(Exception e){Console.Error.WriteLine(e);return 1;}
 }
}
}
