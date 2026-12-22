using System;
using System.IO;
namespace MotronicNative {
// Host-level session guards. Fakes only: K-line uses the protocol bench (no port),
// KW71 uses Kw71FakePort, AEM is refused before any SerialPort is constructed.
internal static class SessionGuardTest {
 static int cases;
 static void Check(bool ok,string label){if(!ok)throw new Exception(label);}
 static void Case(string name,Action action){action();cases++;Console.WriteLine("PASS "+name);}
 static void Refused(Action action,string fragment){
  try{action();}catch(Exception e){if(e.Message.Contains(fragment))return;throw new Exception("Expected '"+fragment+"', got "+e.Message);}
  throw new Exception("Expected refusal: "+fragment);
 }
 public static void Main(string[] args){
  var pack=Path.GetFullPath(args.Length>0?args[0]:"firmware/7951");
  var stock=File.ReadAllBytes(Path.Combine(pack,"7951.bin"));
  Case("pure port guard",()=>{
   SessionGuard.PortFree("aem","com5","COM4","","");
   Refused(()=>SessionGuard.PortFree("aem","com4","COM4","",""),"K-line");
   Refused(()=>SessionGuard.PortFree("kline","COM6","","com6",""),"KW71");
   Refused(()=>SessionGuard.PortFree("kw71"," com7 ","","","COM7"),"AEM");
   Refused(()=>SessionGuard.PortFree("aem","COM3","","com3",""),"KW71");
   Refused(()=>SessionGuard.PortFree("kline","com9","","","com9"),"AEM");
   SessionGuard.PortFree("kline","COM4","COM4","","");SessionGuard.PortFree("kw71","COM4","","COM4","");SessionGuard.PortFree("aem","COM4","","","COM4");
   SessionGuard.PortFree("kline","none","","","NONE");SessionGuard.PortFree("aem","","COM1","COM1","COM1");
  });
  int opened=0;Kw71FakePort last=null;
  using(var host=new StudioHost(root=>new KlineConnection(pack,stock,(name,baud)=>{throw new InvalidOperationException("TEST_FORBIDS_PHYSICAL_SERIAL");}),
   (name,rate,echo)=>{opened++;return last=new Kw71FakePort(echo);})){
   Case("K-line Zero Cal active refuses stock KW71 and diagnostics",()=>{
    host.Dispatch("kline/connect/bench/none/14400/ro/echo/user");
    Check(host.Dispatch("kline/state").Contains("READ_ONLY"),"kline bench active");
    Refused(()=>host.Dispatch("kw71/connect/com7/10000/echo/idle"),"K-line");
    Check(opened==0,"KW71 factory untouched while K-line active");
    Refused(()=>host.Dispatch("diag/start"),"K-line");
    host.Dispatch("kline/disconnect");
   });
   string run="";
   Case("stock KW71 active refuses K-line (bench and ECU), diag and same-port AEM",()=>{
    var v=Data.Obj(Data.Json().DeserializeObject(host.Dispatch("kw71/connect/com7/10000/echo/idle")));
    run=(string)v["runId"];
    Check((string)v["state"]=="READ_ONLY"&&opened==1,"KW71 fake session");
    Refused(()=>host.Dispatch("kline/connect/bench/none/14400/ro/echo/user"),"KW71");
    Refused(()=>host.Dispatch("kline/connect/ecu/com8/14400/ro/echo/user"),"KW71");
    Refused(()=>host.Dispatch("diag/start"),"KW71");
    Refused(()=>host.Dispatch("wideband/connect/com7/1470/1000"),"KW71");
    Check(host.Dispatch("wideband/state").Contains("DISCONNECTED"),"AEM never opened");
    Check(last.WakeCount==1,"no second wake");
   });
   Case("ending KW71 releases the K-line for Zero Cal",()=>{
    host.Dispatch("kw71/end/"+run);
    Check(host.Dispatch("kline/connect/bench/none/14400/ro/echo/user").Contains("READ_ONLY"),"kline after KW71 end");
    host.Dispatch("kline/disconnect");
   });
  }
  Console.WriteLine("SessionGuardTest PASS "+cases+" cases");
 }
}
}
