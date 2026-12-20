using System;
using System.IO;
using System.Linq;
using System.Drawing;
using System.Windows.Forms;
namespace MotronicNative {
internal sealed partial class Studio {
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
  Text="Motronic Studio 1.3.5  •  Тест интерфейса  •  архив DME31 и тестовые входы";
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
