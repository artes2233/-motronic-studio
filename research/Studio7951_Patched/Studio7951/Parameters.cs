using System;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Collections.Generic;
using System.Globalization;
using System.Windows.Media;
partial class Studio {
 ComboBox groups;
 bool InGroup(Map m){
  string s=groups.SelectedItem as string;
  if(s==null||s=="Все разделы")return true;
  if(s=="Только константы")return m.id<0;
  if(s=="Карты и кривые")return m.id>=0;
  if(s=="Изменено")return Enumerable.Range(0,m.Len).Any(i=>m.Read(work,i)!=m.Read(basis,i));
  return m.group==s;
 }
 void Jump(int id){
  groups.SelectedIndex=0;C<TextBox>("search").Clear();
  list.SelectedItem=all.First(m=>m.id==id);list.ScrollIntoView(list.SelectedItem);Select();
 }
 void GroupInit(){
  groups=C<ComboBox>("group");
  groups.ItemsSource=new[]{"Все разделы","Только константы","Карты и кривые","Изменено"}.Concat(all.Select(m=>m.group).Distinct().OrderBy(x=>x)).ToList();
  groups.SelectedIndex=0;groups.SelectionChanged+=(s,e)=>{Filter();if(list.Items.Count>0)list.SelectedIndex=0;};
  Btn("reads",Reads);Btn("testmaf",MafTest);
  C<TextBox>("value").KeyDown+=(s,e)=>{if(e.Key==System.Windows.Input.Key.Enter&&map.id<0){e.Handled=true;Safe(()=>Edit("set"));}};
 }
 static void CheckLimits(byte[] b){
  Require(b[0x6ac6]<=b[0x6ac5],"Окно 4643 перевёрнуто. Проверь 6AC6 и 6AC5.");
  Require(b[0x6ad5]<=b[0x6ad4],"Нижний предел 6AD5 больше 6AD4.");
  Require(Word(b,0x6bc2)<=Math.Min(Word(b,0x6bc0),Word(b,0x6bc4)),"Минимум 44DE выше одного из пределов 44E0.");
  Require(Math.Max(b[0x6ac1],b[0x6ac2])+b[0x6ac3]<=255,"Сумма порога D4 и гистерезиса переполняет байт.");
 }
 string Expansion(Map m){
  int v=m.Read(work,0);
  switch(m.pos){
   case 0x6a6b:return "При пуске    44CE = 44D0 = "+v*50;
   case 0x6a18:return "При гипотезе ×4   ≈ "+(v/4.0).ToString("0.##")+" об/мин    •    проверяется R40 > "+v;
   case 0x6a22:case 0x6a24:return "Значение int16    "+(short)v;
   case 0x6bb8:return "При 4472 = 4000 динамический предел    "+((long)v*4000/65536);
   case 0x6bba:case 0x6bd5:return "При CD < "+work[0x6bd5]+" берётся "+work[0x6bba]+", иначе "+work[0x6bbb];
   case 0x6bd4:return v==255?"Счётчик байтовый. При 255 переход по превышению невозможен.":"Переход из нуля при непрерывном превышении    "+(v+1)+"-я проверка";
   case 0x6bbc:return v==65535?"16-битное превышение недостижимо":"При непрерывном счёте от нуля    "+(v+1)+"-я проверка";
   case 0x6ac4:case 0x6ac5:case 0x6ac6:return "Окно 4643    "+work[0x6ac6]+" … "+work[0x6ac5]+"    •    C0.6 при 4643 ≥ "+work[0x6ac4];
   case 0x6ac1:case 0x6ac2:case 0x6ac3:return "При B7.6 = 0 нужен D4 > "+(work[0x6ac1]+work[0x6ac3])+" или > "+(work[0x6ac2]+work[0x6ac3])+" по B6.1";
   case 0x6aca:case 0x6acb:return "После сдвига вправо   "+(v>>1);
   case 0x6ace:case 0x6acf:return work[0x6ace]>=work[0x6acf]?"Окно пустое. CD3D не устанавливает C2.2.":"Допустимый D2    "+work[0x6ace]+" … "+(work[0x6acf]-1);
   case 0x6a1c:case 0x6bc0:case 0x6bc2:case 0x6bc4:return "RAW / 32768 = "+(v/32768.0).ToString("0.00000")+"    •    значение отдельного слагаемого";
   case 0x6bb4:case 0x6bb6:return "Диапазон 457C    "+Word(work,0x6bb6)+" … "+Word(work,0x6bb4)+" включительно";
   default:return "Физическая единица не установлена. Изменяется только значение RAW.";
  }
 }
 void Parameters(){
  bool scalar=map.id<0;
  C<Border>("param").Visibility=scalar?Visibility.Visible:Visibility.Collapsed;
  foreach(var n in new[]{"add","pct","set","reset","paste","import"})C<Button>(n).IsEnabled=!map.locked;
  C<Button>("smooth").IsEnabled=!scalar;C<Button>("take").IsEnabled=other!=null&&!map.locked;
  C<TextBox>("value").IsEnabled=!map.locked;
  if(!scalar)return;
  int raw=map.Read(work,0);
  Text("raw",raw+"    /    0x"+raw.ToString(map.Step==1?"X2":"X4")+"      База   "+map.Read(basis,0)+(other==null?"":"      Сравнение   "+map.Read(other,0)));
  Text("derived",Expansion(map));Text("explain",map.note);
  Text("sites",map.sites);
  var buttons=C<WrapPanel>("related");buttons.Children.Clear();
  foreach(var n in map.related.Split(new[]{','},StringSplitOptions.RemoveEmptyEntries)){
   int id=int.Parse(n);var btn=new Button{Content="№"+id+"   "+all.First(x=>x.id==id).name};btn.Click+=(s,e)=>Jump(id);buttons.Children.Add(btn);
  }
  Text("info","Файл "+map.pos.ToString("X4")+"    •    CPU "+(map.pos+32768).ToString("X4")+"    •    "+(map.Step==1?"uint8":"uint16 LE")+"    •    "+(map.locked?"Только просмотр":"Ввод RAW + Enter"));
  if(grid.SelectedCells.Count==0)grid.SelectedCells.Add(new DataGridCellInfo(grid.Items[0],grid.Columns[0]));
 }
 class RefRow {
  public string Адрес{get;set;} public string CPU{get;set;} public string Чтение{get;set;} public int Бит{get;set;} public int RAW{get;set;} public int База{get;set;} public string Сравнение{get;set;} public string Параметр{get;set;}
 }
 List<RefRow> AllReads(){
  Require(Hash(File.ReadAllBytes("scalar_reads.csv"))==Known.Reads,"Каталог чтений изменён.");
  var rows=new List<RefRow>();
  foreach(string l in File.ReadLines("scalar_reads.csv").Skip(1)){
   var r=l.Split(';');int a=Convert.ToInt32(r[0],16);int w=int.Parse(r[1]);
   Func<byte[],int> val=b=>w==1?b[a]:Word(b,a);Map m=all.FirstOrDefault(t=>t.pos==a&&t.id<0);
   rows.Add(new RefRow{Адрес=r[0],CPU=r[2],Чтение=r[3],Бит=w*8,RAW=val(work),База=val(basis),Сравнение=other==null?"—":val(other).ToString(),Параметр=m==null?"Справка":m.name});
  }return rows;
 }
 Window Dialog(string title,DockPanel d){
  d.Margin=new Thickness(14);
  return new Window{Title=title,Owner=win,WindowStartupLocation=WindowStartupLocation.CenterOwner,Width=1010,Height=590,MinWidth=740,MinHeight=400,Background=ColorOf("#16212F"),Content=d,Foreground=Brushes.White,FontSize=14};
 }
 DataGrid Results(){return new DataGrid{IsReadOnly=true,AutoGenerateColumns=true,CanUserAddRows=false,RowHeight=27,FontSize=13,Foreground=Brushes.Black,AlternatingRowBackground=ColorOf("#E8F1F8"),HeadersVisibility=DataGridHeadersVisibility.Column};}
 void Reads(){
  var rows=AllReads();var d=new DockPanel();var w=Dialog("Чтения констант 7951    •    двойной щелчок открывает параметр",d);
  var q=new TextBox{Padding=new Thickness(7),Margin=new Thickness(0,0,0,9),ToolTip="Поиск по смещению, CPU, инструкции или имени"};
  DockPanel.SetDock(q,Dock.Top);d.Children.Add(q);
  var count=new TextBlock{Margin=new Thickness(0,0,0,9)};DockPanel.SetDock(count,Dock.Top);d.Children.Add(count);
  var g=Results();d.Children.Add(g);
  Action update=()=>{var r=rows.Where(x=>(x.Адрес+" "+x.CPU+" "+x.Чтение+" "+x.Параметр).IndexOf(q.Text.Trim(),StringComparison.OrdinalIgnoreCase)>=0).ToList();g.ItemsSource=r;count.Text="Найдено чтений   "+r.Count+"    /    адресов   "+r.Select(x=>x.Адрес).Distinct().Count()+"    •    Поиск по смещению, CPU и имени. Справочные строки не редактируются.";};
  q.TextChanged+=(s,e)=>update();update();
  g.MouseDoubleClick+=(s,e)=>{var x=g.SelectedItem as RefRow;if(x==null)return;var m=all.FirstOrDefault(t=>t.pos.ToString("X4")==x.Адрес&&t.id<0);if(m!=null){w.Close();Jump(m.id);}};
  w.ShowDialog();
 }
 class LimitRow {
  public int АЦП{get;set;}public int Проект{get;set;}public int База{get;set;}public int Дельта{get;set;}public string Сравнение{get;set;}public int Предел{get;set;}public string Проверка{get;set;}public string Спад{get;set;}
 }
 List<LimitRow> Limits(int speed){
  int limit=(int)((long)speed*Word(work,0x6bb8)/65536);var m=all[0];
  return Enumerable.Range(0,256).Select(i=>{
   int v=m.Read(work,i);return new LimitRow{АЦП=i,Проект=v,База=m.Read(basis,i),Дельта=v-m.Read(basis,i),Сравнение=other==null?"—":m.Read(other,i).ToString(),Предел=limit,Спад=i>0&&v<m.Read(work,i-1)?"Да":"",
    Проверка=v<Word(work,0x6bb6)?"Ниже минимума":v>Word(work,0x6bb4)?"Выше максимума":v>limit?"Счётчик 46C6":"В пределах"};
  }).ToList();
 }
 void MafTest(){
  var d=new DockPanel();var w=Dialog("ДМРВ    /    Проверка всех 256 узлов",d);
  var top=new StackPanel{Orientation=Orientation.Horizontal};DockPanel.SetDock(top,Dock.Top);d.Children.Add(top);
  top.Children.Add(new TextBlock{Text="4472, RAW   ",VerticalAlignment=VerticalAlignment.Center});
  var speed=new TextBox{Text="4000",Padding=new Thickness(6),Width=90};top.Children.Add(speed);
  var filter=new CheckBox{Content="Только отклонения",Foreground=Brushes.White,Margin=new Thickness(18,6,0,0)};top.Children.Add(filter);
  var info=new TextBlock{Margin=new Thickness(0,10,0,10),TextWrapping=TextWrapping.Wrap};DockPanel.SetDock(info,Dock.Top);d.Children.Add(info);
  var g=Results();d.Children.Add(g);
  Action update=()=>{int n;if(!int.TryParse(speed.Text,out n)||n<0||n>65535){info.Text="Ожидается 0…65535";g.ItemsSource=null;return;}
   var rows=Limits(n);g.ItemsSource=rows.Where(r=>filter.IsChecked!=true||r.Проверка!="В пределах"||r.Спад!="").ToList();
   info.Text="Статика "+Word(work,0x6bb6)+"…"+Word(work,0x6bb4)+"    •    Динамический предел "+rows[0].Предел+"    •    Спадов "+rows.Count(r=>r.Спад!="")+"    •    Изменено "+rows.Count(r=>r.Дельта!=0)+"\nМодель при 457C = значению точки и B6.2 = 0. В реальном блоке проверяется среднее. Строка не предсказывает регистрацию ошибки. Двойной щелчок — переход к точке.";
  };speed.TextChanged+=(s,e)=>update();filter.Click+=(s,e)=>update();update();
  g.MouseDoubleClick+=(s,e)=>{var row=g.SelectedItem as LimitRow;if(row==null)return;w.Close();Jump(0);int i=row.АЦП;span=32;start=Math.Max(0,Math.Min(224,i-16));grid.SelectedCells.Clear();grid.SelectedCells.Add(new DataGridCellInfo(grid.Items[i/16],grid.Columns[i%16]));grid.ScrollIntoView(grid.Items[i/16],grid.Columns[i%16]);Draw();};w.ShowDialog();
 }
 void TestParameters(){
  Require(all.Count==151&&AllReads().Count==323,"catalog");
  Require(Limits(4000)[0].Предел==719&&Limits(24000)[255].Предел==4319,"dynamic");
  Jump(-0x6ac4);C<TextBox>("value").Text="93";Edit("set");Require(Seal(work)[0x6ac4]==93&&work[0x6ac5]==basis[0x6ac5],"byte edit");History(past,future);
  Jump(-0x6bb8);C<TextBox>("value").Text="13000";Edit("set");Require(Limits(4000)[1].Предел==793,"word edit");History(past,future);
  foreach(var p in new[]{0x6a1c,0x6ac6,0x6ad5,0x6ac3}){bool reject=false;var b=Clone(work);b[p]=255;try{Seal(b);}catch{reject=true;}Require(reject,"guard");}
  Jump(-0x6ace);Require(C<TextBox>("value").Text=="2","scalar selection");win.UpdateLayout();Draw();var bmp=new System.Windows.Media.Imaging.RenderTargetBitmap((int)win.ActualWidth,(int)win.ActualHeight,96,96,PixelFormats.Pbgra32);bmp.Render((Visual)win.Content);
  var enc=new System.Windows.Media.Imaging.PngBitmapEncoder();enc.Frames.Add(System.Windows.Media.Imaging.BitmapFrame.Create(bmp));using(var f=File.Create("scalar.png"))enc.Save(f);
 }
}
