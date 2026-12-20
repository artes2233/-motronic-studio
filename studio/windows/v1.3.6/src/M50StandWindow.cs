using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Windows.Forms;

namespace MotronicNative {
internal sealed class EngineScope : Control {
 internal StandSnapshot Data;
 internal EngineScope(){DoubleBuffered=true;Dock=DockStyle.Fill;BackColor=Color.FromArgb(15,28,44);}
 protected override void OnPaint(PaintEventArgs e){
  base.OnPaint(e);var g=e.Graphics;g.Clear(BackColor);g.SmoothingMode=SmoothingMode.AntiAlias;var v=Data;
  float top=7,height=Math.Max(24,Height-18)/3f,x=8,right=Width-8;
  using(var p=new Pen(Color.FromArgb(44,59,75))){
   for(int k=0;k<=8;k++)g.DrawLine(p,x+k*(right-x)/8,top,x+k*(right-x)/8,top+height*3);
   for(int k=0;k<=6;k++)g.DrawLine(p,x,top+k*height*.5f,right,top+k*height*.5f);
  }
  var colors=new[]{Color.FromArgb(106,216,201),Color.FromArgb(236,156,89),Color.FromArgb(149,199,244)};
  using(var tx=new SolidBrush(colors[0]))g.DrawString("ДПКВ · фронты модели",Font,tx,x+2,top);
  using(var tx=new SolidBrush(colors[1]))g.DrawString("Катушки · импульсы не наблюдаются",Font,tx,x+2,top+height+3);
  using(var tx=new SolidBrush(colors[2]))g.DrawString("Форсунки · импульсы не наблюдаются",Font,tx,x+2,top+height*2+3);
  if(v==null||v.Failed||v.Stopped||v.Edges==null||v.Edges.Length<2){g.DrawString("Нет наблюдаемых фронтов",Font,Brushes.SlateGray,x+3,top+21);return;}
  long first=v.Edges.First()[0],last=v.Edges.Last()[0];
  if(last<=first||v.ModelTick-last>1200000L){g.DrawString("Нет свежих фронтов",Font,Brushes.SlateGray,x+3,top+21);return;}
  Func<long,float> xx=t=>x+(right-x)*(float)((t-first)/(double)(last-first));
  float hi=top+Math.Min(height*.62f,38),lo=top+height-7;
  if(hi>lo)hi=lo-4;
  using(var p=new Pen(colors[0],1.3f)){
   long[] a=v.Edges[0];
   foreach(var b in v.Edges.Skip(1)){
    float yy=a[1]==0?lo:hi;
    g.DrawLine(p,xx(a[0]),yy,xx(b[0]),yy);
    if(a[1]!=b[1])g.DrawLine(p,xx(b[0]),lo,xx(b[0]),hi);
    a=b;
   }
  }
 }
}

internal sealed class ContinuousTrace : Control {
 internal StandSnapshot Data;
 internal StandReadPoint CursorPoint;
 internal bool[] Channels={true,false,false,true,true,false,true,true};
 internal ContinuousTrace(){DoubleBuffered=true;Dock=DockStyle.Fill;BackColor=Color.White;}
 protected override void OnPaint(PaintEventArgs e){
  base.OnPaint(e);var g=e.Graphics;g.Clear(BackColor);g.SmoothingMode=SmoothingMode.AntiAlias;var v=Data;
  ReviewPlot.Draw(g,Font,Width,Height,v,CursorPoint,Channels);
 }
}
internal static class ReviewPlot {
 static readonly Color[] palette={Color.SteelBlue,Color.DarkGoldenrod,Color.SeaGreen,Color.SteelBlue,Color.Firebrick,Color.Indigo,Color.MediumVioletRed,Color.DarkCyan};

