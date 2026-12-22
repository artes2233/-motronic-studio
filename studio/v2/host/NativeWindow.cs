#if !SYNTHETIC
using System;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Diagnostics;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace MotronicNative {
// The UI thread owns the mutex until the HTTP host and its VM have been disposed.
internal sealed class StudioInstance : IDisposable {
 readonly Mutex mutex;
 readonly EventWaitHandle activate;
 System.Windows.Forms.Timer timer;
 internal readonly bool IsFirst;
 internal StudioInstance(){
  activate=new EventWaitHandle(false,EventResetMode.AutoReset,@"Local\MotronicStudio2.Activate");
  mutex=new Mutex(false,@"Local\MotronicStudio2.Instance");
  try{IsFirst=mutex.WaitOne(0);}catch(AbandonedMutexException){IsFirst=true;}
 }
 internal void Activate(){activate.Set();}
 internal void Attach(Form form){
  timer=new System.Windows.Forms.Timer{Interval=200};
  timer.Tick+=(s,e)=>{
   if(!activate.WaitOne(0))return;
   if(form.WindowState==FormWindowState.Minimized)form.WindowState=FormWindowState.Normal;
   form.Show();form.Activate();
  };
  timer.Start();
 }
 public void Dispose(){
  if(timer!=null)timer.Dispose();
  if(IsFirst)mutex.ReleaseMutex();
  mutex.Dispose();activate.Dispose();
 }
}

internal static class StudioWindowState {
 internal static void Load(Form form,string file){
  form.StartPosition=FormStartPosition.CenterScreen;
  try{
   int[] v=File.ReadAllText(file).Split(',').Select(x=>int.Parse(x,CultureInfo.InvariantCulture)).ToArray();
   if(v.Length!=5||v[2]<640||v[3]<480||v[2]>16000||v[3]>16000)return;
   var rect=new Rectangle(v[0],v[1],v[2],v[3]);
   var area=Screen.AllScreens.Select(s=>s.WorkingArea).FirstOrDefault(a=>a.IntersectsWith(rect));
   if(area.IsEmpty)return; // Removed monitor: default to the current screen.
   rect.Width=Math.Min(rect.Width,area.Width);rect.Height=Math.Min(rect.Height,area.Height);
   rect.X=Math.Max(area.Left,Math.Min(rect.X,area.Right-rect.Width));
   rect.Y=Math.Max(area.Top,Math.Min(rect.Y,area.Bottom-rect.Height));
   form.StartPosition=FormStartPosition.Manual;form.Bounds=rect;
   if(v[4]==1)form.WindowState=FormWindowState.Maximized;
  }catch(IOException){}catch(UnauthorizedAccessException){}catch(FormatException){}catch(OverflowException){}
 }
 internal static void Save(Form form,string file){
  try{
   var b=form.WindowState==FormWindowState.Normal?form.Bounds:form.RestoreBounds;
   Directory.CreateDirectory(Path.GetDirectoryName(file));
   File.WriteAllText(file,string.Join(",",new[]{b.X,b.Y,b.Width,b.Height,form.WindowState==FormWindowState.Maximized?1:0}));
  }catch(IOException){}catch(UnauthorizedAccessException){}
 }
}

internal sealed class StudioWindow : Form {
 internal const string RuntimeDownload="https://go.microsoft.com/fwlink/p/?LinkId=2124703";
 readonly string url,stateFile,smokeDir;
 WebView2 web;
 System.Windows.Forms.Timer deadline;
 internal bool SmokeFailed;
 internal StudioWindow(string url,string[] args){
  this.url=url;
  smokeDir=args.FirstOrDefault(x=>x.StartsWith("--window-smoke-dir=",StringComparison.Ordinal));
  if(smokeDir!=null){smokeDir=Path.GetFullPath(smokeDir.Substring("--window-smoke-dir=".Length));Directory.CreateDirectory(smokeDir);}
  var local=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"MotronicStudio");
  stateFile=Path.Combine(smokeDir??local,"window.txt");
  Text="Motronic Studio";Width=1280;Height=850;MinimumSize=new Size(640,480);
  StudioWindowState.Load(this,stateFile);
  Shown+=async(s,e)=>{
   try{
    CoreWebView2Environment.GetAvailableBrowserVersionString();
    web=new WebView2{Dock=DockStyle.Fill};Controls.Add(web);
    var env=await CoreWebView2Environment.CreateAsync(null,Path.Combine(local,"WebView2"));
    if(IsDisposed)return;
    await web.EnsureCoreWebView2Async(env);
    if(IsDisposed)return;
    web.CoreWebView2.Settings.AreDevToolsEnabled=false;
    web.CoreWebView2.Settings.IsStatusBarEnabled=false;
    web.CoreWebView2.NewWindowRequested+=(sender,ev)=>{ev.Handled=true;};
    web.CoreWebView2.NavigationStarting+=(sender,ev)=>{
     // Only our numeric loopback origin belongs inside the privileged desktop window.
     if(!ev.Uri.StartsWith(url,StringComparison.Ordinal))ev.Cancel=true;
    };
    web.NavigationCompleted+=(sender,ev)=>{
     if(smokeDir==null)return;
     if(!ev.IsSuccess){SmokeFailed=true;Close();return;}
     File.WriteAllText(Path.Combine(smokeDir,"ready.txt"),url+Environment.NewLine+Handle.ToInt64());
    };
    web.Source=new Uri(url);
   }catch(Exception ex){
    if(IsDisposed)return;
    if(smokeDir!=null){File.WriteAllText(Path.Combine(smokeDir,"error.txt"),ex.ToString());SmokeFailed=true;Close();return;}
    Debug.WriteLine(ex);
    ShowBrowserFallback(OpenExternal,message=>MessageBox.Show(this,message,"Motronic Studio — WebView2",MessageBoxButtons.OK,MessageBoxIcon.Information));
   }
  };
  if(smokeDir!=null){
   deadline=new System.Windows.Forms.Timer{Interval=60000};
   deadline.Tick+=(s,e)=>{SmokeFailed=true;Close();};deadline.Start();
  }
 }
 internal void ShowBrowserFallback(Action<string> open,Action<string> notify){
  if(web!=null){Controls.Remove(web);web.Dispose();web=null;}
  var message="Не удалось запустить WebView2. Установите Microsoft Edge WebView2 Runtime:\r\n"+RuntimeDownload+
   "\r\n\r\nStudio откроется в системном браузере. Для остановки локального сервера и виртуального ЭБУ закройте это окно.";
  var text=new Label{Dock=DockStyle.Top,Height=125,Padding=new Padding(16),Text=message};
  var link=new LinkLabel{Dock=DockStyle.Top,Height=35,Padding=new Padding(16,0,0,0),Text=RuntimeDownload};
  link.LinkClicked+=(s,e)=>open(RuntimeDownload);
  var address=new TextBox{Dock=DockStyle.Top,ReadOnly=true,Text=url};
  var openButton=new Button{Dock=DockStyle.Top,Height=40,Text="Открыть Studio в браузере"};
  openButton.Click+=(s,e)=>open(url);
  Controls.Add(openButton);Controls.Add(address);Controls.Add(link);Controls.Add(text);
  notify(message);
  open(url);
 }
 void OpenExternal(string target){
  try{Process.Start(new ProcessStartInfo(target){UseShellExecute=true});}
  catch{MessageBox.Show(this,"Откройте адрес вручную:\r\n"+target,"Motronic Studio");}
 }
 protected override void OnFormClosing(FormClosingEventArgs e){
  base.OnFormClosing(e);
  if(!e.Cancel)StudioWindowState.Save(this,stateFile);
 }
 protected override void Dispose(bool disposing){
  if(disposing){
   if(deadline!=null)deadline.Dispose();
   if(web!=null){web.Dispose();web=null;}
  }
  base.Dispose(disposing);
 }
}
}
#endif
