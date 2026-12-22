using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Windows.Forms;

namespace MotronicNative {
internal sealed partial class Studio {
 void Safe(Action act){try{act();}catch(Exception ex){status.Text="Не выполнено: "+ex.Message;MessageBox.Show(this,ex.Message,"Motronic Studio",MessageBoxButtons.OK,MessageBoxIcon.Warning);}}
 string Pick(string title,string filter){
  using(var d=new OpenFileDialog{Title=title,Filter=filter,CheckFileExists=true,Multiselect=false})return d.ShowDialog(this)==DialogResult.OK?d.FileName:null;
 }
 string SavePath(string title,string filter,string file){
  using(var d=new SaveFileDialog{Title=title,Filter=filter,FileName=file,OverwritePrompt=true,AddExtension=true})return d.ShowDialog(this)==DialogResult.OK?d.FileName:null;
 }
 internal RawBinComparison OfflineComparison {get;private set;}
 internal int BinDiff{get{return OfflineComparison==null?-1:OfflineComparison.ChangedTotal;}}
 internal int VisibleMaps{get;private set;}internal int VisibleConstants{get;private set;}
 internal int GridRows{get{return grid.Rows.Count;}} internal int GridColumns{get{return grid.Columns.Count;}}
 internal bool GridWritable{get{return !grid.ReadOnly;}}
 internal void EditFirstCellForQa(int n){
  grid.CurrentCell=grid.Rows[0].Cells[0];Data.Need(grid.BeginEdit(true),"Ячейка не вошла в режим правки");
  var editing=grid.EditingControl as TextBox;Data.Need(editing!=null,"Нет нативного редактора клетки");
  editing.Text=n.ToString(Data.Invariant);Data.Need(grid.EndEdit(),"Ячейка не приняла значение");
 }
 internal void UndoQa(){undo.PerformClick();} internal void RedoQa(){redo.PerformClick();}
 internal string Metric(int i){return tileValues[i].Text;}
 internal string ModeLabel{get{return mode.Text;}}
 internal bool HasCsv{get{return export.Enabled;}}