 internal static void Draw(Graphics g,Font Font,int Width,int Height,StandSnapshot v,StandReadPoint cursor,bool[] Channels){
  float x=110,right=Width-20,y=8,stride=(Height-30f)/Math.Max(1,Channels.Count(n=>n));
  long end=v==null?8000000:Math.Max(8000000L,v.Points.Length==0?0L:v.Points.Last().Native.Response);
  using(var p=new Pen(Color.FromArgb(222,229,235)))for(int k=0;k<=6;k++)g.DrawLine(p,x+(right-x)*k/6,y,x+(right-x)*k/6,Height-23);
  if(right<x+6||stride<10)return;
  if(cursor!=null){
   float at=x+(right-x)*(float)(cursor.Native.Response/(double)end);
   using(var p=new Pen(Color.FromArgb(20,78,150),1.5f)){p.DashStyle=DashStyle.Dash;g.DrawLine(p,at,y,at,Height-23);}
  }
  for(int i=0;i<Channels.Length;i++){
   if(!Channels[i])continue;
   var c=Session.Channels[i];
   var samples=v==null?new Point[0]:v.Points.Select(p=>p.Native).Where(p=>p.Channel==c).ToArray();
   using(var tx=new SolidBrush(palette[i]))g.DrawString(c.Name,Font,tx,2,y+2);
   float yy=y;y+=stride;
   if(samples.Length==0)continue;
   double lo=Math.Min(0,samples.Min(a=>a.Value)),hi=Math.Max(1,samples.Max(a=>a.Value));
   if(i==0)hi=Math.Max(hi,1600);
   using(var p=new Pen(v!=null&&v.Valid?palette[i]:Color.SlateGray,1.8f))foreach(var epoch in samples.GroupBy(a=>a.Epoch)){
    PointF? previous=null;
    foreach(var a in epoch){
     float ax=x+(right-x)*(float)(a.Response/(double)end);
     float ay=yy+stride-4-(stride-10)*(float)((a.Value-lo)/Math.Max(.00001,hi-lo));
     if(previous.HasValue)g.DrawLine(p,previous.Value.X,previous.Value.Y,ax,ay);
     if(cursor!=null&&Object.ReferenceEquals(a,cursor.Native))g.FillEllipse(Brushes.DarkBlue,ax-4,ay-4,8,8);
     g.DrawEllipse(p,ax-1.9f,ay-1.9f,3.8f,3.8f);previous=new PointF(ax,ay);
    }
   }
  }
  g.DrawString(Width<550?"Время модели":"Такт ответа ECU · разрывы между эпохами",Font,Brushes.DimGray,x,Height-19);
  g.DrawString((end/8000000d).ToString("0.0")+" с",Font,Brushes.DimGray,right-44,Height-19);
 }
}

internal sealed class M50StandWindow : Form {
 readonly Studio owner;
 readonly VirtualM50BayView bay=new VirtualM50BayView();
 readonly EngineScope scope=new EngineScope();
 readonly StreamReview review=new StreamReview();
 readonly Label reviewStatus=new Label{Dock=DockStyle.Fill,TextAlign=ContentAlignment.MiddleLeft,AutoEllipsis=true,ForeColor=Color.FromArgb(25,68,111)};
 Button hold,back,next,tail,saveView,standView;
 internal ReviewKey SelectedReviewKey {get{return review.LiveMapKey;}}
 internal ReviewKey SelectedReviewBookmark {get{return review.Key;}}
 readonly ContinuousTrace plots=new ContinuousTrace();
 readonly VirtualPedal pedal;
 readonly TrackBar load=new TrackBar{Minimum=0,Maximum=60,Value=11,TickFrequency=10,SmallChange=1,LargeChange=6,AutoSize=false,Height=23,Dock=DockStyle.Top};
 readonly NumericUpDown intake=new NumericUpDown{Minimum=0,Maximum=50,Value=20,Width=55};
 readonly NumericUpDown ect=new NumericUpDown{Minimum=0,Maximum=100,Value=82,Width=55};
 readonly NumericUpDown volume=new NumericUpDown{Minimum=0,Maximum=100,Value=28,Width=48};
 readonly CheckBox fast=new CheckBox{Checked=true,Text="Чаще RPM, ДПДЗ и ДМРВ",AutoSize=true};
 readonly CheckBox enabledAudio=new CheckBox{Checked=false,Text="Синтез звука",AutoSize=true};
 readonly Label status=new Label(),meta=new Label(),pTxt=new Label(),loadTxt=new Label(),tt=new Label(),vv=new Label(),guideStatus=new Label();
 readonly Label[] measuring=Enumerable.Range(0,4).Select(x=>new Label()).ToArray();
 readonly DataGridView current=new DataGridView();
 readonly TabControl pages=new TabControl{Dock=DockStyle.Fill};
 readonly Timer updateTimer=new Timer{Interval=90};
 readonly M50ModelSound sound=new M50ModelSound();
 readonly Button power, connect, starter, save;

