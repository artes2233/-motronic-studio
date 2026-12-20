using System;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Windows.Forms;

namespace MotronicNative {
internal sealed partial class Studio {
 Frame BuildLogger(){
  var p=new TableLayoutPanel{Dock=DockStyle.Fill,RowCount=4,ColumnCount=1,Margin=new Padding(0)};
  p.RowStyles.Add(new RowStyle(SizeType.Absolute,26));p.RowStyles.Add(new RowStyle(SizeType.Absolute,53));p.RowStyles.Add(new RowStyle(SizeType.Percent,100));p.RowStyles.Add(new RowStyle(SizeType.Absolute,24));
  var src=new Panel{Dock=DockStyle.Fill,Margin=new Padding(0),Padding=new Padding(1,0,0,0)};
  var choose=Compact("Архив…",60,ChooseArchive);choose.Dock=DockStyle.Right;
  var compare=Compact("Линия B…",67,ChooseReference);compare.Dock=DockStyle.Right;
  sourcesButton=choose;comparisonButton=compare;
  runSource.Dock=DockStyle.Fill;runSource.TextAlign=ContentAlignment.MiddleLeft;runSource.AutoEllipsis=true;src.Controls.Add(runSource);src.Controls.Add(compare);src.Controls.Add(choose);p.Controls.Add(src,0,0);
  var rack=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=tiles.Length,RowCount=1,Margin=new Padding(0)};
  foreach(var i in tiles){
   rack.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100f/tiles.Length));
   var tile=new Panel{Dock=DockStyle.Fill,Margin=new Padding(1,2,2,2),BorderStyle=BorderStyle.FixedSingle,BackColor=Color.FromArgb(243,246,249)};
   var name=new Label{Dock=DockStyle.Top,Height=19,Text=Session.Channels[i].Name,TextAlign=ContentAlignment.MiddleCenter,AutoEllipsis=true};
   var val=new Label{Dock=DockStyle.Fill,Text="—",TextAlign=ContentAlignment.TopCenter,Font=new Font("Segoe UI",9f,FontStyle.Bold),AutoEllipsis=true};
   tile.Controls.Add(val);tile.Controls.Add(name);rack.Controls.Add(tile,tileValues.Count,0);tileNames.Add(name);tileValues.Add(val);
  }
  p.Controls.Add(rack,0,1);
  Trend.Margin=new Padding(2);p.Controls.Add(Trend,0,2);
  var footer=new Panel{Dock=DockStyle.Fill,Margin=new Padding(0)};
  export=Compact("CSV…",53,SaveCsv);export.Dock=DockStyle.Right;export.Enabled=false;
  runFoot.Dock=DockStyle.Fill;runFoot.AutoEllipsis=true;runFoot.TextAlign=ContentAlignment.MiddleLeft;footer.Controls.Add(runFoot);footer.Controls.Add(export);p.Controls.Add(footer,0,3);
  logFrame.Body.Controls.Add(p);return logFrame;
 }
 Frame BuildAssist(){
  var layout=new TableLayoutPanel{Dock=DockStyle.Fill,RowCount=6,ColumnCount=1,Margin=new Padding(0)};
  layout.RowStyles.Add(new RowStyle(SizeType.Absolute,24));layout.RowStyles.Add(new RowStyle(SizeType.Absolute,105));
  layout.RowStyles.Add(new RowStyle(SizeType.Absolute,42));layout.RowStyles.Add(new RowStyle(SizeType.Absolute,27));
  layout.RowStyles.Add(new RowStyle(SizeType.Percent,100));layout.RowStyles.Add(new RowStyle(SizeType.Absolute,28));
  var headline=new Label{Dock=DockStyle.Fill,Text="Советник по настройке",Font=new Font(Font,FontStyle.Bold),TextAlign=ContentAlignment.MiddleLeft};
  layout.Controls.Add(headline,0,0);
  var group=new GroupBox{Dock=DockStyle.Fill,Text="Условия надёжной рекомендации",Padding=new Padding(7,11,3,3),Margin=new Padding(0)};
  var rules=new FlowLayoutPanel{Dock=DockStyle.Fill,FlowDirection=FlowDirection.TopDown,WrapContents=false,Margin=new Padding(0)};
  foreach(var txt in new[]{"Однозначный профиль исходного BIN","Карта и телеметрия из одного такта","Достоверная смесь: λ или AFR","Достаточное покрытие ячеек"}){
   var check=new CheckBox{Text=txt,Width=340,Height=18,AutoCheck=false,Margin=new Padding(0,0,0,0),TabStop=false};rules.Controls.Add(check);checks.Add(check);
  }
  group.Controls.Add(rules);layout.Controls.Add(group,0,1);
  var explanation=new Label{Text="Данных для расчёта поправок нет.\nНапряжение зонда не является AFR или λ.",TextAlign=ContentAlignment.MiddleLeft,Dock=DockStyle.Fill,ForeColor=Theme.Muted};
  layout.Controls.Add(explanation,0,2);
  var actions=new FlowLayoutPanel{Dock=DockStyle.Fill,WrapContents=false,Margin=new Padding(0)};
  actions.Controls.Add(Compact("Предложить правку",127,null));actions.Controls.Add(Compact("Применить к ECU",127,null));layout.Controls.Add(actions,0,3);
  var lower=new Label{Text="Диагностические шкалы показаны как ответ программы, не физический замер.",Dock=DockStyle.Fill,ForeColor=Theme.Muted,AutoEllipsis=true,TextAlign=ContentAlignment.MiddleLeft};
  layout.Controls.Add(lower,0,4);
  var b=Compact("Данные виртуального блока…",210,OpenBench);b.Anchor=AnchorStyles.Left;layout.Controls.Add(b,0,5);advicePanel=layout;assistFrame.Body.Controls.Add(layout);assistFrame.Body.Controls.Add(sessionDetails);return assistFrame;
 }
 void ChooseStream(){SourceChangeAllowed();var file=Pick("Подключить растущий локальный файл R3","События R3 (*.jsonl)|*.jsonl");if(file!=null)Attach(file,false);}
 void ChooseArchive(){SourceChangeAllowed();var file=Pick("Открыть сохранённый отчёт R3","События R3 (*.jsonl)|*.jsonl");if(file!=null)Attach(file,true);}
 void ChooseReference(){Data.Need(!unified.Bound,"Для линии B откройте архив R3.");var file=Pick("Открыть другой закрытый сеанс для линии B","События R3 (*.jsonl)|*.jsonl");if(file!=null)AttachReference(file);}
 internal void Attach(string path,bool archive){SourceChangeAllowed();var nextFeed=new Feed(path,archive);LeaveSession();Feed=nextFeed;Reference=null;paused=false;RunUi();}
 internal void AttachReference(string path){
  var probe=new Feed(path,true);
  Data.Need(!probe.Failed&&probe.Session.Closed&&Feed!=null&&Feed.Session.Id.Length>0&&probe.Session.Id!=Feed.Session.Id,"Нужен отдельный корректно закрытый сеанс с другим run_id");
  Reference=probe.Session;RunUi();
 }
 void PollUi(){if(!paused&&Feed!=null){Feed.Poll(false);RunUi();}}
 internal void UpdateOne(){PollUi();}
 void TogglePause(){if(unified.Bound){unified.Toggle();ClearLiveTracker();UpdateTrack();return;}if(Feed==null||Feed.Archive){status.Text="Нет подключённого потока для заморозки.";return;}paused=!paused;RunUi();}
 void Detach(){if(unified.Bound){if(StandRunning){StandPowerOff();UpdateTrack();return;}LeaveSession();}if(HasOwnedSession&&workerTask!=null&&!workerTask.IsCompleted){CancelBench();return;}Feed=null;Reference=null;paused=false;RunUi();}
 internal void RunUi(){
  if(unified.Bound){UpdateTrack();return;}
  var s=Feed==null?null:Feed.Session;
  bool fail=Feed!=null&&(Feed.Failed||s.Failure);
  bool current=Feed!=null&&Feed.Current&&!paused;
  if(Feed==null){runSource.Text="Источник не выбран  ·  Откройте архив или подключите поток";runFoot.Text="● Нет сеанса";runHead.Text="VM DME31 · ожидание данных";mode.Text="Только чтение";}
  else{
   string id=s.Id.Length>0?s.Id.Substring(0,8):"—";
   runSource.Text=(HasOwnedSession?"Новый виртуальный R3 · Windows":Feed.Archive?"Архив R3":"Локальный поток R3")+"   ·   сеанс "+id+(Reference!=null?"   •   B "+Reference.Id.Substring(0,8):"");
   mode.Text=current?"Виртуальный поток":fail?"UNKNOWN · без CSV":s.Closed?"Архив / завершён":"Только чтение";
   if(fail){runFoot.Text="● UNKNOWN  ·  "+(Feed.Error??s.Reason)+"  ·  подтверждённый префикс "+s.Points.Count;runHead.Text="VM DME31 · UNKNOWN";}
   else if(s.Closed){runFoot.Text="● Сеанс завершён  ·  "+s.Points.Count+" кадров  ·  CSV подтверждён";runHead.Text="VM DME31 · сохранённый сеанс";}
   else if(paused){runFoot.Text="● Отображение заморожено  ·  VM не остановлена";runHead.Text="VM DME31 · заморожено";}
   else if(current){runFoot.Text="● Приём VM  ·  "+s.Points.Count+" подтверждённых ответов  ·  не физический ADS";runHead.Text="VM DME31 · приём нового файла";}
   else {runFoot.Text="● Ожидание новых кадров; старые точки не текущие";runHead.Text="VM DME31 · ожидание кадров";}
  }
  runFoot.ForeColor=current?Color.SeaGreen:fail?Color.Maroon:Theme.Muted;
  for(int j=0;j<tiles.Length;j++){
   var p=s==null||fail||(!current&&!s.Closed)?null:s.Points.LastOrDefault(x=>x.Channel==Session.Channels[tiles[j]]);
   tileValues[j].Text=p==null?"—":p.Display+" "+p.Channel.UiUnit;tileValues[j].ForeColor=p==null?Theme.Muted:Theme.Text;
  }
  if(HasOwnedSession&&s!=null){
   if(fail)status.Text="Сеанс "+s.Id+"  ·  UNKNOWN";
   else if(s.Closed)status.Text="Сеанс "+s.Id+"  ·  завершён и подтверждён";
   else if(current&&s.ObservedIdentity!=null)status.Text="Свежий виртуальный 405  ·  DME31 ID "+s.ObservedIdentity+"  ·  только чтение";
  }
  export.Enabled=s!=null&&s.Closed&&!fail;Trend.Primary=s;Trend.Reference=Reference;Trend.Current=current;Trend.Archive=Feed==null||Feed.Archive;Trend.Invalidate();
  BenchButtons();checks[0].Checked=Stock!=null&&Stock.Known;
  UpdateBench();RefreshManual();
 }
 void SaveCsv(){if(unified.Bound){Data.Need(export.Enabled,"Экспорт после подтверждённого завершения сеанса.");SaveContinuousCsv();return;}Data.Need(HasCsv,"Нужен подтверждённый CLOSED и совпавшая SHA CSV");
  string p=SavePath("Сохранить CSV именно этого сеанса","CSV (*.csv)|*.csv","R3_"+Feed.Session.Id+".csv");
  if(p!=null){Feed.Session.Export(p);status.Text="CSV сохранён: "+Feed.Session.Id;}
 }
 void OpenBench(){
  if(bench!=null&&!bench.IsDisposed){bench.Activate();return;}
  bench=new Form{Text="Виртуальный стенд · диагностика 405",Owner=this,Size=new Size(890,485),MinimumSize=new Size(780,410),StartPosition=FormStartPosition.CenterParent,Font=Font,BackColor=Theme.Chrome};
  var p=new TableLayoutPanel{Dock=DockStyle.Fill,RowCount=5,ColumnCount=1,Padding=new Padding(8)};
  p.RowStyles.Add(new RowStyle(SizeType.Absolute,72));p.RowStyles.Add(new RowStyle(SizeType.Absolute,30));p.RowStyles.Add(new RowStyle(SizeType.Absolute,28));p.RowStyles.Add(new RowStyle(SizeType.Percent,100));p.RowStyles.Add(new RowStyle(SizeType.Absolute,45));
  benchInfo=new Label{Dock=DockStyle.Fill,AutoEllipsis=true,TextAlign=ContentAlignment.MiddleLeft};
  p.Controls.Add(benchInfo,0,0);
  var launchBar=new FlowLayoutPanel{Dock=DockStyle.Fill,WrapContents=false};ConfigureBenchRun(launchBar);p.Controls.Add(launchBar,0,1);
  var bar=new FlowLayoutPanel{Dock=DockStyle.Fill,WrapContents=false};
  bar.Controls.Add(Compact("Принять поток…",114,ChooseStream));bar.Controls.Add(Compact("Открыть запись…",116,ChooseArchive));
  bar.Controls.Add(Compact("Экспорт CSV…",96,SaveCsv));bar.Controls.Add(Compact("Коды неисправностей",132,null));bar.Controls.Add(Compact("Тесты выходов",98,null));p.Controls.Add(bar,0,2);
  benchGrid=new DataGridView{Dock=DockStyle.Fill,ReadOnly=true,AllowUserToAddRows=false,AllowUserToDeleteRows=false,RowHeadersVisible=false,AutoSizeColumnsMode=DataGridViewAutoSizeColumnsMode.Fill,BackgroundColor=Color.White};
  foreach(var c in new[]{"Параметр DME31","Представление","RAW","Такт ответа"})benchGrid.Columns.Add(c,c);p.Controls.Add(benchGrid,0,3);
  p.Controls.Add(new Label{Dock=DockStyle.Fill,Text="Меняется заранее выбранный виртуальный сценарий. Диагностика читается из нового штатного расчёта, не из ползунка. Изменения входов во время работы и физическое подключение отсутствуют.",TextAlign=ContentAlignment.MiddleLeft},0,4);
  bench.Controls.Add(p);
  bench.FormClosing+=(a,b)=>{if(!StopAndCleanBench()){b.Cancel=true;MessageBox.Show(this,"Профиль ещё занят или очистка не подтверждена. Попробуйте закрыть окно ещё раз.","Виртуальный стенд");}};
  bench.Show(this);UpdateBench();
 }
 void UpdateBench(){
  if(bench==null||bench.IsDisposed||benchGrid==null)return;
  var s=Feed==null?null:Feed.Session;
  var show=s!=null&&!s.Failure&&(Feed.Current&&!paused||s.Closed);
  benchInfo.Text="Цифровая модель 405, стоковый B25/7951. Не физический ADS и не полный DIS.\n"+runFoot.Text+"\n"+(s==null||s.Id.Length==0?"Идентификатор сеанса ещё не получен.":"run_id: "+s.Id+"  ·  405: "+(s.ObservedIdentity??"ID не записан в этот источник"));
  benchGrid.Rows.Clear();
  foreach(var c in Session.Channels){
   var row=show?s.Points.LastOrDefault(x=>x.Channel==c):null;
   benchGrid.Rows.Add(c.Name,row==null?"—":row.Display+" "+c.UiUnit,row==null?"—":row.Raw.ToString(),row==null?"—":row.Response.ToString());
  }
  benchGrid.Rows.Add("Скорость автомобиля","Отдельный проверенный прогон P22; не этот источник","—","—");
 }
}
}