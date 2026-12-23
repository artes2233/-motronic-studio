using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Globalization;

namespace MotronicNative {
internal sealed class BodyHit {
 internal int Id,Count,Address,PC,Raw,Row,Col;
 internal long Tick;
}
internal sealed class ReadBlock {
 internal long Slot,End,Steps,Received;
 internal int Pedal,Load,Intake;
 internal double Rpm,Ect;
 internal int[] Ram;
 internal BodyHit[] Hits;
}
internal sealed class ReadView {
 internal ReadBlock Block;
 internal List<BodyHit> History;
 internal BodyHit[] Last;
 internal long[] Totals;
 internal int[] Rates;
 internal string State;
 internal bool Done;
}
internal sealed class MapMonitor {
 readonly object traceLock=new object();
 System.IO.StreamWriter trace; int traceSeq,requestRevision; bool traceBroken;
 readonly string hostPid=Process.GetCurrentProcess().Id.ToString(Data.Invariant);
 readonly bool capture=Environment.GetEnvironmentVariable("MOTRONIC_MAP_RECEIPT")=="1";
 void OpenTrace(string workerSha){
  if(!capture)return;
  var d=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Motronic","MapReceipts");Directory.CreateDirectory(d);
  lock(sync){
   Data.Need(requestRevision==0,"Для журнала начните без изменения педали");
   trace=new StreamWriter(new FileStream(Path.Combine(d,Id+".tsv"),FileMode.CreateNew,FileAccess.Write,FileShare.Read),new System.Text.UTF8Encoding(false));trace.AutoFlush=true;
   Record("OPEN","VM",Environment.OSVersion.Platform.ToString(),"isolated",Data.Sha(stock.Bytes),Data.Sha(File.ReadAllBytes(typeof(MapMonitor).Assembly.Location)),workerSha);
  }
 }
 void Record(params string[] fields){
  lock(traceLock){
   if(trace==null||traceBroken)return;
   try{trace.WriteLine(String.Join("\t",new[]{(traceSeq++).ToString(Data.Invariant),Id,hostPid,clock.ElapsedMilliseconds.ToString(Data.Invariant)}.Concat(fields).ToArray()));}
   catch(IOException){traceBroken=true;}catch(UnauthorizedAccessException){traceBroken=true;}
  }
 }
 internal void DisposeReceipt(){lock(traceLock){if(trace!=null){trace.Dispose();trace=null;}}}
 internal void UiPedal(int value){lock(sync){if(Pedal!=value){Pedal=value;requestRevision++;Record("INPUT",requestRevision.ToString(Data.Invariant),value.ToString(Data.Invariant),(latest==null?0:latest.End).ToString(Data.Invariant));}}}
 internal void UiFrame(ReadView v,BodyHit h,int logs,bool liveRam,bool liveRows,bool marked){
  if(!capture)return;var b=v.Block;Record("VIEW",b==null?"-":b.Slot.ToString(Data.Invariant),h==null?"-":h.Tick.ToString(Data.Invariant),h==null?"-":h.Id.ToString(Data.Invariant),h==null?"-":h.Address.ToString(Data.Invariant),h==null?"-":h.Raw.ToString(Data.Invariant),logs.ToString(Data.Invariant),liveRam?"1":"0",liveRows?"1":"0",v.Done?"1":"0",marked?"1":"0");
 }
 readonly Stock stock;
 readonly MapBodyIndex index;
 readonly object sync=new object();
 readonly Stopwatch clock=Stopwatch.StartNew();
 readonly Queue<ReadBlock> window=new Queue<ReadBlock>();
 readonly Queue<BodyHit> history=new Queue<BodyHit>();
 readonly long[] totals=new long[100];
 readonly int[] rates=new int[100];
 readonly BodyHit[] last=new BodyHit[100];
 internal readonly string Id=Guid.NewGuid().ToString("N");
 internal volatile int Pedal,Load=11,Intake=20;
 internal volatile bool Crank=true,Stop;
 bool done;
 MapFailureStage failureStage;long pendingSlot=-1,lastBudgetAt=-1;
 string state="Ожидание виртуального ЭБУ";
 ReadBlock latest;
 internal MapMonitor(Stock s,MapBodyIndex ix){
  Data.Need(ix.VerifyB25(s),"Нужен проверенный профиль B25");stock=s;index=ix;
 }
 internal ReadView View(){
  lock(sync){
   bool ok=!done&&!Stop&&latest!=null&&clock.ElapsedMilliseconds-latest.Received<850;
   return new ReadView{Block=ok?latest:null,History=history.Reverse().Take(200).ToList(),
    Last=ok?(BodyHit[])last.Clone():new BodyHit[100],Totals=(long[])totals.Clone(),
    Rates=ok?(int[])rates.Clone():new int[100],Done=done,
    State=done?state:Stop?"Выключение":ok?"Сеанс активен":latest==null?state:"Нет свежего кадра"};
  }
 }
 static long N(string s,long max){
  long v;Data.Need(long.TryParse(s,NumberStyles.None,Data.Invariant,out v)&&v>=0&&v<=max,"Число вне границ кадра");return v;
 }
 internal BodyHit Decode(string[] a){
  Data.Need(a.Length==7&&a[0]=="H","Неполная запись карты");
  var h=new BodyHit{Id=(int)N(a[1],99),Count=(int)N(a[2],360000),Tick=N(a[3],long.MaxValue),
   PC=(int)N(a[4],65535),Address=(int)N(a[5],65535),Raw=(int)N(a[6],255)};
  Data.Need(h.Id>0&&h.Count>0&&index.Entries[h.Id-1].CellAt(h.Address,out h.Row,out h.Col)
   &&stock.Bytes[h.Address-32768]==h.Raw,"Адрес или байт карты не соответствует образу");
  return h;
 }
 internal void Publish(ReadBlock b){
  lock(sync){
   Data.Need(b.Slot==(latest==null?0:latest.Slot+1)&&b.Steps>(latest==null?0:latest.Steps)
    &&b.End>=(b.Slot+1)*320000&&b.End<(b.Slot+1)*320000+200
    &&b.Ram.Length==8&&b.Hits.Length<=99&&b.Hits.Select(x=>x.Id).Distinct().Count()==b.Hits.Length
    &&b.Hits.All(x=>x.Tick>=(latest==null?0:latest.End)&&x.Tick<b.End&&b.Slot>=25&&b.Rpm>=40),"Пропуск или повтор в потоке VM");
   b.Received=clock.ElapsedMilliseconds;
   window.Enqueue(b);
   if(window.Count>25)foreach(var h in window.Dequeue().Hits)rates[h.Id]-=h.Count;
   foreach(var h in b.Hits.OrderBy(x=>x.Tick)){
    last[h.Id]=h;rates[h.Id]+=h.Count;totals[h.Id]+=h.Count;
    history.Enqueue(h);if(history.Count>200)history.Dequeue();
   }
   latest=b;
  }
 }
 internal void End(string message){lock(sync){state=message;done=true;}}
 internal void Pump(IsolatedWorker pipe,int[] ntc,CancellationToken token){
  var model=new ApproxM50(ntc);model.ResetStationary(82);
  var pace=Stopwatch.StartNew();long startUntil=0,previous=0,offset=0;
  for(long slot=0;;slot++){
   pendingSlot=slot;failureStage=MapFailureStage.Loop;token.ThrowIfCancellationRequested();
   if(Stop){
    failureStage=MapFailureStage.SendOff;pipe.Send("0 0 0 0 0 0 0 0");
    failureStage=MapFailureStage.ReadOff;var off=pipe.ReadLine();
    failureStage=off==null?MapFailureStage.StdoutEofOff:MapFailureStage.ValidateOff;
    Data.Need(off=="OFF "+slot+" "+previous,"Нет подтверждения выключения");
    failureStage=MapFailureStage.JoinOff;Data.Need(pipe.Join()==0,"Нет подтверждения выключения");Record("OFF",off);
    End("Питание выключено");return;
   }
   if(Crank){Crank=false;if(model.Rpm<500)startUntil=slot+50;}
   if(model.Rpm>650)startUntil=0;
   model.Starter=slot<startUntil;
   int pedal,revision;lock(sync){pedal=Pedal;revision=requestRevision;}int load=Load,intake=Intake;
   model.Set(pedal,intake);model.Load=load;
   for(int i=0;i<4;i++)model.Step(.01,null);
   long rpm=(long)Math.Round(model.Rpm*1000);
   string sent="1 "+rpm+" "+String.Join(" ",model.RawNow().Select(x=>x.ToString(Data.Invariant)));failureStage=MapFailureStage.Send;pipe.Send(sent);var rawHits=capture?new List<string>():null;
   var hits=new List<BodyHit>();
   while(true){
    failureStage=MapFailureStage.Read;string line=pipe.ReadLine();
    failureStage=line==null?MapFailureStage.StdoutEof:MapFailureStage.ValidateFrame;
    Data.Need(line!=null,"Нет следующего кадра виртуального ЭБУ");
    var a=line.Split(' ');
    if(a[0]=="H"&&hits.Count<99){hits.Add(Decode(a));if(capture)rawHits.Add(line);continue;}
    Data.Need(a.Length==15&&a[0]=="S"&&N(a[1],long.MaxValue)==slot&&N(a[2],long.MaxValue)==previous
     &&N(a[5],6800000)==rpm&&N(a[6],99)==hits.Count,"Повреждён кадр VM");
    var b=new ReadBlock{Slot=slot,End=N(a[3],long.MaxValue),Steps=N(a[4],long.MaxValue),Pedal=pedal,Load=load,Intake=intake,
     Rpm=rpm/1000.0,Ect=model.Ect,Ram=a.Skip(7).Select(x=>(int)N(x,255)).ToArray(),Hits=hits.ToArray()};
    lock(sync){Publish(b);if(capture)Record(new[]{"SLOT",revision.ToString(Data.Invariant),pedal.ToString(Data.Invariant),sent,line,"HITS"}.Concat(rawHits).ToArray());}previous=b.End;break;
   }
   if(slot%125==124){failureStage=MapFailureStage.Budget;pipe.ProgressBudget();lastBudgetAt=clock.ElapsedMilliseconds;}
   failureStage=MapFailureStage.Loop;
   long wait=offset+(slot+1)*40-pace.ElapsedMilliseconds;
   if(wait>0&&token.WaitHandle.WaitOne((int)Math.Min(wait,40)))token.ThrowIfCancellationRequested();
   if(wait< -250)offset-=wait;
  }
 }
 internal void Run(string root,string profile,CancellationToken token){
  string boundary=null;
  try{
   var r=R3Inputs.Open(root,"demo");var assets=Path.Combine(root,"runtime-win");
   var exe=Data.Bounded(Path.Combine(assets,"MotronicMapWorker.exe"),8000000);
   var boot=Data.Bounded(Path.Combine(assets,"stand_zero.boot.csv"),4096);
   Data.Need(Data.Sha(exe)==MonitorPin.Sha&&Data.Sha(boot)=="416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83","Проверка сборки наблюдателя не пройдена");
   var work=Path.Combine(Path.GetTempPath(),"MotronicMaps_"+Id);
   Directory.CreateDirectory(work);
   try{
    foreach(var f in new[]{Tuple.Create("7951.bin",r.Rom),Tuple.Create("mask.bin",r.Mask),Tuple.Create("boot.csv",boot),Tuple.Create("MotronicStockR3Worker.exe",exe)})
     using(var o=new FileStream(Path.Combine(work,f.Item1),FileMode.CreateNew,FileAccess.Write))o.Write(f.Item2,0,f.Item2.Length);
    using(var pipe=new IsolatedWorker(work,token,profile)){
     try{
      Data.Need(pipe.IsolationConfirmed,"Не подтверждена изоляция VM");if(capture)OpenTrace(Data.Sha(exe));Pump(pipe,r.Ntc,token);
     }catch(Exception failure){
      // Snapshot before Dispose can stop the process. Never revive or continue on failure.
      var snapshot=pipe.PeekExit();var bad=failure is InvalidDataException;
      long lastTick;lock(sync){lastTick=latest==null?-1:latest.End;}
      var row=MapExitEvidence.Fields(failureStage,snapshot,bad,pendingSlot,lastTick,lastBudgetAt<0?-1:clock.ElapsedMilliseconds-lastBudgetAt);
      boundary=row[2];Record(row);throw;
     }
    }
   }finally{foreach(string f in new[]{"7951.bin","mask.bin","boot.csv","MotronicStockR3Worker.exe"})File.Delete(Path.Combine(work,f));Directory.Delete(work);}
  }catch(Exception e){End("Сеанс прерван. "+e.GetBaseException().Message+(boundary==null?"":" ["+boundary+"]"));}
 }
}
}
