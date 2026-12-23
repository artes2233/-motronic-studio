using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Windows.Forms;

namespace MotronicNative {
internal sealed partial class Studio : Form {
 readonly Catalog catalog;readonly string root;
 internal Stock Stock,BaseStock;
 internal Map SelectedMap;internal Scalar SelectedScalar;
 internal readonly Draft Draft=new Draft();
 internal int[] MapValues;
 internal Feed Feed;internal Session Reference;
 internal readonly TreeView Tree=new TreeView();
 readonly TextBox search=new TextBox();
 readonly CheckBox onlyNamed=new CheckBox();
 readonly Label count=new Label(),info=new Label(),runHead=new Label(),runFoot=new Label(),runSource=new Label(),hint=new Label();
 readonly ToolStripStatusLabel status=new ToolStripStatusLabel(),mode=new ToolStripStatusLabel(),profile=new ToolStripStatusLabel();
 readonly Frame mapFrame=new Frame("Рабочая карта"),logFrame=new Frame("Каналы сеанса и сравнение A/B"),assistFrame=new Frame("Оценка данных и условия коррекции");
 readonly DataGridView grid=new DataGridView();
 readonly MapPlot mapPlot=new MapPlot();
 internal readonly Trend Trend=new Trend();
 readonly SplitContainer overall=new SplitContainer(),right=new SplitContainer(),tail=new SplitContainer();
 readonly Panel mapBody=new Panel(),cards=new Panel();
 readonly List<Label> tileValues=new List<Label>();
 readonly List<Label> tileNames=new List<Label>();
 readonly List<RadioButton> modes=new List<RadioButton>();
 readonly List<CheckBox> checks=new List<CheckBox>();
 readonly int[] tiles={0,7,3,1,4,6};
 readonly Timer timer=new Timer{Interval=220};
 Label viewHelp;
 Button undo,redo,plus,minus,export;
 internal string View="grid";bool changing,paused;
 Form bench;DataGridView benchGrid;Label benchInfo;

