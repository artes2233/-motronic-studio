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
 internal long Slot,Start,End,Steps,Received;
 internal int Pedal,Load,Intake;
 internal double Rpm,Ect;
 // A value snapshot at the same model step as Rpm. Never expose the mutable plant.
 internal object Model;
 internal int[] Ram;
 internal BodyHit[] Hits;
 internal bool PreparedAtRest;
 internal IacWindowReceipt Iac;
 internal LogicalIoWindowReceipt LogicalIo;
}
internal sealed class ReadView {
 internal ReadBlock Block;
 internal List<BodyHit> History;
 internal BodyHit[] Last;
 internal long[] Totals;
 internal int[] Rates;
 internal string State;
 internal bool Done;
 internal object MapEvidence;
}
internal sealed class MapMonitor {
#if MOTRONIC_ACTUATOR_RECEIPTS && !SYNTHETIC
 internal FuelTrial Trial;
 internal bool CoupleEngine,GeometricCatch,V3AirFilmProfile,V3Lg1Profile;
 internal int IacHypothesis; // Set only at session creation; 0 retains the baseline plant.
 internal int V3ColdIacPolarity; // Internal opt-in; no user route. 0 leaves every existing profile unchanged.
#endif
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
 internal readonly B25Prestart InitialTemperatures;
 int Pedal,Load=11,Intake=B25Prestart.DefaultIntakeC,Hold;
 volatile bool waitingPrestart;
 internal void SetInputs(int p,int l,int a,int hold){
  Data.Need(p>=0&&p<=100&&l>=0&&l<=60&&a>=0&&a<=50&&(hold==0||hold>=800&&hold<=6400),"Параметр вне диапазона");
#if MOTRONIC_ACTUATOR_RECEIPTS && !SYNTHETIC
  Data.Need(IacHypothesis==0||hold==0,"Опыт РХХ требует свободных оборотов");
#endif
  lock(sync){
   Data.Need(!InitialTemperatures.FrostLab,"Лаборатория мороза: только стартер и OFF");
   Data.Need(!waitingPrestart,"Условия подготовки заморожены до стартера");
   Pedal=p;Load=l;Intake=a;Hold=hold;
  }
 }
 internal volatile bool Crank=true;
 internal void RequestCrank(){
  lock(sync){
   Data.Need(!InitialTemperatures.Requested||!Stop&&!done&&latest!=null&&clock.ElapsedMilliseconds-latest.Received<850,
    "Дождитесь подтверждённого окна подготовки B25");
   Crank=true;
  }
 }
 internal volatile bool Stop;
 readonly VmFailureTape diagnostic=new VmFailureTape(MapClock.NativeHz);
 string requestedStop="none";
 internal void RequestStop(string origin){lock(sync){if(!Stop){requestedStop=origin;Stop=true;}}}
 bool done;
 object terminalEvidence;
 string state="Ожидание виртуального ЭБУ";
 ReadBlock latest;
 internal MapMonitor(Stock s,MapBodyIndex ix,B25Prestart init=null){
  Data.Need(ix.VerifyB25(s),"Нужен проверенный профиль B25");stock=s;index=ix;
  InitialTemperatures=init??B25Prestart.Regular;Intake=InitialTemperatures.IntakeC;
  waitingPrestart=InitialTemperatures.Requested;Crank=!waitingPrestart;
 }
 internal object PrestartView(ReadView v){
  if(!InitialTemperatures.Requested)return null;
  var phase=v.Done?"CLOSED":v.Block==null?(waitingPrestart?"WAITING_FRAME":"STARTER_SELECTED"):(v.Block.PreparedAtRest?"APPLIED_AT_REST":"STARTER_SELECTED");
  return new{source="HOST_MODEL_INPUTS",run=Id,requestedCoolantC=InitialTemperatures.CoolantC,requestedIntakeC=InitialTemperatures.IntakeC,
   preset=InitialTemperatures.FrostLab?"FROST_LAB":"TEMPERATURE_ENTRY",phase=phase,slot=phase=="APPLIED_AT_REST"?(long?)v.Block.Slot:null};
 }
 internal ReadView View(){
  lock(sync){
   bool ok=!done&&!Stop&&latest!=null&&clock.ElapsedMilliseconds-latest.Received<850;
   return new ReadView{Block=ok?latest:null,History=history.Reverse().Take(200).ToList(),
    Last=ok?(BodyHit[])last.Clone():new BodyHit[100],Totals=(long[])totals.Clone(),
    Rates=ok?(int[])rates.Clone():new int[100],Done=done,
    MapEvidence=ok?MapWindow(latest):terminalEvidence,
    State=done?state:Stop?"Выключение":ok?"Сеанс активен":latest==null?state:"Нет свежего кадра"};
  }
 }
 object MapWindow(ReadBlock b){
  return new{schema="studio-v2-map-evidence/v1",nativeHz=MapClock.NativeHz,run=Id,epoch=1,kind="window",
   semantics="last-read-per-map-per-slot",slot=b.Slot,nativeStart=b.Start,nativeEnd=b.End,
   hits=b.Hits.Select(h=>new{map=h.Id,count=h.Count,nativeTick=h.Tick,pc=h.PC,address=h.Address,raw=h.Raw}).ToArray()};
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
   Data.Need(b.Slot==(latest==null?0:latest.Slot+1)&&b.Steps>(latest==null?0:latest.Steps)&&b.Start==(latest==null?0:latest.End)
    &&b.End>=(b.Slot+1)*MapClock.NativeSlotTicks&&b.End<(b.Slot+1)*MapClock.NativeSlotTicks+200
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
 internal void Pump(IsolatedWorker pipe,int[] ntc,CancellationToken token,bool approvedReceipts=false){
#if MOTRONIC_ACTUATOR_RECEIPTS && !SYNTHETIC
  var iac=new IacReceiptReader(approvedReceipts);
  var logicalIo=new LogicalIoReceiptReader(approvedReceipts);
#else
  Data.Need(!approvedReceipts,"Наблюдение выходов VM недоступно для этой сборки");
  var iac=new IacReceiptReader(false);
  var logicalIo=new LogicalIoReceiptReader(false);
#endif
  var model=new ApproxM50(ntc);InitialTemperatures.Apply(model);
  V3ColdIac coldIac=null;
  IacWindowReceipt previousIac=null;
#if MOTRONIC_ACTUATOR_RECEIPTS && !SYNTHETIC
  Data.Need(IacHypothesis==0||approvedReceipts,"Для опыта РХХ требуются подтверждённые окна VM");
  model.IacHypothesis=IacHypothesis;
  Data.Need(!CoupleEngine||approvedReceipts&&IacHypothesis!=0,"Для модели двигателя нужны штатные квитанции VM");
  model.UncalibratedCoupling=CoupleEngine;
  model.GeometricStart=GeometricCatch;
  model.V3Model=V3AirFilmProfile;
  model.V3WithLg1=V3Lg1Profile;
  model.ConfigureV3ThermalExperiment(InitialTemperatures.FrostLab);
  if(V3ColdIacPolarity!=0){
   Data.Need(approvedReceipts&&model.GeometricStart&&model.UncalibratedCoupling&&model.V3Model&&model.V3WithLg1&&IacHypothesis!=0,
    "Холодный РХХ требует опытного V3×LG1 и штатных квитанций");
   coldIac=new V3ColdIac(Id,V3ColdIacPolarity);
  }
#endif
  var coupling=model.UncalibratedCoupling?new EngineCoupling(Id,model.GeometricStart,model.V3Model&&!model.V3WithLg1,model.V3WithLg1):null;
  LogicalIoWindowReceipt previousIo=null;int? previousAngle=null;
  var pace=Stopwatch.StartNew();long startUntil=0,previous=0,offset=0;
  for(long slot=0;;slot++){
   token.ThrowIfCancellationRequested();
   if(Stop){
    pipe.Send("0 0 0 0 0 0 0 0");diagnostic.SentOff();
    Data.Need(iac.NoPending&&logicalIo.NoPending&&pipe.ReadLine()=="OFF "+slot+" "+previous&&pipe.Join()==0,"Нет подтверждения выключения");
    lock(sync){
     terminalEvidence=new{schema="studio-v2-map-evidence/v1",nativeHz=MapClock.NativeHz,run=Id,epoch=1,kind="off",nextSlot=slot,nativeTick=previous};
     End("Питание выключено");
    }
    return;
   }
   if(Crank){Crank=false;if(model.Rpm<500){waitingPrestart=false;startUntil=slot+50;}}
   bool preparedAtRest=waitingPrestart;
   if(model.Rpm>650)startUntil=0;
   model.Starter=slot<startUntil;
   int pedal,load,intake,hold;lock(sync){pedal=Pedal;load=Load;intake=Intake;hold=Hold;}
   // A frost laboratory run never accepts changes of model inputs after admission.
   if(!InitialTemperatures.FrostLab)model.Set(pedal,intake);
   model.Load=load;model.HoldRpm=hold;
   if(coupling!=null)model.CoupledActuation=coupling.Next(Id,slot,previous,previousIo,previousAngle,model.CylinderAirflow,model.Rpm);
   V3ColdIac.Command? coldOpening=coldIac==null?null:coldIac.Next(Id,slot,previous,previousIac,
    !preparedAtRest&&model.LastCoupledStep.CombustionJ>0,model.Starter,model.Rpm,model.Ect,pedal,model.Iacv);
   if(!preparedAtRest)for(int i=0;i<4;i++)model.Step(.01,null,coldOpening);
   long rpm=(long)Math.Round(model.Rpm*1000);
   if(coupling!=null)Data.Need(rpm>=0&&rpm<=6800000,"Модель вышла за рабочий диапазон наблюдателя");
   int[] raw=model.RawNow();
   string input="1 "+rpm.ToString(Data.Invariant)+" "+String.Join(" ",raw.Select(x=>x.ToString(Data.Invariant)));
   pipe.Send(input);diagnostic.Sent(slot,input);
   var hits=new List<BodyHit>();
   while(true){
    string line=pipe.ReadLine();
    Data.Need(line!=null,"Виртуальный процесс завершился без кадра");
    var a=line.Split(' ');
    if(a[0]=="J1"){iac.Read(a);continue;}
    if(a[0]=="J2"){logicalIo.Read(a);continue;}
    if(a[0]=="H"&&hits.Count<99){hits.Add(Decode(a));continue;}
    Data.Need(a.Length==15&&a[0]=="S"&&N(a[1],long.MaxValue)==slot&&N(a[2],long.MaxValue)==previous
     &&N(a[5],6800000)==rpm&&N(a[6],99)==hits.Count,"Повреждён кадр VM");
    var b=new ReadBlock{Slot=slot,Start=previous,End=N(a[3],long.MaxValue),Steps=N(a[4],long.MaxValue),Pedal=pedal,Load=load,Intake=intake,
     Rpm=rpm/1000.0,Ect=model.Ect,PreparedAtRest=preparedAtRest,
     Model=new{holdRpm=model.HoldRpm,brakeNm=model.BrakeNm,mafV=model.MAFv,tpsV=model.TpsV,battery=model.Ubatt,o2=model.O2,afr=model.Afr,
       spark=model.Spark,injector=model.Injector,torque=model.Torque,idle=model.Iacv,dwell=model.Dwell,
#if MOTRONIC_ACTUATOR_RECEIPTS && !SYNTHETIC
       throttleAirGs=model.ThrottleAirflow,iacAirGs=model.IacAirflow,airGs=model.Airflow,mafAdc=raw[0],idleControl=model.IdleControl,iacHypothesis=IacHypothesis,
       v3AirFilm=model.V3View(),
       coupling=model.CoupledActuation==null?null:model.CoupledActuation.Evidence(Id,slot,previous,rpm,raw,model.ManifoldPa/1000,model.GeometricStart?(double?)model.CylinderAirflow:null,
        model.GeometricStart?(double?)model.ModelFuelCapacityGs:null),
       iacAppliedFromSlot=model.IdleControl==V3ColdIac.ActiveLabel&&coldOpening.HasValue?(long?)coldOpening.Value.SourceSlot:
        model.IdleControl=="VM_LOGIC_EXPERIMENT"?(long?)(slot-1):null,
#endif
       fuelCut=model.FuelCut,fan=model.Fan,starter=model.Starter,running=model.Running},
     Ram=a.Skip(7).Select(x=>(int)N(x,255)).ToArray(),Hits=hits.ToArray()};
    b.Iac=iac.Confirm(b.Slot,b.Start,b.End);
    b.LogicalIo=logicalIo.Confirm(b.Slot,b.Start,b.End);
    Publish(b);diagnostic.Confirm(slot,line);
#if MOTRONIC_ACTUATOR_RECEIPTS && !SYNTHETIC
    // Both logical HIGH fractions are taken from one completed, contiguous J1 receipt.
    // Never treat them as electrical winding duty. Window N affects model input N+1.
    if(IacHypothesis!=0&&b.Iac!=null){
     double span=b.Iac.End-b.Iac.Start;
     model.SetIacLogic(b.Iac.Hso2.HighTicks/span,b.Iac.Hso3.HighTicks/span);
    }
#endif
    previousIo=b.LogicalIo;previousIac=b.Iac;previousAngle=b.Ram[3];
    previous=b.End;break;
   }
   if(slot%125==124)pipe.ProgressBudget();
   long wait=offset+(slot+1)*40-pace.ElapsedMilliseconds;
   if(wait>0&&token.WaitHandle.WaitOne((int)Math.Min(wait,40)))token.ThrowIfCancellationRequested();
   if(wait< -250)offset-=wait;
  }
 }
 internal void Run(string root,string profile,CancellationToken token){
  var pins=new string[5];
  Tuple<string,uint?,string> exit=null;
  DateTime? failureUtc=null;
  const string lostFrame="Виртуальный процесс завершился без кадра";
  try{
   var assets=Path.Combine(root,"runtime-win");
   var rom=Data.Bounded(Path.Combine(assets,"7951.bin"),32768);
   var mask=Data.Bounded(Path.Combine(assets,"mask.bin"),8192);
   var profileBytes=Data.Bounded(Path.Combine(assets,"normal_dme31.json"),30000);
   pins[0]=Data.Sha(rom);pins[1]=Data.Sha(mask);pins[4]=Data.Sha(profileBytes);
   Data.Need(pins[0]==Data.B25&&pins[1]==Data.Mask&&pins[4]=="fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60","Несовместимые входные данные B25");
   var meta=Data.Obj(Data.Json().DeserializeObject(Data.Utf8.GetString(profileBytes)));
   var ntc=Data.Arr(meta["ntc"]).Select(Data.Int).ToArray();
   Data.Need(ntc.Length==1024,"Некорректная шкала NTC");
   var exe=Data.Bounded(Path.Combine(assets,"MotronicMapWorker12B25.exe"),8000000);
   var boot=Data.Bounded(Path.Combine(assets,"stand_zero.boot.csv"),4096);
   pins[2]=Data.Sha(exe);pins[3]=Data.Sha(boot);
   Data.Need(pins[2]==MonitorPin.Sha&&pins[3]=="416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83","Проверка сборки наблюдателя не пройдена");
   var work=Path.Combine(Path.GetTempPath(),"MotronicMaps_"+Id);
   Directory.CreateDirectory(work);
   try{
    foreach(var f in new[]{Tuple.Create("7951.bin",rom),Tuple.Create("mask.bin",mask),Tuple.Create("boot.csv",boot),Tuple.Create("MotronicStockR3Worker.exe",exe)})
     using(var o=new FileStream(Path.Combine(work,f.Item1),FileMode.CreateNew,FileAccess.Write))o.Write(f.Item2,0,f.Item2.Length);
    using(var pipe=new IsolatedWorker(work,token,profile)){
     try{
      Data.Need(pipe.IsolationConfirmed,"Не подтверждена изоляция VM");
#if MOTRONIC_ACTUATOR_RECEIPTS && !SYNTHETIC
      if(Trial!=null){
       using(var twin=new IsolatedWorker(work,token,profile)){
        Data.Need(twin.IsolationConfirmed,"Нет изоляции второй VM");
        Trial.Execute(pipe,twin,stock.Bytes,ntc,()=>Stop||token.IsCancellationRequested,()=>{pipe.ProgressBudget();twin.ProgressBudget();});
       }
       End(Trial.Complete?"Парный опыт завершён · OFF × 2":"Парный опыт прерван");
      }else Pump(pipe,ntc,token,true);
#else
      Pump(pipe,ntc,token);
#endif
     }
     catch(Exception failure){
      failureUtc=DateTime.UtcNow;
      try{exit=pipe.SnapshotBeforeCleanup(failure.GetBaseException().Message==lostFrame);}catch(Exception){}
      throw;
     }
    }
   }finally{
    foreach(string f in new[]{"7951.bin","mask.bin","boot.csv","MotronicStockR3Worker.exe"})try{File.Delete(Path.Combine(work,f));}catch(IOException){}catch(UnauthorizedAccessException){}
    try{Directory.Delete(work);}catch(IOException){}catch(UnauthorizedAccessException){}
   }
  }catch(Exception e){
   var cause=e.GetBaseException();
   string message="Сеанс прерван. "+cause.Message;
   string requested;lock(sync)requested=requestedStop;
   if(token.IsCancellationRequested&&requested=="host_close"){End(message);return;}
   var status=exit!=null&&exit.Item2.HasValue?" Код выхода VM: "+exit.Item2.Value.ToString(Data.Invariant)+".":" Код выхода VM недоступен.";
   string kind=cause.Message==lostFrame?"worker_eof":cause.GetType().Name;
   string observed=VmFailureTape.ConfirmedFault(kind,exit);
   if(observed!=null)message+=" "+observed;
   End(message+status+" Сохраняется аварийный журнал…");
   try{diagnostic.QueueSave(Id,pins,failureUtc??DateTime.UtcNow,kind,requested,exit,saved=>End(message+status+
    (saved?" Журнал: %LOCALAPPDATA%\\MotronicStudio2\\VM-Diagnostics\\VM_"+Id+".txt":" Не удалось сохранить аварийный журнал.")));}
   catch(Exception){End(message+status+" Не удалось сохранить аварийный журнал.");}
  }
 }
}
}