 string lastRun=null;
 long lastFrame=-1;
 internal M50StandWindow(Studio s){
  owner=s;pedal=new VirtualPedal(owner.SharedPedal,false){Dock=DockStyle.Top,Height=52};
  Text="Motronic Studio 1.3.6 • Просмотр • Виртуальный двигатель M50B25";Size=new Size(1344,756);MinimumSize=new Size(1000,620);
  AutoScaleMode=AutoScaleMode.None;Font=new Font("Segoe UI",9f);BackColor=Theme.Chrome;StartPosition=FormStartPosition.CenterParent;
  power=Button("Включить зажигание",146,()=>{if(owner.StandRunning)owner.StandPowerOff();else owner.StartIntegratedStand(fast.Checked,(int)ect.Value);});
  connect=Button("Подключить диагностику",164,()=>owner.StandToggleDiagnostic());
  starter=Button("Стартер",69,()=>owner.StandStartCrank());
  save=Button("Сохранить данные…",130,()=>owner.SaveContinuousCsv());
  var layout=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=1,RowCount=4,Padding=new Padding(5),Margin=new Padding(0)};
  layout.RowStyles.Add(new RowStyle(SizeType.Absolute,37));layout.RowStyles.Add(new RowStyle(SizeType.Absolute,26));layout.RowStyles.Add(new RowStyle(SizeType.Percent,100));layout.RowStyles.Add(new RowStyle(SizeType.Absolute,21));
  var bar=Flow();bar.Controls.AddRange(new Control[]{power,connect,starter,Button("Стоп и закрыть",108,owner.StandPowerOff),save,Button("← Карты",71,()=>{Hide();owner.Activate();})});
  layout.Controls.Add(bar,0,0);
  status.Dock=DockStyle.Fill;status.TextAlign=ContentAlignment.MiddleLeft;layout.Controls.Add(status,0,1);
  var engine=new TabPage("Виртуальный двигатель");engine.Controls.Add(BuildBay());
  var flowPage=new TabPage("Поток данных");flowPage.Controls.Add(BuildFlow());
  var guide=new TabPage("Ведомая диагностика");guide.Controls.Add(BuildGuide());
  pages.TabPages.AddRange(new[]{engine,flowPage,guide});layout.Controls.Add(pages,0,2);
  meta.Dock=DockStyle.Fill;meta.AutoEllipsis=true;meta.ForeColor=Theme.Muted;layout.Controls.Add(meta,0,3);Controls.Add(layout);
  Deactivate+=(o,e)=>pedal.Abort();
  load.ValueChanged+=(o,e)=>owner.SetIntegratedLoad(load.Value);
  intake.ValueChanged+=(o,e)=>owner.SetIntegratedIntake((int)intake.Value);
  enabledAudio.CheckedChanged+=(o,e)=>sound.Enabled=enabledAudio.Checked;
  volume.ValueChanged+=(o,e)=>sound.Volume=(float)volume.Value/100f;
  updateTimer.Tick+=(o,e)=>UpdateView();updateTimer.Start();
  FormClosing+=(o,e)=>{if(e.CloseReason==CloseReason.UserClosing){e.Cancel=true;Hide();owner.Activate();}};
  FormClosed+=(o,e)=>{updateTimer.Dispose();sound.Dispose();};
 }
 internal void ViewIndex(int i){pages.SelectedIndex=i;}
 internal void InvalidateStand(){sound.Stop();bay.ClearReadings();Hide();}
 internal void Mirror(int x){pTxt.Text="Запрос педали • "+x+" %";}
 internal void PresetApplied(){owner.SetIntegratedLoad(load.Value);owner.SetIntegratedIntake((int)intake.Value);}
 Control BuildBay(){
  var split=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=2,RowCount=1,Padding=new Padding(5)};
  split.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,67));split.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,33));
  var left=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=1,RowCount=2};
  left.RowStyles.Add(new RowStyle(SizeType.Percent,100));left.RowStyles.Add(new RowStyle(SizeType.Absolute,114));
  var drawing=new Frame("Подкапотное пространство · M50B25");bay.Dock=DockStyle.Fill;drawing.Body.Controls.Add(bay);left.Controls.Add(drawing,0,0);
  var controls=new Frame("Органы управления");var row=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=4,RowCount=1};
  for(int k=0;k<4;k++)row.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,25));
  var g=Group("Педаль газа");pTxt.Dock=DockStyle.Top;pTxt.Height=20;g.Controls.Add(pedal);g.Controls.Add(pTxt);row.Controls.Add(g,0,0);
  g=Group("Трансмиссия");g.Controls.Add(Line("Передача и скорость не моделируются"));row.Controls.Add(g,1,0);
  g=Group("Нагрузка стенда");loadTxt.Dock=DockStyle.Top;loadTxt.Height=20;g.Controls.Add(load);g.Controls.Add(loadTxt);row.Controls.Add(g,2,0);
  g=Group("Виртуальное зажигание");g.Controls.Add(Line("Включение и стартер — выше"));row.Controls.Add(g,3,0);
  controls.Body.Controls.Add(row);left.Controls.Add(controls,0,1);split.Controls.Add(left,0,0);
  var right=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=1,RowCount=2};
  right.RowStyles.Add(new RowStyle(SizeType.Absolute,190));right.RowStyles.Add(new RowStyle(SizeType.Percent,100));
  var env=new Frame("Начальные условия и модель");var list=new FlowLayoutPanel{Dock=DockStyle.Fill,FlowDirection=FlowDirection.TopDown,WrapContents=false};
  list.Controls.Add(CompactRow("Начальная ОЖ, °C",ect));list.Controls.Add(CompactRow("Впуск модели, °C",intake));list.Controls.Add(tt);list.Controls.Add(vv);list.Controls.Add(fast);var aw=Flow();aw.Controls.Add(enabledAudio);aw.Controls.Add(volume);list.Controls.Add(aw);
  env.Body.Controls.Add(list);right.Controls.Add(env,0,0);
  var outp=new Frame("Текущие данные и осциллограф");
  var outBox=new TableLayoutPanel{Dock=DockStyle.Fill,RowCount=2,ColumnCount=1};outBox.RowStyles.Add(new RowStyle(SizeType.Absolute,68));outBox.RowStyles.Add(new RowStyle(SizeType.Percent,100));
  var cells=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=4,RowCount=1,Margin=new Padding(0)};
  for(int k=0;k<4;k++){cells.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,25));var m=measuring[k];m.Dock=DockStyle.Fill;m.BackColor=Color.FromArgb(232,239,244);m.Margin=new Padding(2);m.TextAlign=ContentAlignment.MiddleCenter;cells.Controls.Add(m,k,0);}
  outBox.Controls.Add(cells,0,0);outBox.Controls.Add(scope,0,1);outp.Body.Controls.Add(outBox);right.Controls.Add(outp,0,1);split.Controls.Add(right,1,0);return split;
 }
 Control BuildFlow(){
  var a=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=2,RowCount=2,Padding=new Padding(8)};
  a.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,168));a.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));a.RowStyles.Add(new RowStyle(SizeType.Percent,45));a.RowStyles.Add(new RowStyle(SizeType.Percent,55));
  var select=new CheckedListBox{Dock=DockStyle.Fill,CheckOnClick=true};for(int i=0;i<Session.Channels.Length;i++)select.Items.Add(Session.Channels[i].Name,plots.Channels[i]);
  select.ItemCheck+=(s,e)=>{plots.Channels[e.Index]=e.NewValue==CheckState.Checked;plots.Invalidate();};
  a.Controls.Add(select,0,0);a.SetRowSpan(select,2);
  current.Dock=DockStyle.Fill;current.RowHeadersVisible=false;current.AllowUserToAddRows=false;current.AllowUserToDeleteRows=false;current.ReadOnly=true;current.BackgroundColor=Color.White;
  foreach(var c in new[]{"Канал","На курсоре","Единица","Модельный такт","Опрос / с","Задержка модели"}){int ix=current.Columns.Add("col"+current.Columns.Count,c);current.Columns[ix].AutoSizeMode=DataGridViewAutoSizeColumnMode.Fill;}
  foreach(var c in Session.Channels)current.Rows.Add(c.Name,"—",c.UiUnit,"—","—","—");
  a.Controls.Add(current,1,0);a.Controls.Add(plots,1,1);
  var pane=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=1,RowCount=3,Padding=new Padding(4)};
  pane.RowStyles.Add(new RowStyle(SizeType.Absolute,34));pane.RowStyles.Add(new RowStyle(SizeType.Absolute,23));pane.RowStyles.Add(new RowStyle(SizeType.Percent,100));
  var nav=Flow();
  hold=Button("Пауза просмотра",131,()=>{review.Pause();RefreshReview();});
  back=Button("← Назад",78,()=>{review.Step(-1);RefreshReview();});
  next=Button("Вперёд →",82,()=>{review.Step(1);RefreshReview();});
  tail=Button("К текущему",105,()=>{review.Current();RefreshReview();});
  saveView=Button("Снимок CSV…",118,SaveReview);
  standView=Button("К стенду",86,()=>{review.Return(owner.ReadIntegrated());RefreshReview();});
  nav.Controls.AddRange(new Control[]{hold,back,next,tail,saveView,Button("Открыть CSV…",124,OpenReview),standView});
  pane.Controls.Add(nav,0,0);pane.Controls.Add(reviewStatus,0,1);pane.Controls.Add(a,0,2);
  return pane;
 }
 void RefreshReview(){UpdateReview(owner.ReadIntegrated());plots.Invalidate();}
 void OpenReview(){
  using(var d=new OpenFileDialog{Filter="CSV потока (*.csv)|*.csv",CheckFileExists=true}){
   if(d.ShowDialog(this)!=DialogResult.OK)return;
   try{review.Load(d.FileName,R3Inputs.Open(AppDomain.CurrentDomain.BaseDirectory,"demo",false));RefreshReview();}
   catch(Exception ex){MessageBox.Show(this,"Файл отклонён. Оставлен прежний источник.\n"+ex.Message,"Просмотр CSV");}
  }
 }
 void SaveReview(){
  // Capture the displayed tick before a modal dialog starts pumping timer events.
  var buffer=review.Buffer;var key=review.Key;if(key==null)return;
  using(var d=new SaveFileDialog{Filter="CSV потока (*.csv)|*.csv",FileName="Review_"+key.Run+"_"+key.Tick+".csv",OverwritePrompt=false}){
   if(d.ShowDialog(this)!=DialogResult.OK)return;
   try{ReviewCsv.Write(d.FileName,buffer,key);}
   catch(Exception ex){MessageBox.Show(this,"Выберите новое имя файла.\n"+ex.Message,"Снимок CSV");}
  }
 }
 void UpdateReview(StandSnapshot live){
  review.Update(live);
  var selected=review.Selected;var view=review.View;var buffer=review.Buffer;
  int count=buffer==null?0:buffer.Points.Length;
  back.Enabled=count>0&&review.Index!=0;next.Enabled=review.Index>=0&&review.Index+1<count;
  hold.Enabled=selected!=null&&!review.Paused&&!review.Archive;tail.Enabled=review.Paused;
  tail.Text=review.Archive?"К концу файла":"К текущему";
  saveView.Enabled=review.Key!=null;standView.Enabled=review.Archive;
  string text=review.SourceCaption;
  string point=selected==null?"нет полного текущего ответа":("эпоха "+selected.Native.Epoch+" · такт "+selected.Native.Response+" · "+selected.Native.Channel.Name+" "+Value(selected));
  string feed=review.LiveFeedStatus;
  reviewStatus.Text=text+"   |   "+point+"   |   "+(review.Index<0?"—":(review.Index+1).ToString())+" / "+count+
    (feed.Length>0?"   |   "+feed:"")+
    (review.Archive&&owner.StandRunning&&live!=null?"   |   отдельная запись VM "+live.Count:"");
  for(int i=0;i<Session.Channels.Length;i++){
   var c=Session.Channels[i];var a=review.At(c);var row=current.Rows[i];
   row.Cells[1].Value=a==null?"—":a.Native.Display;
   row.Cells[3].Value=a==null?"—":a.Native.Response.ToString();
   row.Cells[4].Value="—";
   if(selected!=null){
    var epoch=view.Points.Take(review.Index+1).Where(z=>z.Native.Epoch==selected.Native.Epoch&&z.Native.Channel==c).ToArray();
    if(epoch.Length>1)row.Cells[4].Value=((epoch.Length-1)*8000000d/(epoch.Last().Native.Response-epoch.First().Native.Response)).ToString("0.00");
   }
   row.Cells[5].Value=a==null?"—":((a.Native.Response-a.Native.Request)/8000.0).ToString("0.0")+" мс";
   row.DefaultCellStyle.BackColor=a==null?Color.White:Color.FromArgb(221,239,255);
  }
  current.ClearSelection();plots.Data=view;plots.CursorPoint=selected;
 }
 Control BuildGuide(){
  var a=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=2,RowCount=1,Padding=new Padding(8)};
  a.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,205));a.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
  var side=new Frame("Функции этого профиля");var items=new FlowLayoutPanel{Dock=DockStyle.Fill,FlowDirection=FlowDirection.TopDown,WrapContents=false};
  items.Controls.Add(Button("Текущие показатели",163,()=>ViewIndex(1)));items.Controls.Add(Button("Подключить чтение",163,owner.StandToggleDiagnostic));items.Controls.Add(Button("Сохранить отчёт",163,owner.SaveContinuousCsv));items.Controls.Add(Button("Архив ошибок DOT51",163,()=>MotronicArchive.Dot51History.OpenWindow(this)));
  foreach(var q in new[]{"Память неисправностей","Очистка неисправностей","Тесты механизмов","Сброс адаптаций","Кодирование"}){var b=Button(q,163,null);b.Enabled=false;items.Controls.Add(b);}
  side.Body.Controls.Add(items);a.Controls.Add(side,0,0);var content=new Frame("Проверка виртуального 405");guideStatus.Dock=DockStyle.Fill;guideStatus.Padding=new Padding(12);content.Body.Controls.Add(guideStatus);a.Controls.Add(content,1,0);return a;
 }
 void UpdateView(){
  var j=owner.ReadIntegrated();var during=owner.StandRunning;
  power.Text=during?"Снять зажигание":"Включить зажигание";
  pedal.Enabled=during;connect.Enabled=during;connect.Text=j!=null&&j.DesiredDiagnostic?"Отключить диагностику":"Подключить диагностику";starter.Enabled=during;fast.Enabled=!during;ect.Enabled=!during;save.Enabled=owner.StandCsvAvailable;
  status.Text=j==null?"Виртуальное зажигание выключено":"Виртуальный 405  •  "+j.Status;
  var m=j!=null?j.Model:null;
  loadTxt.Text=load.Value+" % · модельная нагрузка";Mirror(owner.StandPedal);
  tt.Text=m==null?"ОЖ модели: —":"ОЖ модели: "+m.Ect.ToString("0.0")+" °C";
  vv.Text=m==null?"Питание модели: —":"Питание модели: "+m.Volt.ToString("0.00")+" В";
  tt.AutoSize=vv.AutoSize=true;
  if(j==null||lastRun!=j.Id||j.Failed||j.Stopped){bay.ClearReadings();sound.Stop();lastFrame=-1;}
  if(j!=null&&m!=null&&m.Slot!=lastFrame&&!j.Failed&&!j.Stopped){
   lastFrame=m.Slot;lastRun=j.Id;
   sound.SetInput(m.Rpm,m.Load/60.0,m.Running,m.Starter);
   bay.SetReading("crank",m.Rpm.ToString("0")+" об/мин · модель","Модель вращения; импульсы отдельно");
   bay.SetReading("throttle",m.Pedal+" % подано","Применённый модельный вход");
  }
  var native=j==null||!j.Valid?new StandReadPoint[0]:j.Points.Where(x=>x.Native.Epoch==j.Epoch&&x.HostNs+3500000000L>j.HostNs).ToArray();
  var live=Enumerable.Range(0,8).Select(i=>native.LastOrDefault(p=>p.Native.Channel==Session.Channels[i])).ToArray();
  bay.SetReading("maf",live[3]==null?null:Value(live[3]),live[3]==null?null:"Штатный ответ виртуального блока");
  bay.SetReading("coolant",live[1]==null?null:Value(live[1]),live[1]==null?null:"Штатный ответ виртуального блока");
  measuring[0].Text="Обороты ECU\n"+Value(live[0]);measuring[1].Text="ДМРВ ECU\n"+Value(live[3]);measuring[2].Text="Впрыск\nне наблюдается";measuring[3].Text="Угол ECU\n"+Value(live[6]);
  UpdateReview(j);
  guideStatus.Text=j==null?"1. Включите виртуальное зажигание.\n2. Подключите штатное чтение.\n3. Сверьте идентификацию и текущие значения.":
   "Профиль: Bosch 405 · B25 / 7951\n\nСостояние: "+j.Status+"\nID DME31: "+(j.Identity??"пока нет подтверждённого ответа")+"\nСеанс модели: "+j.Id+"\nЭпоха диагностики: "+j.Epoch+
   "\n\nМодель и электроника виртуальны. Не штатный физический ADS.\nИстория DOT51 открывается отдельно. Текущий журнал, очистка, тесты выходов и сброс не поддерживаются.";
  meta.Text=j==null?"Сток только для чтения. Физический ЭБУ недоступен.":j.Id+"  |  "+j.Count+" завершённых кадров  |  эпоха "+j.Epoch+"  |  модель "+(j.ModelTick/8000000d).ToString("0.00")+" с  |  стенка "+(j.HostNs/1e9).ToString("0.00")+" с";
  scope.Data=j;
  if(Visible){plots.Invalidate();scope.Invalidate();}
 }
 static string Value(StandReadPoint x){return x==null?"—":x.Native.Display+" "+x.Native.Channel.UiUnit;}
 static FlowLayoutPanel Flow(){return new FlowLayoutPanel{Dock=DockStyle.Fill,WrapContents=false,Margin=new Padding(0)};}
 static Button Button(string name,int wide,Action act){var b=new Button{Text=name,Width=wide,Height=27,Margin=new Padding(2),FlatStyle=FlatStyle.System};if(act!=null)b.Click+=(o,e)=>act();return b;}
 static GroupBox Group(string text){return new GroupBox{Text=text,Dock=DockStyle.Fill,Margin=new Padding(2),Padding=new Padding(3)};}
 static Label Line(string str){return new Label{Text=str,AutoSize=false,Dock=DockStyle.Top,Height=40};}
 static Control CompactRow(string text,Control c){var a=new FlowLayoutPanel{Height=27,Width=360,WrapContents=false,Margin=new Padding(0)};a.Controls.Add(new Label{Text=text,Width=196,TextAlign=ContentAlignment.MiddleLeft});a.Controls.Add(c);return a;}
}
}

