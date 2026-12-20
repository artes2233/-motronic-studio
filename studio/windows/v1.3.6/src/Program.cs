using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("Motronic Studio for Bosch 405")]
[assembly: AssemblyDescription("Native WinForms dashboard, stock BIN inspector and read-only virtual DME31 viewer")]
[assembly: AssemblyVersion("1.3.6.0")]
[assembly: AssemblyFileVersion("1.3.6.0")]

namespace MotronicNative {
internal static class Program {
 [STAThread]
 public static int Main(string[] args){
  Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
  string root=AppDomain.CurrentDomain.BaseDirectory;
  if(args.Length==2&&args[0]=="--self-test")return WinQA.Run(root,args[1]);
  if(args.Length==2&&args[0]=="--self-test-r3")return WinFreshQA.Run(root,args[1]);
  if(args.Length==2&&args[0]=="--self-test-manual")return ManualWindowsQa.Run(root,args[1]);
  try{
   using(var f=new Studio(root)){
    var fixture=Path.Combine(root,"data","7951-stock.bin");
    if(args.Length==0&&File.Exists(fixture))f.LoadBin(fixture);
    else if(args.Length==2&&args[0]=="--bin")f.LoadBin(args[1]);
    else if(args.Length>0)throw new ArgumentException("Поддерживаемые аргументы: --bin <файл>.");
    Application.Run(f);
   } return 0;
  }catch(Exception ex){MessageBox.Show(ex.Message,"Motronic Studio",MessageBoxButtons.OK,MessageBoxIcon.Error);return 1;}
 }
}
internal static class WinQA {
 static readonly List<string> passes=new List<string>();
 static readonly List<string> facts=new List<string>();
 static void Check(bool ok,string role){if(!ok)throw new Exception(role);passes.Add(role);}
 static string Example(string root,string n){return Path.Combine(root,"examples",n);}
 static void Pause(){for(int i=0;i<4;i++){Thread.Sleep(70);Application.DoEvents();}}
 static TreeNode Find(TreeNodeCollection nodes,Predicate<TreeNode> f){foreach(TreeNode n in nodes){if(f(n))return n;var c=Find(n.Nodes,f);if(c!=null)return c;}return null;}
 static void Append(string file,string[] lines,int a,int b){
  using(var s=new FileStream(file,FileMode.Append,FileAccess.Write,FileShare.Read)){
   byte[] bytes=Data.Utf8.GetBytes(String.Join("\n",lines.Skip(a).Take(b-a))+"\n");
   s.Write(bytes,0,bytes.Length);s.Flush();
  }
 }
 public static int Run(string root,string output){
  Directory.CreateDirectory(output);
  var report=Path.Combine(output,"Windows_Acceptance_RU.txt");
  try{
   string stock=Path.Combine(root,"data","7951-stock.bin");string a=Example(root,"A.events.jsonl"), b=Example(root,"B.events.jsonl"), refusal=Example(root,"Refusal.events.jsonl");
   using(var f=new Studio(root)){
    f.Show();Pause();Check(f.IsHandleCreated&&f.Visible&&f.Width==1344&&f.Height==756,"Настоящее окно WinForms 1344×756 открыто");
    Check(f.Controls.Find("WebView",true).Length==0,"У приложения нет HTML/WebView");
    f.LoadBin(stock);Check(f.Stock.Hash==Data.B25&&f.VisibleMaps==99&&f.Stock.Scalars.Count==51&&f.VisibleConstants==51,"Открыт точный стоковый B25: 99 структур / 51 поле");
    Check(f.Stock.Scalars.Count(v=>v.Named)==20,"20 подписей скаляров из KB44 (9 основных + 11 дополнительных), не физические шкалы");
    f.Filter("F20A");Check(f.VisibleMaps==1,"Поиск отфильтровал F20A до единственной структуры");
    var node=Find(f.Tree.Nodes,n=>n.Tag is Map&&((Map)n.Tag).Address=="F20A");f.Tree.SelectedNode=node;f.Filter("");
    Check(f.SelectedMap.Address=="F20A"&&f.SelectedMap.Cols*f.SelectedMap.Rows==42&&f.GridColumns*f.GridRows==42&&!f.GridWritable,"F20A выбран через TreeView: 42 подтверждённые RAW ячейки, только чтение");
    f.SetMode("2d");Check(f.View=="2d"&&f.MapValues.Length==42,"2D использует точную структуру F20A");Pause();
    f.SetMode("3d");Check(f.View=="3d"&&f.MapValues.Length==42,"3D использует ту же структуру F20A");Pause();
    f.LoadBase(stock);f.SetMode("delta");Check(f.BinDiff==0&&f.MapValues.Length==42&&f.MapValues.All(v=>v==0),"Дельта идентичных стоков: 0 из 32 768, 42 нулевые ячейки");
    f.SelectScalar("EA16");Check(f.SelectedScalar.Named&&f.SelectedScalar.Value(f.Stock.Bytes)==43478&&f.GridRows==1&&!f.GridWritable,"EA16 отображается как RAW 43478, изменение недоступно");
    var syntheticBin=Path.Combine(output,"TEST_SYNTHETIC_UNKNOWN_32K.bin");File.WriteAllBytes(syntheticBin,new byte[32768]);
    f.LoadBase(syntheticBin);Check(f.BinDiff>0&&!f.BaseStock.Known,"Второй неизвестный BIN: только общий подсчёт, неизвестный профиль");
    File.Delete(syntheticBin);
    f.SetMode("grid");f.ShowDraft();int prior=f.Draft.Cells[0];f.EditFirstCellForQa(prior+1);
    Check(f.GridWritable&&f.MapValues[0]==prior+1,"Учебная карта редактируется из отдельного объекта, не BIN");
    f.UndoQa();bool undoResult=f.Draft.Cells[0]==prior;f.RedoQa();Check(undoResult&&f.Draft.Cells[0]==prior+1&&f.Draft.Export().Contains("SYNTHETIC_NOT_FOR_FLASH"),"Правка в нативной ячейке, кнопки отмены/повтора и отдельный JSON");
    f.Attach(a,true);f.AttachReference(b);
    Check(f.Feed.Archive&&f.HasCsv&&f.Feed.Session.Points.Count==120&&f.Reference.Points.Count==120&&f.Feed.Session.Id!=f.Reference.Id&&!f.Feed.Current,"Два проверенных архива A/B не смешаны и не выданы за LIVE");
    Check(f.Feed.Session.CsvBytes().SequenceEqual(File.ReadAllBytes(Example(root,"A.live.csv"))),"CSV A совпал с принятым нативным журналом побайтно");
    facts.Add("АРХИВ A: "+f.Feed.Session.Id+"  CSV SHA "+f.Feed.Session.CsvHash);
    facts.Add("АРХИВ B: "+f.Reference.Id+"  CSV SHA "+f.Reference.CsvHash);
    f.LoadBin(stock);f.SelectMap("F20A");f.WindowState=FormWindowState.Normal;Pause();
    using(var shot=new Bitmap(f.Width,f.Height)){f.DrawToBitmap(shot,new Rectangle(0,0,f.Width,f.Height));shot.Save(Path.Combine(output,"Motronic_Studio_Native_Windows.png"),ImageFormat.Png);}
    Check(File.Exists(Path.Combine(output,"Motronic_Studio_Native_Windows.png")),"Скриншот собственного нативного окна сохранён (архив A/B)");
    var linesA=File.ReadAllLines(a,Data.Utf8);var linesB=File.ReadAllLines(b,Data.Utf8);var failed=File.ReadAllLines(refusal,Data.Utf8);
    var stream=Path.Combine(output,"TEST_APPEND_NOT_FRESH_A.events.jsonl");
    File.WriteAllBytes(stream,new byte[0]);f.Attach(stream,false);Append(stream,linesA,0,1);f.UpdateOne();
    Check(!f.Feed.Current&&!f.HasCsv,"Пустой поток и STARTING не дают текущих данных");
    Append(stream,linesA,1,9);f.UpdateOne();
    Check(f.Feed.Current&&!f.HasCsv&&f.Feed.Session.Points.Count==8&&f.Metric(0)!="—"&&f.Metric(1)!="—","QA-подача сохранённых байтов: RPM и зонд видны до CLOSED (не свежий VM)");
    Append(stream,linesA,9,linesA.Length);f.UpdateOne();Check(f.HasCsv&&f.Feed.Session.Closed&&f.Feed.Session.CsvBytes().SequenceEqual(File.ReadAllBytes(Example(root,"A.live.csv"))),"Тот же run_id завершён, CSV подтверждён");
    string first=f.Feed.Session.Id;
    var stream2=Path.Combine(output,"TEST_APPEND_NOT_FRESH_B.events.jsonl");File.WriteAllBytes(stream2,new byte[0]);f.Attach(stream2,false);Append(stream2,linesB,0,12);f.UpdateOne();
    Check(f.Feed.Current&&f.Feed.Session.Id!=first&&f.Feed.Session.Points.Count==11&&!f.HasCsv&&f.Reference==null,"Подключение второго потока сбрасывает прежнюю сессию");
    Append(stream2,linesB,12,linesB.Length);f.UpdateOne();Check(f.HasCsv&&f.Feed.Session.Points.Count==120&&f.Feed.Session.CsvBytes().SequenceEqual(File.ReadAllBytes(Example(root,"B.live.csv"))),"Сеанс B замкнут и экспортируется отдельно");
    var bad=Path.Combine(output,"TEST_REFUSAL.events.jsonl");File.WriteAllBytes(bad,new byte[0]);f.Attach(bad,false);Append(bad,failed,0,failed.Length-1);f.UpdateOne();Check(f.Feed.Session.Points.Count==20&&!f.HasCsv,"До отказа только достоверные 20 полных ответов");
    Append(bad,failed,failed.Length-1,failed.Length);f.UpdateOne();Check(f.Feed.Session.Status=="UNKNOWN"&&!f.HasCsv&&f.Metric(0)=="—"&&f.Metric(1)=="—","UNKNOWN гасит текущие значения и запрещает CSV");
    var other=Path.Combine(output,"TEST_MIXED.events.jsonl");File.WriteAllBytes(other,new byte[0]);f.Attach(other,false);Append(other,linesA,0,1);f.UpdateOne();Append(other,linesB,1,2);f.UpdateOne();
    Check(f.Feed.Failed&&!f.HasCsv&&f.Metric(0)=="—","Подмена run_id отвергнута");
    var cut=Path.Combine(output,"TEST_PARTIAL.events.jsonl");File.WriteAllBytes(cut,new byte[0]);f.Attach(cut,false);Append(cut,linesA,0,8);
    File.AppendAllText(cut,linesA[8].Substring(0,linesA[8].Length/2),Data.Utf8);f.UpdateOne();
    Check(f.Feed.Session.Points.Count==7&&!f.HasCsv&&f.Metric(1)=="—","Недописанная строка не публикует показание");
    Check(Data.Sha(File.ReadAllBytes(stock))==Data.B25,"Исходный B25 после приёмки не изменён");
    f.Close();
   }
   File.WriteAllLines(report,new[]{"PASS_WINDOWS_NATIVE_UI_AND_R3_FILE_CONTRACT_ONLY","OS: "+Environment.OSVersion+"; CLR: "+Environment.Version+"; WinForms interactive: "+Environment.UserInteractive,
     "R3 stream QA: ARCHIVED_NATIVE_BYTES_APPEND_TEST, not fresh Windows VM. WSL/ADS NOT RUN.","No network, physical ECU, ROM writes or tuning outputs."}.Concat(facts).Concat(passes.Select(p=>"PASS | "+p)),Data.Utf8);
   return 0;
  }catch(Exception ex){
   File.WriteAllLines(report,new[]{"FAIL_WINDOWS_NATIVE","Where: "+ex}.Concat(passes.Select(p=>"PASS | "+p)),Data.Utf8);return 1;
  }
 }
}
}