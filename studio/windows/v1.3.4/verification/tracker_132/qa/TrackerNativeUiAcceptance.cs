using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;

internal static class TrackerNativeUiAcceptance {
 const BindingFlags Hidden=BindingFlags.Instance|BindingFlags.Public|BindingFlags.NonPublic;
 static void Need(bool b,string why){if(!b)throw new Exception(why);}
 static IEnumerable<Control> Tree(Control x){
  yield return x;
  foreach(Control child in x.Controls)foreach(var c in Tree(child))yield return c;
 }
 static void Pump(){for(int i=0;i<8;i++){Application.DoEvents();Thread.Sleep(20);}Application.DoEvents();}
 static object Read(object g,string name){return g.GetType().GetField(name,Hidden).GetValue(g);}
 static object Call(object g,string name,params object[] data){return g.GetType().GetMethod(name,Hidden).Invoke(g,data);}
 static void Record(Form f,string p){
  using(var b=new Bitmap(f.Width,f.Height)){
   using(var g=Graphics.FromImage(b))g.CopyFromScreen(f.Location,new Point(0,0),f.Size,CopyPixelOperation.SourceCopy);
   b.Save(p,ImageFormat.Png);
  }
 }
 [STAThread] public static int Main(string[] args){
  try{
   Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
   string path=Path.GetFullPath(args[0]), output=Path.GetFullPath(args[1]);Directory.CreateDirectory(output);
   var exe=Assembly.LoadFrom(Path.Combine(path,"MotronicStudio.exe"));var ty=exe.GetType("MotronicNative.Studio",true);
   using(var f=(Form)Activator.CreateInstance(ty,Hidden,null,new object[]{path},null)){
    Call(f,"LoadBin",Path.Combine(path,"data/7951-stock.bin"));f.Show();Pump();
    Need(f.Width==1344&&f.Height==756&&f.Text.Contains("1.3.2"),"A native Studio window must open on the exact release");
    var menu=Tree(f).OfType<MenuStrip>().FirstOrDefault();Need(menu!=null,"Main menu");
    var tracker=menu.Items.OfType<ToolStripMenuItem>().Single(x=>x.Text=="Трекер");
    var a=tracker.DropDownItems.OfType<ToolStripMenuItem>().Single(x=>x.Text.EndsWith("D2=30"));
    var b=tracker.DropDownItems.OfType<ToolStripMenuItem>().Single(x=>x.Text.EndsWith("D2=38"));
    var live=tracker.DropDownItems.OfType<ToolStripMenuItem>().Single(x=>x.Text=="Свежий виртуальный 405");
    var grid=Read(f,"grid") as DataGridView;
    var stand=Read(f,"smallStand") as Label;
    a.PerformClick();Pump();
    Need(grid!=null&&grid.Rows.Count==16&&grid.Columns.Count==12&&grid.ReadOnly&&stand.Text.Contains("АРХИВ")&&stand.Text.Contains("2 яч."),
     "Menu entry F425 D2=30 must show archive 2 cells");
    Record(f,Path.Combine(output,"F425_Archive_D2_30_Linux_WinForms.png"));
    b.PerformClick();Pump();
    Need(stand.Text.Contains("АРХИВ")&&stand.Text.Contains("4 яч.")&&stand.Text.Contains("7122494"),"Second archived lookup has 4 distinct cells");
    Record(f,Path.Combine(output,"F425_Archive_D2_38_Linux_WinForms.png"));
    Call(f,"SelectMap","F0FC");Pump();
    Need(stand.Text.Contains("АРХИВ")&&stand.Text.Contains("не подтверждено"),"No archive crossover into F0FC");
    live.PerformClick();Pump();
    Need(stand.Text.Contains("ВИРТУАЛЬНЫЙ")&&stand.Text.Contains("нет свежего"),"No old marker selected as live");
    b.PerformClick();Pump();
    Call(f,"SetMode","2d");Pump();
    Need(stand.Text.Contains("для таблицы стока"),"Archive proof does not draw over 2D");
    f.Close();Pump();
   }
   Console.WriteLine("PASS LINUX_XVFB_WINFORMS exact EXE; 1344x756 native menu paths, 2/4 archived cells, map/source/view separation; no VM started; Windows NOT_RUN");
   return 0;
  }catch(Exception e){Console.Error.WriteLine(e);return 1;}
 }
}
