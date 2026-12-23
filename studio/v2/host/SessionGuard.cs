using System;
namespace MotronicNative {
// One owner per COM port. Zero Cal K-line and stock KW71 are ECU sessions on the
// same K-line and exclude each other in StudioHost; the AEM wideband is an
// independent receive-only COM, but never on a port another session already owns.
internal static class SessionGuard {
 internal static string Norm(string port){return (port??"").Trim().ToUpperInvariant();}
 internal static void PortFree(string requester,string port,string klinePort,string kw71Port,string aemPort){
  string p=Norm(port);if(p==""||p=="NONE")return;
  Data.Need(requester=="kline"||p!=Norm(klinePort),"COM "+p+" уже занят K-line (Zero Cal)");
  Data.Need(requester=="kw71"||p!=Norm(kw71Port),"COM "+p+" уже занят стоковым KW71");
  Data.Need(requester=="aem"||p!=Norm(aemPort),"COM "+p+" уже занят ШДК AEM");
 }
}
}
