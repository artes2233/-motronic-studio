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
internal static class ManualWindowsQa {
 static readonly List<string> pass=new List<string>();
 static readonly Stopwatch clock=Stopwatch.StartNew();
 static void Need(bool valid,string line){if(!valid)throw new InvalidDataException(line);pass.Add("PASS | "+line);}
 static void Step(){Thread.Sleep(48);Application.DoEvents();}
 static void Wait(Studio f,Func<bool> ok,string reason,int ms){
  var w=Stopwatch.StartNew();
  while(!ok()){
   Step();
   if(f.Feed!=null&&f.Feed.Session.Failure)throw new InvalidDataException("Сеанс отказал раньше: "+(f.Feed.Error??f.Feed.Session.Reason));
   if(w.ElapsedMilliseconds>ms)throw new TimeoutException(reason);
  }
 }
 static void Image(Studio studio,string path){
  using(var im=new Bitmap(studio.Width,studio.Height)){studio.DrawToBitmap(im,new Rectangle(0,0,im.Width,im.Height));im.Save(path,ImageFormat.Png);}
 }
 static void FinishCopy(Studio f,string keep,string tag){
  foreach(string n in new[]{"events.jsonl","live.csv","model_inputs.csv","session.json","native-wire.csv","native.log"}){
   var p=Path.Combine(f.Owned.Dir,n);Data.Need(File.Exists(p),"Нет фактического артефакта: "+n);
   File.Copy(p,Path.Combine(keep,tag+"_"+n),false);
  }
 }
 internal static int Run(string root,string keep){
  Directory.CreateDirectory(keep);
  string report=Path.Combine(keep,"Windows_Manual_Pedal_Acceptance.txt");
  try{
   using(var f=new Studio(root)){
    f.ApproveBenchTest();f.LoadBin(Path.Combine(root,"data","7951-stock.bin"));f.Show();f.ShowManual(true);
    try{
     var wall=Stopwatch.StartNew();f.ManualStartQa();
     Wait(f,()=>f.IsLiveOwnManualQa&&f.Owned.Manual.AcceptedSlots>=22,"Нет первых текущих точек",15000);
     string idA=f.Owned.Id;var aA=f.Feed.Session.Points.Count;
     f.SetPedalQa(26);f.PressManualQa();
     Wait(f,()=>f.Owned.Manual.Latest.Pedal==26&&f.Feed.Session.Points.Any(q=>q.Slot>=24&&q.Channel==Session.Channels[4]&&q.Raw==260)
      &&f.Feed.Session.Points.Any(q=>q.Slot>=26&&q.Channel==Session.Channels[0]&&q.Value>1700),"Не доказан ответ на педаль",12000);
     Need(f.Feed.Session.Id==idA&&f.Feed.Current&&!f.HasCsv,"Применение педали и штатные RPM/ДПДЗ видны до CLOSED в том же run_id");
     Image(f,Path.Combine(keep,"Manual_Pedal_Live_Windows.png"));
     Wait(f,()=>f.Owned.Manual.AcceptedSlots>=55,"Не достигнуто удержание педали",16000);
     f.ReleaseManualQa();
     Wait(f,()=>f.Owned.Manual.Latest.Pedal==0&&f.Feed.Session.Points.Any(q=>q.Slot>=56&&q.Channel==Session.Channels[4]&&q.Raw==0),"Не доказано отпускание",12000);
     Wait(f,()=>f.Owned.Manual.AcceptedSlots>=79,"Нет интервала для впуска",12000);
     f.SetIntakeQa(32);
     Wait(f,()=>f.Owned.Manual.Latest.Intake==32&&f.Feed.Session.Points.Any(q=>q.Slot>=78&&q.Channel==Session.Channels[2]&&q.Value==32),"Не доказан штатный ответ впуска",12000);
     Wait(f,()=>f.Owned.Manual.AcceptedSlots>=99,"Нет безопасного окна возврата впуска",12000);
     f.SetIntakeQa(20);
     Wait(f,()=>f.Owned.Manual.Latest.Intake==20&&f.Feed.Session.Points.Any(q=>q.Slot>=100&&q.Channel==Session.Channels[2]&&q.Value==20)
      &&f.Feed.Session.Points.Any(q=>q.Slot>=82&&q.Channel==Session.Channels[0]&&q.Value<1500),"Не доказан возврат впуска/оборотов",14000);
     f.StopManualQa();
     Wait(f,()=>f.BenchStatus=="CLOSED"&&f.HasCsv,"Кнопка Стоп не завершила штатно",8500);
     wall.Stop();Need(f.Feed.Session.Id==idA&&f.Feed.Session.Points.Count>aA&&f.Feed.Session.Points.Count<127&&wall.Elapsed.TotalSeconds>=19,"Стоп завершил тот же длительный сеанс и сохранил CSV; стена "+wall.Elapsed.TotalSeconds.ToString("0.00",Data.Invariant)+" с");
     FinishCopy(f,keep,"MANUAL");
     f.ManualStartQa();
     Wait(f,()=>f.IsLiveOwnManualQa&&f.Owned.Manual.AcceptedSlots>=8,"Нет независимого контроля",15000);
     string idB=f.Owned.Id;Need(idB!=idA,"Новый контроль, не повтор старой записи");
     Wait(f,()=>f.BenchStatus=="CLOSED"&&f.HasCsv,"Контроль не завершился",45000);
     Need(f.Feed.Session.Points.Count==127&&f.Owned.Manual.ActualSeries().All(m=>m.Pedal==0&&m.Intake==20),"Контроль без команд, 127/127");
     FinishCopy(f,keep,"CONTROL");
    }finally{
     bool ok=f.StopAndCleanBench();
     if(f.ProfileReceipt!=null&&File.Exists(f.ProfileReceipt))File.Copy(f.ProfileReceipt,Path.Combine(keep,"Manual_Profile_Lifecycle.txt"),false);
     Need(ok&&f.ProfileCleaned,"Единственный временный профиль удалён и проверен повторно");
     f.Close();
    }
   }
   File.WriteAllLines(report,new[]{"PASS_WINDOWS_FRESH_TEMPO_M50_PEDAL_AND_STOP","PORTABLE_NATIVE_NO_REAL_ECU; 127 bounded; no physical I/O or WSL."}.Concat(pass),Data.Utf8);return 0;
  }catch(Exception x){File.WriteAllLines(report,new[]{"FAIL_OR_BLOCKED_WINDOWS_MANUAL",x.ToString()}.Concat(pass),Data.Utf8);return 1;}
 }
}
}