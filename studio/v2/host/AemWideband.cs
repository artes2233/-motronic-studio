using System;
using System.IO;
using System.IO.Ports;
using System.Globalization;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;

namespace MotronicNative {
// Receive-only; independent from ECU transport. No port is opened by construction/polling.
internal sealed class AemParser {
 readonly StringBuilder pending=new StringBuilder();
 readonly double stoich; readonly long ttl;
 bool dropping; string candidate="", mode=""; int confirmations;
 internal long Sequence, ReceivedMs=-1; internal double? Lambda; internal string Quality="NO_DATA";
 internal AemParser(double stoichAfr,long staleMs){
  if(double.IsNaN(stoichAfr)||double.IsInfinity(stoichAfr)||stoichAfr<6||stoichAfr>25||staleMs<100||staleMs>10000)throw new ArgumentException("AFR / timeout");
  stoich=stoichAfr;ttl=staleMs;
 }
 internal void Feed(string bytes,long now){
  foreach(char c in bytes){
   if(c=='\r'||c=='\n'){
    if(dropping){dropping=false;pending.Length=0;continue;}
    if(pending.Length>0){Line(pending.ToString(),now);pending.Length=0;}
   }else if(!dropping){
    if(c<32||c>126||pending.Length>=32){dropping=true;pending.Length=0;Invalidate("GARBAGE");}
    else pending.Append(c);
   }
  }
 }
 void Invalidate(string reason){Lambda=null;Quality=reason;candidate="";confirmations=0;}
 void Line(string line,long now){
  double value;string s=line.Trim();
  if(!Regex.IsMatch(s,@"^\d{1,2}(?:\.\d{1,4})?$")||!double.TryParse(s,NumberStyles.AllowDecimalPoint,CultureInfo.InvariantCulture,out value)){
   Invalidate("GARBAGE");return;
  }
  string detected=value>=.55&&value<=2?"lambda":value>=8&&value<=20?"AFR":"";
  if(detected==""){Invalidate("OUT_OF_RANGE");return;}
  if(candidate!=detected){candidate=detected;confirmations=0;}
  confirmations=Math.Min(3,confirmations+1);
  if(confirmations<3){Lambda=null;Quality="DETECTING_MODE";return;}
  double lambda=detected=="lambda"?value:value/stoich;
  if(lambda<.55||lambda>2){Invalidate("OUT_OF_RANGE");return;}
  mode=detected;Lambda=lambda;Quality="VALID";ReceivedMs=now;Sequence++;
 }
 internal object View(long now){
  bool fresh=Lambda.HasValue&&now>=ReceivedMs&&now-ReceivedMs<=ttl;
  return new{source="AEM_30_0300_SERIAL",unit="lambda",mode=mode,quality=Lambda.HasValue&&!fresh?"STALE":Quality,
   lambda=fresh?Lambda:null,receivedMs=ReceivedMs,sequence=Sequence,ageMs=ReceivedMs<0?(long?)null:now-ReceivedMs,staleMs=ttl};
 }
 internal static object Analog(double volts){
  bool good=!double.IsNaN(volts)&&!double.IsInfinity(volts)&&volts>=.5&&volts<=4.5;
  return new{source="AEM_30_0300_ANALOG_CONVERSION_ONLY",volts=volts,quality=good?"VALID":volts<.5?"SENSOR_NOT_READY":"SENSOR_ERROR",
   lambda=good?(double?)(.1621*volts+.4990):null,afrGasoline=good?(double?)(2.3750*volts+7.3125):null};
 }
}
internal sealed class AemWideband : IDisposable {
 readonly object sync=new object(); readonly Func<long> now;
 SerialPort port;Thread reader;volatile bool closing;AemParser parser;
 string status="DISCONNECTED",name="",error="",session="";long lastPoll;
 internal AemWideband(Func<long> monotonicMs){now=monotonicMs;}
 internal string Port{get{lock(sync){return port!=null?name:"";}}}
 internal string Dispatch(string op){
  string[] a=op.Split('/');
  if(op=="wideband/ports")return Data.Json().Serialize(new{ports=SerialPort.GetPortNames()});
  if(op=="wideband/disconnect"){Dispose();return View();}
  if(a.Length==5&&a[0]=="wideband"&&a[1]=="connect"){
   if(!Regex.IsMatch(a[2],@"^com[1-9][0-9]{0,3}$"))throw new InvalidDataException("COM port required");
   double stoich=int.Parse(a[3],CultureInfo.InvariantCulture)/100.0;long ttl=long.Parse(a[4],CultureInfo.InvariantCulture);
   var next=new AemParser(stoich,ttl);Dispose();
   // This is the only Open call: authenticated explicit UI connect. No writes, DTR or RTS.
   var device=new SerialPort(a[2].ToUpperInvariant(),9600,Parity.None,8,StopBits.One){Handshake=Handshake.None,DtrEnable=false,RtsEnable=false,ReadTimeout=100,Encoding=Encoding.ASCII};
   try{device.Open();}catch{device.Dispose();throw;}
   lock(sync){port=device;parser=next;name=device.PortName;error="";status="CONNECTED";session=Guid.NewGuid().ToString("N");closing=false;lastPoll=now();}
   reader=new Thread(Read){IsBackground=true};reader.Start();return View();
  }
  if(op!="wideband/state")throw new InvalidDataException("Unknown wideband action");
  return View();
 }
 void Read(){
  try{while(!closing){string s=port.ReadExisting();if(s.Length>0)lock(sync){parser.Feed(s,now());}Thread.Sleep(10);}}
  catch(Exception ex){lock(sync){status="ERROR";error=ex.GetType().Name;parser=null;if(port!=null){port.Dispose();port=null;}}}
 }
 internal void Expire(){if(port!=null&&now()-lastPoll>30000)Dispose();}
 string View(){lock(sync){lastPoll=now();return Data.Json().Serialize(new{schema="motronic.wideband.v1",clockMs=now(),session=session,status=status,port=name,error=error,reading=parser==null?null:parser.View(now()),ecuWritePolicy="EXPLICIT_USER_APPLY_VERIFIED_SESSION",telemetryScales="UNQUALIFIED_AA55"});}}
 public void Dispose(){
  closing=true;var t=reader;if(t!=null)t.Join(1500);reader=null;
  lock(sync){if(port!=null){port.Dispose();port=null;}parser=null;status="DISCONNECTED";session="";}
 }
}
}
