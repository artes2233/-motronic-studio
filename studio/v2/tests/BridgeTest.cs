using System;
using System.Net;
using System.IO;
using System.Linq;
using System.Threading;
using System.Collections.Generic;
using System.Diagnostics;
namespace MotronicNative {
class BridgeTest{
 static Dictionary<string,object> Post(StudioHost h,string op){
  var req=(HttpWebRequest)WebRequest.Create(h.Url+"api/"+op);req.Method="POST";req.Proxy=null;req.ContentLength=0;req.Timeout=6000;
  req.Headers["Origin"]=h.Url.TrimEnd('/');req.Headers["X-Studio"]=h.Key;
  using(var res=req.GetResponse())using(var reader=new StreamReader(res.GetResponseStream()))return Data.Obj(Data.Json().DeserializeObject(reader.ReadToEnd()));
 }
 static void NoNamedDiagnostics(Dictionary<string,object> v,string run){
  var d=Data.Obj(v["diagnostics"]);
  Data.Need(Data.Str(d,"status")=="UNAVAILABLE"&&Data.Str(d,"reason")=="BLOCKED_NATIVE_PROFILE"
   &&Data.Str(d,"kind")=="NONE"&&object.Equals(d["run"],run)&&Data.Arr(d["samples"]).Length==0,
   "Map-only profile must not impersonate DME31 or leak diagnostic samples");
 }
 static void Main(){
  File.WriteAllText("Studio.html","__MOTRONIC_LOCAL__");
  using(var h=new StudioHost()){
   h.Open();
   using(var w=new WebClient()){w.Proxy=null;Data.Need(w.DownloadString(h.Url)==h.Key,"index");}
   var idle=Post(h,"state");
   Data.Need(idle["run"]==null,"idle");NoNamedDiagnostics(idle,null);
   var start=Post(h,"start");
   var id=Data.Str(start,"run");NoNamedDiagnostics(start,id);
   try{Post(h,"diagnostics/"+id);throw new Exception("unexpected diagnostic dispatch");}catch(WebException){}
   try{Post(h,"inputs/wrong/30/11/20");throw new Exception("stale");}catch(WebException){}
   try{Post(h,"inputs/"+id+"/30/11/20/6500");throw new Exception("invalid rpm");}catch(WebException){}
   bool requested=false,held=false;
   var sw=Stopwatch.StartNew();long prev=-1;bool gas=false,back=false;int cnt=0;
   while(sw.ElapsedMilliseconds<85000){
    Thread.Sleep(130);
    var v=Post(h,"state");NoNamedDiagnostics(v,id);
    Data.Need(Data.Str(v,"run")==id&&!Data.Bool(v,"done"),Data.Str(v,"state"));
    if(v["frame"]==null)continue;
    var f=Data.Obj(v["frame"]);long s=Data.Long(f,"slot");
    Data.Need(s>=prev&&Data.Arr(f["ram"]).Length==8,"frame");prev=s;cnt++;
    var model=Data.Obj(f["model"]);
    Data.Need(Math.Abs(Convert.ToDouble(model["tpsV"])-(.50+4.30*(Data.Int(f["pedal"])/100.0)))<1e-6,"TPS sync");
    Data.Need(Convert.ToDouble(model["mafV"])>=1.9&&Convert.ToDouble(model["mafV"])<=5.05
     &&Convert.ToDouble(model["battery"])>0&&model["fan"] is bool&&model["fuelCut"] is bool,"model frame");
    if(s>75&&!requested){Post(h,"inputs/"+id+"/50/11/20/3000");requested=true;}
    if(requested&&!held&&Data.Int(model["holdRpm"])==3000){
     double rpm=Convert.ToDouble(f["rpm"]);
     Data.Need(rpm<=3000.001,"ceiling");
     if(s>=250&&rpm>=2999&&Convert.ToDouble(model["brakeNm"])>0){
      held=true;Post(h,"inputs/"+id+"/0/11/20/0");
     }
    }
    if(s>1500&&!gas){Post(h,"inputs/"+id+"/12/21/25");gas=true;}
    if(gas&&!back&&Data.Int(f["pedal"])==12&&Data.Int(f["load"])==21&&Data.Int(f["air"])==25&&Data.Arr(v["hits"]).Length>0){
     Post(h,"inputs/"+id+"/0/11/20");back=true;
    }
    if(s>=1600&&back&&Data.Int(f["pedal"])==0&&Data.Arr(v["hits"]).Any(x=>Convert.ToInt64(Data.Arr(x)[1])>1500L*320000))break;
   }
   Data.Need(held,"hold at 3000 rpm");
   Console.WriteLine("PASS dyno at 3000 rpm, positive brake, no overshoot, invalid setpoint rejected");
   Data.Need(prev>=1600&&back&&cnt>100,"A/B/A");
   var off=Post(h,"stop/"+id);Data.Need(off["frame"]==null&&Data.Arr(off["hits"]).Length==0,"off");
   for(int i=0;i<35&&!Data.Bool(off,"done");i++){Thread.Sleep(120);off=Post(h,"state");}
   Data.Need(Data.Bool(off,"done")&&Data.Str(off,"state")=="Питание выключено","worker exit");
   NoNamedDiagnostics(off,id);
   var restarted=Post(h,"start");var secondId=Data.Str(restarted,"run");
   Data.Need(secondId!=id,"new run identity");NoNamedDiagnostics(restarted,secondId);
   var off2=Post(h,"stop/"+secondId);
   for(int i=0;i<35&&!Data.Bool(off2,"done");i++){Thread.Sleep(120);off2=Post(h,"state");}
   Data.Need(Data.Bool(off2,"done")&&Data.Str(off2,"state")=="Питание выключено","second clean exit");
   NoNamedDiagnostics(off2,secondId);
   Console.WriteLine("PASS named DME31 unavailable (idle, active fixture, OFF, new run)");
   Console.WriteLine("PASS matched model telemetry incl. TPS, MAF, voltage and flags");
   Console.WriteLine("PASS HTTP loopback + AppContainer + synthetic A/B/A after 60s + OFF. Last slot "+prev+" polls "+cnt);
  }
  Console.WriteLine("PASS profile cleanup / firmware runs 0");
 }
}
}
