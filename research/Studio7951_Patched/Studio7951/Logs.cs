using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Globalization;
partial class Studio {
 int[] coverage;
 string UnitHint(int raw){
  if(map.id==0)return "Гипотезы кг/ч   ÷4 "+(raw/4.0).ToString("0.##")+"   ÷8 "+(raw/8.0).ToString("0.###")+"     ";
  if(map.id==8)return "44D2 = "+(raw*50)+"    ";
  if(new[]{47,48,49,51,53,55,56,57,58}.Contains(map.id))return "Вклад A3DA в R20   "+(30-raw)+"    ";
  return "";
 }
 void Details(){
  if(map.id<0){MessageBox.Show(win,map.note+"\n\n"+map.sites,map.name);return;}
  string text=map.name+"    •    "+map.Len+" значений RAW\nБанк 0x"+map.pos.ToString("X4")+"    CPU 0x"+(32768+map.pos).ToString("X4")+"\n";
  if(map.id>0){
   text+="Указатель CPU "+(0xf8ce+map.id*2).ToString("X4")+"    Заголовок "+(map.header+32768).ToString("X4")+"\nДескрипторы "+map.descriptor+"\nЗагрузка R1A по сигнатуре   "+(String.IsNullOrEmpty(map.sites)?"прямая загрузка не найдена":map.sites)+"\n";
   var axes=map.axes.Split('/');int p=map.header;
   foreach(var a in axes){text+="\nR"+a+"    "+String.Join("  ",Axis(p));p+=2+work[p+1];}
   text+="\n\nПервый регистр задаёт строки матрицы, второй — столбцы. Для кривой используется одна ось. При длинной кривой таблица переносится через 16 значений.\nПроверка 363D подтверждает структуру эталона 7951. Регистр или адрес ветки не определяет физическую величину.";
  }else if(map.id==0)text+="DABB–DAD1   •   EBFC + 2 × АЦП\n457C — среднее. При 4006.2 = 1 используется 44CC.\nПорог диагностики "+Word(work,0x6bb6)+"…"+Word(work,0x6bb4)+" RAW.\nПеревод в кг/ч не подтверждён.";
  else if(map.id==-1)text+="Входит в расчёт 44D0 при B6.2 = 0. Единицы расхода форсунок по одному слову не определяются.";
  else text+="C35B–C42E   •   сравнение среднего 457C. Дополнительно действуют динамический порог и блокировки.";
  if(map.id==8)text+="\n963C–9647. В 44D2 записывается R49 × 50.";
  if(map.id==9)text+="\n964C–964F. R49 записывается в 4649. Длительность тика не подтверждена.";
  if(map.id==33)text+="\nC30F–C356. Один из путей вычисления 44CC. Выбор зависит от R27.";
  if(map.id==14)text+="\n9820–983C. Множитель R48, второй операнд выбирается через 4315.";
  if(map.id==62)text+="\nA389–A3C4. Результат ограничивается снизу через 4646 и попадает в 445A.";
  if(map.id>=70&&map.id<=75)text+="\n9BA5–9BDC. Проверяй вместе с регулятором C61B и флагом 6AF8.2.";
  if(map.related.Length>0)text+="\nСвязанные константы   "+map.related;
  var links=all.Where(x=>x.id<0 && x.related.Split(',').Contains(map.id.ToString())).ToList();
  if(links.Count==0){MessageBox.Show(win,text,"Справочник 7951");return;}
  var d=new DockPanel();var w=Dialog("Справочник 7951 • переход к константам",d);
  var panel=new StackPanel();d.Children.Add(new ScrollViewer{Content=panel});
  panel.Children.Add(new TextBlock{Text=text,TextWrapping=TextWrapping.Wrap,Foreground=ColorOf("#DEEAF4"),Margin=new Thickness(10),FontSize=15});
  foreach(var entry in links){
   var item=entry;
   var button=new Button{Content=item.pos.ToString("X4")+"    "+item.name+"    •    "+item.Read(work,0)+" RAW",HorizontalContentAlignment=HorizontalAlignment.Left,Padding=new Thickness(10),Margin=new Thickness(3)};
   button.Click+=(s,e)=>{w.Close();Jump(item.id);};panel.Children.Add(button);
  }
  w.ShowDialog();
 }
 class Sample {
  public int? a4114,correction; public int b7=-1,c1=-1,c2=-1,c5=-1,bd=-1; public double time;public int adc,raw,o2,flags,c0,b6,load,tps;public double? afr,k;
 }
 class Summary{
  public List<Sample> data=new List<Sample>();public int[] hits=new int[256];public int skip;
  public double Rate{get{return data.Count>1&&data.Last().time>0?(data.Count-1)/data.Last().time:0;}}
 }
 static int SignedWord(int v){return v>=32768?v-65536:v;}
 static Summary ReadLog(TextReader f){
  var s=new Summary();var h=(f.ReadLine()??"").TrimStart('\ufeff').Split(';');
  var names="utc op revision maf_adc maf_avg lambda4643 flags4006 flags_b6 reg_c0 load tps aem_afr aem_age_ms".Split(' ');
  bool ext=h.Contains("lambda44de");if(ext)names=names.Concat("lambda44de adapt44ea adapt4114".Split(' ')).ToArray();
  var col=names.Select(k=>Array.IndexOf(h,k)).ToArray();Require(col.Min()>=0,"Нужен CSV Studio 7951, например r0001_log.csv");
  int[] regs="reg_b7 reg_c1 reg_c2 reg_c5 reg_bd".Split(' ').Select(k=>Array.IndexOf(h,k)).ToArray();
  string revision=null,line;DateTime t0=DateTime.MinValue;
  while((line=f.ReadLine())!=null){
   var r=line.Split(';');if(r.Length!=h.Length||r[col[1]]!="0"||r[col[2]]==""){s.skip++;continue;}
   if(revision==null)revision=r[col[2]];
   Require(revision==r[col[2]],"В файле несколько ревизий. Выбери один rXXXX_log.csv из папки _data.");
   Func<int,int> val=i=>int.Parse(r[col[i]],CultureInfo.InvariantCulture);
   int adc=val(3);if(adc<0||adc>255){s.skip++;continue;}
   DateTime t=DateTime.Parse(r[col[0]],CultureInfo.InvariantCulture,DateTimeStyles.RoundtripKind);
   if(t0==DateTime.MinValue)t0=t;
   var q=new Sample{time=(t-t0).TotalSeconds,adc=adc,raw=val(4),o2=val(5),flags=val(6),b6=val(7),c0=val(8),load=val(9),tps=val(10)};
   Func<int,int> reg=i=>regs[i]<0||r[regs[i]]==""?-1:byte.Parse(r[regs[i]],CultureInfo.InvariantCulture);
   q.b7=reg(0);q.c1=reg(1);q.c2=reg(2);q.c5=reg(3);q.bd=reg(4);
   Require(s.data.Count==0||q.time>=s.data.Last().time,"Нарушен порядок времени.");
   double a,age;
   if(double.TryParse(r[col[11]],NumberStyles.Float,CultureInfo.InvariantCulture,out a)&&a>0&&double.TryParse(r[col[12]],NumberStyles.Float,CultureInfo.InvariantCulture,out age)&&age>=0&&age<=250)q.afr=a;
   if(ext){q.a4114=SignedWord(val(15));q.correction=val(13);int delta=Math.Max(-32768,Math.Min(32767,val(14)-32768+SignedWord(val(15))));q.k=Math.Max(0,Math.Min(65535,val(13)+delta))/32768.0;}
   s.data.Add(q);if((q.flags&4)==0&&(q.b6&4)==0)s.hits[adc]++;
  }
  Require(s.data.Count>0,"Нет кадров с активной ревизией и АЦП.");return s;
 }
 void DrawCoverage(){
  int top=Math.Max(1,coverage.Max());
  for(int i=start;i<start+span;i++)if(coverage[i]>0){
   double h=5+Math.Log(1+coverage[i])/Math.Log(1+top)*H*.23;
   Line(new Point(X(i),H+17),new Point(X(i),H+17-h),coverage[i]<5?"#BAF1A343":"#BD53ADEB",Math.Max(1,W/span*.82));
  }
 }
 static string OxygenState(Sample q){
  bool known=q.b7>=0&&q.c1>=0&&q.c5>=0;
  bool ok=known&&(q.b7&96)==64&&(q.c1&167)==39&&(q.c5&66)==0&&(q.b6&4)==0;
  string status=!known?"нет флагов":ok?"флаги совместимы с CA24":"нет полного набора флагов";
  string zone=q.c2<0||q.bd<0||q.b7<0?"нет данных":(q.b7&32)!=0?"B7.5":(q.bd&1)!=0?"блок BD.0":
   (q.c2&248)!=0?"блок "+String.Join(", ",Enumerable.Range(3,5).Where(i=>(q.c2&(1<<i))!=0).Select(i=>"C2."+i)):
   (q.c2&7)==0?"зона неизвестна":"зона "+(q.c2&7)+" • запись не подтверждена";
  return "УДК по кадру — "+status+"    /    410E–4118 — "+zone;
 }
 void ChooseLog(){
  string path=Choose(false,"Журнал Studio • одна ревизия|*.csv","");if(path==null)return;Summary s;
  using(var r=new StreamReader(new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.ReadWrite)))s=ReadLog(r);
  ShowSamples(path,s,false);
 }
 void ShowSamples(string path,Summary s,bool test){
  var w=new Window{Owner=win,Title="Журнал    /    "+Path.GetFileName(path),Width=970,Height=620,MinWidth=760,MinHeight=490,WindowStartupLocation=WindowStartupLocation.CenterOwner,Background=ColorOf("#10161F"),Foreground=Brushes.White};
  var dock=new DockPanel{Margin=new Thickness(20)};w.Content=dock;
  Action<FrameworkElement,Dock> add=(c,d)=>{DockPanel.SetDock(c,d);dock.Children.Add(c);};
  var b=new StackPanel{Orientation=Orientation.Horizontal};add(b,Dock.Bottom);
  var mark=new Button{Content="Показать покрытие на ДМРВ",Padding=new Thickness(12,7,12,7)};
  mark.Click+=(o,e)=>{coverage=s.hits;groups.SelectedIndex=0;C<TextBox>("search").Clear();list.SelectedItem=all[0];Select();w.Close();Text("status","Покрытие   "+Path.GetFileName(path)+"    •    Янтарный 1–4 кадра, синий ≥5. Без пуска и подстановки. Карта не изменена.");};b.Children.Add(mark);
  var clear=new Button{Content="Снять покрытие",Margin=new Thickness(12,0,0,0)};clear.Click+=(o,e)=>{coverage=null;Draw();w.Close();};b.Children.Add(clear);
  var header=new TextBlock{FontSize=16,Text=s.data.Count+" кадров     "+s.Rate.ToString("F2")+" пак/с     "+s.hits.Count(v=>v>0)+" / 256 АЦП     Alpha-N "+s.data.Count(v=>(v.flags&4)!=0)+"     Пуск "+s.data.Count(v=>(v.b6&4)!=0)+"     AFR "+s.data.Count(v=>v.afr.HasValue),Margin=new Thickness(0,0,0,12)};
  add(header,Dock.Top);
  var read=new TextBlock{FontSize=13,Foreground=ColorOf("#F7B768"),Margin=new Thickness(0,6,0,12),TextWrapping=TextWrapping.Wrap};
  add(read,Dock.Bottom);
  var axis=new TextBlock{Foreground=ColorOf("#ABBFD7"),Margin=new Thickness(84,3,0,0),Text="Время от начала   0 … "+s.data.Last().time.ToString("0.###")+" с"};add(axis,Dock.Bottom);
  var cv=new Canvas{Background=ColorOf("#192331"),ClipToBounds=true};dock.Children.Add(cv);
  var data=s.data;double end=Math.Max(.001,data.Last().time);
  Func<Sample,double?>[] fn={q=>q.adc,q=>q.raw,q=>q.o2,q=>q.afr,q=>q.k};
  string[] labels={"АЦП","457C","УДК","AFR","K"};
  var marker=new System.Windows.Shapes.Line{Stroke=Brushes.White,Opacity=.7};
  Action<int> show=i=>{
   Sample q=data[i];marker.X1=marker.X2=84+q.time/end*(cv.ActualWidth-100);marker.Y2=cv.ActualHeight;
   read.Text=q.time.ToString("F3")+" с     "+String.Join("     ",labels.Select((l,j)=>l+" "+(fn[j](q).HasValue?fn[j](q).Value.ToString("0.#####"):"—")))+"     TPS "+q.tps+"     D2 "+q.load+((q.flags&4)!=0?"     Alpha-N":"")+"\n"+OxygenState(q)+(q.a4114.HasValue?"    •    44DE "+q.correction+"   4114 "+q.a4114+(i>0&&data[i-1].a4114!=q.a4114?" (изменение)":""):"")+"\nAFR возрастом до 250 мс. K показан без проверки активности контура. Покрытие не подтверждает пригодность для настройки.";
  };
  cv.SizeChanged+=(o,e)=>{
   cv.Children.Clear();double h=cv.ActualHeight/5;
   for(int j=0;j<5;j++){
    var getter=fn[j];var valid=data.Where(q=>getter(q).HasValue).Select(q=>getter(q).Value).ToList();
    double min=valid.Count==0?0:valid.Min(),max=valid.Count==0?1:valid.Max();
    var text=new TextBlock{Text=labels[j]+"\n"+(valid.Count==0?"—":max.ToString("0.#####")+"\n"+min.ToString("0.#####")),Foreground=ColorOf("#B6CBE2")};Canvas.SetLeft(text,10);Canvas.SetTop(text,j*h+6);cv.Children.Add(text);
    var geom=new StreamGeometry();using(var g=geom.Open()){bool connect=false;double last=0;
     foreach(var q in data){var v=getter(q);if(!v.HasValue){connect=false;continue;}
      var p=new Point(84+q.time/end*(cv.ActualWidth-100),j*h+8+(h-16)*(max==min?.5:(max-v.Value)/(max-min)));
      if(!connect||q.time-last>Math.Max(1,3/Math.Max(1,s.Rate))){g.BeginFigure(p,false,false);g.LineTo(new Point(p.X+1,p.Y),true,false);}else g.LineTo(p,true,false);
      last=q.time;connect=true;
     }
    }geom.Freeze();cv.Children.Add(new System.Windows.Shapes.Path{Data=geom,Stroke=ColorOf(new[]{"#62E3C2","#70BCFF","#F4BC68","#E693CB","#C8ACFF"}[j]),StrokeThickness=1.7});
   }
   cv.Children.Add(marker);show(0);
  };
  cv.MouseMove+=(o,e)=>{double t=end*(e.GetPosition(cv).X-84)/(cv.ActualWidth-100);int a=0,z=data.Count-1;while(a<z){int mid=(a+z)/2;if(data[mid].time<t)a=mid+1;else z=mid;}if(a>0&&Math.Abs(data[a-1].time-t)<Math.Abs(data[a].time-t))a--;show(a);};
  if(test){
   w.ShowInTaskbar=false;w.Opacity=0;w.Show();w.UpdateLayout();
   Require(cv.Children.Count==11,"graph");
   var bmp=new System.Windows.Media.Imaging.RenderTargetBitmap(970,620,96,96,PixelFormats.Pbgra32);bmp.Render(dock);
   var enc=new System.Windows.Media.Imaging.PngBitmapEncoder();enc.Frames.Add(System.Windows.Media.Imaging.BitmapFrame.Create(bmp));using(var fs=File.Create("log-test.png"))enc.Save(fs);w.Close();
  }else w.ShowDialog();
 }
 void TestLogs(){
  string h="utc;op;revision;maf_adc;maf_avg;lambda4643;flags4006;flags_b6;reg_c0;load;tps;aem_afr;aem_age_ms;lambda44de;adapt44ea;adapt4114\n";
  string s=h+"2026-01-01T00:00:00Z;0;1;80;231;88;0;0;0;1;2;14.7;50;32768;32768;65535\n2026-01-01T00:00:01Z;0;1;81;232;96;4;0;64;1;2;15;400;32768;32768;0";
  var probe=new Sample{b7=64,c1=39,c2=17,c5=0,bd=0};
  Require(OxygenState(probe).Contains("C2.4")&&OxygenState(probe).Contains("CA24"),"gates");
  Require(OxygenState(new Sample()).Contains("нет данных"),"missing flags");
  var r=ReadLog(new StringReader(s));
  Require(r.data[0].a4114==-1&&r.data[1].a4114==0,"signed adaptation");
  var full=s.Replace("utc;","reg_b7;reg_c1;reg_c2;reg_c5;reg_bd;utc;").Replace("2026-","64;39;17;0;0;2026-");
  r=ReadLog(new StringReader(full));Require(OxygenState(r.data[0]).Contains("C2.4"),"CSV gates");ShowSamples("Тест • синтетические данные",r,true);
  foreach(var dir in new[]{"FAST14400","UDK/14400","UDK/2400"}){
   string d="../ENG7951/"+dir+"/test";if(!Directory.Exists(d))continue;
   var p=Directory.GetFiles(d,"r0001_log.csv",SearchOption.AllDirectories).OrderByDescending(f=>new FileInfo(f).Length).FirstOrDefault();
   if(p!=null)using(var f=File.OpenText(p)){var check=ReadLog(f);Require(check.data.All(t=>t.k.HasValue==dir.StartsWith("UDK")),"CSV profile");}
  }
  Require(r.hits[80]==1&&r.hits[81]==0&&r.data[0].k==32767/32768.0&&r.data[0].afr==14.7&&!r.data[1].afr.HasValue&&r.Rate==1,"log");
 }
}
