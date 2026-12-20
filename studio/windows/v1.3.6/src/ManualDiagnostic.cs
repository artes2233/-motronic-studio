using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Linq;
using System.Windows.Forms;

namespace MotronicNative {
internal sealed class ManualTrend : Control {
 internal M50ModelSlot[] Inputs=new M50ModelSlot[0];internal Session Feed;
 internal bool[] VisibleSignals=Enumerable.Repeat(true,9).ToArray();
 internal static readonly int[] ORDER={0,4,3,6,7,2,1,5};
 static readonly Color[] Colors={Color.SteelBlue,Color.DarkGoldenrod,Color.SeaGreen,Color.DarkCyan,Color.MediumVioletRed,Color.Indigo,Color.SlateGray,Color.OliveDrab,Color.IndianRed};
 public ManualTrend(){Dock=DockStyle.Fill;BackColor=Color.White;DoubleBuffered=true;}
 protected override void OnPaint(PaintEventArgs e){
  base.OnPaint(e);var g=e.Graphics;g.Clear(BackColor);g.SmoothingMode=SmoothingMode.AntiAlias;
  int shown=VisibleSignals.Count(enabled=>enabled);if(shown==0)return;
  long start=19680000, end=Math.Max(start+2000000,Feed!=null&&Feed.Points.Count>0?Feed.Points.Last().Response:start);
  if(Inputs.Length>0)end=Math.Max(end,Inputs.Last().AppliedTick);
  float x=140,right=Width-35,top=8,bottom=Height-27,step=(bottom-top)/shown;
  if(right<=x+30||step<8)return;
  Func<long,float> X=t=>x+(right-x)*(float)((t-start)/(double)(end-start));
  using(var pen=new Pen(Color.FromArgb(225,231,236))){
   for(int k=0;k<=8;k++){float v=x+(right-x)*k/8;g.DrawLine(pen,v,top,v,bottom);}
   for(int k=0;k<=shown;k++)g.DrawLine(pen,x,top+k*step,right,top+k*step);
  }
  int j=0;
  for(int i=0;i<VisibleSignals.Length;i++){
   if(!VisibleSignals[i])continue;
   float y=top+step*j++;
   string name=i==0?"Педаль применена, %":Session.Channels[ORDER[i-1]].Name+" · "+Session.Channels[ORDER[i-1]].UiUnit;
   using(var b=new SolidBrush(Colors[i]))g.DrawString(name,Font,b,3,y+3);
   if(i==0&&Inputs.Length>0){
    Func<int,float> YY=k=>y+step-5-(step-9)*k/100f;
    using(var p=new Pen(Colors[i],1.8f)){
     for(int n=1;n<Inputs.Length;n++){float b=X(Inputs[n-1].AppliedTick),c=X(Inputs[n].AppliedTick);
      g.DrawLine(p,b,YY(Inputs[n-1].Pedal),c,YY(Inputs[n-1].Pedal));g.DrawLine(p,c,YY(Inputs[n-1].Pedal),c,YY(Inputs[n].Pedal));}
     var z=Inputs.Last();g.DrawEllipse(p,X(z.AppliedTick)-2,YY(z.Pedal)-2,4,4);
    }
   } else if(i>0&&Feed!=null){
    var c=Session.Channels[ORDER[i-1]];
    var current=Feed.Points.Where(z=>z.Channel==c).ToArray();
    if(current.Length==0)continue;
    double lo=(c.UiUnit=="°C"||c==Session.Channels[6])?Math.Min(0,current.Min(z=>z.Value)):0;
    double hi=Math.Max(c==Session.Channels[0]?6800:1,current.Max(z=>z.Value)); 
    var points=current.Select(z=>new PointF(X(z.Response),y+step-5-(step-9)*(float)((z.Value-lo)/Math.Max(.001,hi-lo)))).ToArray();
    using(var p=new Pen(Feed.Failure?Theme.Muted:Colors[i],1.8f)){
     if(points.Length>1)g.DrawLines(p,points);
     foreach(var z in points)g.DrawEllipse(p,z.X-1.5f,z.Y-1.5f,3,3);
    }
   }
  }
  g.DrawString("Модельное время, с; точки DME31 имеют собственные такты",Font,Brushes.DimGray,x,Height-22);
  g.DrawString(((end-start)/8000000d).ToString("0.0",Data.Invariant),Font,Brushes.DimGray,right-22,Height-22);
 }
}
internal sealed partial class Studio {
 Panel manualScreen;
 ManualTrend manualTrend;
 DataGridView manualNow;
 CheckedListBox manualLegend;
 Label manualStatus,pedalText,manualBits;
 TrackBar pedalTravel;
 NumericUpDown intakeValue;
 Button pedalHold,manualStart,manualStop,manualSave,modelSave;
 bool pedalPressed,manualShown;
 internal bool ManualShown{get{return manualShown;}}
 Panel BuildManualDiagnostics(){
  manualScreen=new Panel{Dock=DockStyle.Fill,BackColor=Theme.Chrome,Visible=false,Padding=new Padding(6)};
  var p=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=2,RowCount=1,Margin=new Padding(0)};
  p.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,304));p.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
  var left=new Frame("Виртуальный двигатель M50B25");
  var f=new FlowLayoutPanel{Dock=DockStyle.Fill,FlowDirection=FlowDirection.TopDown,WrapContents=false,AutoScroll=true};
  manualStart=Compact("Запустить M50",135,()=>BeginBench(2,false));
  manualStop=Compact("Остановить / сохранить",170,EndManualFromPanel);
  manualSave=Compact("CSV диагностики…",160,SaveCsv);
  modelSave=Compact("CSV входов и отметок…",169,SaveModelInputs);
  f.Controls.Add(Compact("← В редактор карт",153,()=>ShowManual(false)));f.Controls.Add(manualStart);f.Controls.Add(manualStop);
  pedalText=Quiet("Педаль газа   26 % при удержании",270);
  f.Controls.Add(pedalText);
  pedalTravel=new TrackBar{Minimum=0,Maximum=100,Value=26,TickFrequency=10,SmallChange=1,LargeChange=10,Width=271,Height=34,Margin=new Padding(2)};
  pedalTravel.ValueChanged+=(o,e)=>{pedalText.Text="Педаль газа   "+pedalTravel.Value+" % при удержании";if(pedalPressed)Safe(()=>QueueManual("pedal",pedalTravel.Value));};
  f.Controls.Add(pedalTravel);
  pedalHold=Compact("УДЕРЖИВАТЬ ПЕДАЛЬ  ·  Space",267,null);
  pedalHold.Height=43;pedalHold.BackColor=Color.FromArgb(213,230,244);
  pedalHold.MouseDown+=(o,e)=>{if(e.Button==MouseButtons.Left)Safe(PressManual);};
  pedalHold.MouseUp+=(o,e)=>Safe(ReleaseManual);
  pedalHold.MouseCaptureChanged+=(o,e)=>{if(!pedalHold.Capture)Safe(ReleaseManual);};
  pedalHold.LostFocus+=(o,e)=>Safe(ReleaseManual);
  pedalHold.KeyDown+=(o,e)=>{if(e.KeyCode==Keys.Space){e.SuppressKeyPress=true;Safe(PressManual);}};
  pedalHold.KeyUp+=(o,e)=>{if(e.KeyCode==Keys.Space){e.SuppressKeyPress=true;Safe(ReleaseManual);}};
  f.Controls.Add(pedalHold);
  var temp=new FlowLayoutPanel{Width=277,Height=28,WrapContents=false,Margin=new Padding(0)};
  temp.Controls.Add(Quiet("Впуск модели, °C:",108));
  intakeValue=new NumericUpDown{Minimum=0,Maximum=50,Value=20,Width=58,Margin=new Padding(1,3,2,0)};
  temp.Controls.Add(intakeValue);temp.Controls.Add(Compact("Задать",72,()=>QueueManual("intake",(int)intakeValue.Value)));f.Controls.Add(temp);
  manualStatus=new Label{Width=273,Height=46,AutoEllipsis=true,ForeColor=Theme.Muted};f.Controls.Add(manualStatus);
  manualBits=new Label{Width=273,Height=54,AutoEllipsis=true,Text="Задано ≠ применено ≠ ответ",ForeColor=Theme.Text};f.Controls.Add(manualBits);
  f.Controls.Add(manualSave);f.Controls.Add(modelSave);
  var tip=new Label{Text="Один ограниченный прогон ≈34 с. Стенд виртуальный; физический блок не подключается.",Width=271,Height=39,ForeColor=Theme.Muted};f.Controls.Add(tip);
  left.Body.Controls.Add(f);p.Controls.Add(left,0,0);
  var right=new Frame("Поток данных · штатный виртуальный 405");
  var rows=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=2,RowCount=2};
  rows.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,205));rows.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
  rows.RowStyles.Add(new RowStyle(SizeType.Absolute,226));rows.RowStyles.Add(new RowStyle(SizeType.Percent,100));
  manualLegend=new CheckedListBox{Dock=DockStyle.Fill,CheckOnClick=true,IntegralHeight=false,BackColor=Theme.Surface};
  manualLegend.Items.Add("Педаль · вход модели",true);
  foreach(int k in ManualTrend.ORDER)manualLegend.Items.Add(Session.Channels[k].Name,manualLegend.Items.Count<6);
  manualLegend.ItemCheck+=(o,e)=>{manualTrend.VisibleSignals[e.Index]=e.NewValue==CheckState.Checked;manualTrend.Invalidate();};
  rows.Controls.Add(manualLegend,0,0);
  manualNow=new DataGridView{Dock=DockStyle.Fill,ReadOnly=true,AllowUserToAddRows=false,RowHeadersVisible=false,AutoSizeColumnsMode=DataGridViewAutoSizeColumnsMode.Fill,BackgroundColor=Color.White};
  foreach(var label in new[]{"Параметр","Текущее","Ед.","Модельный такт","Источник"})manualNow.Columns.Add(label,label);
  rows.Controls.Add(manualNow,1,0);
  manualTrend=new ManualTrend();for(int k=0;k<9;k++)manualTrend.VisibleSignals[k]=k<6;
  rows.Controls.Add(manualTrend,0,1);rows.SetColumnSpan(manualTrend,2);
  right.Body.Controls.Add(rows);p.Controls.Add(right,1,0);manualScreen.Controls.Add(p);return manualScreen;
 }
 internal void ShowManual(bool show){
  if(!show&&pedalPressed)Safe(ReleaseManual);
  manualShown=show;overall.Visible=!show;manualScreen.Visible=show;
  if(show){manualScreen.BringToFront();RefreshManual();}
 }
 void PressManual(){if(pedalPressed)return;QueueManual("pedal",pedalTravel.Value);pedalPressed=true;}
 void ReleaseManual(){if(!pedalPressed)return;pedalPressed=false;if(IsManualRunning)QueueManual("pedal",0);}
 internal bool IsLiveOwnManualQa{get{return IsManualRunning&&Feed.Current;}}
 internal void ManualStartQa(){manualStart.PerformClick();}
 internal void PressManualQa(){PressManual();}
 internal void ReleaseManualQa(){ReleaseManual();}
 internal void SetPedalQa(int value){pedalTravel.Value=value;}
 internal void SetIntakeQa(int value){intakeValue.Value=value;QueueManual("intake",value);}
 internal void StopManualQa(){manualStop.PerformClick();}
 bool IsManualRunning{get{return HasOwnedSession&&Owned.Manual!=null&&BenchStatus=="RUNNING"&&Owned.Manual.Active&&!Owned.Manual.StopWanted;}}
 void QueueManual(string key,int value){
  Data.Need(IsManualRunning,"Сначала запустите управляемый виртуальный двигатель");
  Owned.Manual.Queue(key,value);
 }
 void EndManualFromPanel(){
  if(!IsManualRunning)return;
  pedalPressed=false;
  if(Feed.Session.Points.Count==0)CancelBench();else Owned.RequestManualStop();
 }
 void SaveModelInputs(){
  Data.Need(HasOwnedSession&&Owned.Manual!=null&&HasCsv,"Нужен завершённый сеанс ручного стенда");
  var src=Path.Combine(Owned.Dir,"model_inputs.csv");
  Data.Need(File.Exists(src),"Нет подтверждённых отметок применения");
  var p=SavePath("Отметки входов той же сессии","CSV (*.csv)|*.csv","Входы_"+Owned.Id+".csv");
  if(p!=null)File.Copy(src,p,false);
 }
 void RefreshManual(){
  if(!manualShown||manualNow==null)return;
  var m=HasOwnedSession?Owned.Manual:null;var d=m==null?null:Feed.Session;var slot=m==null?null:m.Latest;
  bool active=IsManualRunning,good=d!=null&&!d.Failure&&(Feed.Current||d.Closed);
  pedalHold.Enabled=active;manualStart.Enabled=BenchStatus!="RUNNING";manualStop.Enabled=active;manualSave.Enabled=HasCsv&&m!=null;modelSave.Enabled=manualSave.Enabled&&File.Exists(Path.Combine(Owned.Dir,"model_inputs.csv"));
  manualStatus.Text=d==null?"Нет сеанса":d.Id+"  ·  "+(d.Failure?"UNKNOWN":d.Closed?"Завершён":active?"Свежая виртуальная диагностика":"Ожидание");
  manualBits.Text=slot==null||!good?"Применённый вход ещё не подтверждён.":"Педаль "+slot.Pedal+"% и впуск "+slot.Intake+" °C\nПрименены в модели @ "+slot.AppliedTick+"\nМомент модели "+slot.PredictedTorque.ToString("0.0",Data.Invariant)+" Н·м (оценка)";
  manualNow.Rows.Clear();
  manualNow.Rows.Add("Педаль",slot!=null&&good?slot.Pedal.ToString():"—","%",slot!=null&&good?slot.AppliedTick.ToString():"—","Применённый вход модели");
  foreach(int k in ManualTrend.ORDER){
   var c=Session.Channels[k];var q=good?d.Points.LastOrDefault(z=>z.Channel==c):null;
   manualNow.Rows.Add(c.Name,q==null?"—":q.Display,c.UiUnit,q==null?"—":q.Response.ToString(),"Виртуальный ECU");
  }
  manualTrend.Feed=d;manualTrend.Inputs=m==null?new M50ModelSlot[0]:m.ActualSeries();manualTrend.Invalidate();
 }
}
}