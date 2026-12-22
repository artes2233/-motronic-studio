using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Security.Cryptography;
using System.Windows.Forms;

static class TripleIntegrationQa {
 static int checks;
 static void Check(bool v,string text){
  if(!v)throw new InvalidOperationException(text);Console.WriteLine("PASS "+text);checks++;
 }
 static Control[] All(Control c){return new[]{c}.Concat(c.Controls.Cast<Control>().SelectMany(All)).ToArray();}
 static bool Menu(MenuStrip m,string title,string child){
  return m.Items.OfType<ToolStripMenuItem>().Any(x=>x.Text==title&&x.DropDownItems.OfType<ToolStripMenuItem>().Any(i=>i.Text.StartsWith(child,StringComparison.Ordinal)&&i.Enabled));
 }
 static string Hash(Stream f){using(var h=SHA256.Create())return String.Concat(h.ComputeHash(f).Select(x=>x.ToString("x2")));}
 [STAThread] static int Main(string[] args){
  var dir=Path.GetFullPath(args[0]);var a=Assembly.LoadFrom(Path.Combine(dir,"MotronicStudio.exe"));
  PortableExecutableKinds kind;ImageFileMachine machine;a.ManifestModule.GetPEKind(out kind,out machine);
  Check(a.GetName().Version.ToString()=="1.3.6.0"&&machine==ImageFileMachine.AMD64&&(kind&PortableExecutableKinds.PE32Plus)!=0,"actual 1.3.6 Windows x64 PE");
  using(var f=a.GetManifestResourceStream("MotronicNative.Kb44Reference.html"))
   Check(f!=null&&Hash(f)=="6eede4980b1e3cdb29af7cde592f660cf40b4af88e4ac84bacf0bbd953f34bc2","exact KB44 HTML bytes embedded");
  var stat=BindingFlags.Static|BindingFlags.NonPublic;var inst=BindingFlags.Instance|BindingFlags.NonPublic;
  Func<string,Type> T=n=>a.GetType("MotronicNative."+n,true);
  Check((string)T("MonitorPin").GetField("Sha",stat).GetRawConstantValue()=="2313cc1c81b1b1b8b6183b9bbf1a54ef797d29a03855edb4677572ce602fa4f4","compiled isolation worker pin unchanged");
  var mt=T("MapMonitor");
  Check(mt.GetMethod("UiPedal",inst)!=null&&mt.GetMethod("UiFrame",inst)!=null&&mt.GetMethod("DisposeReceipt",inst)!=null,"legacy journal entrypoints preserved");
  var snaps=T("WorkerExitSnapshot");var snap=Activator.CreateInstance(snaps,true);
  var eof=Enum.Parse(T("MapFailureStage"),"StdoutEof");
  var boundary=T("MapExitEvidence");
  var fields=(string[])boundary.GetMethod("Fields",stat).Invoke(null,new[]{eof,snap,false,(object)2106L,(object)673920008L,(object)4311L});
  Check(fields.Length==15&&fields[0]=="ABORT"&&fields[1]=="BOUNDARY_V1"&&fields[2]=="STDOUT_EOF_CAUSE_UNKNOWN"&&fields[6]=="-","actual EXE emits ABORT, not OFF, for unproven EOF");
  snaps.GetField("State",inst).SetValue(snap,Enum.Parse(T("WorkerHandleState"),"Exited"));
  snaps.GetField("HasExitCode",inst).SetValue(snap,true);
  snaps.GetField("NativeStatus",inst).SetValue(snap,(uint)126);
  var kind126=(string)boundary.GetMethod("Classify",stat).Invoke(null,new[]{eof,snap,false});
  Check(kind126=="PROCESS_EXIT_OBSERVED","actual EXE does not invent timeout from exit 126");
  Check(T("IsolatedWorker").GetMethod("PeekExit",inst)!=null,"nonblocking process snapshot method compiled");
  Application.EnableVisualStyles(); Application.SetCompatibleTextRenderingDefault(false);
  using(var ui=(Form)Activator.CreateInstance(T("Studio"),inst,null,new object[]{dir},null)){
   var list=All(ui).OfType<MenuStrip>().ToArray();
   Check(list.Any(m=>Menu(m,"Справка","Экспорт справочника KB44")),"actual WinForms KB44 menu constructed");
   Check(list.Any(m=>Menu(m,"Стенд","Карты VM")),"actual WinForms Cards VM menu constructed");
  }
  Console.WriteLine("TOTAL="+checks+" WINDOW_SHOWN=0 WORKER_EXECUTIONS=0 FIRMWARE_EXECUTIONS=0");return 0;
 }
}
