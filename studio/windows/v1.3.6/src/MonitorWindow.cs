using System;
using System.Drawing;
using System.Linq;
using System.IO;
using System.Windows.Forms;
using System.Threading;
using System.Threading.Tasks;

namespace MotronicNative {
internal sealed partial class Studio {
 void OpenMonitor(){
  Data.Need(!StandRunning&&(workerTask==null||workerTask.IsCompleted),"Завершите предыдущий сеанс");
  StandRuntimeAdmission.Require(root,StudioRuntimeMode.MapsVm,Stock==null);
  Data.Need(mapReadIndex!=null,"data/tracker/body-index.csv: индекс карт отсутствует или не совпал с выпуском");
  Data.Need(Stock!=null&&mapReadIndex.VerifyB25(Stock),"Карты VM: откройте точный B25 (data/7951-stock.bin)");
  if(isolatedProfile==null){
   if(MessageBox.Show(this,"Создать временный профиль Windows без сети для виртуального 405? При выходе из Studio профиль будет удалён.","Виртуальный стенд B25",MessageBoxButtons.YesNo,MessageBoxIcon.Question)!=DialogResult.Yes)return;
   isolatedProfile=new R3SandboxProfile();ProfileReceipt=isolatedProfile.Receipt;ProfileCleaned=false;
  }
  using(var w=new MonitorWindow(Stock,mapReadIndex,root,isolatedProfile.Name))w.ShowDialog(this);
 }
}
internal sealed class CellCanvas : Control {
 internal Map Table;
 internal BodyHit Hit;
 internal CellCanvas(){DoubleBuffered=true;BackColor=Color.White;Dock=DockStyle.Fill;}
 protected override void OnPaint(PaintEventArgs e){
  base.OnPaint(e);var m=Table;if(m==null)return;
  int w=(Width-10)/(m.Cols+1),h=Math.Min(42,(Height-10)/(m.Rows+1));
  if(w<2||h<2)return;
  using(var f=new Font("Segoe UI",Math.Max(6,Math.Min(13,Math.Min(w/3,h-4))),FontStyle.Regular,GraphicsUnit.Pixel))
  for(int r=-1;r<m.Rows;r++)for(int c=-1;c<m.Cols;c++){
   var rect=new Rectangle(5+(c+1)*w,5+(r+1)*h,w-1,h-1);
   bool head=r<0||c<0,lit=Hit!=null&&Hit.Row==r&&Hit.Col==c;
   int v=head?0:m.Expected[r*m.Cols+c];
   string s=r<0?(c<0?"RAW":m.X.Points[c].ToString()):c<0?(m.Y==null?"—":m.Y.Points[r].ToString()):v.ToString();
   Color bg=head?Color.FromArgb(222,231,240):lit?Color.FromArgb(255,183,58):Color.FromArgb(242-v/3,249-v/9,250-v/12);
   using(var b=new SolidBrush(bg))e.Graphics.FillRectangle(b,rect);
   TextRenderer.DrawText(e.Graphics,s,f,rect,Color.FromArgb(19,48,68),TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter|TextFormatFlags.NoPadding|TextFormatFlags.SingleLine);
  }
 }
}
internal sealed class MonitorWindow : Form {
 readonly Stock stock;readonly MapBodyIndex index;readonly string root,profile;
 internal MapMonitor Session;
 Task work;CancellationTokenSource cancel;
 readonly System.Windows.Forms.Timer timer=new System.Windows.Forms.Timer{Interval=160};
 readonly ListView maps=new ListView{View=System.Windows.Forms.View.Details,Dock=DockStyle.Fill,FullRowSelect=true,HideSelection=false,MultiSelect=false,HeaderStyle=ColumnHeaderStyle.Nonclickable};
 readonly ListBox log=new ListBox{Dock=DockStyle.Fill,IntegralHeight=false,Font=new Font("Consolas",10)};
 readonly Label summary=Band(),ram=Band(),caption=Band(),detail=Band(),footer=Band();
 readonly Label historyLabel=Band();
 readonly CellCanvas canvas=new CellCanvas();
 readonly Button power=new Button{Text="Зажигание ВКЛ",Width=148,Height=32},starter=new Button{Text="Стартер",Width=86,Height=32};
 readonly CheckBox follow=new CheckBox{Text="Автовыбор",AutoSize=true,Checked=true,Margin=new Padding(10,9,0,0)},active=new CheckBox{Text="Только активные",AutoSize=true,Checked=true,Margin=new Padding(12,9,0,0)};
 readonly NumericUpDown pedal=Dial(100,0),load=Dial(60,11),air=Dial(50,20);
 int chosen=27;long lastSwitch=-1;
 internal int Chosen {get{return chosen;}}
 internal BodyHit CursorHit {get{return canvas.Hit;}}
 static Label Band(){return new Label{Dock=DockStyle.Fill,TextAlign=ContentAlignment.MiddleLeft,Padding=new Padding(9,0,4,0),AutoEllipsis=true,BackColor=Color.FromArgb(234,241,247),ForeColor=Color.FromArgb(22,53,80)};}
 static NumericUpDown Dial(int max,int value){return new NumericUpDown{Width=60,Maximum=max,Value=value,Margin=new Padding(3,6,4,0)};}
 static Label TagText(string s){return new Label{Text=s,AutoSize=true,Margin=new Padding(10,9,1,0)};}
 static TableLayoutPanel Stack(params int[] heights){
  var t=new TableLayoutPanel{ColumnCount=1,RowCount=heights.Length,Dock=DockStyle.Fill,Margin=new Padding(0)};
  t.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
  foreach(int h in heights)t.RowStyles.Add(h==0?new RowStyle(SizeType.Percent,100):new RowStyle(SizeType.Absolute,h));
  return t;
 }
 internal MonitorWindow(Stock s,MapBodyIndex ix,string path,string name){
  stock=s;index=ix;root=path;profile=name;
  Text="Карты VM   •   Motronic 405   /   M50B25   •   1.3.6";
  Size=new Size(1240,744);MinimumSize=new Size(1040,635);StartPosition=FormStartPosition.CenterParent;
  Font=new Font("Segoe UI",9.5f);BackColor=Color.White;Padding=new Padding(7);
  var main=Stack(42,39,38,0,32);Controls.Add(main);
  var bar=new FlowLayoutPanel{Dock=DockStyle.Fill,WrapContents=false,Margin=new Padding(0)};
  bar.Controls.AddRange(new Control[]{power,starter,TagText("Газ, %"),pedal,TagText("Нагрузка, %"),load,TagText("Впуск, °C"),air,follow,active});
  main.Controls.Add(bar,0,0);main.Controls.Add(summary,0,1);main.Controls.Add(ram,0,2);
  summary.BackColor=Color.FromArgb(18,51,75);summary.ForeColor=Color.White;summary.Font=new Font("Segoe UI",10,FontStyle.Bold);
  var body=new TableLayoutPanel{ColumnCount=2,RowCount=1,Dock=DockStyle.Fill,Margin=new Padding(0)};
  body.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,36));body.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,64));
  body.RowStyles.Add(new RowStyle(SizeType.Percent,100));main.Controls.Add(body,0,3);
  var left=Stack(32,0);var right=Stack(32,0,35,30,124);
  body.Controls.Add(left,0,0);body.Controls.Add(right,1,0);
  var head=Band();head.Text="Чтения за последнюю секунду модели";left.Controls.Add(head,0,0);
  foreach(var h in new[]{"Карта","Байт/с","Всего","Ячейка","RAW"})maps.Columns.Add(h,70);
  maps.Resize+=(o,e)=>{int w=Math.Max(57,(maps.ClientSize.Width-24)/5);foreach(ColumnHeader c in maps.Columns)c.Width=w;};
  left.Controls.Add(maps,0,1);maps.Click+=(o,e)=>{if(maps.SelectedItems.Count>0)Pin((int)maps.SelectedItems[0].Tag);};
  right.Controls.Add(caption,0,0);right.Controls.Add(canvas,0,1);right.Controls.Add(detail,0,2);
  var hlog=historyLabel;hlog.Text="История  ·  до 200 записей  /  последняя ячейка каждой карты за 40 мс";
  right.Controls.Add(hlog,0,3);right.Controls.Add(log,0,4);
  main.Controls.Add(footer,0,4);
  power.Click+=(o,e)=>{if(work!=null&&!work.IsCompleted){Session.Stop=true;Render();}else BeginRun();};
  starter.Click+=(o,e)=>{if(Session!=null)Session.Crank=true;};
  pedal.ValueChanged+=(o,e)=>ApplyInputs();load.ValueChanged+=(o,e)=>ApplyInputs();air.ValueChanged+=(o,e)=>ApplyInputs();
  timer.Tick+=(o,e)=>Render();FormClosing+=(o,e)=>Finish();
  FormClosed+=(o,e)=>timer.Dispose();
  if(profile!=null)Shown+=(o,e)=>{BeginRun();timer.Start();};
 }
 void ApplyInputs(){if(Session!=null){Session.UiPedal((int)pedal.Value);Session.Load=(int)load.Value;Session.Intake=(int)air.Value;}}
 void BeginRun(){
  if(cancel!=null)cancel.Dispose();cancel=new CancellationTokenSource();
  var token=cancel.Token;pedal.Value=0;lastSwitch=-1;
  if(Session!=null)Session.DisposeReceipt();var run=new MapMonitor(stock,index);Session=run;ApplyInputs();Render();
  work=Task.Factory.StartNew(()=>run.Run(root,profile,token),CancellationToken.None,TaskCreationOptions.LongRunning,TaskScheduler.Default);
 }
 void Finish(){
  timer.Stop();if(Session!=null)Session.Stop=true;
  if(work!=null&&!work.Wait(1200)){cancel.Cancel();work.Wait();}
  if(Session!=null){Render();Session.DisposeReceipt();}if(cancel!=null)cancel.Dispose();
 }
 internal void Pin(int id){follow.Checked=false;chosen=id;Render();}
 internal void Render(){
  var v=Session.View();var b=v.Block;
  bool running=!v.Done&&!Session.Stop;
  starter.Enabled=running;power.Enabled=running||work==null||work.IsCompleted;
  power.Text=running?"Зажигание ВЫКЛ":"Зажигание ВКЛ";
  int n=v.Rates.Count(x=>x>0);
  summary.Text=b==null?v.State:String.Format("M50B25   /   модель     {0:F1} с      {1:F0} об/мин      Газ {2}%      Нагрузка {3}%      Впуск {4} °C      ОЖ {5:F1} °C       •       Активно {6} из 99",b.End/8e6,b.Rpm,b.Pedal,b.Load,b.Intake,b.Ect,n);
  ram.Text="RAM виртуального 405   /   HEX      "+(b==null?"—":String.Join("      ",new[]{"CD","D2","D4","AE","44D8","44D9","44E2","44E3"}.Select((x,i)=>x+"  "+b.Ram[i].ToString("X2"))));
  if(follow.Checked&&n>0&&(v.Rates[chosen]==0||lastSwitch<0||b.Slot-lastSwitch>=25)){
   chosen=Enumerable.Range(1,99).Where(i=>v.Rates[i]>0).OrderByDescending(i=>v.Last[i].Tick).First();lastSwitch=b.Slot;
  }
  var ids=Enumerable.Range(1,99).Where(i=>!active.Checked||v.Rates[i]>0).ToArray();
  maps.BeginUpdate();
  if(!ids.SequenceEqual(maps.Items.Cast<ListViewItem>().Select(x=>(int)x.Tag))){
   maps.Items.Clear();
   foreach(int i in ids)maps.Items.Add(new ListViewItem(new[]{stock.Maps[i-1].Address,"","","",""}){Tag=i});
  }
  foreach(ListViewItem row in maps.Items){
   int i=(int)row.Tag;var h=v.Rates[i]>0?v.Last[i]:null;
   row.SubItems[1].Text=b==null?"—":v.Rates[i].ToString();row.SubItems[2].Text=v.Totals[i].ToString();
   row.SubItems[3].Text=h==null?"—":h.Address.ToString("X4");row.SubItems[4].Text=h==null?"—":h.Raw.ToString();
   row.BackColor=i==chosen?Color.FromArgb(255,226,159):h==null?Color.White:Color.FromArgb(224,245,239);
  }
  maps.EndUpdate();
  var m=stock.Maps[chosen-1];var hit=v.Rates[chosen]>0?v.Last[chosen]:null;
  caption.Text=m.Address+"    /    "+m.Dims+"    /    "+m.Name;
  canvas.Table=m;canvas.Hit=hit;canvas.Invalidate();
  detail.Text=hit==null?"Нет свежего чтения этой карты":String.Format("Такт {0}    PC {1:X4}    Адрес {2:X4}    Строка {3}    Столбец {4}    RAW {5}",hit.Tick,hit.PC,hit.Address,hit.Row+1,hit.Col+1,hit.Raw);
  int top=Math.Max(log.TopIndex,0);
  log.BeginUpdate();log.Items.Clear();
  foreach(var h in v.History)log.Items.Add(String.Format("{0,9:F3} с    {1}    PC {2:X4}    {3:X4}    RAW {4,3}    ×{5}",h.Tick/8e6,stock.Maps[h.Id-1].Address,h.PC,h.Address,h.Raw,h.Count));
  if(log.Items.Count>top)log.TopIndex=top;log.EndUpdate();
  Session.UiFrame(v,canvas.Hit,log.Items.Count,!ram.Text.EndsWith("—",StringComparison.Ordinal),maps.Items.Cast<ListViewItem>().Any(x=>x.SubItems[3].Text!="—"),historyLabel.Text.StartsWith("История",StringComparison.Ordinal));
  footer.Text="Сеанс "+Session.Id.Substring(0,8)+"     •     Выберите строку для фиксации карты. Жёлтая ячейка показывает последнее чтение байта. Влияние на выход ЭБУ не проверяется.";
 }
}
}
