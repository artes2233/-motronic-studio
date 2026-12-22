using System;
using System.IO;
namespace MotronicNative {
internal static class AemWidebandTest {
 static int count;
 static void Check(bool ok,string name){if(!ok)throw new Exception(name);count++;}
 static double? Value(AemParser p,long now){var d=Data.Obj(Data.Json().DeserializeObject(Data.Json().Serialize(p.View(now))));return d["lambda"]==null?(double?)null:Convert.ToDouble(d["lambda"]);}
 static string Quality(AemParser p,long now){return (string)Data.Obj(Data.Json().DeserializeObject(Data.Json().Serialize(p.View(now))))["quality"];}
 static void Main(){
  var p=new AemParser(14.7,1000);
  Check(Value(p,0)==null,"initial no data");p.Feed("1.",0);Check(Value(p,0)==null,"fragment");
  p.Feed("050\r\n1.050\r\n",100);Check(Value(p,100)==null,"three lines required");
  p.Feed("1.050\r",200);Check(Math.Abs(Value(p,200).Value-1.05)<1e-8,"lambda assembled");
  Check(Value(p,1200).HasValue,"inclusive TTL");Check(Value(p,1201)==null&&Quality(p,1201)=="STALE","stale no hold");
  p.Feed("15.0\n",1300);Check(Value(p,1300)==null,"mode switch clears value");p.Feed("15.0\r\n15.0\r\n",1400);
  Check(Math.Abs(Value(p,1400).Value-15/14.7)<1e-8,"AFR converted");
  foreach(string bad in new[]{"bAtt","Err","--","NaN","Infinity","1,05","+1.05","1e0","0.1","7.99","20.1","12x","1.05 extra"}){
   p.Feed(bad+"\r\n",1500);Check(Value(p,1500)==null,"reject "+bad);
  }
  p.Feed(new string('1',300)+"\r\n1.1\r\n1.1\r\n1.1\r\n",1600);Check(Math.Abs(Value(p,1600).Value-1.1)<1e-8,"oversize recovery");
  p.Feed("1.\u0000\n",1700);Check(Value(p,1700)==null,"control garbage");
  p.Feed("1.05\n1.05\n1.05\n",1800);Check(Value(p,1800).HasValue,"garbage recovery");
  Check(Value(p,1799)==null,"clock reversal");
  var ethanol=new AemParser(9.8,100);ethanol.Feed("9.8\n9.8\n9.8\n",0);Check(Math.Abs(Value(ethanol,0).Value-1)<1e-8,"explicit stoich");
  var analog=Data.Obj(Data.Json().DeserializeObject(Data.Json().Serialize(AemParser.Analog(3))));
  Check(Math.Abs(Convert.ToDouble(analog["lambda"])-.9853)<1e-8,"analog lambda");Check(Math.Abs(Convert.ToDouble(analog["afrGasoline"])-14.4375)<1e-8,"analog AFR");
  foreach(double v in new[]{-.1,0,.49,4.51,5.0}){var a=Data.Obj(Data.Json().DeserializeObject(Data.Json().Serialize(AemParser.Analog(v))));Check(a["lambda"]==null,"analog invalid "+v);}
  try{new AemParser(0,1000);throw new Exception("bad stoich accepted");}catch(ArgumentException){count++;}
  long clock=0;using(var host=new AemWideband(()=>clock)){
   Check(host.Dispatch("wideband/state").Contains("DISCONNECTED"),"poll never connects");clock=40000;host.Expire();Check(host.Dispatch("wideband/state").Contains("EXPLICIT_USER_APPLY_VERIFIED_SESSION"),"ECU policy no longer globally blocked");
   try{host.Dispatch("wideband/connect/com0/1470/1000");throw new Exception("invalid COM");}catch(InvalidDataException){count++;}
   Check(host.Dispatch("wideband/disconnect").Contains("DISCONNECTED"),"idempotent disconnect");
  }
  Console.WriteLine("PASS AEM fake serial/analog/host: "+count+" assertions; physical ports opened: 0");
 }
}
}
