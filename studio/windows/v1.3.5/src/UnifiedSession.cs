using System;
using System.Drawing;
using System.Linq;
using System.Windows.Forms;

namespace MotronicNative {
// Only ContinuousStand supplies the live series. No import path can arm it.
internal sealed class UnifiedSession {
 internal const long MaxAgeNs=3500000000L;
 internal string Run { get; private set; }
 internal bool Bound { get { return Run!=null; } }
 internal bool Held { get; private set; }
 internal StandSnapshot Latest { get; private set; }
 internal StandSnapshot View { get; private set; }
 internal bool Fresh { get { return Latest!=null && !Held; } }
 long lastClock;
 int lastEpoch,lastCount;

 internal void Bind(string id) {
  Run=id; lastClock=-1; lastEpoch=lastCount=0; Reset();
 }
 void Reset(){Latest=View=null;Held=false;}
 internal void Toggle(){
  if(Latest==null)return;
  Held=!Held;if(!Held)View=Latest;
 }
 internal void Accept(StandSnapshot s,bool running){
  if(!running||!Bound||s==null||s.Id!=Run||s.Stopped||s.Failed||!s.Valid||
     !s.DesiredDiagnostic||s.Epoch<1||s.Epoch>3||s.Epoch<lastEpoch||
     s.Count<lastCount||s.HostNs<lastClock||s.Points==null||s.Count!=s.Points.Length||
     s.Count==0||s.Count>381){Reset();return;}
  if(lastEpoch!=s.Epoch)Reset();
  long previous=0,host=-1,wire=0,epoch=0,seq=0;
  for(int i=0;i<s.Count;i++){
   var row=s.Points[i];
   var p=row==null?null:row.Native;
   if(p==null||row.RunId!=Run||p.Slot!=i||p.Epoch<1||p.Epoch>s.Epoch||
      (p.Epoch==epoch?p.Sequence!=seq+2:p.Epoch!=epoch+1||p.Sequence!=3)||
      p.Sequence>255||p.Request<=previous||p.Response<=p.Request||
      p.Response>ContinuousStand.ModelCap||row.WireLine<=wire||
      row.HostNs<0||row.HostNs<host||row.HostNs>s.HostNs||
      !Session.Channels.Contains(p.Channel)||String.IsNullOrEmpty(p.Display)){
    Reset();return;
   }
   epoch=p.Epoch;seq=p.Sequence;previous=p.Response;wire=row.WireLine;host=row.HostNs;
  }
  if(epoch!=s.Epoch||s.HostNs-host>=MaxAgeNs){Reset();return;}
  lastEpoch=s.Epoch;lastCount=s.Count;lastClock=s.HostNs;
  Latest=s;if(!Held)View=s;
 }
 internal StandReadPoint Reading(int channel){
  var s=View;
  return s==null?null:s.Points.LastOrDefault(x=>x.Native.Epoch==s.Epoch&&
   x.Native.Channel==Session.Channels[channel]&&s.HostNs-x.HostNs<MaxAgeNs);
 }
}

internal sealed partial class Studio {
 readonly UnifiedSession unified=new UnifiedSession();
 readonly ToolTip signalTips=new ToolTip();
 ToolStripButton ignitionButton,crankButton,diagnosticsButton;
 Button sourcesButton,comparisonButton;
 Control advicePanel;
 static readonly string[] ShortSignals={"об/мин","Зонд, В","ДМРВ, В","ОЖ, °C","ДПДЗ, В","Угол, °"};
 void DashboardLayout(bool active){
  advicePanel.Visible=!active;
  sourcesButton.Visible=comparisonButton.Visible=!active;
  sessionDetails.Visible=active;
  for(int i=0;i<tiles.Length;i++)
   tileNames[i].Text=active?ShortSignals[i]:Session.Channels[tiles[i]].Name;
  AdjustPanes();
 }
 readonly Label sessionDetails=new Label{Dock=DockStyle.Fill,Padding=new Padding(8,7,3,3),
  TextAlign=ContentAlignment.TopLeft,Visible=false,BackColor=Color.FromArgb(242,247,251),
  ForeColor=Color.FromArgb(27,59,88),AutoEllipsis=true};

