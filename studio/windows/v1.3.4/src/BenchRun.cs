using System;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace MotronicNative {
internal sealed partial class Studio {
 ComboBox benchCases;
 Button benchStart,benchStop;
 R3LocalRun owned;
 CancellationTokenSource stopRun;
 Task<bool> workerTask;
 R3SandboxProfile isolatedProfile;
 bool qaApproved;
 internal string ProfileReceipt{get;private set;}
 internal bool ProfileCleaned{get;private set;}
 internal void ApproveBenchTest(){qaApproved=true;}
 internal bool StopAndCleanBench(){
  CancelBench();
  if(workerTask!=null&&!workerTask.IsCompleted){
   try{if(!workerTask.Wait(6500))return false;}catch(AggregateException){if(!workerTask.IsCompleted)return false;}
  }
  if(isolatedProfile!=null){
   ProfileReceipt=isolatedProfile.Receipt;
   if(!isolatedProfile.Cleanup()){status.Text="Удаление временного профиля не подтверждено. Повторите закрытие.";return false;}
   isolatedProfile=null;ProfileCleaned=true;
  }
  return true;
 }
 internal string BenchStatus{get{return workerTask==null?"IDLE":workerTask.IsCompleted?((workerTask.IsFaulted||workerTask.IsCanceled)?"UNKNOWN":workerTask.Result?"CLOSED":"UNKNOWN"):"RUNNING";}}
 bool HasOwnedSession{get{return owned!=null&&Feed!=null&&String.Equals(owned.Events,Feed.Path,StringComparison.OrdinalIgnoreCase);}}
 internal R3LocalRun Owned{get{return owned;}}
 string CurrentTestError{get{return workerTask!=null&&workerTask.IsFaulted?workerTask.Exception.GetBaseException().Message:null;}}
 void ConfigureBenchRun(FlowLayoutPanel bar){
  benchCases=new ComboBox{DropDownStyle=ComboBoxStyle.DropDownList,Width=180,Margin=new Padding(0,2,3,0)};
  benchCases.Items.Add("Прогретый · разгон / впуск");
  benchCases.Items.Add("Ступени модельной нагрузки");
  benchCases.SelectedIndex=0;
  benchStart=Compact("Запустить стенд",110,()=>BeginBench(benchCases.SelectedIndex,false));
  benchStop=Compact("Остановить",85,CancelBench);
  bar.Controls.Add(benchCases);bar.Controls.Add(benchStart);bar.Controls.Add(benchStop);
  benchStart.Enabled=NativeWorkerPin.Available;benchStop.Enabled=false;
 }
 internal void BeginBench(int index,bool refusal){
  Data.Need(NativeWorkerPin.Available,"Нативное ядро Windows не прошло проверку. Старый архив доступен, новый прогон не имитируется.");
  Data.Need(!StandRunning&&(workerTask==null||workerTask.IsCompleted),"Предыдущий сеанс ещё не закончен");
  Data.Need(index==0||index==1||index==2,"Выберите один из двух штатных сценариев");
  if(isolatedProfile==null){
   if(!qaApproved&&MessageBox.Show(this,"Для запуска Windows создаст отдельный временный профиль изоляции без сетевых разрешений. Он будет удалён, когда вы закроете виртуальный стенд. Продолжить?","Разрешение на виртуальный стенд",MessageBoxButtons.YesNo,MessageBoxIcon.Question)!=DialogResult.Yes)return;
   isolatedProfile=new R3SandboxProfile();ProfileReceipt=isolatedProfile.Receipt;ProfileCleaned=false;
  }
  if(stopRun!=null)stopRun.Dispose();
  stopRun=new CancellationTokenSource();
  string outPath=Path.Combine(Path.GetTempPath(),"MotronicStudio405_R3",Guid.NewGuid().ToString("N"));
  var r=new R3LocalRun(root,outPath,index==0?"demo":index==1?"bench_load_targets":"manual",refusal,isolatedProfile.Name);
  owned=r;Attach(r.Events,false);
  var token=stopRun.Token;workerTask=Task.Factory.StartNew(()=>r.Execute(token),CancellationToken.None,TaskCreationOptions.LongRunning,TaskScheduler.Default);
  status.Text="Новый виртуальный сеанс "+r.Id+" · ожидаем идентификацию 405";
  RunUi();
 }
 internal void CancelBench(){
  if(workerTask!=null&&!workerTask.IsCompleted&&stopRun!=null){
   stopRun.Cancel();status.Text="Запрошена остановка виртуального процесса";
  }
 }
 void BenchButtons(){
  if(benchStart==null||benchStart.IsDisposed)return;
  bool busy=workerTask!=null&&!workerTask.IsCompleted;
  benchStart.Enabled=NativeWorkerPin.Available&&!busy;benchStop.Enabled=busy;benchCases.Enabled=!busy;
  if(CurrentTestError!=null&&HasOwnedSession)status.Text="Нативный стенд: "+CurrentTestError;
 }
 internal void OpenBenchQa(){OpenBench();}
 internal void BenchClickQa(int scenario){benchCases.SelectedIndex=scenario;benchStart.PerformClick();}
 internal void BenchStopQa(){benchStop.PerformClick();}
}
}