 internal Studio(string rootPath){
  root=rootPath;catalog=new Catalog(Path.Combine(rootPath,"data","catalog.json"));OpenMapTracking();
  Text="Motronic Studio 1.3.6  •  Bosch 405";Size=new Size(1344,756);MinimumSize=new Size(1050,645);StartPosition=FormStartPosition.CenterScreen;
  Font=new Font("Segoe UI",9f);BackColor=Theme.Chrome;AutoScaleMode=AutoScaleMode.None;
  var shell=new TableLayoutPanel{Dock=DockStyle.Fill,RowCount=4,ColumnCount=1,Margin=new Padding(0),Padding=new Padding(0),BackColor=Theme.Chrome};
  shell.RowStyles.Add(new RowStyle(SizeType.Absolute,24));shell.RowStyles.Add(new RowStyle(SizeType.Absolute,55));shell.RowStyles.Add(new RowStyle(SizeType.Percent,100));shell.RowStyles.Add(new RowStyle(SizeType.Absolute,22));
  shell.Controls.Add(BuildMenu(),0,0);shell.Controls.Add(BuildToolbar(),0,1);
  overall.Dock=DockStyle.Fill;overall.Margin=new Padding(0);overall.Padding=new Padding(1);overall.SplitterWidth=5;overall.BackColor=Theme.Border;
  right.Dock=DockStyle.Fill;right.Orientation=Orientation.Horizontal;right.SplitterWidth=5;right.BackColor=Theme.Border;
  tail.Dock=DockStyle.Fill;tail.SplitterWidth=5;tail.BackColor=Theme.Border;
  overall.Panel1.Controls.Add(BuildTree());overall.Panel2.Controls.Add(right);
  right.Panel1.Controls.Add(BuildMap());right.Panel2.Controls.Add(tail);
  tail.Panel1.Controls.Add(BuildLogger());tail.Panel2.Controls.Add(BuildAssist());
  var workSurface=new Panel{Dock=DockStyle.Fill,Margin=new Padding(0)};workSurface.Controls.Add(overall);
  workSurface.Controls.Add(BuildManualDiagnostics());manualScreen.Visible=false;
  shell.Controls.Add(workSurface,0,2);
  var sb=new StatusStrip{SizingGrip=false,BackColor=Color.FromArgb(233,239,244),Dock=DockStyle.Fill,Margin=new Padding(0)};
  status.Spring=true;status.TextAlign=ContentAlignment.MiddleLeft;status.Text="Готово";
  mode.Text="Только чтение";profile.Text="Профиль не открыт";
  sb.Items.AddRange(new ToolStripItem[]{status,profile,mode});shell.Controls.Add(sb,0,3);
  Controls.Add(shell);
  Load+=(s,e)=>AdjustPanes();
  Shown+=(s,e)=>{AdjustPanes();}; SizeChanged+=(s,e)=>{if(IsHandleCreated)AdjustPanes();};
  timer.Tick+=(s,e)=>PollUi();timer.Start();FormClosing+=(s,e)=>{if(!StopIntegratedAndWait()||!StopAndCleanBench()){e.Cancel=true;}};FormClosed+=(s,e)=>{timer.Stop();CancelBench();};
  Rebuild();RunUi();
 }
 void AdjustPanes(){
  if(overall.Width>700)overall.SplitterDistance=(int)(overall.Width*.296);
  if(right.Height>440)right.SplitterDistance=(int)(right.Height*.526);
  if(tail.Width>600)tail.SplitterDistance=unified.Bound?Math.Min(tail.Width-244,(int)(tail.Width*.65)):(int)(tail.Width*.596);
 }
 MenuStrip BuildMenu(){
  var bar=new MenuStrip{BackColor=Color.White,Margin=new Padding(0),Dock=DockStyle.Fill};
  bar.Items.Add(Group("Проект",MI("Открыть BIN…",ChooseBin),MI("Сравнить с BIN…",ChooseBase),MI("Байты BIN…",ShowRawBin),MI("Проверить профиль",CheckStock),MI("Выход",Close)));
  bar.Items.Add(Group("Правка",MI("Учебная карта",ShowDraft),MI("Отменить",()=>{if(Draft.Undo())RefreshMap();}),MI("Повторить",()=>{if(Draft.Redo())RefreshMap();}),MI("Сохранить учебный черновик…",SaveDraft)));
  bar.Items.Add(Group("Вид",MI("Таблица",()=>SetMode("grid")),MI("Срезы",()=>SetMode("2d")),MI("Поверхность",()=>SetMode("3d")),MI("Разница",()=>SetMode("delta")),MI("Поиск",()=>search.Focus())));
  bar.Items.Add(Group("Сеанс",MI("Показать стенд и F0FC",FocusSession),MI("Подключить файл потока…",ChooseStream),MI("Открыть архив…",ChooseArchive),MI("Добавить архив сравнения…",ChooseReference),MI("Экспорт CSV…",SaveCsv),MI("Отсоединить",Detach)));
  bar.Items.Add(Group("Стенд",MI("Карты VM · чтения карт",OpenMonitor),MI("Виртуальный двигатель · модель и диагностика",()=>ShowIntegratedStand(0)),MI("Поток данных",()=>ShowIntegratedStand(1)),MI("Ведомая диагностика",()=>ShowIntegratedStand(2)),MI("Режим 1.2 / резерв",()=>ShowManual(true)),MI("Готовые сценарии",OpenBench),MI("История ошибок",()=>MotronicArchive.Dot51History.OpenWindow(this)),
   Unavailable("Чтение и очистка неисправностей"),Unavailable("Тесты исполнительных механизмов"),Unavailable("Сброс адаптаций"),Unavailable("Комплектация и кодирование")));

  bar.Items.Add(BuildMapTraceMenu());
  bar.Items.Add(Group("Справка",MI("Экспорт справочника KB44 · B25 / 951…",ExportKb44Reference),MI("О приложении",()=>MessageBox.Show(this,"Нативное приложение Windows. Стоковый BIN: только чтение.\nИсточник DME31: проверенный виртуальный R3; это не физический ADS и не полный BMW DIS.","Motronic Studio"))));
  return bar;
 }
 ToolStripMenuItem Group(string text,params ToolStripItem[] children){var p=new ToolStripMenuItem(text);p.DropDownItems.AddRange(children);return p;}
 ToolStripMenuItem Unavailable(string name){return new ToolStripMenuItem(name+" · недоступно"){Enabled=false};}
 ToolStripMenuItem MI(string text,Action act){var p=new ToolStripMenuItem(text);p.Click+=(s,e)=>Safe(act);return p;}
 ToolStrip BuildToolbar(){
  var b=new ToolStrip{Dock=DockStyle.Fill,GripStyle=ToolStripGripStyle.Hidden,BackColor=Color.FromArgb(246,246,245),ImageScalingSize=new Size(35,31),Margin=new Padding(0),Padding=new Padding(4,0,4,0),CanOverflow=false};
  b.Items.Add(ToolIcon("Открыть BIN","bin",Color.Goldenrod,ChooseBin));b.Items.Add(ToolIcon("Сравнить","bin",Color.SteelBlue,ChooseBase));b.Items.Add(ToolIcon("Поиск","find",Color.SteelBlue,()=>search.Focus()));b.Items.Add(ToolIcon("Профиль","ok",Color.SeaGreen,CheckStock));
  b.Items.Add(new ToolStripSeparator());
  b.Items.Add(ToolIcon("Карты VM","grid",Color.Teal,OpenMonitor));
  BuildSessionTools(b);
  b.Items.Add(new ToolStripSeparator());b.Items.Add(ToolIcon("Поток","play",Color.SeaGreen,ChooseStream));b.Items.Add(ToolIcon("Пауза","pause",Color.SlateGray,TogglePause));b.Items.Add(ToolIcon("Закрыть","stop",Color.IndianRed,Detach));
  b.Items.Add(ToolIcon("Вирт. стенд","curve",Color.SteelBlue,()=>ShowIntegratedStand(0)));
  var led=new ToolStripLabel{Alignment=ToolStripItemAlignment.Right,BackColor=Color.FromArgb(235,238,240),Font=new Font("Segoe UI",8f),Text="VM DME31 · физический блок недоступен",Margin=new Padding(3),Padding=new Padding(4)};
  runHead.AutoSize=true;runHead.TextChanged+=(s,e)=>led.Text=runHead.Text;b.Items.Add(led);
  return b;
 }
 ToolStripButton ToolIcon(string text,string shape,Color tint,Action act){
  var b=new ToolStripButton(text,Theme.Icon(shape,tint)){DisplayStyle=ToolStripItemDisplayStyle.ImageAndText,TextImageRelation=TextImageRelation.ImageAboveText,AutoSize=false,Width=70,Height=50,ImageScaling=ToolStripItemImageScaling.None,Enabled=act!=null,ToolTipText=text};
  if(act!=null)b.Click+=(s,e)=>Safe(act);return b;
 }
 Frame BuildTree(){
  var f=new Frame("Карты и константы профиля");
  var p=new TableLayoutPanel{Dock=DockStyle.Fill,RowCount=4,ColumnCount=1,Margin=new Padding(0)};
  p.RowStyles.Add(new RowStyle(SizeType.Absolute,24));p.RowStyles.Add(new RowStyle(SizeType.Absolute,25));p.RowStyles.Add(new RowStyle(SizeType.Percent,100));p.RowStyles.Add(new RowStyle(SizeType.Absolute,23));
  var strip=new FlowLayoutPanel{Dock=DockStyle.Fill,WrapContents=false,Margin=new Padding(0)};
  onlyNamed.Text="Только подтверждённые названия";onlyNamed.AutoSize=true;onlyNamed.Margin=new Padding(1,2,0,0);
  onlyNamed.CheckedChanged+=(s,e)=>Rebuild();strip.Controls.Add(onlyNamed);p.Controls.Add(strip,0,0);
  search.Dock=DockStyle.Fill;search.Margin=new Padding(0,2,0,2);search.TextChanged+=(s,e)=>Rebuild();p.Controls.Add(search,0,1);
  var tips=new ToolTip();tips.SetToolTip(search,"Поиск по адресу, названию или обозначению");Tree.Dock=DockStyle.Fill;Tree.HideSelection=false;Tree.ShowNodeToolTips=true;Tree.FullRowSelect=true;Tree.Margin=new Padding(0);Tree.BorderStyle=BorderStyle.FixedSingle;Tree.ItemHeight=19;
  Tree.AfterSelect+=(s,e)=>{if(changing)return;var m=e.Node.Tag as Map;var k=e.Node.Tag as Scalar;if(m!=null){SelectedScalar=null;SelectedMap=m;RefreshMap();}else if(k!=null){SelectedMap=null;SelectedScalar=k;RefreshMap();}};
  p.Controls.Add(Tree,0,2);count.Dock=DockStyle.Fill;count.TextAlign=ContentAlignment.MiddleLeft;count.ForeColor=Theme.Muted;p.Controls.Add(count,0,3);f.Body.Controls.Add(p);return f;
 }
 Frame BuildMap(){
  var p=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=1,RowCount=5,Margin=new Padding(0)};
  p.RowStyles.Add(new RowStyle(SizeType.Absolute,25));p.RowStyles.Add(new RowStyle(SizeType.Absolute,30));p.RowStyles.Add(new RowStyle(SizeType.Absolute,0));p.RowStyles.Add(new RowStyle(SizeType.Percent,100));p.RowStyles.Add(new RowStyle(SizeType.Absolute,21));
  var view=new FlowLayoutPanel{Dock=DockStyle.Fill,WrapContents=false,Margin=new Padding(0)};view.Controls.Add(Quiet("Вид:",34));
  foreach(var item in new[]{new[]{"grid","Таблица"},new[]{"2d","Срезы 2D"},new[]{"3d","Поверхность 3D"},new[]{"delta","Разница"}}){
   var r=new RadioButton{Text=item[1],Tag=item[0],AutoSize=true,Margin=new Padding(0,4,10,0),Checked=item[0]=="grid"};
   r.CheckedChanged+=(s,e)=>{if(r.Checked&&!changing){View=(string)r.Tag;RefreshMap();}};modes.Add(r);view.Controls.Add(r);
  }
  viewHelp=Quiet("  |   RAW · только чтение",370);viewHelp.AutoEllipsis=true;view.Controls.Add(viewHelp);p.Controls.Add(view,0,0);
  var edits=new FlowLayoutPanel{Dock=DockStyle.Fill,WrapContents=false,Margin=new Padding(0)};edits.Controls.Add(Quiet("Правка:",47));
  plus=Compact("+",31,()=>AdjustCell(1));minus=Compact("−",31,()=>AdjustCell(-1));undo=Compact("Отменить",69,()=>{if(IsDraft()&&Draft.Undo())RefreshMap();});redo=Compact("Повторить",73,()=>{if(IsDraft()&&Draft.Redo())RefreshMap();});
  edits.Controls.AddRange(new Control[]{plus,minus,undo,redo,Compact("Учебный черновик",125,ShowDraft),Compact("Сохранить черновик",132,SaveDraft)});
  new LabelReplacement(hint,edits,235);
  p.Controls.Add(edits,0,1);p.Controls.Add(StandQuickStrip(p),0,2);
  mapBody.Dock=DockStyle.Fill;mapBody.Margin=new Padding(0);mapBody.Padding=new Padding(0);mapBody.BackColor=Color.White;mapBody.BorderStyle=BorderStyle.FixedSingle;
  grid.Dock=DockStyle.Fill;grid.Margin=new Padding(0);grid.BorderStyle=BorderStyle.None;grid.ColumnHeadersHeight=27;grid.RowHeadersWidth=64;grid.RowHeadersWidthSizeMode=DataGridViewRowHeadersWidthSizeMode.DisableResizing;grid.AllowUserToAddRows=false;grid.AllowUserToDeleteRows=false;grid.AllowUserToResizeRows=false;
  grid.MultiSelect=false;grid.SelectionMode=DataGridViewSelectionMode.CellSelect;grid.BackgroundColor=Color.White;grid.GridColor=Color.FromArgb(171,186,198);grid.EnableHeadersVisualStyles=false;grid.RowHeadersDefaultCellStyle.BackColor=Color.FromArgb(228,235,241);
  grid.ColumnHeadersDefaultCellStyle.BackColor=Color.FromArgb(218,229,239);grid.DefaultCellStyle.Alignment=DataGridViewContentAlignment.MiddleCenter;grid.DefaultCellStyle.SelectionBackColor=Color.FromArgb(41,100,150);grid.DefaultCellStyle.SelectionForeColor=Color.White;
  grid.CellValidating+=ValidateCell;grid.CellEndEdit+=CommitCell;grid.SelectionChanged+=(s,e)=>SyncCell();
  mapBody.Controls.Add(mapPlot);mapBody.Controls.Add(grid);p.Controls.Add(mapBody,0,3);mapBody.SizeChanged+=(s,e)=>FillRows();
  info.AutoEllipsis=true;info.TextAlign=ContentAlignment.MiddleLeft;info.Dock=DockStyle.Fill;info.ForeColor=Theme.Muted;p.Controls.Add(info,0,4);
  mapFrame.Body.Controls.Add(p);return mapFrame;
 }
 sealed class LabelReplacement {
  public readonly Label Value;public LabelReplacement(Label dest,FlowLayoutPanel p,int width){Value=dest;dest.Size=new Size(width,25);dest.Margin=new Padding(5,0,0,0);dest.TextAlign=ContentAlignment.MiddleLeft;dest.ForeColor=Theme.Muted;p.Controls.Add(dest);}
 }
 Label Quiet(string text,int width){return new Label{Text=text,Width=width,Height=23,Margin=new Padding(0),TextAlign=ContentAlignment.MiddleLeft,ForeColor=Theme.Text};}
 Button Compact(string text,int width,Action act){var b=new Button{Text=text,Width=width,Height=23,Margin=new Padding(2,1,2,0),FlatStyle=FlatStyle.System};if(act!=null)b.Click+=(s,e)=>Safe(act);else b.Enabled=false;return b;}
}
}