using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Diagnostics;
namespace MotronicNative {
internal sealed class Kw71FakePort : IKw71Port {
 internal sealed class Step {internal byte Tx;internal byte[] Rx;}
 readonly Queue<Step> steps=new Queue<Step>(); readonly Queue<byte> incoming=new Queue<byte>();
 internal readonly List<byte> Written=new List<byte>();internal int Chunk=256,WakeCount,DisposeCount,WakeAddress,WakeBaud;internal bool Timeout,Unplug,CorruptEcho,CorruptAck;
 internal byte[] Keywords={0x55,0,0x81};internal string Fingerprint="5040021620";internal long Time;
 public long NowMs{get{return Time;}} public bool Echo{get;set;}
 internal Kw71FakePort(bool echo=true){Echo=echo;}
 public void Wait(int ms){Time+=ms;}
 void Add(byte tx,params byte[] rx){steps.Enqueue(new Step{Tx=tx,Rx=rx});}
 internal void FrameAfter(byte tx,byte[] frame){
  Add(tx,frame[0]);for(int i=0;i<frame.Length-1;i++)Add((byte)(frame[i]^255),frame[i+1]);
 }
 public void Wake(byte address,int baud){WakeCount++;WakeAddress=address;WakeBaud=baud;Time+=2500;
  foreach(byte b in Keywords)incoming.Enqueue(b);
  var id=System.Text.Encoding.ASCII.GetBytes(Fingerprint);FrameAfter(0x7e,new[]{(byte)(id.Length+3),(byte)1,(byte)0xf6}.Concat(id).Concat(new byte[]{3}).ToArray());
 }
 internal void Prepare(byte[] request,byte[] frame){
  for(int i=0;i<request.Length-1;i++)Add(request[i],(byte)(request[i]^255));FrameAfter(request[request.Length-1],frame);
 }
 internal void Live(int seq,string key,int raw=21,int? replySeq=null,int? type=null,int terminator=3){
  var q=Kw71Scales.Get(key);
  var req=q.Command==1?new byte[]{6,(byte)seq,1,2,(byte)(q.Address>>8),(byte)q.Address,3}:new byte[]{4,(byte)seq,8,(byte)q.Address,3};
  byte a=q.Command==1?(byte)raw:(byte)(raw>>8),b=q.Command==1?(byte)7:(byte)raw;
  Prepare(req,new byte[]{5,(byte)(replySeq??seq+1),(byte)(type??(q.Command==1?0xfe:0xfb)),a,b,(byte)terminator});
 }
 internal void Dtc(int seq,bool next,params byte[] payload){Prepare(new byte[]{3,(byte)seq,(byte)(next?9:7),3},new[]{(byte)(payload.Length+3),(byte)(seq+1),(byte)(payload.Length==0?9:0xfc)}.Concat(payload).Concat(new byte[]{3}).ToArray());}
 public void Write(byte[] bytes){foreach(byte b in bytes){
  if(Unplug)throw new IOException("UNPLUG");Written.Add(b);
  if(steps.Count==0)throw new Exception("FAKE_UNEXPECTED_TX "+b);
  Step s=steps.Dequeue();if(b!=s.Tx)throw new Exception("FAKE_EXPECT_TX "+s.Tx+" got "+b);
  if(Echo)incoming.Enqueue((byte)(CorruptEcho?b^1:b));
  foreach(byte v in s.Rx)incoming.Enqueue((byte)(CorruptAck?v^1:v));
 }}
 public byte[] Read(int ms){Time++;if(Unplug)throw new IOException("UNPLUG");if(Timeout||incoming.Count==0){Time+=ms;return new byte[0];}
  int n=Math.Min(Chunk,incoming.Count);var b=new byte[n];for(int i=0;i<n;i++)b[i]=incoming.Dequeue();return b;}
 public void Dispose(){DisposeCount++;}
}
internal sealed class Kw71VmPort : IKw71Port {
 readonly Process process;readonly string scenario;bool waiting,closed;long tick,time;int delay=3200;byte? first;
 public bool Echo{get{return false;}}public long NowMs{get{return time;}}
 internal Kw71VmPort(string executable,string root){
  scenario=Path.GetTempFileName();File.WriteAllText(scenario,"0;BOARD;0;32\n0;ADC;0;117\n0;ADC;2;100\n0;ADC;3;822\n0;ADC;6;360\n0;MUX;0;688\n0;MUX;1;256\n");
  var start=new ProcessStartInfo(executable,"\""+scenario+"\" \""+Path.Combine(root,"firmware/7951/7951.bin")+"\" \""+Path.Combine(root,"firmware/7951/mask.bin")+"\""){UseShellExecute=false,RedirectStandardInput=true,RedirectStandardOutput=true,RedirectStandardError=true,CreateNoWindow=true};
  process=Process.Start(start);
 }
 void Advance(int b){process.StandardInput.WriteLine(b+" "+delay+" 0");process.StandardInput.Flush();waiting=false;delay=3200;}
 byte Next(){
  if(waiting)Advance(-1);
  var task=process.StandardOutput.ReadLineAsync();if(!task.Wait(10000))throw new IOException("VM_READ_TIMEOUT");
  var line=task.Result;if(line==null)throw new IOException("VM_EOF "+process.StandardError.ReadToEnd());
  var fields=line.Split(' ');tick=long.Parse(fields[0]);time=tick/3200;waiting=true;int b=int.Parse(fields[1]);if(b<0||b>255)throw new IOException("VM_FRAMING");return (byte)b;
 }
 public void Wake(byte address,int baud){if(address!=0x10||baud!=10000)throw new Exception("VM_PROFILE");first=Next();}
 public void Wait(int milliseconds){delay+=milliseconds*3200;time+=milliseconds;}
 public void Write(byte[] bytes){if(bytes.Length!=1||!waiting)throw new Exception("VM_TX_TURN");Advance(bytes[0]);}
 public byte[] Read(int ms){byte b;if(first.HasValue){b=first.Value;first=null;}else b=Next();return new[]{b};}
 public void Dispose(){if(closed)return;closed=true;try{if(!process.HasExited)process.Kill();process.WaitForExit();}finally{process.Dispose();File.Delete(scenario);}}
}
internal static class Kw71ProtocolTest {
 static int passed;
 static void Need(bool ok,string label){if(!ok)throw new Exception(label);}
 static void Test(string name,Action test){test();passed++;Console.WriteLine("PASS "+name);}
 static void Reject(Action test,string fragment){try{test();}catch(Exception e){Need(e.Message.Contains(fragment),"Wrong error: "+e.Message);return;}throw new Exception("Expected "+fragment);}
 static Kw71Session Started(Kw71FakePort p){var s=new Kw71Session(p);s.Start(10000,true);return s;}
 public static int Main(string[] args){try{
  if(args.Length>0&&args[0]=="--vm"){
   Test("existing Virtual_ECU_405_Workbench stock KW71 F6 + RAM + ADC",()=>{
    using(var p=new Kw71VmPort(args[1],args[2]))using(var s=new Kw71Session(p)){
     s.Start(10000,true);Need(s.Identity=="5040021620","VM fingerprint");
     foreach(string key in Kw71Scales.Keys){var sample=s.ReadLive(key);Console.WriteLine("VM "+key+" RAW="+sample.raw+" display="+sample.value+" "+sample.unit);}
     Need(s.Samples.Length==9,"VM samples");
     var expected=new Dictionary<string,int>{{"mafVolts",117},{"tpsVolts",100},{"batteryVolts",822},{"narrowbandVolts",360},{"intake",688},{"coolant",256}};
     foreach(var sample in s.Samples)if(expected.ContainsKey(sample.key))Need(sample.raw==expected[sample.key],"VM exact ADC "+sample.key);
    }
   });Console.WriteLine("PASS "+passed+" VM integration; no physical hardware");return 0;
  }
  Test("5-baud 10 LSB-first 200ms K/L waveform",()=>{
   var pins=new List<bool>();var delays=new List<int>();int flush=0;
   Kw71Wake.Wave(pins.Add,delays.Add,()=>flush++);
   Need(string.Join("",pins.Select(x=>x?"0":"1"))=="0000010001","wire symbols");
   Need(delays.SequenceEqual(new[]{200,200,200,200,200,200,200,200,200,200})&&flush==1,"bit periods");
  });
  foreach(bool echo in new[]{true,false})foreach(int chunk in new[]{1,256}){bool e=echo;int c=chunk;
   Test("handshake / echo="+e+" chunk="+c,()=>{var p=new Kw71FakePort(e){Chunk=c};using(var s=Started(p)){Need(s.Identity=="5040021620"&&s.Active,"F6");Need(p.WakeAddress==0x10&&p.WakeBaud==10000,"wake");p.Live(2,"rpm");Need(s.ReadLive("rpm").value==840,"CD x 40");}Need(p.DisposeCount==1,"one close");});
  }
  Test("DME31.prg nine channels, sparse samples, exact payload",()=>{
   var p=new Kw71FakePort();using(var s=Started(p)){int seq=2;foreach(var key in Kw71Scales.Keys){int raw=key=="coolant"?256:key=="intake"?688:key=="narrowbandVolts"?360:100;p.Live(seq,key,raw);var a=s.ReadLive(key);Need(a.raw==raw&&a.source=="STOCK_KW71"&&a.provenance=="DME31.prg","provenance");if(key=="coolant")Need(a.value==80,"NTC ECT");if(key=="intake")Need(a.value==25,"NTC IAT");if(key=="narrowbandVolts")Need(Math.Abs(a.value-.45)<1e-10,"O2 volts");seq+=2;}Need(s.Samples.Length==9,"count");}
  });
  Test("raw10 range violation fences session",()=>{var p=new Kw71FakePort();using(var s=Started(p)){p.Live(2,"coolant",1024);Reject(()=>s.ReadLive("coolant"),"ADC_RANGE");Need(!s.Active&&s.Samples.Length==0,"no sample");}});
  Test("unknown/unsafe jobs rejected before transmission",()=>{var p=new Kw71FakePort();using(var s=Started(p)){int n=p.Written.Count;foreach(var key in new[]{"FS_LOESCHEN","STEUERN_EV1","UPROG","CO_ABGLEICH_PROGRAMMIEREN","RAM_WRITE","0842","ROM_LESEN"})Reject(()=>s.ReadLive(key),"READ_NOT_ALLOWED");Need(p.Written.Count==n,"no writes");}});
  Test("idle confirmation mandatory before factory",()=>{int n=0;Reject(()=>Kw71Connect.Open(rate=>{n++;return new Kw71FakePort();},0,false),"IDLE_CONFIRMATION");Need(n==0,"factory untouched");});
  Test("keyword mismatch closes without diagnostic requests",()=>{var p=new Kw71FakePort(){Keywords=new byte[]{0x55,0,0x82}};using(var s=new Kw71Session(p)){Reject(()=>s.Start(10000,true),"KEYWORDS");Need(p.Written.Count==0&&!s.Active&&p.DisposeCount==1,"fenced");}});
  Test("F6 rejects unsupported family",()=>{var p=new Kw71FakePort(){Fingerprint="0000000000"};using(var s=new Kw71Session(p)){Reject(()=>s.Start(10000,true),"UNSUPPORTED_IDENTITY");Need(!s.Active,"fenced");}});
  Test("receive timeout clears current state",()=>{var p=new Kw71FakePort();using(var s=Started(p)){p.Timeout=true;p.Live(2,"rpm");Reject(()=>s.ReadLive("rpm"),"TIMEOUT");Need(!s.Active&&p.DisposeCount==1,"closed");}});
  Test("unplug closes and never auto reconnects",()=>{var p=new Kw71FakePort();using(var s=Started(p)){p.Unplug=true;Reject(()=>s.ReadLive("rpm"),"UNPLUG");s.Tick();Need(p.WakeCount==1&&!s.Active,"no retry");}});
  Test("echo mismatch is fatal",()=>{var p=new Kw71FakePort();using(var s=Started(p)){p.CorruptEcho=true;p.Live(2,"rpm");Reject(()=>s.ReadLive("rpm"),"ECHO_MISMATCH");Need(!s.Active,"fence");}});
  Test("request complement mismatch fatal",()=>{var p=new Kw71FakePort(false);using(var s=Started(p)){p.CorruptAck=true;p.Live(2,"rpm");Reject(()=>s.ReadLive("rpm"),"REQUEST_ACK");}});
  foreach(string fault in new[]{"counter","type","terminator"}){string f=fault;Test("invalid reply "+f,()=>{var p=new Kw71FakePort();using(var s=Started(p)){p.Live(2,"rpm",21,f=="counter"?5:(int?)null,f=="type"?0xfd:(int?)null,f=="terminator"?4:3);Reject(()=>s.ReadLive("rpm"),f=="counter"?"COUNTER":f=="type"?"REPLY_TYPE":"TERMINATOR");Need(s.Samples.Length==0&&!s.Active,"no invalid sample");}});}
  Test("block counter stops before wrap",()=>{var p=new Kw71FakePort();using(var s=Started(p)){for(int i=0;i<127;i++){p.Live(2+2*i,"rpm");s.ReadLive("rpm");}int n=p.Written.Count;Reject(()=>s.ReadLive("rpm"),"127_REQUEST_CAP");Need(p.Written.Count==n&&s.Samples.Length==127&&!s.Active,"bounded");}});
  Test("keep-alive polls read whitelist",()=>{var p=new Kw71FakePort();using(var s=Started(p)){p.Time+=249;s.Tick();Need(s.Samples.Length==0,"not early");p.Time++;p.Live(2,"rpm");s.Tick();Need(s.Samples.Length==1&&s.Samples[0].key=="rpm","read-only heartbeat");}});
  Test("DTC first,next,end raw pages, no clear",()=>{var p=new Kw71FakePort();using(var s=Started(p)){p.Dtc(2,false,1,2,3,4,5);p.Dtc(4,true,6,7,8,9,10);p.Dtc(6,true);s.ReadFaults();Need(s.Active&&s.Samples.Length==0,"DTC not telemetry");}});
  Test("explicit baud search uses fresh wake and closes rejected port",()=>{var bad=new Kw71FakePort(){Keywords=new byte[]{0x55,0,0}};var good=new Kw71FakePort();int n=0;using(var s=Kw71Connect.Open(rate=>++n==1?bad:good,0,true)){Need(n==2&&bad.DisposeCount==1&&s.Baud==9600,"candidate search");}});
  Test("identity mismatch never triggers baud retry",()=>{int n=0;Reject(()=>Kw71Connect.Open(rate=>{n++;return new Kw71FakePort(){Fingerprint="0000000000"};},0,true),"UNSUPPORTED_IDENTITY");Need(n==1,"no replay");});
  Test("edge measurement stable 55",()=>Need(Kw71Session.DetectBaud(Enumerable.Range(0,10).Select(i=>(long)i*320).ToArray(),3200000,new[]{10000,9600})==10000,"rate"));
  Test("bad / ambiguous sync edges rejected",()=>{Reject(()=>Kw71Session.DetectBaud(new long[10],3200000,new[]{10000}),"UNSTABLE");Reject(()=>Kw71Session.DetectBaud(Enumerable.Range(0,10).Select(i=>(long)i*320).ToArray(),3200000,new[]{10000,10001}),"AMBIGUOUS");});
  Test("monotonic session clock",()=>{var p=new Kw71FakePort();using(var s=Started(p)){p.Time=0;Reject(()=>s.ReadLive("rpm"),"NON_MONOTONIC");Need(!s.Active,"closed");}});
  Console.WriteLine("PASS "+passed+" fake-serial tests; MODEL_ONLY; no hardware opened");return 0;
 }catch(Exception e){Console.Error.WriteLine(e);return 1;}}
}
}
