using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Input;
using System.Windows.Markup;
using System.Windows.Data;
using System.Web.Script.Serialization;
using System.Security.Cryptography;
using Microsoft.Win32;
using System.Globalization;
using System.Diagnostics;
class Map {
 public int id,header=0,pos,x,y;public string name,axes,descriptor="",sites="";
 public int width=0;public bool locked=false;public string group="",note="",related="";
 public int Len{get{return x*y;}}public int Step{get{return width>0?width:id<=0?2:1;}}
 public int At(int i){if(i<0||i>=Len)throw new Exception("Выбор вне карты");return pos+i*Step;}
 public int Read(byte[] b,int i){int p=At(i);return b[p]+(Step==2?256*b[p+1]:0);}
 public void Put(byte[] b,int i,int v){if(v<0||v>(Step==2?65535:255)||(id==-1&&v==0))throw new Exception("Значение вне диапазона. Изменение отменено.");int p=At(i);b[p]=(byte)v;if(Step==2)b[p+1]=(byte)(v>>8);}
 public override string ToString(){if(id<0)return pos.ToString("X4")+"    "+name;return (id>0?id.ToString("00")+"    ":"")+" "+name+"    "+(id>0?axes:"");}
}
class Project {public string basis,work,hash,label;public int map;}
partial class Studio {
 static JavaScriptSerializer json=new JavaScriptSerializer();
 static string Hash(byte[] b){using(var a=SHA256.Create())return BitConverter.ToString(a.ComputeHash(b)).Replace("-","").ToLowerInvariant();}
 static int Word(byte[] b,int p){return b[p]+256*b[p+1];}
 static int Sum(byte[] b){return b.Skip(0x6a00).Take(0xf9c).Sum(v=>(int)v)&65535;}
 static int Stored(byte[] b){return b[0x799c]*256+b[0x799d];}
 static byte[] Clone(byte[] b){return (byte[])b.Clone();}
 static void Require(bool ok,string msg){if(!ok)throw new Exception(msg);}
 List<Map> all;Dictionary<string,byte[]> banks=new Dictionary<string,byte[]>();Map map;
 byte[] basis,work,other;string label,refLabel,saved;bool guard;
 Stack<byte[]> past=new Stack<byte[]>(),future=new Stack<byte[]>();
 Window win;Canvas plot;DataGrid grid;ListBox list;ComboBox profiles;CheckBox lambda,trim;
 T C<T>(string n)where T:class{return win.FindName(n) as T;}
 void Text(string n,string s){C<TextBlock>(n).Text=s;}
 void Safe(Action a){try{a();}catch(Exception e){MessageBox.Show(win,e.Message,"Motronic Studio");}}
 void Btn(string n,Action a){C<Button>(n).Click+=(s,e)=>Safe(a);}
 bool Ask(string s){return MessageBox.Show(win,s,"Motronic Studio",MessageBoxButton.YesNo,MessageBoxImage.Question,MessageBoxResult.No)==MessageBoxResult.Yes;}
 string Choose(bool save,string filter,string name){
  FileDialog d=save?(FileDialog)new SaveFileDialog{OverwritePrompt=false}:new OpenFileDialog();
  d.Filter=filter;d.FileName=name;return d.ShowDialog(win)==true?d.FileName:null;
 }
 static void Write(string path,byte[] bytes){using(var f=new FileStream(path,FileMode.CreateNew,FileAccess.Write))f.Write(bytes,0,bytes.Length);Require(File.ReadAllBytes(path).SequenceEqual(bytes),"Ошибка сверки файла");}
 string Identify(byte[] b){
  Require(b.Length==32768,"Нужен банк 32 КиБ");
  string id=banks.Keys.FirstOrDefault(k=>banks[k].Take(0x6a00).SequenceEqual(b.Take(0x6a00))&&banks[k].Skip(0x799e).SequenceEqual(b.Skip(0x799e)));
  Require(id!=null,"Неизвестный код или служебная область 7951. Экспорт для этого образа отключён.");
  foreach(var m in all.Where(q=>q.id>0)){
   Require(Word(b,0x78ce+m.id*2)==m.header+32768,"Изменён указатель "+m.id);
   int j=m.header;
   foreach(string axis in m.axes.Split('/')){
    Require(b[j].ToString("X2")==axis&&b[j+1]==banks[id][j+1],"Изменён дескриптор "+m.id);j+=2+b[j+1];
   }
   Require(j==m.pos,"Смещение "+m.id);
  }
  return id;
 }
 void Validate(byte[] b){
  Require(Identify(b)==Identify(basis),"Разные профили кода");
  var allowed=new bool[32768];
  foreach(var m in all.Where(t=>!t.locked))for(int i=0;i<m.Len*m.Step;i++)allowed[m.pos+i]=true;
  for(int p=0;p<b.Length;p++)if(!allowed[p])Require((b[p]^basis[p])==(p==0x6af8?((b[p]^basis[p])&132):0),"Посторонняя правка "+p.ToString("X4"));
  CheckLimits(b);
  Require(Word(b,0x6a16)>0&&Word(b,0x6bb6)<Word(b,0x6bb4),"Проверь K_ti и границы ДМРВ");
 }
 byte[] Seal(byte[] b){
  Validate(b);var r=Clone(b);int s=Sum(r);r[0x799c]=(byte)(s>>8);r[0x799d]=(byte)s;
  Require(Stored(r)==Sum(r)&&Word(r,0x7ffc)==(r.Take(0x6a00).Sum(v=>(int)v)&65535),"Ошибка контрольной суммы");return r;
 }
 byte[] Bank(string path,out string name){
  var b=File.ReadAllBytes(path);name=Path.GetFileName(path);
  if(b.Length==65536){
   var a=b.Take(32768).ToArray();var z=b.Skip(32768).ToArray();
   if(!a.SequenceEqual(z)){
    var pick=MessageBox.Show(win,"Банки различаются. Да — A (0000), Нет — B (8000). В проект попадёт один банк.","Выбор банка",MessageBoxButton.YesNoCancel);
    if(pick==MessageBoxResult.Cancel)return null;
    name+=pick==MessageBoxResult.Yes?" / A":" / B";return pick==MessageBoxResult.Yes?a:z;
   }return a;
  }Require(b.Length==32768,"Допустимы 32 или 64 КиБ");return b;
 }
 string ProjectText(){return json.Serialize(new Project{basis=Convert.ToBase64String(basis),work=Convert.ToBase64String(work),hash=Hash(basis),label=label,map=map.id});}
 void Load(byte[] b,string name,byte[] edits=null,int selected=0){
  Identify(b);var old=basis;basis=Clone(b);
  try{Validate(edits??b);}catch{basis=old;throw;}
  coverage=null;label=name;work=Clone(edits??b);saved=Hash(work);other=null;past.Clear();future.Clear();
  groups.SelectedIndex=0;C<TextBox>("search").Clear();Filter();list.SelectedItem=all.FirstOrDefault(m=>m.id==selected)??all[0];Select();
 }
 void OpenProject(string content){
  var p=json.Deserialize<Project>(content);var b=Convert.FromBase64String(p.basis);Require(Hash(b)==p.hash,"Повреждена база");
  Load(b,p.label,Convert.FromBase64String(p.work),p.map);
 }
 bool Discard(){return Hash(work)==saved||Ask("Закрыть проект без сохранения правок?");}
 void Open(bool compare){
  if(!compare&&!Discard())return;
  var path=Choose(false,"Прошивка или проект|*.bin;*.dat;*.m31","");if(path==null)return;
  string name;byte[] b;
  if(Path.GetExtension(path).ToLower()==".m31"){
   string content=File.ReadAllText(path);if(!compare){OpenProject(content);return;}
   b=Convert.FromBase64String(json.Deserialize<Project>(content).work);name=Path.GetFileName(path);
  }else b=Bank(path,out name);
  if(b==null)return;Identify(b);
  if(compare){other=b;refLabel=name;View();}else Load(b,name);
 }
 void Export(){
  var a=Seal(work);var m=all[0];int drops=Enumerable.Range(1,255).Count(i=>m.Read(a,i)<m.Read(a,i-1));
  int outside=Enumerable.Range(0,256).Count(i=>m.Read(a,i)<Word(a,0x6bb6)||m.Read(a,i)>Word(a,0x6bb4));
  var d=new SaveFileDialog{FileName="7951_edit.bin",Filter="64 КиБ • одинаковые банки|*.bin|32 КиБ • один банк|*.bin|64 КиБ • проект A и второй BIN B|*.bin",OverwritePrompt=false};
  if(d.ShowDialog(win)!=true)return;
  byte[] z=a;string bank="";if(d.FilterIndex==3){
   string path=Choose(false,"Второй банк|*.bin;*.dat","");if(path==null)return;
   byte[] b=Bank(path,out bank);if(b==null)return;
   Require(Identify(b)==Identify(basis),"Для A/B нужен один профиль кода");
   z=SealIndependent(b);bank="\nБанк B  "+bank+"   КС "+Sum(z).ToString("X4");
  }
  byte[] result=d.FilterIndex==2?a:a.Concat(z).ToArray();
  if(!Ask(Identify(a)+"    "+result.Length+" байт\nБанк проекта   КС "+Stored(work).ToString("X4")+" → "+Sum(a).ToString("X4")+bank+"\nСпадов ДМРВ в проекте  "+drops+"    За порогами  "+outside+"\nСборка для стендовой проверки. Создать новый файл?"))return;
  Write(d.FileName,result);Text("status","Сверено   "+d.FileName+"    SHA-256   "+Hash(result).Substring(0,16));
 }
 byte[] SealIndependent(byte[] b){var old=basis;try{basis=b;return Seal(b);}finally{basis=old;}}
 static byte[] AdaptMode(byte[] image,byte[] source,bool stop){
  var next=(byte[])image.Clone();
  next[0x6ad2]=stop?(byte)255:source[0x6ad2]==255?(byte)168:source[0x6ad2];
  return next;
 }
 Action<byte[],byte[]> onCommit;
 void Commit(byte[] b){if(work.SequenceEqual(b))return;Validate(b);var prev=work;past.Push(work);future.Clear();work=b;View();if(onCommit!=null)onCommit(prev,b);}
 void History(Stack<byte[]> a,Stack<byte[]> b){if(a.Count>0){var prev=work;b.Push(work);work=a.Pop();View();if(onCommit!=null)onCommit(prev,work);}}
 int cols{get{return map.y>1?map.y:Math.Min(16,map.x);}}
 int[] Selection(){return grid.SelectedCells.Where(c=>c.IsValid&&c.Column!=null&&c.Item!=null).Select(c=>grid.Items.IndexOf(c.Item)*cols+grid.Columns.IndexOf(c.Column)).Where(i=>i>=0&&i<map.Len).OrderBy(i=>i).ToArray();}
 void Change(int[] cells,Func<int,int,int> op){
  Require(!map.locked,"Только просмотр");Require(cells.Length>0,"Выдели ячейки таблицы.");byte[] b=Clone(work);
  foreach(int i in cells)map.Put(b,i,op(i,map.Read(work,i)));Commit(b);
 }
 void Edit(string action){
  var s=Selection();double n=0;
  if(action!="reset"&&action!="smooth")Require(double.TryParse(C<TextBox>("value").Text.Replace(',','.'),NumberStyles.Float,CultureInfo.InvariantCulture,out n),"Введи число");
  Change(s,(i,v)=>{
   if(action=="reset")return map.Read(basis,i);
   if(action=="smooth"){int stride=map.y>1?map.y:map.Len;return (2*v+map.Read(work,i%stride==0?i:i-1)+map.Read(work,i%stride==stride-1?i:i+1)+2)/4;}
   return checked((int)Math.Round(action=="pct"?v*(1+n/100):action=="add"?v+n:n,MidpointRounding.AwayFromZero));});
 }
 void AxisMatch(){
  Require(other!=null,"Сначала выбери файл сравнения");
  if(map.id>0)Require(work.Skip(map.header).Take(map.pos-map.header).SequenceEqual(other.Skip(map.header).Take(map.pos-map.header)),"Узлы осей различаются. Перенос заблокирован.");
 }
 void Filter(){
  string q=C<TextBox>("search").Text.Trim();list.ItemsSource=all.Where(m=>InGroup(m)&&(m+" "+m.pos.ToString("X4")+" "+m.group+" "+m.sites+" "+m.note+" "+m.descriptor).IndexOf(q.Trim().Replace("0x",""),StringComparison.OrdinalIgnoreCase)>=0).ToList();
  Text("count","Каталог    /    "+list.Items.Count);
 }
 void Select(){if(list.SelectedItem==null)return;grid.SelectedCells.Clear();map=(Map)list.SelectedItem;C<TextBox>("value").Text=map.id<0?map.Read(work,0).ToString():"5";start=0;span=map.Len;surface=map.y>1;View();}
 int[] Axis(int p){
  int n=work[p+1],v=256;int[] a=new int[n];
  for(int j=n-1;j>=0;j--){v-=work[p+2+j];a[j]=v;}return a;
 }
 void View(){
  guard=true;
  C<CheckBox>("freeze").IsChecked=work[0x6ad2]==255;
  C<CheckBox>("freeze").IsEnabled=(work[0x6af8]&4)!=0;
  trim.IsChecked=(work[0x6af8]&128)!=0;lambda.IsChecked=(work[0x6af8]&4)!=0;guard=false;
  Text("bits","0x"+work[0x6af8].ToString("X2")+"   "+Convert.ToString(work[0x6af8],2).PadLeft(8,'0'));
  Text("file",label+(label==Identify(work)?"":"   •   "+Identify(work))+"   •   КС "+Stored(work).ToString("X4")+" → "+Sum(work).ToString("X4")+(Hash(work)!=saved?"    ●":""));
  Text("title",map.name+(map.id<0?"":"    /    "+map.x+" × "+map.y));
  Text("info","0x"+map.pos.ToString("X4")+"    •    "+map.axes+"    •    RAW "+(map.Step*8)+" бит    •    "+(map.name.StartsWith("Карта ")?"Назначение уточняется":"7951"));
  Text("refname",other==null?"":"━  "+refLabel+"    •    Отличий "+Enumerable.Range(0,map.Len).Count(i=>map.Read(work,i)!=map.Read(other,i)));
  foreach(var n in new[]{"take","clear"})C<Button>(n).IsEnabled=other!=null;
  C<Button>("undo").IsEnabled=past.Count>0;C<Button>("redo").IsEnabled=future.Count>0;
  C<Button>("mode").IsEnabled=map.y>1;C<Button>("mode").Content=surface?"2D":"3D";
  var selected=Selection();selecting=true;grid.SelectedCells.Clear();grid.ItemsSource=null;for(int j=grid.Columns.Count-1;j>=0;j--)grid.Columns.RemoveAt(j);
  var xs=map.id>0?Axis(map.header):Enumerable.Range(0,map.Len).ToArray();var ys=map.y>1?Axis(map.header+2+map.x):xs;
  for(int j=0;j<cols;j++)grid.Columns.Add(new DataGridTextColumn{Header=map.id==0?"+"+j:ys[j].ToString(),Binding=new Binding("["+j+"]"),Width=51});
  var rows=new List<string[]>();for(int i=0;i<map.Len;i+=cols){var r=new string[cols];for(int j=0;j<cols&&i+j<map.Len;j++)r[j]=map.Read(work,i+j).ToString();rows.Add(r);}
  grid.LoadingRow-=Header;grid.LoadingRow+=Header;grid.ItemsSource=rows;
  selecting=true;foreach(int i in selected.Where(i=>i<map.Len))grid.SelectedCells.Add(new DataGridCellInfo(grid.Items[i/cols],grid.Columns[i%cols]));
  selecting=false;Parameters();Text("status","Выдели ячейки мышью   •   Ctrl+Z / Ctrl+Y   •   Колесо — масштаб   •   3D — вращение мышью");Draw();
 }
 void Header(object s,DataGridRowEventArgs e){int i=e.Row.GetIndex();e.Row.Header=map.y>1?Axis(map.header)[i].ToString():(i*cols).ToString();}
 int start,span,held=-1,max,origin;bool surface,pan;double angle=-.62,mx,my;int? preview;
 Brush ColorOf(string s){return (Brush)new BrushConverter().ConvertFromString(s);}
 void Line(Point a,Point b,string color,double thickness=1){
  plot.Children.Add(new System.Windows.Shapes.Line{X1=a.X,Y1=a.Y,X2=b.X,Y2=b.Y,Stroke=ColorOf(color),StrokeThickness=thickness});
 }
 void Caption(string text,double x,double y,string color){
  var l=new TextBlock{Text=text,Foreground=ColorOf(color),FontSize=11};Canvas.SetLeft(l,x);Canvas.SetTop(l,y);plot.Children.Add(l);
 }
 double W{get{return plot.ActualWidth-87;}} double H{get{return plot.ActualHeight-53;}}
 double X(int i){return 60+W*(span==1?.5:(i-start)/(double)(span-1));}
 double Y(int v){return 17+H*(1-v/(double)max);}
 int Nearest(double x){return Math.Max(start,Math.Min(start+span-1,start+(int)Math.Round((x-60)*(span-1)/W)));}
 void Draw(){
  if(map==null||map.id<0||W<50||H<50)return;plot.Children.Clear();
  var series=new[]{basis,other,work};string[] colors={"#8FA7C4","#FFB363","#5BE2BB"};
  if(held<0)max=Math.Max(1,(int)Math.Ceiling(series.Where(b=>b!=null).Max(b=>Enumerable.Range(start,span).Max(i=>map.Read(b,i)))*1.09));
  if(surface){
   Func<int,int,Point> pt=(i,v)=>{
    double x=i/map.y/(map.x-1.0)-.5,z=i%map.y/(map.y-1.0)-.5;
    return new Point(60+W*(.5+.64*(x*Math.Cos(angle)-z*Math.Sin(angle))),18+H*(.715+.32*(x*Math.Sin(angle)+z*Math.Cos(angle))-.46*v/max));};
   for(int i=0;i<map.Len;i++){
    if(i%map.y==0||i>=map.Len-map.y)Line(pt(i,0),pt(i,map.Read(work,i)),"#40566C");
    if(i>=map.y)Line(pt(i-map.y,0),pt(i,0),"#314255");
    if(i%map.y!=0)Line(pt(i-1,0),pt(i,0),"#314255");
   }
   for(int k=0;k<3;k++){
    var b=series[k];if(b==null)continue;
    for(int i=0;i<map.Len;i++){
     var p=pt(i,map.Read(b,i));if(i>=map.y)Line(pt(i-map.y,map.Read(b,i-map.y)),p,colors[k],1.5);
     if(i%map.y!=0)Line(pt(i-1,map.Read(b,i-1)),p,colors[k],1.5);
    }
   }
   Caption("Вращение  •  ЛКМ        "+map.axes+"   /   RAW",14,8,"#B4C5DA");
   foreach(int i in Selection()){var p=pt(i,map.Read(work,i));Caption("●",p.X-4,p.Y-8,"#FFE788");}
   return;
  }
  for(int j=0;j<=4;j++){
   double y=17+H*j/4;Line(new Point(60,y),new Point(W+60,y),"#324255");Caption(((int)Math.Round(max*(4-j)/4.0)).ToString(),10,y-8,"#ABC2DB");
  }
  for(int j=0;j<=Math.Min(8,span-1);j++){
   int i=start+(int)Math.Round((span-1)*j/(double)Math.Max(1,Math.Min(8,span-1)));double x=X(i);
   Line(new Point(x,17),new Point(x,17+H),"#304055");Caption((map.id>0&&map.y==1?Axis(map.header)[i]:i).ToString(),x-7,H+21,"#ABC2DB");
  }
  for(int k=0;k<3;k++){
   var b=series[k];if(b==null)continue;
   var l=new System.Windows.Shapes.Polyline{Stroke=ColorOf(colors[k]),StrokeThickness=k==2?2.4:1.7};
   if(k==0)l.StrokeDashArray=new DoubleCollection{4,3};
   for(int i=start;i<start+span;i++){
    double x=X(i),y=Y(k==2&&held==i&&preview.HasValue?preview.Value:map.Read(b,i));l.Points.Add(new Point(x,y));
    if(span<=32)Caption("●",x-4,y-8,colors[k]);
   }
   plot.Children.Add(l);
  }
  if(map.id==0&&coverage!=null)DrawCoverage();
  foreach(int i in Selection().Where(i=>i>=start&&i<start+span))Line(new Point(X(i),18),new Point(X(i),H+17),"#55FBB84F",Math.Max(2,W/span));
 }
 void Graph(){
  plot.SizeChanged+=(s,e)=>Draw();
  plot.MouseWheel+=(s,e)=>{if(surface||plot.IsMouseCaptured||map.Len<5)return;int i=Nearest(e.GetPosition(plot).X),n=Math.Max(4,Math.Min(map.Len,(int)Math.Round(span*(e.Delta>0?.7:1.4))));
   start=Math.Max(0,Math.Min(map.Len-n,i-(int)Math.Round((i-start)*(n-1.0)/(span-1))));span=n;Draw();};
  plot.MouseDown+=(s,e)=>{
   var p=e.GetPosition(plot);mx=p.X;my=p.Y;origin=start;pan=e.ChangedButton==MouseButton.Right;
   if(!surface&&!pan){
    int i=Nearest(mx);held=i;preview=null;grid.SelectedCells.Clear();
    grid.SelectedCells.Add(new DataGridCellInfo(grid.Items[i/cols],grid.Columns[i%cols]));grid.ScrollIntoView(grid.Items[i/cols],grid.Columns[i%cols]);
   }
   plot.CaptureMouse();
  };
  plot.MouseMove+=(s,e)=>{
   if(map==null||map.id<0||W<50)return;var p=e.GetPosition(plot);
   if(!plot.IsMouseCaptured){if(!surface){int i=Nearest(p.X);Text("status",UnitHint(map.Read(work,i))+(map.id==0&&coverage!=null?"Кадров "+coverage[i]+"    ":"")+"#"+i+"     0x"+map.At(i).ToString("X4")+"     RAW "+map.Read(work,i)+"     База "+map.Read(basis,i)+(other==null?"":"     Сравнение "+map.Read(other,i)+"     Δ "+(map.Read(work,i)-map.Read(other,i))));}return;}
   if(surface){angle+=(p.X-mx)*.01;mx=p.X;}
   else if(pan)start=Math.Max(0,Math.Min(map.Len-span,origin-(int)((p.X-mx)*span/W)));
   else if(held>=0){
    if(!preview.HasValue&&Math.Abs(p.X-mx)>Math.Abs(p.Y-my)){
     int i=Nearest(p.X);range=true;selecting=true;grid.SelectedCells.Clear();
     for(int n=Math.Min(i,held);n<=Math.Max(i,held);n++)grid.SelectedCells.Add(new DataGridCellInfo(grid.Items[n/cols],grid.Columns[n%cols]));selecting=false;
    }else if(!range&&Math.Abs(p.Y-my)>3){
     preview=Math.Min(map.Step==1?255:65535,Math.Max(0,map.Read(work,held)+(int)Math.Round((my-p.Y)*max/H)));Text("status","Ячейка "+held+"    →    "+preview);
    }
   }Draw();
  };
  plot.MouseUp+=(s,e)=>{int i=held;int? v=preview;plot.ReleaseMouseCapture();if(i>=0&&v.HasValue)Safe(()=>Change(new[]{i},(n,x)=>v.Value));};
  plot.LostMouseCapture+=(s,e)=>{held=-1;preview=null;range=false;pan=false;Draw();};
 }
 bool range,selecting;
 void CompareSummary(){
  var b=other??basis;string outp=String.Join("\n",all.Select(m=>new{m,n=Enumerable.Range(0,m.Len).Count(i=>m.Read(b,i)!=m.Read(work,i))}).Where(t=>t.n!=0).Select(t=>t.m.pos.ToString("X4")+"    "+t.m+"    •    "+t.n));
  string str="Сравнение с "+(other==null?"базой":refLabel)+"\n6AF8    "+b[0x6af8].ToString("X2")+" → "+work[0x6af8].ToString("X2")+"\nОтличий в диапазоне кода 0000–69FF    "+Enumerable.Range(0,0x6a00).Count(i=>b[i]!=work[i])+"\n\n"+outp;
  new Window{Owner=win,Title="Сравнение карт",Width=560,Height=480,WindowStartupLocation=WindowStartupLocation.CenterOwner,Content=new TextBox{Text=str,IsReadOnly=true,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,FontSize=15,Padding=new Thickness(12)}}.ShowDialog();
 }
 void Tools(){
  var stack=new StackPanel{Margin=new Thickness(14)};
  var w=new Window{Owner=win,Title="Стенд и журналы",Width=480,SizeToContent=SizeToContent.Height,Content=stack,WindowStartupLocation=WindowStartupLocation.CenterOwner};
  var liveBtn=new Button{Content="Онлайн 951 • K-Line 14400 (все карты, трейсер, команды)",Margin=new Thickness(4,4,4,10),Padding=new Thickness(10,8,10,8),Background=ColorOf("#1E6F5C"),Foreground=Brushes.White,FontWeight=FontWeights.SemiBold};
  liveBtn.Click+=(s,e)=>{w.Close();Safe(OpenOnline951);};
  stack.Children.Add(liveBtn);
  stack.Children.Add(new TextBlock{Text="Отдельные программы для изолированного стенда. Используй парный BIN. Проект автоматически не передаётся.",TextWrapping=TextWrapping.Wrap,Margin=new Thickness(6)});
  foreach(var p in new[]{"ENG7951_Studio_v3.exe","FAST14400/Studio_FAST14400.exe","UDK/2400/Studio_UDK_2400.exe","UDK/14400/Studio_UDK_14400.exe","UDK/Report.exe"}){
   string path=Path.GetFullPath("../ENG7951/"+p);var b=new Button{Content=p,Margin=new Thickness(4),IsEnabled=File.Exists(path)};
   b.Click+=(s,e)=>Safe(()=>Process.Start(new ProcessStartInfo(path){WorkingDirectory=Path.GetDirectoryName(path)}));stack.Children.Add(b);
  }w.ShowDialog();
 }
 byte[] Transfer(byte[] target){
  var b=Clone(target);
  foreach(var m in all)for(int i=0;i<m.Len;i++)if(m.Read(work,i)!=m.Read(basis,i)){
   if(m.id>0)Require(work.Skip(m.header).Take(m.pos-m.header).SequenceEqual(b.Skip(m.header).Take(m.pos-m.header)),"Разные оси у карты "+m.id);
   m.Put(b,i,m.Read(work,i));
  }

  int mask=(basis[0x6af8]^work[0x6af8])&132;b[0x6af8]=(byte)((target[0x6af8]&~mask)|(work[0x6af8]&mask));
  return b;
 }
 void FlagInfo(){
  string[] desc={"Нет описания","8F94–8FAB   •   A8.3 и бит 1 → B8.6","C61B → C620   •   лямбда, также 95CD","Нет описания","Нет описания","Нет описания","Нет описания","8DEC → 8DF1   •   проверка B9.2"};
  MessageBox.Show(win,"Байт 6AF8    /    CPU EAF8\nБит     База → Проект     Назначение или ссылка\n\n"+String.Join("\n",Enumerable.Range(0,8).Select(i=>i+"            "+((basis[0x6af8]>>i)&1)+"   →   "+((work[0x6af8]>>i)&1)+"          "+desc[i]))+"\n\nРедактируются биты 2 и 7. Бит 2 затрагивает также B8EC, B942 и B97E.\nБит 7 разрешает C7.2 при B9.2 = 1. Задействованы 4303–4306 и 4307[R38].\nЭто отдельный механизм, он не включает связь ENG7951.","Конфигурация 7951");
 }
 int[] ParseCsv(string[] lines){
  var v=Enumerable.Repeat(-1,map.Len).ToArray();
  foreach(var row in lines){
   if(String.IsNullOrWhiteSpace(row)||row=="adc;raw"||row=="index;raw")continue;
   var t=row.Split(';');Require(t.Length==2,"Нужны пары индекс и RAW через точку с запятой");
   int i=int.Parse(t[0]),n=int.Parse(t[1]);
   Require(i>=0&&i<v.Length&&v[i]==-1&&n>=0&&n<=(map.Step==2?65535:255),"Повтор или недопустимая пара "+row);v[i]=n;
  }
  Require(v.All(n=>n>=0),"Нужны все "+map.Len+" значений");return v;
 }
 void Init(){
  Require(Hash(File.ReadAllBytes("Catalog3.json"))==Known.Catalog,"Каталог изменён");
  all=json.Deserialize<List<Map>>(File.ReadAllText("Catalog3.json"));
  all.Insert(0,new Map{id=0,name="ДМРВ",x=256,y=1,pos=0x6bfc,axes="АЦП",group="ДМРВ",related="6A16,6BB4,6BB6,6BB8,6BD4"});
  foreach(var path in Directory.GetFiles("Banks","*.dat")){var b=File.ReadAllBytes(path);Require(Known.Banks.Contains(Hash(b)),"Повреждена база "+path);banks.Add(Path.GetFileNameWithoutExtension(path),b);}
  using(var fs=File.OpenRead("Studio31.xaml"))win=(Window)XamlReader.Load(fs);
  plot=C<Canvas>("plot");grid=C<DataGrid>("grid");list=C<ListBox>("maps");profiles=C<ComboBox>("profile");lambda=C<CheckBox>("lambda");
  string defBank=banks.ContainsKey("951 Full Online 14400")?"951 Full Online 14400":"Личная 7951";
  profiles.ItemsSource=banks.Keys;profiles.SelectedItem=defBank;
  Btn("create",()=>{if(Discard()){string k=(string)profiles.SelectedItem;Load(banks[k],k);}});
  GroupInit();
  trim=C<CheckBox>("trim");
  trim.Click+=(s,e)=>{if(guard)return;trim.IsChecked=(work[0x6af8]&128)!=0;
   if(Ask("Бит 7 влияет на штатные поправки топлива и других расчётов при B9.2. Это не переключатель K-Line. Изменить разрешение?"))Safe(()=>{var b=Clone(work);b[0x6af8]^=128;Commit(b);});};
  Btn("logs",ChooseLog);Btn("details",Details);
  Btn("flags",FlagInfo);
  Btn("switchbase",()=>{
   string k=(string)profiles.SelectedItem;var t=banks[k];var v=Transfer(t);
   Require(!work.SequenceEqual(basis),"В проекте пока нет правок.");
   if(Ask("Создать проект на основе «"+k+"»? Переносятся только изменённые ячейки и изменённые флаги. Все остальные калибровки будут из выбранной базы. История текущего проекта закроется.")){
    int id=map.id;Load(t,k,null,id);Commit(v);
   }
  });
  Btn("open",()=>Open(false));Btn("compare",()=>Open(true));Btn("clear",()=>{other=null;View();});
  Btn("save",()=>{var p=Choose(true,"Проект Studio|*.m31","project.m31");if(p!=null){Write(p,System.Text.Encoding.UTF8.GetBytes(ProjectText()));saved=Hash(work);View();Text("status","Сохранено   "+p);}});
  Btn("export",Export);Btn("undo",()=>History(past,future));Btn("redo",()=>History(future,past));
  Btn("diff",CompareSummary);Btn("tools",OpenOnline951);
  foreach(var key in new[]{"set","add","pct","smooth","reset"})Btn(key,()=>Edit(key));
  Btn("take",()=>{AxisMatch();if(Ask("Заменить всю карту «"+map.name+"» значениями из "+refLabel+"?"))Change(Enumerable.Range(0,map.Len).ToArray(),(i,x)=>map.Read(other,i));});
  Btn("fit",()=>{span=map.Len;start=0;angle=-.62;Draw();});Btn("mode",()=>{surface=!surface;span=map.Len;start=0;Draw();});
  Btn("import",()=>{var path=Choose(false,"Карта CSV|*.csv","");if(path==null)return;var a=ParseCsv(File.ReadAllLines(path));if(Ask("Заменить "+map.Len+" значений «"+map.name+"» по индексам? CSV не содержит осей."))Change(Enumerable.Range(0,map.Len).ToArray(),(i,v)=>a[i]);});
  Btn("csv",()=>{var path=Choose(true,"Таблица CSV|*.csv","map_"+map.pos.ToString("X4")+".csv");if(path!=null)Write(path,System.Text.Encoding.UTF8.GetBytes((map.id==0?"adc":"index")+";raw\r\n"+String.Join("\r\n",Enumerable.Range(0,map.Len).Select(i=>i+";"+map.Read(work,i)))));});
  Btn("paste",()=>{var a=Clipboard.GetText().Split(new[]{'\r','\n','\t',' ',';'},StringSplitOptions.RemoveEmptyEntries).Select(int.Parse).ToArray();var c=Selection();Require(a.Length==c.Length,"Выдели столько же ячеек, сколько скопировано чисел.");int j=0;Change(c,(i,v)=>a[j++]);});
  C<CheckBox>("freeze").Click+=(s,e)=>{
   if(guard)return;
   bool stop=work[0x6ad2]!=255;
   C<CheckBox>("freeze").IsChecked=!stop;
   var next=AdaptMode(work,basis,stop);
   if(Ask("Изменить 6AD2 с "+work[0x6ad2]+" на "+next[0x6ad2]+"?\n"+(stop?"Блокируется накопление 410E–4118 через CBB3. Старые значения, сбросы и 44EA остаются.":"Вернётся порог базы (168 при базе 255). Для возврата к собственной правке используй отмену.")+"\nРежим проверен только в модели 7951."))Safe(()=>{Commit(next);if(map.pos==0x6ad2)C<TextBox>("value").Text=work[0x6ad2].ToString();});
  };
  lambda.Click+=(s,e)=>{if(!guard)Safe(()=>{var b=Clone(work);b[0x6af8]^=4;Commit(b);});};
  list.SelectionChanged+=(s,e)=>Select();C<TextBox>("search").TextChanged+=(s,e)=>Filter();
  grid.SelectedCellsChanged+=(s,e)=>{if(!selecting&&work!=null){var a=Selection();if(a.Length>0)Text("status",UnitHint(map.Read(work,a[0]))+"Выделено   "+a.Length+"     /     "+a.First()+" … "+a.Last()+"     •     Введи число и выбери действие");Draw();}};
  Graph();win.Closing+=(s,e)=>e.Cancel=!Discard();
  win.PreviewKeyDown+=(s,e)=>{if(Keyboard.Modifiers==ModifierKeys.Control&&!(Keyboard.FocusedElement is TextBox)){if(e.Key==Key.Z)History(past,future);if(e.Key==Key.Y)History(future,past);}};
  Load(banks[defBank],defBank);
 }
 void Test(){
  foreach(var pair in banks){
   Load(pair.Value,pair.Key);
   foreach(Map m in all){
    if(m.id>0){Require(Axis(m.header).Length==m.x,"ось X");if(m.y>1)Require(Axis(m.header+2+m.x).Length==m.y,"ось Y");}
    var a=Clone(work);for(int j=0;j<m.Len;j++)m.Put(a,j,m.Read(work,j));Require(a.SequenceEqual(work),m.name);
   }
   Seal(work);
   var enabled=Clone(work);enabled[0x6af8]|=4;
   var blocked=AdaptMode(enabled,basis,true);
   Require(Seal(blocked)[0x6ad2]==255&&AdaptMode(blocked,basis,false).SequenceEqual(enabled),"adapt switch");
   Commit(blocked);Require(C<CheckBox>("freeze").IsChecked==true&&lambda.IsChecked==true,"mode");
   History(past,future);Require(work.SequenceEqual(basis),"mode undo");
  }
  Load(banks["Личная 7951"],"Личная 7951");var initial=Clone(work);
  Change(Enumerable.Range(80,41).ToArray(),(i,v)=>v+1);var edited=Clone(work);
  History(past,future);Require(work.SequenceEqual(initial),"undo");History(future,past);Require(work.SequenceEqual(edited),"redo");
  var changed=Clone(work);changed[0x6af8]^=4;Commit(changed);OpenProject(ProjectText());Require(work.SequenceEqual(changed),"project");
  var tf=Clone(work);tf[0x6af8]^=128;Commit(tf);Require(trim.IsChecked==true&&Seal(work)[0x6af8]==252,"trim");History(past,future);
  var dest=banks["УДК 14400"];var transfer=Transfer(dest);
  Require(Identify(transfer)=="УДК 14400"&&transfer[0x6af8]==(dest[0x6af8]|4)&&Word(transfer,0x6c9c)==Word(work,0x6c9c)&&Word(transfer,0x6c9a)==Word(dest,0x6c9a),"transfer");
  var output=Seal(work);
  string tmp=Path.Combine(Path.GetTempPath(),Guid.NewGuid()+".bin");
  try{Write(tmp,output.Concat(output).ToArray());string name;var read=Bank(tmp,out name);Require(read.SequenceEqual(output)&&Identify(read)==Identify(basis),"roundtrip");}finally{if(File.Exists(tmp))File.Delete(tmp);}
  Require(output[0x6af8]==0x7c,"lambda");
  for(int i=0;i<32768;i++)if(i!=0x6af8&&i!=0x799c&&i!=0x799d&&(i<0x6c9c||i>=0x6cee))Require(initial[i]==output[i],"diff");
  foreach(int addr in new[]{10,0x6af8,0x6efc,0x7ffc}){var bad=Clone(work);bad[addr]^=1;bool refused=false;try{Seal(bad);}catch{refused=true;}Require(refused,"bad");}
  Load(initial,"Личная 7951");other=banks["Старая 7951"];refLabel="Старая 7951";View();
  win.ShowInTaskbar=false;win.Opacity=0;win.Show();win.UpdateLayout();
  for(int i=0;i<41;i++){int k=80+i;grid.SelectedCells.Add(new DataGridCellInfo(grid.Items[k/16],grid.Columns[k%16]));}
  Edit("pct");Require(Selection().Length==41&&Word(work,0x6c9c)==(int)Math.Round(Word(basis,0x6c9c)*1.05,MidpointRounding.AwayFromZero),"group UI");
  History(past,future);Require(work.SequenceEqual(initial),"group undo");grid.SelectedCells.Clear();
  
  foreach(Map m in all){list.SelectedItem=m;Require(grid.Items.Count==(m.Len+cols-1)/cols&&grid.Columns.Count==cols,"grid "+m.id);}
  list.SelectedItem=all[0];
  var cv=ParseCsv(Enumerable.Range(0,256).Select(i=>i+";"+map.Read(work,i)).ToArray());
  Require(cv.Length==256&&cv[255]==3691,"CSV");
  foreach(int id in new[]{33,0}){
   list.SelectedItem=all.First(m=>m.id==id);win.UpdateLayout();Draw();win.UpdateLayout();
   var bmp=new RenderTargetBitmap((int)win.ActualWidth,(int)win.ActualHeight,96,96,PixelFormats.Pbgra32);bmp.Render((Visual)win.Content);
   var enc=new PngBitmapEncoder();enc.Frames.Add(BitmapFrame.Create(bmp));using(var fs=File.Create("view"+id+".png"))enc.Save(fs);
  }
  TestParameters();TestLogs();win.Close();File.WriteAllText("test.txt",banks.Count+" profiles / "+all.Count+" entries / grid + project + SHA + flag + edit + undo + redo + checksum + rejects + transfer + CSV + BIN roundtrip + UDK chart + adaptation switch OK");
 }
 [STAThread]static int Main(string[] args){
  Directory.SetCurrentDirectory(AppDomain.CurrentDomain.BaseDirectory);
  bool test=args.Contains("--test");try{var a=new Application();var s=new Studio();s.Init();if(test)s.Test();else a.Run(s.win);return 0;}
  catch(Exception e){if(test)File.WriteAllText("failure.txt",e.ToString());else MessageBox.Show(e.Message);return 1;}
 }
}
