using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading;

namespace MotronicNative {
internal sealed class R3LocalRun {
 internal const string Runner="WINDOWS_APPCONTAINER_JOB_ONE", TestBackend="FIXED_MODEL_INPUTS_FRESH_STOCK_VM";
 readonly string appRoot, runDir, scenario, profileName;
 readonly bool injectRefusal;
 readonly string id;
 readonly Stopwatch watch=Stopwatch.StartNew();
 readonly Session session=new Session();
 long emitted, lastNs;
 internal const string InteractiveScope="LIVE_APPROX_M50_PEDAL_R3";
 internal readonly ManualM50 Manual;
 internal void RequestManualStop(){if(Manual!=null)Manual.RequestStop();}
 internal string Events{get{return Path.Combine(runDir,"events.jsonl");}}
 internal string Id{get{return id;}}
 internal string Dir{get{return runDir;}}
 internal R3LocalRun(string appRoot,string runDir,string scenario,bool injectRefusal,string profileName){
  this.appRoot=appRoot;this.runDir=runDir;this.scenario=scenario;this.injectRefusal=injectRefusal;this.profileName=profileName;Manual=scenario=="manual"?new ManualM50():null;
  id=Path.GetFileName(runDir);Data.Need(System.Text.RegularExpressions.Regex.IsMatch(id,@"\A[0-9a-f]{32}\z"),"Путь новой уникальной папки должен содержать идентификатор");
  session.Id=id;session.TestRefusal=injectRefusal;
  Data.Need(!Directory.Exists(runDir),"Этот идентификатор уже использован");
  Directory.CreateDirectory(runDir);
  using(var st=new FileStream(Events,FileMode.CreateNew,FileAccess.Write,FileShare.ReadWrite)){}
 }
 internal bool Execute(CancellationToken token){
  int limit=Manual==null?120:ManualM50.MaxSlots;string scope=Manual==null?TestBackend:InteractiveScope;string workerPin=Manual==null?NativeWorkerPin.Sha:NativeWorkerPin.PacedSha;
  bool stopped=false;
  using(var w=new StreamWriter(new FileStream(Events,FileMode.Append,FileAccess.Write,FileShare.ReadWrite),Data.Utf8){AutoFlush=true,NewLine="\n"}){
   Emit(w,"STARTING",new Dictionary<string,object>{{"wake_kind","SYNTHETIC_VIRTUAL_TAPE"},{"rom_sha256",Data.B25},{"mask_sha256",Data.Mask},
    {"prg_sha256",Data.Prg},{"matrix_sha256",Session.Matrix},{"r3_bridge_sha256",Session.Bridge},{"model_host_source_sha256",Session.Model},
    {"scenario",scenario},{"test_refusal",injectRefusal},{"selected_job",Session.Channels[0].Job},{"runner",Runner},
    {"runtime_scope",scope},{"worker_sha256",workerPin},{"input_sha256",R3Inputs.PlanSha},{"declared_slots",limit}});
   IsolatedWorker worker=null;
   var wire=new StringBuilder("model_tick,ecu_byte,client_byte,schedule_delay_ticks\n");
   try{
    token.ThrowIfCancellationRequested();
    var input=R3Inputs.Open(appRoot,Manual==null?scenario:"demo",Manual!=null);
    if(Manual!=null)Manual.Init(input.Ntc);
    var only=Path.Combine(runDir,"work");input.Stage(only);
    worker=new IsolatedWorker(only,token,profileName,Manual==null?null:(Action<string>)Manual.ObserveLine);
    Data.Need(worker.IsolationConfirmed,"Условия изоляции не выполнены; запуск заблокирован");
    var codec=new R3Codec(input.Selectors,input.Ntc,limit);
    long last=-1, close=0;int lines=0;
    while(true){
     token.ThrowIfCancellationRequested();
     string row=worker.ReadLine();
     token.ThrowIfCancellationRequested();
     Data.Need(row!=null&&++lines<=1600,"Рабочий процесс завершился без полного подтверждения");
     var args=row.Split(new[]{' '},StringSplitOptions.RemoveEmptyEntries);
     Data.Need(args.Length==2,"Неверная строка от виртуального блока");
     if(args[0]=="CLOSED"){
      Data.Need(Int64.TryParse(args[1],out close)&&close>last&&close<(Manual==null?265000000:281000000)&&codec.State==5&&(stopped?session.Points.Count>0:session.Points.Count==limit),"Отсутствует подтверждённое штатное закрытие");
      break;
     }
     long t;int b;
     Data.Need(Int64.TryParse(args[0],out t)&&Int32.TryParse(args[1],out b)&&t>last&&t<(Manual==null?265000000:281000000)&&b>=0&&b<=255,"Повреждённый виртуальный кадр или часы");
     t=Int64.Parse(args[0],Data.Invariant);b=Int32.Parse(args[1],Data.Invariant);last=t;
     if(injectRefusal&&codec.Count==20&&codec.WantsTerminator&&b==3) {
      wire.AppendFormat(Data.Invariant,"{0},{1},-1,0\n",t,b);
      throw new InvalidDataException("TEST_MISSING_REPLY_TERMINATOR");
     }
     Point p;int send=codec.ReadByte(t,b,out p);
     long delay=3200;string controls="";bool finish=codec.State==5&&send>=0;
     if(codec.State==4){
      if(Manual!=null)Manual.JoinPending();
      if(p!=null){
       if(Manual!=null){
        Manual.CurrentDiagnostic(p);
        int[] inputs={-1,8,7,3,4,5,-1,6};int col=inputs[(int)(p.Slot%8)];
        if(col>=0)Data.Need(input.Plan[(int)p.Slot][col]==p.Raw,"Штатное чтение не совпало с ожидаемым модельным входом");
       }
       session.Points.Add(p);Emit(w,"POINT",new Dictionary<string,object>{{"point",Row(p)},{"quality",Session.Quality},{"native_worker_alive",true},{"native_identity",codec.Identity}});}
      Data.Need(codec.Count==session.Points.Count,"Счётчики сеанса изменились");
      delay=R3Codec.Target(codec.Count)-t;Data.Need(delay>320000&&delay<=2000000,"Некорректная граница обновления модельного входа");
      if(Manual!=null&&codec.Count<limit&&!Manual.WaitUntilSlot(codec.Count,token))stopped=true;
      if(stopped&&codec.Count==0)throw new InvalidDataException("OPERATOR_INTERRUPTED_BEFORE_STATUS");
      bool end=stopped||codec.Count==limit;
      send=codec.Issue(end?-1:codec.Count%8,stopped);
      if(!end){if(Manual!=null)input.Plan[codec.Count]=Manual.Next(codec.Count);controls=" "+R3Inputs.FormatPlan(input.Plan[codec.Count]);}
     }
     wire.AppendFormat(Data.Invariant,"{0},{1},{2},{3}\n",t,b,send,send<0?0:delay);
     worker.Send(Data.Format(send)+" "+Data.Format(delay)+" "+(finish?"1":"0")+" "+(controls.Length>0?"1":"0")+controls);
    }
    Data.Need(!injectRefusal&&worker.Join()==0,"Ненулевой выход процесса или несостоявшийся отрицательный тест");
    VerifyNative(worker.NativeErrorText,input,close,session.Points.Count);
    if(Manual!=null){Manual.JoinPending();Data.Need(Manual.AcceptedSlots==session.Points.Count,"Не хватает подтверждений входов");Manual.Export(Path.Combine(runDir,"model_inputs.csv"),id,session.Points);}
    PersistLogs(wire,worker.NativeErrorText);
    byte[] csv=session.CsvBytes();string sha=Data.Sha(csv);File.WriteAllBytes(Path.Combine(runDir,"live.csv"),csv);
    WriteReceipt("CLOSED",close,worker.ProcessId,codec.Identity,input.SourceHash,sha,null);
    Emit(w,"CLOSED",new Dictionary<string,object>{{"native_close_tick",close},{"native_exit_code",0},{"csv_rows",session.Points.Count},{"csv_sha256",sha},{"normal_stop",stopped}});
    return true;
   }catch(Exception x){
    string why=token.IsCancellationRequested?"OPERATOR_INTERRUPTED":x.Message;
    if(worker!=null)worker.Stop();
    if(why.Length>350)why=why.Substring(0,350);
    try{
     if(!File.Exists(Path.Combine(runDir,"native-wire.csv")))PersistLogs(wire,worker==null?"":worker.NativeErrorText);
     WriteReceipt("UNKNOWN",null,worker==null?0:worker.ProcessId,null,null,null,why);
    }finally{
     Emit(w,"UNKNOWN",new Dictionary<string,object>{{"reason",why},{"confirmed_prefix",session.Points.Count},{"csv_available",false},{"native_close_tick",null}});
    }
    return false;
   }finally{if(Manual!=null)Manual.End();if(worker!=null)worker.Dispose();}
  }
 }
 void PersistLogs(StringBuilder wire,string native){
  File.WriteAllText(Path.Combine(runDir,"native-wire.csv"),wire.ToString(),Data.Utf8);
  File.WriteAllText(Path.Combine(runDir,"native.log"),native,Data.Utf8);
 }
 void WriteReceipt(string status,long? tick,uint pid,string identity,string basis,string sha,string error){
  var j=Data.Json();
  var h=j.Serialize(new{scope=Manual==null?TestBackend:InteractiveScope,runner=Runner,run_id=id,scenario,status,worker_pid=pid,identity,prefix=session.Points.Count,
   native_close_tick=tick,rom_sha256=Data.B25,mask_sha256=Data.Mask,prg_sha256=Data.Prg,worker_sha256=Manual==null?NativeWorkerPin.Sha:NativeWorkerPin.PacedSha,
   input_sha256=R3Inputs.PlanSha,fixed_input_origin_sha256=basis,csv_sha256=sha,reason=error,
   physical_io=false,dependent_engine_feedback=Manual!=null});
  File.WriteAllText(Path.Combine(runDir,"session.json"),h+"\n",Data.Utf8);
 }
 static Dictionary<string,object> Row(Point p){
  return new Dictionary<string,object>{{"epoch",p.Epoch},{"slot",p.Slot},{"sequence",p.Sequence},{"job",p.Channel.Job},{"request_tick",p.Request},
   {"response_tick",p.Response},{"raw",p.Raw},{"raw_encoding",p.Channel.Encoding},{"diagnostic_display",p.Display},{"diagnostic_unit",p.Channel.Unit}};
 }
 void Emit(StreamWriter w,string kind,Dictionary<string,object> fields){
  var elapsed=(long)(watch.ElapsedTicks*(1e9/Stopwatch.Frequency));lastNs=Math.Max(lastNs,elapsed);
  var record=new Dictionary<string,object>{{"schema",Session.Schema},{"event",kind},{"event_seq",emitted++},{"run_id",id},{"source_kind",Session.Kind},{"clock",Session.Clock},{"host_elapsed_ns",lastNs}};
  foreach(var f in fields)record.Add(f.Key,f.Value);
  w.WriteLine(Data.Json().Serialize(record));
 }
 internal static void VerifyNative(string log,R3Inputs input,long close,int expected=120){
  int applied=0,windows=0,end=0;long prev=-1;
  foreach(string line in log.Split(new[]{'\r','\n'},StringSplitOptions.RemoveEmptyEntries)){
   var f=line.Split(',');
   if(f[0]=="PLANT_APPLIED"){
    Data.Need(f.Length==14&&applied<expected,"PLANT_APPLIED: неверная запись");
    var a=f.Skip(1).Select(x=>Int64.Parse(x,Data.Invariant)).ToArray();var p=input.Plan[applied];
    Data.Need(a[0]==applied&&a[1]==p[1]&&a[2]>=a[1]&&a[2]<=a[1]+128&&a[2]>prev&&a[3]==p[2]&&a[5]==p[9]&&a[6]==0&&a.Skip(7).SequenceEqual(p.Skip(3).Take(6)),"PLANT_APPLIED: виртуальный вход не связан с этим сеансом");
    prev=a[2];applied++;
   }else if(f[0]=="CPU_WINDOW"){
    Data.Need(f.Length==18&&f.Skip(13).All(x=>x=="0"),"Есть сброс или ошибка виртуального ядра");
    windows++;
   }else if(f[0]=="MODEL_END"){
    Data.Need(f.Length==5&&f[1]==Data.Format(expected)&&f[3]=="ROM_UNCHANGED"&&f[4]=="MASK_UNCHANGED","Штатная прошивка или маска не подтверждены");
    end++;
   }else throw new InvalidDataException("Неизвестная нативная запись. Сеанс не принят.");
  }
  Data.Need(applied==expected&&windows==expected+1&&end==1&&close>prev,"Неполная квитанция модели");
 }
}
}