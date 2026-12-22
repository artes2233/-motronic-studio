using System;
using System.Drawing;
using System.Diagnostics;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace MotronicNative {
internal sealed partial class Studio {
 M50StandWindow newStandWindow;
 ContinuousStand integrated;
 CancellationTokenSource continuousToken;
 Task<bool> integratedWork;
 int lastPedal;
 string integratedOutput;

 VirtualPedal compactPedal;
 readonly StandPedalMotion sharedPedal=new StandPedalMotion();
 readonly Stopwatch pedalClock=Stopwatch.StartNew();
 System.Windows.Forms.Timer pedalAnimation;
 long pedalAt;
 internal StandPedalMotion SharedPedal {get{return sharedPedal;}}
 Label smallStand;
 TableLayoutPanel layoutWithStand;
 System.Windows.Forms.Timer trackerUi;

 internal void ReleaseIntegratedPedal(){sharedPedal.Release(null);}
 internal bool StandRunning {get{return integratedWork!=null&&!integratedWork.IsCompleted;}}
 internal bool StandCsvAvailable {get{return integratedWork!=null&&integratedWork.Status==TaskStatus.RanToCompletion&&integratedWork.Result&&!String.IsNullOrEmpty(integratedOutput)&&File.Exists(Path.Combine(integratedOutput,"live.csv"))&&File.Exists(Path.Combine(integratedOutput,"model.csv"));}}
 internal int StandPedal{get{return lastPedal;}}
 internal void ShowIntegratedStand(int which){
  if(newStandWindow==null||newStandWindow.IsDisposed)newStandWindow=new M50StandWindow(this);
  newStandWindow.ViewIndex(which);
  if(!newStandWindow.Visible)newStandWindow.Show(this);
  newStandWindow.BringToFront();
 }
 internal StandSnapshot ReadIntegrated(){return integrated==null?null:integrated.Snapshot();}
 internal void SetIntegratedPedal(int value){
  Safe(()=>{Data.Need(value>=0&&value<=100,"Педаль 0–100");lastPedal=value;if(integrated!=null)integrated.SetPedal(value);});
 }
 internal void SetIntegratedLoad(int value){if(integrated!=null)Safe(()=>integrated.SetLoad(value));}
 internal void SetIntegratedIntake(int value){if(integrated!=null)Safe(()=>integrated.SetIntake(value));}
 internal void StandStartCrank(){if(StandRunning)Safe(()=>integrated.StartCranking());}
 internal void StandToggleDiagnostic(){if(StandRunning)Safe(()=>{var s=ReadIntegrated();integrated.RequestDiagnostic(s==null||!s.DesiredDiagnostic);if(s!=null&&s.DesiredDiagnostic)ClearLiveTracker();});}
 internal void StandPowerOff(){sharedPedal.Reset();ClearLiveTracker();if(StandRunning)integrated.Stop();UpdateTrack();}
 internal void StartIntegratedStand(bool fast,int temperature){
  Safe(()=>{
   Data.Need(!StandRunning&&(workerTask==null||workerTask.IsCompleted),"Сначала завершите предыдущий виртуальный сеанс");
   StandRuntimeAdmission.Require(root,StudioRuntimeMode.VirtualEngine);
   string asset=Path.Combine(root,"runtime-win");
   string x=Path.Combine(asset,"MotronicStockR3ContinuousWorker.exe");
   Data.Need(Data.ShaText(ContinuousWorkerPin.WindowsSha)&&File.Exists(x),"runtime-win/MotronicStockR3ContinuousWorker.exe: отсутствует, недоступен или не задана контрольная сумма");
   byte[] image=Data.Bounded(x,8000000);
   Data.Need(Data.Sha(image)==ContinuousWorkerPin.WindowsSha,"runtime-win/MotronicStockR3ContinuousWorker.exe: не совпал SHA-256");
   byte[] boot=Data.Bounded(Path.Combine(asset,"stand_zero.boot.csv"),4096);
   Data.Need(Data.Sha(boot)=="416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83","Не совпали начальные условия виртуальной платы");
   var baseline=R3Inputs.Open(root,"demo",false);
   if(isolatedProfile==null){
    if(!qaApproved&&MessageBox.Show(this,"Виртуальный стенд работает в отдельном временном профиле без сети. Создать его? При закрытии окна программы он будет удалён.","Изоляция виртуального стенда",MessageBoxButtons.YesNo,MessageBoxIcon.Question)!=DialogResult.Yes)return;
    isolatedProfile=new R3SandboxProfile();ProfileReceipt=isolatedProfile.Receipt;ProfileCleaned=false;
   }
   if(continuousToken!=null)continuousToken.Dispose();
   continuousToken=new CancellationTokenSource();
   string id=Guid.NewGuid().ToString("N"),data=Path.Combine(Path.GetTempPath(),"MotronicStudio405_Continuous",id),work=Path.Combine(data,"isolated");
   Directory.CreateDirectory(work);
   foreach(var f in new[]{Tuple.Create("7951.bin",baseline.Rom),Tuple.Create("mask.bin",baseline.Mask),Tuple.Create("boot.csv",boot),Tuple.Create("MotronicStockR3Worker.exe",image)})
    using(var o=new FileStream(Path.Combine(work,f.Item1),FileMode.CreateNew,FileAccess.Write))o.Write(f.Item2,0,f.Item2.Length);
   var r=new ContinuousStand(id,baseline.Selectors,baseline.Ntc,fast,true,temperature);
   integrated=r;integratedOutput=data;sharedPedal.Reset();lastPedal=0;mapReads.Clear();
   if(newStandWindow!=null)newStandWindow.PresetApplied();
   string profileName=isolatedProfile.Name;
   var token=continuousToken.Token;
   integratedWork=Task.Factory.StartNew(()=>{
    using(var low=new IsolatedWorker(work,token,profileName,r.FeedNativeError)){
     Data.Need(low.IsolationConfirmed,"Изоляция виртуального ЭБУ не подтверждена");return r.Execute(low,data,token);
    }
   },CancellationToken.None,TaskCreationOptions.LongRunning,TaskScheduler.Default);
   BindSession(id);UpdateTrack();
  });
 }
 internal void SaveContinuousCsv(){
  Safe(()=>{
   Data.Need(StandCsvAvailable,"Нет подтверждённого закрытого виртуального сеанса");
   using(var dialog=new FolderBrowserDialog{Description="Папка для двух CSV подтверждённого сеанса",ShowNewFolderButton=true}){
    if(dialog.ShowDialog(this)!=DialogResult.OK)return;
    string e=Path.Combine(dialog.SelectedPath,"DME31_"+integrated.Id+".csv"),m=Path.Combine(dialog.SelectedPath,"M50_модель_"+integrated.Id+".csv");
    Data.Need(!File.Exists(e)&&!File.Exists(m),"Файлы этого сеанса уже существуют");
    File.Copy(Path.Combine(integratedOutput,"live.csv"),e,false);File.Copy(Path.Combine(integratedOutput,"model.csv"),m,false);
    status.Text="Сохранены два CSV одного виртуального сеанса";
   }
  });
 }
 internal bool StopIntegratedAndWait(){
  if(StandRunning){
   integrated.Stop();
   try{
    if(!integratedWork.Wait(4500)){continuousToken.Cancel();if(!integratedWork.Wait(4500))return false;}
   }catch(AggregateException){if(!integratedWork.IsCompleted)return false;}
  }
  if(newStandWindow!=null&&!newStandWindow.IsDisposed)newStandWindow.InvalidateStand();
  return true;
 }
 Control StandQuickStrip(TableLayoutPanel panel){
  layoutWithStand=panel;
  var b=new FlowLayoutPanel{Dock=DockStyle.Fill,WrapContents=false,Margin=new Padding(0),BackColor=Color.FromArgb(230,239,247)};
  b.Controls.Add(Quiet("Педаль",46));
  compactPedal=new VirtualPedal(sharedPedal,true){Margin=new Padding(2),Height=26};b.Controls.Add(compactPedal);
  b.Controls.Add(Compact("Отпустить",65,ReleaseIntegratedPedal));
  b.Controls.Add(Compact("Двигатель…",86,()=>ShowIntegratedStand(0)));
  var history=new CheckBox{Text="След 1 с",Checked=true,AutoSize=true,Margin=new Padding(7,6,3,0)};history.CheckedChanged+=(o,e)=>{mapReads.History=history.Checked;grid.Invalidate();};b.Controls.Add(history);
  smallStand=Quiet("Трекер: ожидается точное чтение",284);smallStand.AutoEllipsis=true;b.Controls.Add(smallStand);
  grid.Paint+=(o,e)=>PaintMapTracking(e.Graphics);
  trackerUi=new System.Windows.Forms.Timer{Interval=55};
  trackerUi.Tick+=(o,e)=>UpdateTrack();trackerUi.Start();
  sharedPedal.Changed+=SetIntegratedPedal;
  pedalAnimation=new System.Windows.Forms.Timer{Interval=20};
  pedalAt=pedalClock.ElapsedTicks;
  pedalAnimation.Tick+=(o,e)=>{long t=pedalClock.ElapsedTicks;sharedPedal.Advance((t-pedalAt)/(double)Stopwatch.Frequency);pedalAt=t;};
  pedalAnimation.Start();Deactivate+=(o,e)=>compactPedal.Abort();
  FormClosed+=(o,e)=>{trackerUi.Dispose();pedalAnimation.Dispose();sharedPedal.Changed-=SetIntegratedPedal;if(newStandWindow!=null&&!newStandWindow.IsDisposed)newStandWindow.Dispose();};
  return b;
 }

}
internal static class ContinuousWorkerPin {
 // The Windows runtime is pinned at packaging; Linux QA cannot manufacture this proof.
 internal const string WindowsSha="2c5f146bfdd50247e12eab3161b8f6d1131632f6f4124d380d296f17dfa3c372";
}
}

