using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading;

namespace MotronicNative {
internal sealed class PedalRequest {
 public int Id,Value; public string Channel;public long At;
}
internal sealed class M50ModelSlot {
 public readonly int Number,Pedal,Intake;
 public readonly long[] Plan;
 public readonly int PedalId,IntakeId;
 public readonly long PedalAt,IntakeAt;
 public readonly double PredictedRpm,PredictedTorque,PredictedO2BearingAir;
 public long AppliedTick;
 public M50ModelSlot(int n,PedalRequest p,PedalRequest a,long[] plan,IM50Plant dyn){
  Number=n;Pedal=p.Value;Intake=a.Value;PedalId=p.Id;IntakeId=a.Id;PedalAt=p.At;IntakeAt=a.At;Plan=plan;
  PredictedRpm=dyn.Rpm;PredictedTorque=dyn.Torque;PredictedO2BearingAir=dyn.Airflow;
 }
}
internal sealed class ManualM50 {
 public const int MaxSlots=127, WallPaceMilliseconds=265;
 readonly object gate=new object();
 readonly Queue<PedalRequest> pedals=new Queue<PedalRequest>(),intakes=new Queue<PedalRequest>();
 PedalRequest p=new PedalRequest{Channel="pedal",Value=0},a=new PedalRequest{Channel="intake",Value=20};
 readonly List<M50ModelSlot> slots=new List<M50ModelSlot>();
 readonly Queue<string> applied=new Queue<string>();
 readonly System.Diagnostics.Stopwatch monotonic=System.Diagnostics.Stopwatch.StartNew();
 volatile bool ended,stop;int serial;int observed;
 IM50Plant engine;
 double? ignition;int ignitionSlot=-1;long ignitionTick;
 long paceStart=-1;
 internal bool StopWanted{get{return stop;}}
 internal int AcceptedSlots{get{lock(gate)return observed;}}
 internal bool Active{get{return !ended;}}
 internal M50ModelSlot Latest{get{lock(gate)return observed>0?slots[observed-1]:null;}}
 internal M50ModelSlot[] ActualSeries(){lock(gate)return slots.Take(observed).ToArray();}
 internal void Init(int[] nts){engine=new ApproxM50(nts);}
 internal void Queue(string channel,int value){
  Data.Need(channel=="pedal"||channel=="intake","Неизвестный модельный канал");
  Data.Need(value>=0&&value<=(channel=="pedal"?100:50),"Параметр вне границ модели");
  lock(gate){
   Data.Need(!ended&&!stop,"Нет активного управляемого сеанса");
   var list=channel=="pedal"?pedals:intakes;
   bool release=channel=="pedal"&&value==0;
   if(list.Count>=12&&release)list.Clear(); // never bury a release behind a backlog of press requests
   Data.Need(list.Count<12,"Очередь изменений заполнена; дождитесь применения");
   list.Enqueue(new PedalRequest{Id=++serial,Value=value,Channel=channel,At=(long)(monotonic.ElapsedTicks*(1e9/System.Diagnostics.Stopwatch.Frequency))});
  }
 }
 internal void RequestStop(){stop=true;}
 internal void End(){ended=true;stop=true;}
 internal void CurrentDiagnostic(Point row){
  if(row.Channel!=Session.Channels[6])return; // exact completed spark diagnostic reply only
  ignition=row.Value>=4&&row.Value<=45?(double?)row.Value:null;ignitionSlot=(int)row.Slot;ignitionTick=row.Response;
 }
 internal bool WaitUntilSlot(int slot,CancellationToken token){
  if(paceStart<0)paceStart=monotonic.ElapsedMilliseconds;
  long deadline=paceStart+WallPaceMilliseconds*(long)slot;
  while(!stop&&monotonic.ElapsedMilliseconds<deadline){
   if(token.WaitHandle.WaitOne((int)Math.Max(1,Math.Min(30,deadline-monotonic.ElapsedMilliseconds))))token.ThrowIfCancellationRequested();
  }
  return !stop;
 }
 internal long[] Next(int slot){
  lock(gate){
   Data.Need(engine!=null&&slot==slots.Count&&slot>=0&&slot<MaxSlots,"Модельная последовательность нарушена");
   if(pedals.Count>0)p=pedals.Dequeue();
   if(intakes.Count>0)a=intakes.Dequeue();
   long t=R3Codec.Target(slot)-320000;
   engine.Set(p.Value,a.Value);
   var r=engine.SnapshotRaw(ignitionSlot>=0&&slot-ignitionSlot<=8&&ignitionTick<t?ignition:null);
   long[] v=new[]{(long)slot,t,(long)Math.Round(engine.Rpm*1000),r[0],r[1],r[2],r[3],r[4],r[5],1};
   slots.Add(new M50ModelSlot(slot,p,a,v,engine));
   return v;
  }
 }
 internal void ObserveLine(string row){
  if(!row.StartsWith("PLANT_APPLIED,",StringComparison.Ordinal))return;
  lock(gate){Data.Need(applied.Count<MaxSlots,"Переполнение журнала модели");applied.Enqueue(row);}
 }
 internal void JoinPending(){
  lock(gate){
   while(applied.Count>0){
    var row=applied.Dequeue().Split(',');
    Data.Need(row.Length==14&&observed<slots.Count,"Нет соответствующего запроса для нативного применения");
    var number=row.Skip(1).Select(x=>Int64.Parse(x,Data.Invariant)).ToArray();
    var item=slots[observed];var v=item.Plan;
    Data.Need(number[0]==observed&&number[1]==v[1]&&number[2]>=v[1]&&number[2]<v[1]+128&&number[3]==v[2]&&number[5]==1&&number[6]==0
      &&number.Skip(7).SequenceEqual(v.Skip(3).Take(6)),"Нативное применение не совпало с запросом модели");
    item.AppliedTick=number[2];observed++;
   }
  }
 }
 internal void Export(string path,string runId,IEnumerable<Point> points){
  var obs=points.ToDictionary(q=>q.Slot);
  var data=new StringBuilder("run_id,slot,pedal_request_id,pedal_req_host_ns,pedal_model_percent,intake_request_id,intake_req_host_ns,intake_model_C,scheduled_tick,applied_tick,applied_ADC2_RAW10,applied_MUX0_RAW10,model_crank_RPM,model_torque_estimate_Nm,confirmed_stock_job,response_tick,response_raw,diagnostic_display,diagnostic_unit\n");
  foreach(var item in ActualSeries()){
   Point q;obs.TryGetValue(item.Number,out q);
   if(q!=null)Data.Need(item.AppliedTick<q.Request&&q.Request<q.Response,"Диагностический ответ предшествует применению");
   data.Append(String.Join(",",new[]{runId,Data.Format(item.Number),Data.Format(item.PedalId),Data.Format(item.PedalAt),Data.Format(item.Pedal),Data.Format(item.IntakeId),Data.Format(item.IntakeAt),
    Data.Format(item.Intake),Data.Format(item.Plan[1]),Data.Format(item.AppliedTick),Data.Format(item.Plan[4]),Data.Format(item.Plan[7]),item.PredictedRpm.ToString("0.000",Data.Invariant),item.PredictedTorque.ToString("0.000",Data.Invariant),
    q==null?"":q.Channel.Job,q==null?"":Data.Format(q.Response),q==null?"":Data.Format(q.Raw),q==null?"":q.Display,q==null?"":q.Channel.Unit}));data.Append('\n');
  }
  File.WriteAllText(path,data.ToString(),Data.Utf8);
 }
}
}