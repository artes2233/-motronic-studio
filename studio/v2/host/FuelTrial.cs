using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Threading;
namespace MotronicNative {
// One paired experiment, one clock and identical sensors. The second process has only
// a temporary data-read view over F0FC. No general memory access is exposed.
internal sealed class FuelTrial {
 internal const int Count=350;
 internal readonly string RunId;
 readonly object gate=new object();
 readonly List<object> rows=new List<object>();
 internal bool Complete{get;private set;}
 internal FuelTrial(string id){RunId=id;}
 internal object View(bool full){
  lock(gate){
   return new{schema="fuel-pair/v1",run=RunId,profile="B25_12MHZ_F0FC_PAIR",source="VM_PAIR",hz=12000000,
     complete=Complete,total=Count,slots=rows.Count,delta=8,rows=full?rows.ToArray():rows.Skip(Math.Max(0,rows.Count-1)).ToArray()};
  }
 }
 internal sealed class Window {
  internal long First,Last,End;
  internal int Address=-1,Raw=-1,Pc;
  internal LogicalIoWindowReceipt Out;
 }
 internal sealed class Reader {
  readonly int role;
  internal long End,Steps;
  readonly IacReceiptReader iac=new IacReceiptReader(true);
  readonly LogicalIoReceiptReader io=new LogicalIoReceiptReader(true);
  internal Reader(int r){role=r;}
  static long N(string v,long max){return IacReceiptReader.Number(v,max);}
  internal Window Read(IStandPipe p,int slot,long rpm,byte[] stock){
   var w=new Window();var ids=new HashSet<int>();bool header=false;
   long newest=-1,low=End,limit=(slot+1L)*480000;
   for(int lineNo=0;lineNo<104;lineNo++){
    string line=p.ReadLine();Data.Need(line!=null,"Обрыв пары VM");
    string[] a=line.Split(' ');
    if(a[0]=="J1"){iac.Read(a);continue;}
    if(a[0]=="J2"){io.Read(a);continue;}
    if(a[0]=="L5"){
     Data.Need(!header&&a.Length==4&&N(a[1],3)==role&&N(a[2],Count)==slot,"Чужое окно пары");
     w.First=N(a[3],limit+199);header=true;continue;
    }
    if(a[0]=="H"){
     Data.Need(header&&a.Length==7&&slot>=25&&rpm>=40000&&N(a[2],360000)>0,"Неверное событие пары");
     int id=(int)N(a[1],99),addr=(int)N(a[5],65535),raw=(int)N(a[6],255);
     long hit=N(a[3],limit+199);int pc=(int)N(a[4],65535);
     Data.Need(id>0&&ids.Add(id)&&addr>=32768&&hit>=low&&((id==27)==(addr>=0xf11c&&addr<0xf1dc)),"Некорректный адрес F0FC");
     newest=Math.Max(newest,hit);
     int delta=role==3&&slot>=150&&slot<250&&id==27?8:0;
     Data.Need(raw==Math.Min(255,stock[addr-32768]+delta),"Несовпадение калибровки");
     if(id==27){w.Address=addr;w.Raw=raw;w.Pc=pc;w.Last=hit;}
     continue;
    }
    Data.Need(header&&a[0]=="S"&&a.Length==15&&N(a[1],Count)==slot&&N(a[2],limit)==low&&
     N(a[5],6800000)==rpm&&N(a[6],99)==ids.Count,"Перепутаны кадры пары");
    w.End=N(a[3],limit+199);long steps=N(a[4],9007199254740991L);
    Data.Need(w.End>=limit&&newest<w.End&&steps>Steps&&(w.Address<0?w.First==0:w.First>0&&w.First>=low&&w.First<=w.Last&&w.Last<w.End),"Порядок чтения F0FC");
    for(int i=7;i<15;i++)N(a[i],255);
    iac.Confirm(slot,low,w.End);w.Out=io.Confirm(slot,low,w.End);
    End=w.End;Steps=steps;return w;
   }
   throw new InvalidDataException("Слишком много событий в окне пары");
  }
 }
 static string Input(int role,long rpm,ApproxM50 model){
  return role+" "+rpm.ToString(Data.Invariant)+" "+String.Join(" ",model.RawNow().Select(x=>x.ToString(Data.Invariant)));
 }
 static void Advance(ApproxM50 m,double scale){
  m.FuelScale=scale;for(int j=0;j<4;j++)m.Step(.01,null);
 }
 static int? Word(Window w){return w.Out.FuelAccepted>0?(int?)w.Out.LastFuelWord:null;}
 static object Receipt(Window w){
  return new{end=w.End,address=w.Address,raw=w.Raw,pc=w.Pc,first=w.First,last=w.Last,
   count=w.Out.FuelAccepted,word=Word(w),ack=w.Out.LastAckObserved,latch=w.Out.LastBoardLatch};
 }
 internal static double? Ratio(Window a,Window b,int slot){
  if(a.Address<0||a.Address!=b.Address||a.Pc!=b.Pc||a.Raw<=0||b.Raw<=0)return null;
  bool changed=slot>=150&&slot<250;
  if(changed?b.Raw<=a.Raw:b.Raw!=a.Raw)return null;
  if(a.Out.FuelAccepted==0||b.Out.FuelAccepted==0||a.Out.LastFuelWord==0||b.Out.LastFuelWord==0||
     a.Out.LastBoardLatch<=a.Last||b.Out.LastBoardLatch<=b.Last)return null;
  double k=(double)b.Out.LastFuelWord/a.Out.LastFuelWord;
  return k>=.8&&k<=1.2?(double?)k:null;
 }
 static void Off(IStandPipe pipe,int slot,long end){
  pipe.Send("0 0 0 0 0 0 0 0");
  Data.Need(pipe.ReadLine()=="OFF "+slot+" "+end&&pipe.Join()==0,"Нет подтверждения OFF пары");
 }
 internal void Execute(IStandPipe control,IStandPipe trial,byte[] stock,int[] ntc,Func<bool> stop,Action progress){
  Data.Need(control.ProcessId!=trial.ProcessId&&stock.Length==32768,"Требуются две независимые VM");
  var a=new Reader(2);var b=new Reader(3);
  var m=new ApproxM50(ntc);m.ResetStationary(82);m.FuelExperiment=true;m.HoldRpm=3000;m.Load=11;
  int slot=0;double? scale=null;bool cranking=true;
  for(;slot<Count&&!stop();slot++){
   if(m.Rpm>650)cranking=false;
   m.Starter=slot<50&&cranking;
   int pedal=slot<50?0:Math.Min(40,(slot-50)*2);
   m.Set(pedal,20);
   var neutral=m.Fork();Advance(neutral,1);Advance(m,scale??1);
   long rpm=(long)Math.Round(m.Rpm*1000);
   control.Send(Input(2,rpm,m));trial.Send(Input(3,rpm,m));
   var x=a.Read(control,slot,rpm,stock);var y=b.Read(trial,slot,rpm,stock);
   var next=Ratio(x,y,slot);
   var packet=new{slot=slot,pedal=pedal,rpm=m.Rpm,afr=m.Afr,torque=m.Torque,brake=m.BrakeNm,lambdaV=m.O2,
     airflow=m.Airflow,injector=m.Injector,adc=m.RawNow(),cut=m.FuelCut,scale=scale,next=next,
     deltaAfr=m.Afr-neutral.Afr,deltaTorque=m.Torque-neutral.Torque,deltaRpm=m.Rpm-neutral.Rpm,
     control=Receipt(x),trial=Receipt(y)};
   lock(gate){rows.Add(packet);}
   // A missing or unmatched pair never carries the previous command forward.
   scale=next;
   if(slot%100==99)progress();
  }
  Off(control,slot,a.End);Off(trial,slot,b.End);
  lock(gate){Complete=slot==Count;}
 }
}
}