 void BuildSessionTools(ToolStrip bar){
  ignitionButton=ToolIcon("Пуск VM","play",Color.SeaGreen,QuickPower);
  crankButton=ToolIcon("Стартер","chip",Color.SteelBlue,StandStartCrank);
  diagnosticsButton=ToolIcon("DME31","curve",Color.SteelBlue,StandToggleDiagnostic);
  crankButton.Enabled=diagnosticsButton.Enabled=false;
  ignitionButton.ToolTipText="Питание виртуального B25, диагностика и карта F0FC. Затем нажмите Стартер.";
  diagnosticsButton.ToolTipText="Подключить или отключить диагностику виртуального 405";
  bar.Items.AddRange(new ToolStripItem[]{ignitionButton,crankButton,diagnosticsButton});
  FormClosed+=(o,e)=>signalTips.Dispose();
 }
 void QuickPower(){
  if(StandRunning){StandPowerOff();UpdateTrack();return;}
  Data.Need(Stock!=null&&Stock.Hash==Data.B25&&trackerStockMatch,"Для запуска откройте штатный B25 из data/7951-stock.bin.");
  StartIntegratedStand(true,82);
  if(!StandRunning)return;
  integrated.RequestDiagnostic(true);
  FocusSession();
  status.Text="Виртуальное зажигание включено. Нажмите «Стартер».";
 }
 void FocusSession(){
  Data.Need(integrated!=null,"Сначала запустите виртуальный стенд.");
  Data.Need(Stock!=null&&Stock.Hash==Data.B25&&trackerStockMatch,"Для F0FC нужен точный профиль B25.");
  BindSession(integrated.Id);
  search.Clear();onlyNamed.Checked=false;SetMode("grid");SelectMap("F0FC");UpdateTrack();
 }
 void BindSession(string id){
  Feed=null;Reference=null;paused=false;
  trackerSelection=MapTrackSource.LiveVirtual;archiveLookup=0;ClearLiveTracker();
  unified.Bind(id);Trend.StandMode=true;Trend.Reference=Trend.Primary=null;
  comparisonButton.Enabled=sourcesButton.Enabled=false;
  DashboardLayout(true);sessionDetails.BringToFront();
  assistFrame.Title.Text="Один виртуальный сеанс  ·  B25";
  logFrame.Title.Text="DME31  ·  обороты и дроссель";
  UpdateBench();RefreshManual();
 }
 void LeaveSession(){
  if(!unified.Bound)return;
  unified.Bind(null);ClearLiveTracker();Trend.StandMode=false;Trend.Stand=null;
  comparisonButton.Enabled=sourcesButton.Enabled=true;
  DashboardLayout(false);
  assistFrame.Title.Text="Оценка данных и условия коррекции";
  logFrame.Title.Text="Каналы сеанса и сравнение A/B";
  foreach(var label in tileValues)signalTips.SetToolTip(label,null);
 }
 void SourceChangeAllowed(){
  Data.Need(!StandRunning,"Сначала остановите виртуальный сеанс кнопкой «Стоп VM». Затем откройте другой источник.");
 }
 void SessionTick(StandSnapshot s,bool running){
  ignitionButton.Enabled=running||workerTask==null||workerTask.IsCompleted;
  ignitionButton.Text=running?"Стоп VM":"Пуск VM";
  crankButton.Enabled=diagnosticsButton.Enabled=running;
  diagnosticsButton.Checked=running&&s!=null&&s.DesiredDiagnostic;
  if(!unified.Bound)return;
  if(Stock==null||Stock.Hash!=Data.B25||!trackerStockMatch)s=null;
  unified.Accept(s,running);
 }
 void PaintSession(StandSnapshot s,bool running){
  if(!unified.Bound)return;
  bool same=s!=null&&s.Id==unified.Run;
  bool ok=same&&Stock!=null&&Stock.Hash==Data.B25&&trackerStockMatch;
  bool fault=!ok||s.Failed||(!running&&!StandCsvAvailable);
  var v=unified.View;
  string state=!ok?"Проверьте профиль B25":fault?"Разрыв · нет текущих данных":
   !running?"Сеанс закрыт":unified.Held?"Пауза просмотра":unified.Fresh?"Приём DME31":
   !s.DesiredDiagnostic?"Включите DME31":s.Valid?"Нет свежего ответа":s.Status;
  if(!running&&same&&StandCsvAvailable&&s.Stopped)state="Сеанс закрыт · CSV готов";
  runHead.Text="VM · "+state;mode.Text="B25 · только чтение";
  runSource.Text="Виртуальный 405  ·  "+unified.Run.Substring(0,8)+(ok?"  ·  эпоха "+s.Epoch:"");
  runFoot.Text=state+(ok?"  ·  "+s.Count+" ответов":"");
  runFoot.ForeColor=fault?Color.Maroon:unified.Fresh?Color.SeaGreen:Theme.Muted;
  for(int j=0;j<tiles.Length;j++){
   var row=unified.Reading(tiles[j]);var label=tileValues[j];
   label.Text=row==null?"—":row.Native.Value.ToString("0.###",Data.Invariant);
   label.ForeColor=unified.Held?Color.DarkGoldenrod:row==null?Theme.Muted:Theme.Text;
   signalTips.SetToolTip(label,row==null?null:row.Native.Display+" "+row.Native.Channel.UiUnit+" · RAW "+row.Native.Raw+" · такт ответа "+row.Native.Response);
  }
  Trend.Stand=v;Trend.Current=unified.Fresh;Trend.Archive=false;Trend.Invalidate();
  export.Enabled=ok&&StandCsvAvailable&&!fault;
  string inputs="Модель  ·  нет подтверждения входов";
  if(v!=null&&v.Model!=null)inputs="Педаль "+v.Model.Pedal+" %   •   Нагрузка "+v.Model.Load+" %\nМодель   "+v.Model.Iat+" °C   ·   такт "+v.Model.ModelTick;
  var hit=unified.Fresh?mapReads.Visible(ActiveMapKey(s),s.HostNs):null;
  string map=hit==null?"F0FC  ·  нет свежего чтения":"F0FC  ·  0x"+hit.Primary.Native.Address.ToString("X4")+"  ·  RAW "+hit.Primary.Native.Raw+"\nТакт ячейки  "+hit.Primary.Native.Tick;
  string point="DME31  ·  —";
  if(v!=null){
   var p=v.Points.Last().Native;
   point=p.Channel.Name+"   "+p.Value.ToString("0.###",Data.Invariant)+" "+p.Channel.UiUnit+"\nТакт ответа  "+p.Response;
  }
  if(!running||!ok||s.Failed)status.Text=state;
  else status.Text="Виртуальный стенд  •  "+unified.Run+"  •  "+state;
  sessionDetails.Text=state+"\n"+(unified.Held?"История · запись продолжается\n":"")+"\n"+inputs+"\n\n"+point+"\n\n"+map+
   "\n\nУ ответа и карты свои такты.";
 }
}
}
