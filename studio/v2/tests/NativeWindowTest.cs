using System;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Windows.Forms;

namespace MotronicNative {
internal static class NativeWindowTest {
 static void Need(bool value,string name){if(!value)throw new Exception(name);}
 [STAThread]static int Main(){
  var dir=Path.Combine(Path.GetTempPath(),"studio-window-"+Guid.NewGuid().ToString("N"));
  Directory.CreateDirectory(dir);var file=Path.Combine(dir,"window.txt");
  try{
   using(var form=new Form()){
    var area=Screen.PrimaryScreen.WorkingArea;
    var expected=new Rectangle(area.Left+20,area.Top+20,Math.Min(900,area.Width-40),Math.Min(650,area.Height-40));
    form.Bounds=expected;
    StudioWindowState.Save(form,file);
    form.Bounds=new Rectangle(0,0,640,480);
    StudioWindowState.Load(form,file);
    Need(form.Bounds==expected,"round trip bounds");
    form.WindowState=FormWindowState.Maximized;
    StudioWindowState.Save(form,file);
    Need(File.ReadAllText(file).EndsWith(",1"),"maximized persisted");
   }
   foreach(var bad in new[]{"broken","1,2,3","999999999999999999999,0,900,650,0","-90000,-90000,900,650,0","1,2,-1,650,0"}){
    File.WriteAllText(file,bad);
    using(var form=new Form()){
     StudioWindowState.Load(form,file);
     Need(form.StartPosition==FormStartPosition.CenterScreen,"invalid/offscreen state ignored");
    }
   }
   File.WriteAllText(file,"-10,-10,900,650,0");
   using(var form=new Form()){
    StudioWindowState.Load(form,file);
    Need(form.Left>=Screen.PrimaryScreen.WorkingArea.Left&&form.Top>=Screen.PrimaryScreen.WorkingArea.Top,"partially offscreen clamped");
   }
   using(var first=new StudioInstance()){
    Need(first.IsFirst,"first instance");
    // A mutex is reentrant on the owning thread: verify from a separate thread.
    bool duplicate=true;
    var thread=new System.Threading.Thread(()=>{
     using(var second=new StudioInstance()){duplicate=second.IsFirst;second.Activate();}
    });
    thread.Start();thread.Join();Need(!duplicate,"duplicate rejected");
   }
   using(var next=new StudioInstance()){Need(next.IsFirst,"mutex released");}
   using(var window=new StudioWindow("http://127.0.0.1:12345/",new string[0])){
    string opened=null,notice=null;
    window.ShowBrowserFallback(x=>opened=x,x=>notice=x);
    Need(opened=="http://127.0.0.1:12345/","fallback opens host in browser");
    Need(notice!=null&&notice.Contains(StudioWindow.RuntimeDownload),"fallback message has official runtime link");
    Need(window.Controls.OfType<LinkLabel>().Single().Text==StudioWindow.RuntimeDownload,"fallback clickable download");
    Need(window.Controls.OfType<TextBox>().Single().ReadOnly,"fallback manual address");
   }
   Console.WriteLine("PASS_NATIVE_WINDOW: bounds, maximized, invalid/offscreen state, single instance, browser fallback; no VM/transport");
   return 0;
  }finally{Directory.Delete(dir,true);}
 }
}
}
