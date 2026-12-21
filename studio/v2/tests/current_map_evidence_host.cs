// Standalone synthetic target. Compile only with host/MapMonitor.cs and host/MapClock.cs.
// These stubs must never be compiled into the production host.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
namespace MotronicNative {
internal sealed class Stock {
 internal readonly byte[] Bytes=new byte[32768];
}
internal sealed class MapBodyIndex {
 internal readonly Cell[] Entries=Enumerable.Range(1,99).Select(i=>new Cell(i)).ToArray();
 internal bool VerifyB25(Stock stock){return stock!=null;}
 internal sealed class Cell {
  readonly int address;
  internal Cell(int i){address=32767+i;}
  internal bool CellAt(int a,out int r,out int c){r=c=0;return a==address;}
 }
}
internal static class Data {
 internal static readonly CultureInfo Invariant=CultureInfo.InvariantCulture;
 internal static readonly Encoding Utf8=Encoding.UTF8;
 internal const string B25="synthetic",Mask="synthetic";
 internal static void Need(bool value,string error){if(!value)throw new InvalidOperationException(error);}
 internal static JavaScriptSerializer Json(){return new JavaScriptSerializer();}
 internal static byte[] Bounded(string p,int max){throw new InvalidOperationException("fixture must not load native assets");}
 internal static string Sha(byte[] b){throw new NotSupportedException();}
 internal static Dictionary<string,object> Obj(object o){return (Dictionary<string,object>)o;}
 internal static object[] Arr(object o){return (object[])o;}
 internal static int Int(object o){return Convert.ToInt32(o);}
}
internal static class MonitorPin {internal const string Sha="synthetic";}
internal sealed class VmFailureTape {
 internal VmFailureTape(int hz){}
 internal void SentOff(){}
 internal void Sent(long slot,string input){}
 internal void Confirm(long slot,string line){}
 internal void QueueSave(string id,string[] pins,DateTime utc,string kind,string request,Tuple<string,uint?,string> exit,Action<bool> callback){throw new NotSupportedException();}
}
internal sealed class ApproxM50 {
 internal ApproxM50(int[] ntc){}
 internal void ResetStationary(int t){}
 internal void Set(int p,int a){}
 internal void Step(double t,object feedback){}
 internal int[] RawNow(){return new int[6];}
 internal double Rpm=800,Ect=82,BrakeNm,MAFv,TpsV,Ubatt,O2,Afr,Spark,Injector,Torque,Iacv,Dwell;
 internal int Load,HoldRpm;
 internal bool Starter,FuelCut,Fan,Running;
}
internal sealed class IsolatedWorker : IDisposable {
 internal string Reply;
 internal int Exit,Joins;
 internal Action OnSend;
 internal bool IsolationConfirmed {get{throw new NotSupportedException();}}
 internal IsolatedWorker(){}
 internal IsolatedWorker(string p,CancellationToken t,string profile){throw new NotSupportedException();}
 internal void Send(string input){Data.Need(input=="0 0 0 0 0 0 0 0","fixture only supports OFF");OnSend();}
 internal string ReadLine(){return Reply;}
 internal int Join(){Joins++;return Exit;}
 internal void ProgressBudget(){throw new NotSupportedException();}
 internal Tuple<string,uint?,string> SnapshotBeforeCleanup(bool b){throw new NotSupportedException();}
 public void Dispose(){}
}
internal static class CurrentMapEvidenceHostTest {
 static void Assert(bool v,string m){if(!v)throw new Exception(m);}
 static T Expect<T>(Action a) where T:Exception {
  try{a();}catch(T e){return e;}throw new Exception("expected "+typeof(T));
 }
 static Dictionary<string,object> Evidence(ReadView view){
  return Data.Obj(Data.Json().DeserializeObject(Data.Json().Serialize(view.MapEvidence)));
 }
 static long Number(Dictionary<string,object> o,string key){return Convert.ToInt64(o[key]);}
 static ReadBlock Block(int slot,long start,params BodyHit[] hits){
  return new ReadBlock{Slot=slot,Start=start,End=(slot+1L)*480000+19,Steps=slot+1,Rpm=800,Ram=new int[8],Hits=hits};
 }
 static void AssertOff(string reply,int exit,bool pass,int expectedJoins){
  var m=new MapMonitor(new Stock(),new MapBodyIndex());m.RequestStop("fixture");
  using(var p=new IsolatedWorker{Reply=reply,Exit=exit,OnSend=()=>Assert(!m.View().Done&&m.View().MapEvidence==null,"stop request is not OFF")}){
   if(pass){
    m.Pump(p,new int[1024],CancellationToken.None);
    var v=m.View();var e=Evidence(v);
    Assert(v.Done&&v.Block==null&&(string)e["kind"]=="off"&&(string)e["run"]==m.Id&&Number(e,"nextSlot")==0&&Number(e,"nativeTick")==0,"wrong OFF envelope");
   }else{
    Expect<InvalidOperationException>(()=>m.Pump(p,new int[1024],CancellationToken.None));
    Assert(m.View().MapEvidence==null,"failed stop became OFF");
   }
   Assert(p.Joins==expectedJoins,"unexpected Join count");
  }
 }
 public static void Main(){
  var stock=new Stock();stock.Bytes[0]=17;stock.Bytes[1]=29;
  var m=new MapMonitor(stock,new MapBodyIndex());
  Assert(m.View().MapEvidence==null,"window before S");
  long start=0;
  for(int slot=0;slot<25;slot++){var b=Block(slot,start);m.Publish(b);start=b.End;}
  var h1=m.Decode(new[]{"H","1","5",start.ToString(Data.Invariant),"9","32768","17"});
  var h2=m.Decode(new[]{"H","2","2",start.ToString(Data.Invariant),"9","32769","29"});
  Expect<InvalidOperationException>(()=>m.Decode(new[]{"H","1","1",start.ToString(Data.Invariant),"9","32768","18"}));
  Expect<InvalidOperationException>(()=>m.Publish(Block(25,start-1,h1)));
  var latest=Block(25,start,h1,h2);m.Publish(latest);
  var e=Evidence(m.View());var hits=Data.Arr(e["hits"]);
  Assert((string)e["schema"]=="studio-v2-map-evidence/v1"&&(string)e["kind"]=="window"&&(string)e["run"]==m.Id&&Number(e,"epoch")==1&&Number(e,"nativeHz")==12000000,"wrong window scope");
  Assert(Number(e,"slot")==25&&Number(e,"nativeStart")==start&&Number(e,"nativeEnd")==latest.End,"rounded or detached window");
  Assert(hits.Length==2&&hits.All(x=>Number(Data.Obj(x),"nativeTick")==start),"lost same-tick distinct maps");
  m.Publish(Block(26,latest.End));
  Assert(Data.Arr(Evidence(m.View())["hits"]).Length==0&&m.View().Last[1]!=null,"rolling hit leaked into current window");
  var watch=System.Diagnostics.Stopwatch.StartNew();
  while(m.View().Block!=null&&watch.ElapsedMilliseconds<3000)Thread.Sleep(10);
  Assert(m.View().Block==null&&m.View().MapEvidence==null&&!m.View().Done,"stale window remained current or became OFF");
  m.RequestStop("fixture");
  Assert(m.View().MapEvidence==null,"unconfirmed stop");
  m.End("synthetic failure");
  Assert(m.View().Done&&m.View().MapEvidence==null,"failure mislabelled as OFF");
  AssertOff("OFF 0 0",0,true,1);
  AssertOff("OFF 1 0",0,false,0);
  AssertOff("OFF 0 2",0,false,0);
  AssertOff("OFF 0 0",1,false,1);
  AssertOff(null,0,false,0);
  Console.WriteLine("PASS native map host producer: window/freshness/dedup and 5 terminal cases (synthetic)");
 }
}
}
