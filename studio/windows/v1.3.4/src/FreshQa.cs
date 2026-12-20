using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Threading;
using System.Windows.Forms;

namespace MotronicNative {
internal static class WinFreshQA {
 static readonly List<string> evidence=new List<string>();
 static bool captured;
 static void Need(bool truth,string msg){if(!truth)throw new InvalidDataException(msg);evidence.Add("PASS | "+msg);}
 static void Step(){Thread.Sleep(88);Application.DoEvents();}
 static void Snap(Studio s,string path){
  using(var b=new Bitmap(s.Width,s.Height)){s.DrawToBitmap(b,new Rectangle(0,0,s.Width,s.Height));b.Save(path,ImageFormat.Png);}
 }
 static bool RunCase(Studio s,int ci,bool negative,bool cancel,string dir){
  if(negative)s.BeginBench(ci,true);else s.BenchClickQa(ci);
  var r=s.Owned;if(r==null)throw new InvalidDataException("Кнопка не запустила новый сеанс");
  string id=r.Id;
  string firstPath=Path.Combine(dir,"Native_R3_Before_Close.png");
  var sw=Stopwatch.StartNew();
  bool seen=false,asked=false;
  while(sw.Elapsed.TotalSeconds<52){
   Step();
   var f=s.Feed;
   if(f!=null&&f.Session.Id==id&&f.Current&&f.Session.Points.Count>=8&&!s.HasCsv&&s.Metric(0)!="—"&&s.Metric(1)!="—"){
    seen=true;
    if(!captured&&!negative&&!cancel&&f.Session.Points.Count>=24){Snap(s,firstPath);captured=true;}
    if(cancel&&!asked){s.BenchStopQa();asked=true;}
   }
   if(s.BenchStatus!="RUNNING"&&f!=null&&(f.Session.Closed||f.Session.Failure)){
    if(!f.Session.Closed&&!negative&&!cancel)throw new InvalidDataException("Windows R3: "+(f.Error??f.Session.Reason)+"; "+r.Dir);
    break;
   }
  }
  Need(s.Feed!=null&&s.Feed.Session.Id==id&&!s.Feed.Archive,"Поток живого процесса имеет собственный run_id "+id);
  Need(seen,"Из нативного процесса RPM и зонд видны до CLOSED");
  if(negative||cancel){
   Need(s.BenchStatus=="UNKNOWN"&&s.Feed.Session.Failure&&!s.HasCsv&&s.Metric(0)=="—"&&s.Metric(1)=="—","Отказ/остановка гасит текущие показания и не даёт CSV");
   Need(!File.Exists(Path.Combine(r.Dir,"live.csv")),"В каталоге отказа не создан CSV");
   Need(s.Feed.Session.Reason==(cancel?"OPERATOR_INTERRUPTED":"TEST_MISSING_REPLY_TERMINATOR"),"Точная причина отказа "+s.Feed.Session.Reason);
   if(negative)Need(s.Feed.Session.Points.Count==20,"Только 20 завершённых кадров до контрольного обрыва");
  }else{
   Need(s.BenchStatus=="CLOSED"&&s.Feed.Session.Closed&&s.HasCsv&&s.Feed.Session.Points.Count==120,"Нативный Windows R3 завершил 120/120 и разрешил экспорт");
   var a=s.Feed.Session;var csv=Path.Combine(r.Dir,"live.csv");
   Need(a.CsvBytes().SequenceEqual(File.ReadAllBytes(csv)),"CSV совпадает с текущим подтверждённым run_id");
   var outCsv=Path.Combine(dir,(ci==0?"demo":"bench")+"_Windows_Export.csv");
   a.Export(outCsv);
   Need(Data.Sha(File.ReadAllBytes(outCsv))==a.CsvHash,"Нативный экспорт побайтно совпал с закрытым CSV");
   var ex=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"verification",(ci==0?"demo":"bench_load_targets")+".linux-expected.json");
   var doc=Data.Obj(Data.Json().DeserializeObject(Data.Utf8.GetString(Data.Bounded(ex,256000))));
   var rows=Data.Arr(doc["values"]);
   Need(rows.Length==120&&a.CloseTick==Data.Long(doc,"native_close_tick"),"Штатное закрытие соответствует независимому Linux-эталону");
   for(int i=0;i<rows.Length;i++){
    var wr=Data.Obj(rows[i]);var b=a.Points[i];
    if(b.Slot!=Data.Long(wr,"slot")||b.Channel.Job!=Data.Str(wr,"job")||b.Raw!=Data.Long(wr,"raw")||b.Response!=Data.Long(wr,"response_tick")||
      b.Display!=Data.Str(wr,"diagnostic_display")||b.Channel.Unit!=Data.Str(wr,"diagnostic_unit"))
     throw new InvalidDataException("Первое несовпадение Windows ↔ Linux: "+i+" "+b.Channel.Job+" Windows "+b.Display+" @"+b.Response+" expected "+Data.Str(wr,"diagnostic_display")+" @"+Data.Long(wr,"response_tick"));
   }
   Need(true,"120/120 Windows и Linux совпали: имя, RAW, шкала и модельный такт ответа");
  }
  string suffix=negative?"REFUSAL":cancel?"CANCEL":ci==0?"DEMO":"BENCH";
  foreach(string n in new[]{"events.jsonl","session.json","native.log","native-wire.csv"}){
   var src=Path.Combine(r.Dir,n);if(File.Exists(src))File.Copy(src,Path.Combine(dir,suffix+"_"+n),false);
  }
  return seen;
 }
 internal static int Run(string root,string dir){
  Directory.CreateDirectory(dir);
  string report=Path.Combine(dir,"Native_R3_Windows_Acceptance.txt");
  try{
   using(var f=new Studio(root)){
    f.Show();f.LoadBin(Path.Combine(root,"data","7951-stock.bin"));f.OpenBenchQa();f.ApproveBenchTest();
     try{
    RunCase(f,0,false,false,dir);var a=f.Feed.Session;var id=a.Id;
    RunCase(f,1,false,false,dir);var b=f.Feed.Session;
    Need(id!=b.Id&&a.Points.Zip(b.Points,(p,q)=>p.Raw!=q.Raw).Count(x=>x)>0,"Два независимых свежих Windows-сеанса: разные run_id и реакция на сценарий");
    Need(captured&&File.Exists(Path.Combine(dir,"Native_R3_Before_Close.png")),"Реальный скриншот окна до закрытия сеанса");
    RunCase(f,0,true,false,dir);
    RunCase(f,1,false,true,dir);
     } finally {
      bool clean=f.StopAndCleanBench();
      if(f.ProfileReceipt!=null&&File.Exists(f.ProfileReceipt))
       File.Copy(f.ProfileReceipt,Path.Combine(dir,"Profile_Lifecycle_Inside_App.txt"),false);
      Need(clean&&f.ProfileCleaned,"Приложение удалило временный профиль; повторный read-only lookup подтвердил отсутствие");
      f.Close();
     }
   }
   File.WriteAllLines(report,new[]{"PASS_WINDOWS_NATIVE_R3_TWO_FRESH_FIXED_SCENARIOS","Exact B25+mask, isolated Job/AppContainer; no physical I/O, no network or install."}.Concat(evidence),Data.Utf8);return 0;
  }catch(Exception ex){
   File.WriteAllLines(report,new[]{"FAIL_OR_BLOCKED_WINDOWS_NATIVE_R3",ex.ToString()}.Concat(evidence),Data.Utf8);return 1;
  }
 }
}
}