using System;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Text;
using WF=System.Windows.Forms;
partial class Studio {
 static readonly string[] StandNames={"Стенд 2400","FAST 14400","УДК 2400","УДК 14400"};
 static byte[] Resource(string name){
  using(var stream=typeof(Studio).Assembly.GetManifestResourceStream(name)){
   if(stream==null)throw new IOException("Нет ресурса "+name);
   using(var mem=new MemoryStream()){stream.CopyTo(mem);return mem.ToArray();}
  }
 }
 static string ContentOf(string name){return Encoding.UTF8.GetString(Resource(name)).TrimStart('\ufeff');}
 sealed class Owner:WF.IWin32Window {public IntPtr Handle{get;set;}}
 static byte[] DoubleBank(byte[] bank){return bank.Concat(bank).ToArray();}
 byte[] MergeTables(byte[] image){
  Require(image.Length==65536&&image.Take(32768).SequenceEqual(image.Skip(32768)),"Банки расходятся");
  var bank=image.Take(32768).ToArray();
  Require(Identify(bank)==Identify(work)&&Stored(bank)==Sum(bank),"Профиль или КС не совпадает.");
  var b=Clone(work);
  Array.Copy(bank,0x6bfc,b,0x6bfc,512);Array.Copy(bank,0x6a16,b,0x6a16,2);Array.Copy(bank,0x6f71,b,0x6f71,5);
  Require(Seal(b).SequenceEqual(bank),"Изменения за пределами трёх таблиц.");
  return b;
 }
 void Stand(int index,bool test){
  string profile=StandNames[index];bool linked=Identify(work)==profile;
  byte[] image=DoubleBank(linked?Seal(work):banks[profile]);
  var owner=new Owner{Handle=new System.Windows.Interop.WindowInteropHelper(win).Handle};
  byte[] returned=null;
  switch(index){
   case 0:returned=Bench0.Studio.Host(image,owner,linked,test);break;
   case 1:returned=Bench1.Studio.Host(image,owner,linked,test);break;
   case 2:returned=Bench2.Studio.Host(image,owner,linked,test);break;
   case 3:returned=Bench3.Studio.Host(image,owner,linked,test);break;
  }
  if(returned!=null&&linked){
   var b=MergeTables(returned);
   if(test){Require(b.SequenceEqual(work),"stand roundtrip");return;}
   if(!b.SequenceEqual(work)&&Ask("Перенести локальные таблицы стенда в проект? ДМРВ, K_ti и лаг форсунок будут заменены одной отменяемой правкой. Записи в ЭБУ нет."))Commit(b);
  }
 }
 void Tools(){
  var stack=new StackPanel{Margin=new Thickness(20)};
  var w=new Window{Owner=win,Title="Стенд и анализ  •  Studio 4",Width=520,SizeToContent=SizeToContent.Height,Content=stack,WindowStartupLocation=WindowStartupLocation.CenterOwner,Background=ColorOf("#16212F"),Foreground=ColorOf("#EDF6FF")};
  Action<string> info=t=>stack.Children.Add(new TextBlock{Text=t,TextWrapping=TextWrapping.Wrap,Margin=new Thickness(4,6,4,10)});
  Action<string,Action> add=(t,action)=>{var b=new Button{Content=t,Padding=new Thickness(10,7,10,7),Margin=new Thickness(3)};b.Click+=(s,e)=>{w.Close();Safe(action);};stack.Children.Add(b);};
  string id=Identify(work);
  info("Проект   •   "+id+"\nПрофиль должен совпадать с прошивкой стенда. Соединение и запись не запускаются автоматически.");
  var pick=new ComboBox{ItemsSource=StandNames,SelectedIndex=Math.Max(0,Array.IndexOf(StandNames,id)),Margin=new Thickness(4),Height=32,VerticalContentAlignment=VerticalAlignment.Center};stack.Children.Add(pick);
  var hint=new TextBlock{TextWrapping=TextWrapping.Wrap,Foreground=ColorOf("#60DEC1"),Margin=new Thickness(4,8,4,8)};stack.Children.Add(hint);
  Action update=()=>{int i=pick.SelectedIndex;hint.Text=(i<2?"99 • обычный лог":"9A • расширенный лог УДК")+"    /    "+(i%2==0?"2400":"14400")+" бод\n"+(StandNames[i]==id?"Связан с проектом. При закрытии можно вернуть три таблицы.":"Отдельная база стенда. Данные проекта не передаются.");};
  pick.SelectionChanged+=(s,e)=>update();update();
  add("Открыть стенд  •  K-Line, AEM и демо",()=>Stand(pick.SelectedIndex,false));
  info("Анализ файлов   /   без подключения");
  add("Графики и покрытие карты ДМРВ",ChooseLog);
  add("Отчёт УДК по ревизиям и АЦП",()=>{var p=Choose(false,"Логи Studio|*.csv","");if(p!=null)MessageBox.Show(win,OxygenReport.Run(p),"УДК");});
  add("Проверить запись диагностики SRAM",()=>{var p=Choose(false,"Запись SRAM405|*.dat","");if(p!=null)MessageBox.Show(win,Sram405.Reader.Decode(File.ReadAllBytes(p)),"SRAM 405");});
  add("Папка журналов",()=>{var p=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments),"ENG7951","Logs");Directory.CreateDirectory(p);System.Diagnostics.Process.Start("explorer.exe","\""+p+"\"");});
  w.ShowDialog();
 }
 void TestUnified(){
  for(int i=0;i<4;i++){
   string id=StandNames[i];Load(banks[id],id);var a=Clone(work);a[0x6ad2]=255;Commit(a);
   Stand(i,true);
   var b=Clone(work);b[0x6bfc]^=1;Require(MergeTables(DoubleBank(Seal(b))).SequenceEqual(b),"merge");
  }
  Require(Sram405.Reader.Decode(new byte[0]).Contains("INCONCLUSIVE"),"SRAM");
 }
}
