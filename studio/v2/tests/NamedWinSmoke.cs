using System;
using System.IO;
using System.Net;
using System.Linq;
using System.Threading;
using System.Diagnostics;
using System.Collections.Generic;
namespace MotronicNative {
internal static class NamedWinSmoke {
 static Dictionary<string,object> Post(StudioHost h,string op){
  var req=(HttpWebRequest)WebRequest.Create(h.Url+"api/"+op);req.Method="POST";req.Proxy=null;req.ContentLength=0;req.Timeout=6500;
  req.Headers["Origin"]=h.Url.TrimEnd('/');req.Headers["X-Studio"]=h.Key;
  using(var x=req.GetResponse())using(var r=new StreamReader(x.GetResponseStream()))return Data.Obj(Data.Json().DeserializeObject(r.ReadToEnd()));
 }
 internal static void Main(){using(var h=new StudioHost()){
  h.Open();var v=Post(h,"diag/start");
  if(Data.Str(v,"status")=="UNAVAILABLE")throw new Exception(Data.Str(v,"reason"));
  string id=Data.Str(v,"run");Data.Need(id.Length==32,"no diagnostic run");
  try{Post(h,"start");throw new Exception("maps became a second native run");}catch(WebException){}
  try{Post(h,"diag/state/00000000000000000000000000000000");throw new Exception("foreign run accepted");}catch(WebException){}
  var jobs=new HashSet<string>();var sw=Stopwatch.StartNew();
  while(sw.ElapsedMilliseconds<22000&&jobs.Count<8){Thread.Sleep(80);v=Post(h,"diag/state/"+id);
   Data.Need(Data.Str(v,"run")==id&&Data.Str(v,"source")=="STOCK_B25_DME31_WINDOWS"&&Data.Str(v,"status")!="FAILED","bad diagnostic session");
   foreach(var o in Data.Arr(v["samples"])){
    var p=Data.Obj(o);Data.Need(v["identity"]!=null,"sample before identity");var ident=Data.Obj(v["identity"]);
    Data.Need(Data.Str(ident,"value")=="5040021620"&&Data.Long(ident,"wireLine")>0&&Data.Long(ident,"modelTick")<Data.Long(p,"requestTick")&&Data.Str(p,"run")==id&&Data.Long(p,"slot")>=0&&Data.Long(p,"appliedTick")<Data.Long(p,"requestTick")&&Data.Long(p,"requestTick")<Data.Long(p,"responseTick"),"unjoined named value");jobs.Add(Data.Str(p,"job"));
   }
  }
  Data.Need(jobs.SetEquals(NamedDiagChannels.Channels.Select(c=>c.Job)),"missing fresh named statuses");
  v=Post(h,"diag/end/"+id);Data.Need(v["identity"]==null&&Data.Arr(v["samples"]).Length==0,"END exposed stale values");
  sw.Restart();while(sw.ElapsedMilliseconds<8000&&Data.Str(v,"status")!="CLOSED"){Thread.Sleep(100);v=Post(h,"diag/state/"+id);}
  Data.Need(Data.Str(v,"status")=="CLOSED"&&Data.Long(v,"nativeCloseTick")>0&&v["identity"]==null&&Data.Arr(v["samples"]).Length==0,"native END not proved");
  var dtc=Data.Obj(v["dtc"]);Data.Need(Data.Str(dtc,"status")=="UNAVAILABLE","DTC false claim");
  Console.WriteLine("PASS exact native Windows DME31: ID 5040021620 + 8 named channels + clean END; DTC NOT READ");
 }}
}
}
