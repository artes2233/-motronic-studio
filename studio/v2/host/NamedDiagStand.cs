using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading;

namespace MotronicNative {
internal interface IStandPipe : IDisposable {
 string ReadLine(); void Send(string line); uint Join(); void Stop(); uint ProcessId {get;}
}
internal sealed class StandReadPoint {
 internal readonly Point Native;
 internal readonly int WireLine;
 internal readonly string RunId;
 internal readonly long HostNs,AppliedTick,AppliedSlot;
 internal StandReadPoint(Point p,int line,long time,long applied,long appliedSlot,string run=null){RunId=run;Native=p;WireLine=line;HostNs=time;AppliedTick=applied;AppliedSlot=appliedSlot;}
}
internal sealed class StandFrame {
 public long Slot,ModelTick,Retired,CrankEdges,HostNs;
 public double Rpm,Torque,Ect,Volt,Air;
 public int Pedal,Load,Iat;
 public bool Starter,Running;
}
internal sealed class StandSnapshot {
 internal string Id,Status,Identity;
 internal int Epoch,Count;
 internal uint Pid;
 internal long HostNs,ModelTick,ClosingTick,IdentityTick,IdentityLine;
 internal bool Stopping;
 internal bool Valid,Failed,Stopped,DesiredDiagnostic;
 internal StandFrame Model;
 internal StandReadPoint[] Points;
 internal long[][] Edges;
 internal bool FaultDone;
 internal long FaultTick;
 internal byte[][] FaultRecords;
}
internal sealed class NamedDiagStand {
 internal const long Hz=8000000L, ModelCap=281000000L, ControlClock=320000L, FastGap=1630000L, StandardGap=1850000L;
 internal static readonly int[] FastOrder={0,4,0,4,3,6,0,4,0,4,7,3,1,2,5,6},StandardOrder={0,1,2,3,4,5,6,7};
 readonly object gate=new object();
 readonly Stopwatch watch=Stopwatch.StartNew();
 readonly List<StandReadPoint> points=new List<StandReadPoint>();
 readonly List<string> native=new List<string>();
 readonly List<StandFrame> samples=new List<StandFrame>();
 readonly List<long[][]> waveform=new List<long[][]>();
 readonly List<string[]> wire=new List<string[]>();
 readonly Dictionary<long,StandFrame> pendingModel=new Dictionary<long,StandFrame>();
 readonly int[] selectors,ntc,order;
 readonly bool pace, fast, shortTest;
 readonly int initialTemp;
 readonly string runId;
 NamedDiagPlant plant;
 StandFrame applied;
 long monotonic,phaseEnd,modelZero=-1,pumpCount,expectedWire=-1,lastEpochClose,retire=-1,lastStatusTick;
 volatile bool connect,stop,haltCompleted;
 int pedal,load=11,air=20;
 long starterUntil,starterCaughtAt=-1;
 bool diagnosticReady,failed,stopped,terminal;
 string identity, error;
 long identityTick,identityLine;
 long[][] lastEdges=new long[0][];
 double? spark;
 long sparkTick;
 NamedR3Codec linked;
 int epoch;
 long epochAnchor;
 uint worker;
 StreamWriter events;
 int eventIndex;
 internal NamedDiagStand(string id,int[] ids,int[] table,bool faster,bool paced,int initialCoolant,bool readFaultMemory=false){
  Data.Need(Data.ShaText(id.PadRight(64,'0'))&&id.Length==32,"Неверный идентификатор стенда");
  Data.Need(initialCoolant>=0&&initialCoolant<=100,"Начальная ОЖ вне модели");
  selectors=(int[])ids.Clone();ntc=(int[])table.Clone();order=faster?FastOrder:StandardOrder;pace=paced;fast=faster;initialTemp=initialCoolant;runId=id;shortTest=readFaultMemory;
 }
 internal string Id {get{return runId;}}
 internal bool HasFinished{get{return haltCompleted;}}
 internal void SetPedal(int v){Data.Need(v>=0&&v<=100,"Педаль 0–100");lock(gate)pedal=v;}
 internal void SetLoad(int v){Data.Need(v>=0&&v<=60,"Нагрузка 0–60");lock(gate)load=v;}
 internal void SetIntake(int v){Data.Need(v>=0&&v<=50,"Впуск 0–50");lock(gate)air=v;}
 internal void StartCranking(){lock(gate){if(!stop&&!haltCompleted&&(applied==null||applied.Rpm<500)){starterCaughtAt=-1;starterUntil=(applied==null?0:applied.ModelTick)+16000000;}}}
 internal void RequestDiagnostic(bool value){lock(gate)if(!stop&&!haltCompleted){connect=value;if(!value){diagnosticReady=false;identity=null;spark=null;}}}
 internal void Stop(){lock(gate){stop=true;connect=false;diagnosticReady=false;identity=null;spark=null;}}
 internal StandSnapshot Snapshot(){
  lock(gate){
   long now=HostNs();
   return new StandSnapshot{Id=runId,Status=failed?"UNKNOWN · "+error:terminal?(stopped?"Питание выключено":"Закрыто"):stop?"Закрытие":diagnosticReady?"Текущие данные":linked!=null?"Инициализация":connect?"Ожидание разрешённого модельного режима":"Виртуальное зажигание включено",
     Identity=!failed&&!stop&&connect?identity:null,IdentityTick=identityTick,IdentityLine=identityLine,Stopping=stop,Valid=diagnosticReady&&!failed&&!stop,Failed=failed,Stopped=stopped,DesiredDiagnostic=connect,Epoch=epoch,Count=points.Count,Pid=worker,
     ClosingTick=lastEpochClose,HostNs=now,ModelTick=applied!=null?applied.ModelTick:0,Model=applied,Points=points.ToArray(),Edges=lastEdges,
     FaultDone=shortTest&&linked!=null&&linked.FaultDone&&!failed&&!stop&&connect,FaultTick=linked==null?0:linked.FaultTick,FaultRecords=linked==null?new byte[0][]:linked.Faults};
  }
 }
 long HostNs(){return (long)(watch.ElapsedTicks*(1e9/Stopwatch.Frequency));}
 internal void FeedNativeError(string line){
  lock(gate){
   if(native.Count>=3500)throw new InvalidDataException("Граница журнала модели");
   native.Add(line);
   if(line.StartsWith("PLANT_APPLIED,",StringComparison.Ordinal)){
    var a=line.Split(',');Data.Need(a.Length==14,"Неверная запись применения модели");
    long slot=Val(a[1]), planned=Val(a[2]), actual=Val(a[3]),rpm=Val(a[4]),crank=Val(a[5]),ret=Val(a[6]);
    StandFrame f;
    Data.Need(pendingModel.TryGetValue(slot,out f)&&f.ModelTick==planned&&actual>=planned&&actual-planned<200&&rpm==(long)Math.Round(f.Rpm*1000)&&crank==f.CrankEdges&&ret==f.Retired,"Чужая квитанция модели");
    f.ModelTick=actual;pendingModel.Remove(slot);applied=f;samples.Add(f);
   }else if(line.StartsWith("MODEL_HSI1_EDGE_WINDOW,",StringComparison.Ordinal)){
    var x=line.Split(',');
    if(x.Length>4&&x.Length<=130){
      var ed=x.Skip(4).Select(z=>z.Split(':')).Select(z=>new[]{Val(z[0]),Val(z[1])}).ToArray();
      Data.Need(ed.Zip(ed.Skip(1),(u,v)=>u[0]<=v[0]).All(y=>y)&&ed.All(y=>y[1]==0||y[1]==1),"Неверный журнал ДПКВ");
      lastEdges=ed;waveform.Add(ed);
    }
   }
  }
 }
 long Gap {get{return fast?FastGap:StandardGap;}}
 long IssueTime(int local){return epochAnchor+20000000L+Gap*local;}
 static long Val(string x){long n;Data.Need(Int64.TryParse(x,NumberStyles.None,Data.Invariant,out n),"Неверное число модели");return n;}
 static string F(int x){return x.ToString(Data.Invariant);}
 static string G(long x){return x.ToString(Data.Invariant);}
 static string D(double x){return x.ToString("0.000",Data.Invariant);}
 void Record(string name,params KeyValuePair<string,object>[] pairs){
  if(events==null)return;
  var r=new Dictionary<string,object>{{"schema","motronic405.continuous-stock-virtual/v1"},{"event",name},{"event_seq",eventIndex++},{"run_id",runId},{"worker_pid",worker},{"host_elapsed_ns",HostNs()}};
  foreach(var x in pairs)r.Add(x.Key,x.Value);
  events.WriteLine(Data.Json().Serialize(r));
 }
 static KeyValuePair<string,object> P(string k,object v){return new KeyValuePair<string,object>(k,v);}
 internal bool Execute(IStandPipe pipe,string output,CancellationToken cancel,Action<long,NamedDiagStand> scripted=null){
  plant=new NamedDiagPlant(ntc);plant.ResetStationary(initialTemp);
  worker=pipe.ProcessId;
  Directory.CreateDirectory(output);
  events=new StreamWriter(new FileStream(Path.Combine(output,"events.jsonl"),FileMode.CreateNew,FileAccess.Write,FileShare.Read),Data.Utf8){AutoFlush=true,NewLine="\n"};
  Record("STARTING",P("source","ACTUAL_VIRTUAL_DME31_FRAME"),P("model_source","MODEL_ESTIMATE"),P("profile_rom",Data.B25),P("profile_mask",Data.Mask),P("virtual_only",true));
  bool powered=false;
  try{
   int lines=0;
   while(true){
    cancel.ThrowIfCancellationRequested();
    var s=pipe.ReadLine();
    if(s==null){
     var fault=pipe as IStandWorkerFault;
     throw new InvalidDataException(fault!=null&&!String.IsNullOrEmpty(fault.ObservationFailure)?fault.ObservationFailure:"Нативный процесс закрылся без подтверждения");
    }
    Data.Need(++lines<4000,"Сверхлимитное число строк виртуальной модели");
    var a=s.Split(' ');var msg=a[0];long t;
    if(msg=="POWERED"){
     Data.Need(!powered&&a.Length==6&&a.Skip(1).All(x=>x=="0"),"Неверное начало жизненного цикла");
     powered=true;
     Record("POWERED",P("powered",true),P("monotonic_retire_count",0),P("crank_edge_count",0));
    }else if(msg=="PLANT"){
     Data.Need(powered&&a.Length==6,"Повреждён модельный такт");long slot=Val(a[1]),planned=Val(a[2]);t=Val(a[3]);long edges=Val(a[4]), retired=Val(a[5]);
     Data.Need(slot==pumpCount++&&planned==slot*ControlClock&&t>=planned&&t-planned<200&&t<ModelCap&&(retire<retired||t==0),"Нарушен общий порядок модели");
     retire=retired;monotonic=t;
     if(scripted!=null)scripted(t,this);
     if(pace){
      if(modelZero<0)modelZero=watch.ElapsedMilliseconds;
      long due=modelZero+(long)Math.Round((planned*1000.0)/Hz);
      while(watch.ElapsedMilliseconds<due){
       if(cancel.WaitHandle.WaitOne((int)Math.Max(1,Math.Min(20,due-watch.ElapsedMilliseconds))))cancel.ThrowIfCancellationRequested();
      }
     }
     lock(gate){
      if(t>=275000000L||HostNs()>39000000000L){stop=true;connect=false;diagnosticReady=false;}
      if(t<starterUntil){
       if(plant.Rpm>=650){if(starterCaughtAt<0)starterCaughtAt=t;else if(t-starterCaughtAt>=1600000)starterUntil=t;}
       else starterCaughtAt=-1;
      }
      plant.Starter=t<starterUntil&&!stop;
      plant.Set(pedal,air);plant.Load=load;
      double? angle=spark.HasValue&&sparkTick<t&&t-sparkTick<=16000000&&diagnosticReady?spark:null;
      if(slot>0)for(int i=0;i<4;i++)plant.Step(.01,angle);
      var fs=new StandFrame{Slot=slot,ModelTick=planned,Retired=retired,CrankEdges=edges,HostNs=HostNs(),Rpm=plant.Rpm,Torque=plant.Torque,Ect=plant.Ect,Volt=plant.Ubatt,
          Air=plant.Airflow,Pedal=pedal,Load=load,Iat=air,Starter=plant.Starter,Running=plant.Running};
      int action=0;
      if(linked==null&&stop)action=2;
      else if(linked==null&&connect&&epoch<3&&fs.Rpm<1800&&monotonic>=phaseEnd+ControlClock&&monotonic<252000000L)action=1;
      if(action==2){diagnosticReady=false;identity=null;pipe.Send("2 0 0 0 0 0 0 0 0");continue;}
      pendingModel.Add(slot,fs);
      int[] raw=plant.RawNow();
      pipe.Send(F(action)+" "+G((long)Math.Round(plant.Rpm*1000))+" 1 "+String.Join(" ",raw.Select(F)));
     }
    }else if(msg=="WAKE"){
     lock(gate){
      Data.Need(a.Length==5&&linked==null&&Val(a[1])==epoch+1,"Неверная диагностическая эпоха");
      epochAnchor=Val(a[2]);t=Val(a[4]);Data.Need(t>=epochAnchor&&Val(a[3])==epochAnchor+68182,"Не совпала модельная инициализация");
      epoch++;diagnosticReady=false;identity=null;spark=null;
      linked=new NamedR3Codec(selectors,ntc,127,epochAnchor,Gap,order,points.Count,epoch);
      Record("EPOCH_OPEN",P("epoch",epoch),P("native_wake_tick",Val(a[3])),P("current_valid",false),P("wake","DIGITAL_MODEL_WAVEFORM"));
     }
    }else if(msg=="RX"){
     Data.Need(a.Length==3&&linked!=null,"Ответ вне диагностической эпохи");
     t=Val(a[1]); var b=(int)Val(a[2]);Data.Need(t>expectedWire&&t<ModelCap&&b<=255,"Неверный такт/байт провода");expectedWire=t;
     Point p;int send;bool finishing;long delay=3200;
     lock(gate){send=linked.ReadByte(t,b,out p);finishing=linked.State==5&&send>=0;}
     if(linked.State==4){
      lock(gate){
       if(linked.LastWasFault){
        Record("FAULT_READ",P("epoch",epoch),P("response_tick",t),P("complete",linked.FaultDone),P("records",linked.Faults.Length));
       }else if(p==null){
        identity=linked.Identity;identityTick=t;identityLine=wire.Count+2;
        Record("IDENTITY",P("epoch",epoch),P("identity",identity),P("native_model_tick",t),P("native_wire_line",wire.Count+2),P("current_valid",false));
       }else{
        Data.Need(p.Slot==points.Count&&p.Response>lastStatusTick,"Повтор кадра или старый такт");
        lastStatusTick=p.Response;var before=samples.LastOrDefault(x=>x.ModelTick<p.Request);
        var row=new StandReadPoint(p,wire.Count+2,HostNs(),before==null?-1:before.ModelTick,before==null?-1:before.Slot,runId);
        points.Add(row);diagnosticReady=connect&&!stop;
        if(p.Channel==NamedDiagChannels.Channels[6]){spark=p.Value>=4&&p.Value<=45?(double?)p.Value:null;sparkTick=p.Response;}
        Record("POINT",P("epoch",p.Epoch),P("slot",p.Slot),P("native_wire_line",row.WireLine),P("native_worker_alive",true),
         P("sequence",p.Sequence),P("job",p.Channel.Job),P("raw",p.Raw),P("request_tick",p.Request),P("response_tick",p.Response),P("diagnostic_display",p.Display),P("unit",p.Channel.Unit));
       }
       bool end=stop||!connect||linked.Transactions>=127||IssueTime(linked.Transactions)>277000000L||(fast?false:linked.Count>=108);
       long ta=IssueTime(linked.Transactions);delay=ta-t;
       Data.Need(delay>320000&&delay<=2000000,"Не хватает окна до следующего штатного опроса");
       if(!end&&shortTest&&linked.Count==8&&!linked.FaultDone)send=linked.IssueFault(linked.LastWasFault);
       else send=linked.Issue(end?-1:order[linked.Count%order.Length],end);
      }
     }
     wire.Add(new[]{runId,F(epoch),G(t),F(b),F(send),G(send>=0?delay:0)});
     pipe.Send(F(send)+" "+G(delay)+" "+(finishing?"1":"0"));
    }else if(msg=="EPOCH_CLOSE"){
     lock(gate){
      Data.Need(a.Length==7&&linked!=null&&linked.State==5&&Val(a[1])==epoch&&a.Skip(5).All(x=>x=="0"),"Нативное закрытие эпохи не подтверждено");
      t=Val(a[2]);Data.Need(t>expectedWire&&Val(a[3])>=retire,"Неверное происхождение нативного закрытия");
      lastEpochClose=t;phaseEnd=(t/8000000+1)*8000000;linked=null;identity=null;diagnosticReady=false;spark=null;
      Record("EPOCH_END",P("epoch",epoch),P("native_close_tick",t),P("monotonic_retire_count",Val(a[3])),P("crank_edge_count",Val(a[4])),P("cpu_reset",0),P("current_valid",false));
     }
    }else if(msg=="POWER_OFF"){
     uint exit=pipe.Join();
     lock(gate){
      Data.Need(a.Length==6&&linked==null&&stop&&a.Skip(4).All(x=>x=="0")&&exit==0,"Нативное отключение не подтверждено");
      diagnosticReady=false;stopped=true;terminal=true;identity=null;
      Record("POWER_OFF",P("model_tick",Val(a[1])),P("monotonic_retire_count",Val(a[2])),P("crank_edge_count",Val(a[3])),P("actual_readings_available",false));
     }
     Export(output);return true;
    }else throw new InvalidDataException("Неизвестная строка виртуального хоста");
   }
  }catch(Exception x){
    lock(gate){diagnosticReady=false;failed=true;error=x.Message;spark=null;lastEdges=new long[0][];identity=null;terminal=true;
     Record("UNKNOWN",P("reason",error),P("confirmed_prefix",points.Count),P("csv_available",false),P("current_valid",false));}
    pipe.Stop();return false;
  }finally{
   lock(gate){
    File.WriteAllLines(Path.Combine(output,"native.log"),native,Data.Utf8);
    File.WriteAllLines(Path.Combine(output,"native-wire.csv"),new[]{"run_id,epoch,tick,ecu_byte,host_byte,host_delay"}.Concat(wire.Select(x=>String.Join(",",x))),Data.Utf8);
   }
   events.Dispose();events=null;haltCompleted=true;
  }
 }
 void Export(string output){
  lock(gate){
   File.WriteAllLines(Path.Combine(output,"live.csv"),new[]{"run_id,epoch,slot,sequence,job,request_tick,response_tick,raw,diagnostic_display,unit,native_wire_line,host_elapsed_ns"}.Concat(points.Select(x=>String.Join(",",new[]{
    runId,G(x.Native.Epoch),G(x.Native.Slot),G(x.Native.Sequence),x.Native.Channel.Job,G(x.Native.Request),G(x.Native.Response),G(x.Native.Raw),x.Native.Display,x.Native.Channel.Unit,F(x.WireLine),G(x.HostNs)}))),Data.Utf8);
   File.WriteAllLines(Path.Combine(output,"model.csv"),new[]{"run_id,slot,native_applied_tick,retired,crank_edges,pedal,load,intake,model_rpm,model_torque,starter,host_elapsed_ns"}.Concat(samples.Select(x=>String.Join(",",new[]{runId,G(x.Slot),G(x.ModelTick),G(x.Retired),G(x.CrankEdges),F(x.Pedal),F(x.Load),F(x.Iat),D(x.Rpm),D(x.Torque),x.Starter?"1":"0",G(x.HostNs)}))),Data.Utf8);
  }
 }
}
}