 void ChooseBin(){var p=Pick("Открыть исходный BIN (только чтение)","Образ BIN (*.bin)|*.bin|Все файлы (*.*)|*.*");if(p!=null)LoadBin(p);}
 void ChooseBase(){if(Stock==null){status.Text="Сначала откройте исходный BIN.";return;}var p=Pick("Образ для сравнения","Образ BIN (*.bin)|*.bin|Все файлы (*.*)|*.*");if(p!=null)LoadBase(p);}
 internal void LoadBin(string p){SourceChangeAllowed();var m=catalog.Open(p);if(unified.Bound){LeaveSession();RunUi();}Stock=m;BaseStock=null;OfflineComparison=null;SelectedScalar=null;SelectedMap=m.Known?m.Maps.FirstOrDefault(x=>x.Address=="F20A")??m.Maps[0]:null;
  Text="Motronic Studio 1.3.6  •  "+m.Name+"  •  "+Path.GetFileName(p);
  profile.Text=m.Name+"  |  "+m.Bytes.Length.ToString("N0",Data.Invariant)+" B  |  SHA "+m.Hash.Substring(0,12);
  status.Text=m.Known?"Открыт точный стоковый профиль; сохранение BIN запрещено.":"Неизвестный BIN открыт только для чтения; профиль и карты не назначены.";
  Rebuild();
 }
 internal void LoadBase(string p){Data.Need(Stock!=null,"Сначала откройте исходный BIN");var b=catalog.Open(p);OfflineComparison=new RawBinComparison(Stock.Bytes,b.Bytes);BaseStock=b;
  status.Text=OfflineComparison.Summary;RefreshMap();
 }
 void CheckStock(){
  if(Stock==null){status.Text="Нет открытого BIN.";return;}
  MessageBox.Show(this,Stock.Name+"\nРазмер: "+Stock.Bytes.Length.ToString(Data.Invariant)+" байт\n\nSHA-256\n"+Stock.Hash+"\n\n"+(Stock.Known?"Профиль идентифицирован; тело каждой из 99 карт сверено по SHA и байтам.":"Байты прочитаны; профиль не установлен.")+"\n\nЭто проверка профиля, не штатная контрольная сумма ECU.","Проверка образа");
 }
 void Rebuild(){
  changing=true;Tree.BeginUpdate();try{
   Map selected=SelectedMap;Scalar chosen=SelectedScalar;Tree.Nodes.Clear();VisibleMaps=0;VisibleConstants=0;
   var filter=search.Text.Trim();Func<string,bool> match=s=>filter.Length==0||s.IndexOf(filter,StringComparison.OrdinalIgnoreCase)>=0;
   TreeNode found=null;
   if(Stock!=null&&Stock.Known){
    foreach(var group in Stock.Maps.GroupBy(m=>m.Category).OrderBy(g=>g.Key=="Остальные структуры"?1:0)){
     var pick=group.Where(m=>(!onlyNamed.Checked||m.Category!="Остальные структуры"&&m.Category!="Исторические подписи")&&match(m.Caption+" "+m.Reason+" "+m.X.Tag+(m.Y==null?"":" "+m.Y.Tag))).ToList();
     if(pick.Count==0)continue;
     VisibleMaps+=pick.Count;var cat=new TreeNode(group.Key+"  ("+pick.Count+")");Tree.Nodes.Add(cat);
     foreach(var m in pick){var node=new TreeNode(m.Caption){Tag=m,ToolTipText=m.Reason};cat.Nodes.Add(node);if(selected==m)found=node;}
     if(group.Key!="Остальные структуры"||filter.Length>0||(found!=null&&found.Parent==cat))cat.Expand();
    }
    var scalarRows=Stock.Scalars.Where(x=>(!onlyNamed.Checked||x.Named)&&match(x.Name+" "+x.Address+" "+x.Role)).ToList();
    VisibleConstants=scalarRows.Count;
    if(scalarRows.Count>0){
     var cat=new TreeNode("Константы и служебные поля  ("+scalarRows.Count+")");Tree.Nodes.Add(cat);
     foreach(var key in new[]{"featured","known_stock_constants","audit_only"}){
      var list=scalarRows.Where(x=>x.Group==key).ToList();if(list.Count==0)continue;
      var grp=new TreeNode((key=="featured"?"Основные":key=="known_stock_constants"?"Подтверждённые роли":"Технические поля RAW")+"  ("+list.Count+")");cat.Nodes.Add(grp);
      foreach(var x in list){var node=new TreeNode(x.Name+"  ["+x.Address+"]"){Tag=x,ToolTipText=x.Role};grp.Nodes.Add(node);if(chosen==x)found=node;}
      if(filter.Length>0||(found!=null&&found.Parent==grp)){grp.Expand();cat.Expand();}
     }
    } else if(Stock.Scalars.Count==0&&filter.Length==0){Tree.Nodes.Add(new TreeNode("Константы · нет проверенного набора"){ForeColor=Theme.Muted});}
   }
   if(match("Учебная поверхность синтетическая карта черновик")){
    var f=new TreeNode("Отдельный учебный проект");Tree.Nodes.Add(f);
    var node=new TreeNode(Draft.Map.Name){Tag=Draft.Map,ToolTipText=Draft.Map.Reason};f.Nodes.Add(node);if(selected==Draft.Map){found=node;f.Expand();}
   }
   if(found!=null)Tree.SelectedNode=found;
   count.Text=(Stock!=null&&Stock.Known?VisibleMaps+" / 99 карт · "+VisibleConstants+" / "+Stock.Scalars.Count+" полей":"Профиль карт не открыт")+(filter.Length>0?" · фильтр":"");
  }finally{Tree.EndUpdate();changing=false;}
  RefreshMap();
 }
 internal void Filter(string f){search.Text=f;}
 internal void SelectMap(string address){Data.Need(Stock!=null&&Stock.Known,"Нет каталога");SelectedScalar=null;SelectedMap=Stock.Maps.Single(x=>x.Address==address);Rebuild();}
 internal void SelectScalar(string address){Data.Need(Stock!=null&&Stock.Known,"Нет каталога");SelectedMap=null;SelectedScalar=Stock.Scalars.Single(x=>x.Address==address);Rebuild();}
 internal void ShowDraft(){SelectedScalar=null;SelectedMap=Draft.Map;SetMode("grid");Rebuild();}
 internal void SetMode(string view){View=view;changing=true;foreach(var r in modes)r.Checked=(string)r.Tag==view;changing=false;RefreshMap();}
 bool IsDraft(){return SelectedMap!=null&&SelectedMap.Synthetic;}
 Map ClearMapTable(){grid.Columns.Clear();MapValues=null;mapPlot.Map=null;mapPlot.Values=null;return SelectedMap;}
 internal string MapNote{get{return info.Text;}}
 internal void RefreshMap(){
  if(changing)return;
  MapTrackerSelectionChanged();
  var m=ClearMapTable();bool draft=IsDraft();bool delta=View=="delta";
  grid.ReadOnly=!draft||delta;undo.Enabled=draft&&Draft.CanUndo;redo.Enabled=draft&&Draft.CanRedo;plus.Enabled=draft&&!delta;minus.Enabled=draft&&!delta;
  viewHelp.Text=draft?"  |   Учебные значения uint8 · без BIN":"  |   RAW · только чтение";
  grid.Visible=View=="grid"||View=="delta"||m==null;mapPlot.Visible=!grid.Visible;
  if(SelectedScalar!=null){Scalar p=SelectedScalar;mapFrame.Title.Text=p.Name+"   •   "+p.Address;
   grid.Columns.Add("value","Значение");grid.Columns.Add("type","Представление");grid.Columns.Add("comparison","Сравнение с базой");foreach(DataGridViewColumn c in grid.Columns)c.AutoSizeMode=DataGridViewAutoSizeColumnMode.Fill;
   int val=p.Value(Stock.Bytes);var baseS=BaseStock==null?null:BaseStock.Scalars.FirstOrDefault(t=>t.Address==p.Address&&t.Width==p.Width);
   var raw=p.Width==1?"RAW u8":"RAW u16 LE";
   grid.Rows.Add(val,raw,baseS==null?"Нет совместимого поля":(val-baseS.Value(BaseStock.Bytes)).ToString("+0;-0;0"));
   grid.Rows[0].HeaderCell.Value="0x"+p.Address;info.Text=p.Role+"  |  "+p.Refs;FillRows();return;
  }
  if(m==null&&Stock!=null&&!Stock.Known){ShowRawPreview();return;}
  if(m==null){mapFrame.Title.Text="Рабочая карта";info.Text="Откройте подтверждённый BIN или выберите отдельную учебную карту.";hint.Text="Активная точка: нет";return;}
  mapFrame.Title.Text=m.Caption+"   •   "+(draft?"синтетика / правка разрешена":Stock.Name+" / только чтение");
  var cells=draft?(int[])Draft.Cells.Clone():Stock.Cells(m);
  string extra="";int[] shown=cells;int changed=0;
  if(delta){
   if(draft){shown=cells.Zip(m.Expected,(a,b)=>a-b).ToArray();extra="Разница с исходным учебным полем. ";}
   else {
    var other=BaseStock==null||!BaseStock.Known?null:BaseStock.Maps.FirstOrDefault(t=>t.Address==m.Address&&t.Index==m.Index&&t.Rows==m.Rows&&t.Cols==m.Cols);
    if(other==null){info.Text="Нет точной сопоставимой карты. Откройте второй известный BIN.";hint.Text="Дельта недоступна";return;}
    var values=BaseStock.Cells(other);changed=cells.Zip(values,(a,b)=>a!=b).Count(b=>b);
    if(!SameAxis(m.X,other.X)||!SameAxis(m.Y,other.Y)){info.Text="Оси отличаются. Нельзя считать дельту точек. Структурное сравнение байтов: "+changed+" / "+cells.Length+".";hint.Text="Дельта отключена: разные оси";return;}
    shown=cells.Zip(values,(a,b)=>a-b).ToArray();extra="Дельта относительно "+BaseStock.Name+" · "+changed+" отличий. ";
   }
  }
  MapValues=shown;
  if(grid.Visible){
   for(int c=0;c<m.Cols;c++){int i=grid.Columns.Add("x"+c,m.X.Points[c].ToString());grid.Columns[i].SortMode=DataGridViewColumnSortMode.NotSortable;grid.Columns[i].AutoSizeMode=DataGridViewAutoSizeColumnMode.Fill;grid.Columns[i].MinimumWidth=27;}
   for(int r=0;r<m.Rows;r++){
    var row=new object[m.Cols];for(int c=0;c<m.Cols;c++)row[c]=delta?shown[r*m.Cols+c].ToString("+0;-0;0"):shown[r*m.Cols+c].ToString();
    grid.Rows.Add(row);grid.Rows[r].HeaderCell.Value=m.Y==null?m.X.Tag:m.Y.Points[r].ToString();
   }
   ColorTable(delta,shown);FillRows();
  } else {mapPlot.Map=m;mapPlot.Values=shown;mapPlot.Is3d=View=="3d";mapPlot.Invalidate();}
  viewHelp.Text="  |   X "+m.X.Tag+" RAW"+(m.Y==null?"":"  ·  Y "+m.Y.Tag+" RAW");
  info.Text=extra+m.Reason+"  |  "+m.Refs;SyncCell();
 }
 void ShowRawBin(){
  if(Stock==null){status.Text="Сначала откройте BIN.";return;}
  using(var dialog=new OfflineBinDialog(Stock,BaseStock,OfflineComparison))dialog.ShowDialog(this);
 }
 void ShowRawPreview(){
  mapFrame.Title.Text="Байты BIN · первая страница";
  viewHelp.Text="  |   Сырые байты · только чтение";
  grid.Columns.Add("hex","Байты HEX");
  grid.Columns[0].AutoSizeMode=DataGridViewAutoSizeColumnMode.Fill;
  grid.Columns.Add("ascii","ASCII");grid.Columns[1].Width=126;
  foreach(var row in RawBinView.Page(Stock,0)){
   int index=grid.Rows.Add(row.Hex,row.Ascii);grid.Rows[index].HeaderCell.Value="0x"+row.FileOffset.Substring(6);
  }
  info.Text="Смещения в файле, не адреса ЭБУ. Все страницы: Проект → Байты BIN…";
  hint.Text="Нет подтверждённой карты";
  FillRows();
 }
 void ColorTable(bool delta,int[] a){
  var lo=a.Min();var hi=a.Max();int abs=Math.Max(1,Math.Max(-lo,hi));int cols=grid.Columns.Count;
  for(int i=0;i<a.Length;i++)grid.Rows[i/cols].Cells[i%cols].Style.BackColor=Theme.Heat(delta?.5+.5*a[i]/abs:(a[i]-lo)/(double)Math.Max(1,hi-lo));
 }
 static bool SameAxis(Axis a,Axis b){return a==null||b==null?a==b:a.Tag==b.Tag&&a.Points.SequenceEqual(b.Points);}
 void FillRows(){
  if(grid.RowCount==0)return;int n=grid.RowCount;int h=Math.Max(17,Math.Min(42,(grid.ClientSize.Height-grid.ColumnHeadersHeight-4)/n));
  foreach(DataGridViewRow r in grid.Rows)r.Height=h;
 }
 void SyncCell(){
  if(SelectedMap==null||grid.CurrentCell==null||grid.CurrentCell.RowIndex<0){hint.Text="Трек карты: нет связанного отсчёта";return;}
  int i=grid.CurrentCell.RowIndex*SelectedMap.Cols+grid.CurrentCell.ColumnIndex;mapPlot.Selection=i;
  hint.Text=IsDraft()?"Учебная ячейка "+(i+1).ToString():String.Format("Выбрано 0x{0:X4} · не трек ECU",0x8000+SelectedMap.Offset+i);
 }
 void AdjustCell(int dx){
  if(!IsDraft()||grid.CurrentCell==null||View!="grid")return;int col=grid.CurrentCell.ColumnIndex,r=grid.CurrentCell.RowIndex,i=r*SelectedMap.Cols+col;
  Draft.Set(i,Math.Max(0,Math.Min(255,Draft.Cells[i]+dx)));RefreshMap();grid.CurrentCell=grid.Rows[r].Cells[col];
 }
 void ValidateCell(object sender,DataGridViewCellValidatingEventArgs e){
  if(!IsDraft()||grid.ReadOnly)return;int n;if(!Int32.TryParse(Convert.ToString(e.FormattedValue),out n)||n<0||n>255){e.Cancel=true;grid.Rows[e.RowIndex].ErrorText="Введите целое от 0 до 255.";}
 }
 void CommitCell(object sender,DataGridViewCellEventArgs e){
  if(!IsDraft()||grid.ReadOnly||e.RowIndex<0||e.ColumnIndex<0)return;grid.Rows[e.RowIndex].ErrorText="";
  int n;var cell=grid.Rows[e.RowIndex].Cells[e.ColumnIndex];if(Int32.TryParse(Convert.ToString(cell.Value),out n)&&n>=0&&n<=255)Draft.Set(e.RowIndex*SelectedMap.Cols+e.ColumnIndex,n);
  undo.Enabled=Draft.CanUndo;redo.Enabled=Draft.CanRedo;MapValues=(int[])Draft.Cells.Clone();ColorTable(false,MapValues);
 }
 void SaveDraft(){
  if(!IsDraft()){status.Text="Изменения можно сохранить только из учебного проекта.";return;}
  var p=SavePath("Экспорт учебного черновика","Черновик (*.json)|*.json","Учебная_карта.json");
  if(p!=null){using(var fs=new FileStream(p,FileMode.CreateNew,FileAccess.Write,FileShare.None))using(var w=new StreamWriter(fs,Data.Utf8))w.Write(Draft.Export());status.Text="Учебный черновик сохранён. BIN не изменён.";}
 }
}
}