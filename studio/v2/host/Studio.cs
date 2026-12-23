using System;
using System.IO;
using System.Diagnostics;
using System.Linq;
using System.Collections.Generic;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Globalization;
using System.Text.RegularExpressions;
using System.Windows.Forms;
using System.Runtime.InteropServices;

namespace MotronicNative {
internal sealed class StudioHost : IDisposable {
 readonly string root=AppDomain.CurrentDomain.BaseDirectory;
 readonly string ticket=Guid.NewGuid().ToString("N");
 readonly TcpListener server=new TcpListener(IPAddress.Loopback,0);
 readonly Stopwatch clock=Stopwatch.StartNew();
 readonly object gate=new object();
 AemWideband wideband;
 R3SandboxProfile profile; MapMonitor monitor;
 KlineConnection kline; long lastKlinePoll;
 readonly Func<string,KlineConnection> createKline;
 readonly Func<string,int,bool,IKw71Port> createKw71Port;
 string klinePort="",kw71Port="";
 internal StudioHost(Func<string,KlineConnection> factory=null,Func<string,int,bool,IKw71Port> kw71Factory=null){
  createKline=factory??(path=>new KlineConnection(path));
  createKw71Port=kw71Factory??((name,rate,echo)=>new Kw71KklPort(name,rate,echo));
 }
 string KlinePortInUse(){return kline!=null&&kline.Active?klinePort:"";}
 string Kw71PortInUse(){return stockKw71!=null&&stockKw71.Active?kw71Port:"";}
 string AemPortInUse(){return wideband==null?"":wideband.Port;}
 Dme31WinSession diag; long lastDiagPoll;
 Kw71Session stockKw71; long lastKw71Poll;
 Task worker; CancellationTokenSource stop;
 string origin,html;
 long lastPoll;volatile bool closing;
 internal string Url{get{return origin+"/";}}
 internal string Key{get{return ticket;}}
 internal void Open(){
  wideband=new AemWideband(()=>clock.ElapsedMilliseconds);
  html=File.ReadAllText(Path.Combine(root,"Studio.html"),Encoding.UTF8);
  Data.Need(html.Contains("__MOTRONIC_LOCAL__"),"Отсутствует шаблон Studio 2.0");
  html=html.Replace("__MOTRONIC_LOCAL__",ticket);
  server.Start(12);
  origin="http://127.0.0.1:"+((IPEndPoint)server.LocalEndpoint).Port;
  new Thread(Loop){IsBackground=true}.Start();
 }
 void Loop(){
  while(!closing){
   try{
    if(server.Pending()){
     var client=server.AcceptTcpClient();
     ThreadPool.QueueUserWorkItem(x=>{using(client)try{Serve(client);}catch(IOException){}catch(SocketException){}catch(Exception ex){Debug.WriteLine(ex.Message);}});
    }else Thread.Sleep(12);
    lock(gate){
     if(wideband!=null)wideband.Expire();
     if(monitor!=null&&worker!=null&&!worker.IsCompleted&&clock.ElapsedMilliseconds-lastPoll>30000)monitor.RequestStop("frontend_inactive_30s");
     if(diag!=null&&diag.Active&&clock.ElapsedMilliseconds-lastDiagPoll>30000)diag.End();
     if(kline!=null&&kline.Active&&clock.ElapsedMilliseconds-lastKlinePoll>30000)kline.Dispose();
     if(stockKw71!=null&&stockKw71.Active){
      if(clock.ElapsedMilliseconds-lastKw71Poll>5000)stockKw71.Dispose();else stockKw71.Tick();
     }
    }
   }catch(Exception){if(!closing)Thread.Sleep(80);}
  }
 }
 void Start(bool paired=false,int iacHypothesis=0,bool coupled=false,bool geometricCatch=false,B25Prestart initial=null,bool v3AirFilm=false,bool v3Lg1=false){
  Data.Need(kline==null||!kline.Active,"Сначала отключите K-line");
  Data.Need(stockKw71==null||!stockKw71.Active,"Сначала отключите STOCK KW71");
  Data.Need(diag==null||!diag.Active,"Сначала завершите диагностику");
  Data.Need(worker==null||worker.IsCompleted,"Сначала завершите текущий сеанс");
  var stock=new Catalog(Path.Combine(root,"data","catalog.json")).Open(Path.Combine(root,"runtime-win","7951.bin"));
  Data.Need(initial==null||!paired&&iacHypothesis==0&&!coupled&&!geometricCatch,"Подготовка доступна только для штатного виртуального B25");
  var run=new MapMonitor(stock,MapBodyIndex.Open(root),initial);
#if MOTRONIC_ACTUATOR_RECEIPTS && !SYNTHETIC
  Data.Need((iacHypothesis==0||iacHypothesis==1||iacHypothesis==-1)&&(!paired||iacHypothesis==0),"Неверный профиль РХХ");
  if(paired)run.Trial=new FuelTrial(run.Id);
  run.IacHypothesis=iacHypothesis;
  Data.Need(!coupled||!paired&&iacHypothesis!=0,"Неверный профиль двигателя");run.CoupleEngine=coupled;run.GeometricCatch=geometricCatch;run.V3AirFilmProfile=v3AirFilm;run.V3Lg1Profile=v3Lg1;
#else
  Data.Need(!paired&&iacHypothesis==0&&!coupled,"Экспериментальный профиль недоступен");
#endif
  if(profile==null)profile=new R3SandboxProfile();
  if(stop!=null)stop.Dispose();
  stop=new CancellationTokenSource();var token=stop.Token;
  monitor=run;lastPoll=clock.ElapsedMilliseconds;
  worker=Task.Factory.StartNew(()=>{
#if SYNTHETIC
   try{using(var low=new IsolatedWorker(Path.Combine(root,"fixture"),token,profile.Name)){
    Data.Need(low.IsolationConfirmed,"isolation");
    var meta=Data.Obj(Data.Json().DeserializeObject(File.ReadAllText(Path.Combine(root,"normal_dme31.json"))));
    run.Pump(low,Data.Arr(meta["ntc"]).Select(Data.Int).ToArray(),token);
   }}catch(Exception e){run.End("test failed "+e.Message);}
#else
   run.Run(root,profile.Name,token);
#endif
  },CancellationToken.None,TaskCreationOptions.LongRunning,TaskScheduler.Default);
 }
 internal string Dispatch(string op){
  lock(gate){
   Data.Need(!closing,"Выход");
   // Independent second COM port: only explicit authenticated UI connect opens it.
   if(op.StartsWith("wideband/",StringComparison.Ordinal)){
    if(wideband==null)wideband=new AemWideband(()=>clock.ElapsedMilliseconds);
    var w=op.Split('/');
    if(w.Length>2&&w[1]=="connect")SessionGuard.PortFree("aem",w[2],KlinePortInUse(),Kw71PortInUse(),"");
    return wideband.Dispatch(op);
   }
   if(op.StartsWith("kline/",StringComparison.Ordinal)) {
    Data.Need(worker==null||worker.IsCompleted,"Сначала завершите VM");
    Data.Need(diag==null||!diag.Active,"Сначала завершите диагностику");
    var k=op.Substring(6).Split('/');bool connecting=k[0]=="connect";
    if(connecting){
     // Mirror of the KW71 guard: one ECU session on the K-line at a time.
     Data.Need(stockKw71==null||!stockKw71.Active,"Сначала отключите STOCK KW71");
     if(k.Length>2&&k[1]=="ecu")SessionGuard.PortFree("kline",k[2],"",Kw71PortInUse(),AemPortInUse());
    }
    if(kline==null)kline=createKline(root);
    var result=kline.Dispatch(k);
    if(connecting&&kline.Active)klinePort=k.Length>2&&k[1]=="ecu"?SessionGuard.Norm(k[2]):"";
    lastKlinePoll=clock.ElapsedMilliseconds;return Data.Json().Serialize(result);
   }
   if(op.StartsWith("kw71/",StringComparison.Ordinal)){
    var a=op.Split('/');
    if(a.Length==6&&a[1]=="connect"&&(a[4]=="echo"||a[4]=="noecho")&&a[5]=="idle"){
     Data.Need((worker==null||worker.IsCompleted)&&(diag==null||!diag.Active),"Сначала завершите VM/диагностику");
     Data.Need(stockKw71==null||!stockKw71.Active,"KW71 уже подключён");
     Data.Need(kline==null||!kline.Active,"Сначала отключите K-line");
     SessionGuard.PortFree("kw71",a[2],KlinePortInUse(),"",AemPortInUse());
     int baud=int.Parse(a[3],CultureInfo.InvariantCulture);
     if(stockKw71!=null)stockKw71.Dispose();
     stockKw71=Kw71Connect.Open(rate=>createKw71Port(a[2].ToUpperInvariant(),rate,a[4]=="echo"),baud,true);kw71Port=SessionGuard.Norm(a[2]);
     lastKw71Poll=clock.ElapsedMilliseconds;return Data.Json().Serialize(stockKw71.View());
    }
    Data.Need(a.Length==3&&stockKw71!=null&&a[2]==stockKw71.Run,"Неверный сеанс KW71");
    lastKw71Poll=clock.ElapsedMilliseconds;
    if(a[1]=="end")stockKw71.Dispose();
    else if(a[1]=="log")return Data.Json().Serialize(stockKw71.Export());
    else if(a[1]=="faults"){try{stockKw71.ReadFaults();}catch(IOException){}}
    else Data.Need(a[1]=="state","Неизвестная read-only операция KW71");
    return Data.Json().Serialize(stockKw71.View());
   }
   if(op=="diag/start"){
    Data.Need(kline==null||!kline.Active,"Сначала отключите K-line");
    Data.Need(stockKw71==null||!stockKw71.Active,"Сначала отключите STOCK KW71");
    Data.Need(worker==null||worker.IsCompleted,"Сначала завершите сеанс карт");
    Data.Need(diag==null||!diag.Active,"Диагностика уже работает");
    if(diag!=null){diag.Dispose();diag=null;}
    try{
     if(profile==null)profile=new R3SandboxProfile();
     diag=new Dme31WinSession(root,profile.Name);lastDiagPoll=clock.ElapsedMilliseconds;
     return Data.Json().Serialize(diag.View());
    }catch(Exception e){return Data.Json().Serialize(Dme31WinSession.Unavailable(e.GetBaseException().Message));}
   }
   if(op.StartsWith("diag/",StringComparison.Ordinal)){
    var a=op.Split('/');Data.Need(a.Length==3&&diag!=null&&diag.Id==a[2]&&(a[1]=="state"||a[1]=="end"),"Неверный сеанс диагностики");
    lastDiagPoll=clock.ElapsedMilliseconds;if(a[1]=="end")diag.End();return Data.Json().Serialize(diag.View());
   }
   string[] fields=op.Split('/');
   if(op=="startpair")Start(true);
   else if(op=="start")Start();
   else if(fields[0]=="startprepared")Start(initial:B25Prestart.Parse(fields));
   else if(op=="startfrost")Start(initial:B25Prestart.Frost);
   else if(op=="startfrostwarmintake")Start(initial:B25Prestart.FrostWarmIntake);
   else if(op=="startiacplus")Start(false,1);
   else if(op=="startiacminus")Start(false,-1);
   else if(op=="startcoupled")Start(false,1,true); // Application profile only; Pump uses existing worker frames.
   else if(op=="startcoupledgeo")Start(false,1,true,true);
   else if(op=="startcoupledv3")Start(false,1,true,false,v3AirFilm:true);
   else if(op=="startcoupledv3experiment")Start(false,1,true,true,v3AirFilm:true,v3Lg1:true);
   else if(op!="state"){
    Data.Need(monitor!=null&&fields.Length>=2&&fields[1]==monitor.Id,"Неверный сеанс");
#if MOTRONIC_ACTUATOR_RECEIPTS && !SYNTHETIC
    if(monitor.Trial!=null){
     if(fields[0]=="report"&&fields.Length==2&&worker.IsCompleted)return Data.Json().Serialize(monitor.Trial.View(true));
     Data.Need(fields[0]=="stop","Парный опыт использует фиксированный сценарий");
    }
#endif
    if(fields[0]=="stop"&&fields.Length==2)monitor.RequestStop("user_stop");
    else if(fields[0]=="crank"&&fields.Length==2)monitor.RequestCrank();
    else if(fields[0]=="inputs"&&(fields.Length==5||fields.Length==6)){
     int[] v=fields.Skip(2).Select(k=>int.Parse(k,NumberStyles.None,CultureInfo.InvariantCulture)).ToArray();
     monitor.SetInputs(v[0],v[1],v[2],v.Length==4?v[3]:0);
    }else throw new InvalidDataException("Неизвестное действие");
   }
   if(monitor==null)return Data.Json().Serialize(new{run=(string)null,diagnostics=new Dme31Boundary(null)});
   lastPoll=clock.ElapsedMilliseconds;
   var v0=monitor.View();var b=v0.Block;
   var hits=v0.Last.Where(x=>x!=null&&v0.Rates[x.Id]>0).Select(x=>new[]{(long)x.Id,MapClock.UiTick(x.Tick),x.PC,x.Address,x.Raw,x.Row,x.Col,v0.Rates[x.Id],v0.Totals[x.Id]}).ToArray();
   var tail=v0.History.Take(50).Select(x=>new[]{(long)x.Id,MapClock.UiTick(x.Tick),x.PC,x.Address,x.Raw,x.Count}).ToArray();
   object rpmEvidence=null,ioEvidence=null,loadEvidence=null;
#if !SYNTHETIC
   // Run() validated the stock profile and worker; SYNTHETIC does not observe stock RAM.
   if(b!=null)rpmEvidence=new{schema="studio-v2-b25-cd/v1",source="STOCK_B25_VM_RAM",run=monitor.Id,
    slot=b.Slot,nativeTick=b.End,nativeHz=MapClock.NativeHz,address=0xcd,raw=b.Ram[0]};
   if(b!=null)loadEvidence=new{schema="studio-v2-b25-load/v1",source="STOCK_B25_VM_RAM",run=monitor.Id,
    slot=b.Slot,nativeTick=b.End,nativeHz=MapClock.NativeHz,address=0xd2,raw=b.Ram[1]};
   if(b!=null)ioEvidence=new{schema="studio-v2-b25-io/v1",source="STOCK_B25_VM_RAM",run=monitor.Id,
    slot=b.Slot,nativeTick=b.End,nativeHz=MapClock.NativeHz,fuelAddress=0x44d8,fuelRaw=b.Ram[4]+256*b.Ram[5],angleAddress=0xae,angleRaw=b.Ram[3]};
#endif
   object pair=null;
#if MOTRONIC_ACTUATOR_RECEIPTS && !SYNTHETIC
   if(monitor.Trial!=null)pair=monitor.Trial.View(false);
#endif
   long? diagnosticEpoch=null;
   object diagnostics=b==null?(object)new Dme31Boundary(monitor.Id):EngineDtcRegistry12.ResolveForFrame(monitor.Id,b.Slot,b.End,out diagnosticEpoch);
   return Data.Json().Serialize(new{run=monitor.Id,pair=pair,state=v0.State,done=v0.Done&&worker.IsCompleted,source="B25_VM",timingProfile="B25_VM_COMPAT_12MHZ",timer1OscTicks=24,nativeClockHz=MapClock.NativeHz,uiTickHz=MapClock.UiHz,
    prestart=monitor.PrestartView(v0),
    iacEvidence=b==null||b.Iac==null?null:b.Iac.AsEvidence(monitor.Id,MapClock.NativeHz),
    loadEvidence=loadEvidence,
    logicalIoEvidence=b==null||b.LogicalIo==null?null:b.LogicalIo.AsEvidence(monitor.Id,MapClock.NativeHz),
    frame=b==null?null:new{slot=b.Slot,tick=MapClock.UiTick(b.End),nativeTick=b.End,rpm=b.Rpm,ect=b.Ect,pedal=b.Pedal,load=b.Load,air=b.Intake,ram=b.Ram,model=b.Model,rpmEvidence=rpmEvidence,ioEvidence=ioEvidence,diagnosticEpoch=diagnosticEpoch},
    mapEvidence=v0.MapEvidence,hits=hits,history=tail,totals=v0.Totals,diagnostics=diagnostics});
  }
 }
 void Serve(TcpClient client){
  client.ReceiveTimeout=2500;client.SendTimeout=3500;
  using(var stream=client.GetStream()){
   var bytes=new byte[8192];int n=0;
   while(n<bytes.Length){
    int ch=stream.ReadByte();if(ch<0)return;bytes[n++]=(byte)ch;
    if(n>=4&&ch==10&&bytes[n-2]==13&&bytes[n-3]==10&&bytes[n-4]==13)break;
   }
   if(n>=bytes.Length)return;
   string[] lines=Encoding.ASCII.GetString(bytes,0,n).Split(new[]{"\r\n"},StringSplitOptions.None);
   string[] first=lines[0].Split(' ');
   var headers=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
   foreach(string line in lines.Skip(1)){
    if(line.Length==0)break;
    int i=line.IndexOf(':');if(i<=0)return;
    string k=line.Substring(0,i);if(headers.ContainsKey(k))return;headers.Add(k,line.Substring(i+1).Trim());
   }
   Func<string,string> get=k=>headers.ContainsKey(k)?headers[k]:"";
   if(first.Length!=3||"http://"+get("Host")!=origin)return;
   string status="200 OK",type="application/json",msg;
   if(first[0]=="GET"&&first[1]=="/"){type="text/html";msg=html;}
   else if(first[0]=="POST"&&get("Origin")==origin&&get("X-Studio")==ticket&&Regex.IsMatch(first[1],@"^/api/[a-z0-9/]{2,4096}$")){
    try{msg=Dispatch(first[1].Substring(5));}catch(Exception e){status="400 Bad Request";msg=Data.Json().Serialize(new{error=e.Message});}
   }else{status="404 Not Found";msg="{}";}
   byte[] b=Encoding.UTF8.GetBytes(msg);
   byte[] h=Encoding.ASCII.GetBytes("HTTP/1.1 "+status+"\r\nContent-Type: "+type+"; charset=utf-8\r\nContent-Length: "+b.Length+"\r\nCache-Control: no-store\r\nX-Frame-Options: DENY\r\nContent-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'\r\nConnection: close\r\n\r\n");
   stream.Write(h,0,h.Length);stream.Write(b,0,b.Length);
  }
 }
 public void Dispose(){
  closing=true;server.Stop();
  lock(gate){
   if(wideband!=null)wideband.Dispose();
   if(monitor!=null)monitor.RequestStop("host_close");
   if(worker!=null&&!worker.Wait(1800)){stop.Cancel();worker.Wait();}
   if(stop!=null)stop.Dispose();
   if(diag!=null){diag.Dispose();diag=null;}
   if(kline!=null)kline.Dispose();
   if(stockKw71!=null){stockKw71.Dispose();stockKw71=null;}
   if(profile!=null)Data.Need(profile.Cleanup(),"Windows не подтвердила удаление временного профиля");
  }
 }
#if !SYNTHETIC
 [STAThread]static int Main(string[] args){
  Application.EnableVisualStyles();
  Application.SetCompatibleTextRenderingDefault(false);
  try{
   using(var instance=new StudioInstance()){
    if(!instance.IsFirst){instance.Activate();return 0;}
    using(var svc=new StudioHost()){
     svc.Open();
     using(var form=new StudioWindow(svc.Url,args)){
      instance.Attach(form);
      Application.Run(form);
      if(form.SmokeFailed)return 2;
     }
    }
   }
   return 0;
  }catch(Exception ex){MessageBox.Show(ex.GetBaseException().Message,"Motronic Studio");return 1;}
 }
#endif
}
}
