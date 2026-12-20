using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading;
using System.Diagnostics;
using System.Text;
using System.Drawing;
using System.Drawing.Imaging;

namespace MotronicNative {
internal static class Urgent131Qa {
 sealed class Pipe : IStandPipe,IStandWorkerFault {
  readonly Process p; readonly Thread err;
  public string ObservationFailure{get;private set;}
  public uint ProcessId {get{return (uint)p.Id;}}
  internal Pipe(string cwd,ContinuousStand c){
   var x=new ProcessStartInfo("/usr/bin/timeout","45s /bin/bash observed_worker_guard.sh"){
    WorkingDirectory=cwd,UseShellExecute=false,RedirectStandardOutput=true,RedirectStandardInput=true,RedirectStandardError=true,CreateNoWindow=true};
   p=Process.Start(x);
   err=new Thread(()=>{
    try{
     var b=new byte[199];var fr=new NativeObserverFramer(c.FeedNativeError,true);int used=0,n;
     while((n=p.StandardError.BaseStream.Read(b,0,b.Length))>0){
      used+=n;if(used>262144)throw new InvalidDataException("Overall native log cap");
      fr.Push(b,n);
     }
    }catch(Exception e){ObservationFailure=e.Message;Stop();}
   }){IsBackground=true};err.Start();
  }
  public string ReadLine(){return p.StandardOutput.ReadLine();}
  public void Send(string line){p.StandardInput.WriteLine(line);p.StandardInput.Flush();}
  public uint Join(){if(!p.WaitForExit(3000)||!err.Join(2000))throw new InvalidDataException("No worker exit");return (uint)p.ExitCode;}
  public void Stop(){try{p.StandardInput.Close();}catch(IOException){}try{if(!p.HasExited&&!p.WaitForExit(500))p.Kill();}catch(InvalidOperationException){}}
  public void Dispose(){Stop();p.WaitForExit(1600);err.Join(1200);p.Dispose();}
 }
 static void Feed(NativeObserverFramer f,string text){
  byte[] b=Encoding.ASCII.GetBytes(text);
  for(int i=0;i<b.Length;i+=137){int n=Math.Min(137,b.Length-i);var chunk=new byte[n];Array.Copy(b,i,chunk,0,n);f.Push(chunk,n);}
 }
 static bool Refuses(NativeObserverFramer n,string s){try{Feed(n,s);return false;}catch(InvalidDataException){return true;}}
 static int Main(string[] args){
  Data.Need(args.Length==3,"paths");
  string root=Path.GetFullPath(args[0]),bench=Path.GetFullPath(args[1]),proof=Path.GetFullPath(args[2]);Directory.CreateDirectory(proof);
  var logs=new[]{Path.Combine(bench,"continuous","native.log"),Path.Combine(bench,"f0fc","native.log")};
  int h=0, f=0, old=0, oldLf=0, total=0;
  foreach(var p in logs){
   foreach(var line in File.ReadLines(p)){
    ++total;string text=line+"\r\n";string observed=null;
    var tooLong=new NativeObserverFramer(s=>{},false);
    if(Refuses(new NativeObserverFramer(s=>{},false),line+"\n"))oldLf++;
    if(Refuses(tooLong,text)){
     old++;
     if(line.StartsWith("MODEL_HSI1_EDGE_WINDOW,"))h++;
     if(line.StartsWith("F0FC_READ,"))f++;
    }
    var newer=new NativeObserverFramer(s=>observed=s,true);Feed(newer,text);
    Data.Need(observed==line,"Chunked reader changed native witness");
   }
  }
  Data.Need(h==31&&f==20&&old==51&&oldLf==48,"Before wrong reproduced rejection count");
  var safeTest=new[]{"OTHER,"+new string('x',270),"MODEL_HSI1_EDGE_WINDOW,"+new string('1',2080),"F0FC_READ,"+new string('2',540),"META,\0,"};
  Data.Need(safeTest.All(s=>Refuses(new NativeObserverFramer(y=>{},true),s+"\n")),"A bound leaked");
  Console.WriteLine("FRAMING_BEFORE_CRLF="+old+" LF="+oldLf+" HSI="+h+" F0FC="+f+"  AFTER_EXACT_ALL="+total+" MALFORMED_REJECT=4");

  var drive=new StandPedalMotion();object big=new object(),tiny=new object();var observedValues=new List<int>();drive.Changed+=x=>observedValues.Add(x);
  drive.Press(big,76);for(int i=0;i<25;i++)drive.Advance(.02);Data.Need(drive.Percent==76,"No pedal hold");
  drive.Press(tiny,14);drive.Advance(.1);Data.Need(drive.Target==76,"Second control stole pedal");
  drive.Release(big);drive.Advance(.02);Data.Need(drive.Percent>0&&drive.Percent<76,"Release jumps");
  for(int i=0;i<20;i++)drive.Advance(.02);Data.Need(drive.Percent==0&&!drive.Held,"Release did not return to zero");
  drive.Press(tiny,50);drive.Advance(.10);drive.Release(tiny);
  for(int i=0;i<20;i++)drive.Advance(.02);
  Data.Need(drive.Percent==0&&observedValues.Count>8,"Shared pedal lacked ramp");
  using(var image=Image.FromFile(Path.Combine(root,"data","M50_Owner_Reference.png"))){
   Data.Need(image.Width==1120&&image.Height==893,"Wrong user image");
   foreach(var a in new[]{new[]{866,448,96},new[]{642,290,96},new[]{642,290,120}}){
    using(var p=new Bitmap(a[0],a[1])){
     p.SetResolution(a[2],a[2]);
     using(var g=Graphics.FromImage(p)){
      var view=OwnerBayPaint.Render(g,new Rectangle(0,0,a[0],a[1]),image,new[]{"840 об/мин, модель","1,989 В","0 %",null,null,"82 °C"},new[]{"Модель ДПКВ","Ответ ECU","Применённый вход",null,null,"Ответ ECU"});
      Data.Need(Math.Abs(view.Photo.Width/(double)view.Photo.Height-1120.0/893)<0.014,"Owner photo distorts");
      for(int i=0;i<view.Labels.Length;i++)for(int j=i+1;j<view.Labels.Length;j++)Data.Need(!view.Labels[i].IntersectsWith(view.Labels[j]),"Labels overlap");
      Data.Need(view.Labels.All(r=>new Rectangle(0,0,a[0],a[1]).Contains(r)),"Label leaves real panel");
     }
     p.Save(Path.Combine(proof,"Bay_"+a[0]+"x"+a[1]+"_"+a[2]+"dpi.png"),ImageFormat.Png);
    }
   }
  }
  using(var p=new Bitmap(460,88)){
   using(var g=Graphics.FromImage(p)){
    g.Clear(Color.White);
    PedalCanvas.Render(g,new Rectangle(0,0,155,88),0,false,false,false,SystemFonts.MenuFont);
    PedalCanvas.Render(g,new Rectangle(154,0,155,88),55,false,true,true,SystemFonts.MenuFont);
    PedalCanvas.Render(g,new Rectangle(332,30,127,29),55,true,true,true,SystemFonts.MenuFont);
   }
   p.Save(Path.Combine(proof,"Pedal_offscreen.png"),ImageFormat.Png);
  }
  Console.WriteLine("PEDAL_RAMP_AND_RELEASE_PASS; PHOTO_3_LAYOUTS_OFFSCREEN_PASS; NOT_WINDOWS_GUI");

  var inp=R3Inputs.Open(root,"demo",false);
  var r0=new ContinuousStand(Guid.NewGuid().ToString("N"),inp.Selectors,inp.Ntc,true,true,82);
  string out0=Path.Combine(proof,"run_"+r0.Id);
  bool awake=false,started=false;
  long appliedFirstStarter=0;
  using(var pipe=new Pipe(root,r0)){
   bool ok=r0.Execute(pipe,out0,CancellationToken.None,(tick,r)=>{
    if(!awake&&tick>=320000){r.RequestDiagnostic(true);awake=true;}
    if(!started&&tick<24800000){
     var s=r.Snapshot();
     if(s.Points.Any(x=>x.Native.Channel==Session.Channels[0]&&x.Native.Raw==0)){
      r.StartCranking();appliedFirstStarter=tick;started=true;
     }
    }
   });
   Console.WriteLine("RUN_PATH="+out0+"; PIPE_ERR="+pipe.ObservationFailure+"; STATE="+r0.Snapshot().Status);
   Data.Need(ok&&started,"Failed actual powered starter session");
  }
  var final=r0.Snapshot();
  var rpm=final.Points.Where(r=>r.Native.Channel==Session.Channels[0]).ToArray();
  Data.Need(rpm.Any(x=>x.Native.Epoch==1&&x.Native.Raw==0&&x.Native.Response<appliedFirstStarter)&&rpm.Any(x=>x.Native.Epoch==1&&x.Native.Raw>0&&x.Native.Response>appliedFirstStarter),"START_WITH_ACTIVE_DIAGNOSTIC");
  var model=File.ReadAllLines(Path.Combine(out0,"model.csv")).Skip(1).Select(l=>l.Split(',')).ToArray();
  int on=Array.FindIndex(model,x=>x[10]=="1");
  int off=Array.FindIndex(model,on+1,x=>x[10]=="0");
  Data.Need(on>=0&&off>on,"No starter apply/release");
  var after=model.Skip(off).ToArray();
  double span=(Int64.Parse(after.Last()[11],Data.Invariant)-Int64.Parse(after[0][11],Data.Invariant))/1e9;
  double min=after.Min(x=>Double.Parse(x[8],Data.Invariant)),max=after.Max(x=>Double.Parse(x[8],Data.Invariant));
  Data.Need(span>=30.0&&min>580&&max<1250&&after.All(x=>x[5]=="0"&&x[10]=="0"),"No continuous 30s no-pedal idle: "+span+" rpm "+min+".."+max);
  Console.WriteLine("PASS_VIRTUAL_REALTIME_IDLE_NO_PEDAL="+span.ToString("0.000",Data.Invariant)+" s; RPM_MODEL="+min.ToString("0.0")+".."+max.ToString("0.0")+"; EPOCHS="+final.Epoch+"; ECU_POINTS="+final.Count);
  return 0;
 }
}
}

