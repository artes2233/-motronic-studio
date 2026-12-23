// K-only KKL experimental physical adapter. Never instantiated by tests or startup.
using System;
using System.IO;
using System.IO.Ports;
using System.Diagnostics;
using System.Threading;
using System.Text.RegularExpressions;
namespace MotronicNative {
internal sealed class Kw71KklPort : IKw71Port {
 readonly SerialPort port;readonly Stopwatch clock=Stopwatch.StartNew();
 public long NowMs{get{return clock.ElapsedMilliseconds;}}public bool Echo{get;private set;}
 internal Kw71KklPort(string name,int baud,bool echo){
  if(!Regex.IsMatch(name,@"^COM[1-9][0-9]{0,3}$"))throw new InvalidDataException("COM_NAME");
  port=new SerialPort(name,baud,Parity.None,8,StopBits.One){Handshake=Handshake.None,DtrEnable=false,RtsEnable=false,ReadTimeout=500,WriteTimeout=500};
  Echo=echo;try{port.Open();port.DiscardInBuffer();}catch{port.Dispose();throw;}
 }
 public void Wait(int milliseconds){if(milliseconds>0)Thread.Sleep(milliseconds);}
 public void Wake(byte address,int baud){
  port.BaudRate=baud;port.BreakState=false;Wait(500);port.DiscardInBuffer();
  try{
   if(address!=0x10)throw new InvalidDataException("KW71_WAKE_ADDRESS");
   Kw71Wake.Wave(v=>port.BreakState=v,Wait,port.DiscardInBuffer);
  }catch{try{port.BreakState=false;}catch{}throw;}
 }
 public void Write(byte[] bytes){port.Write(bytes,0,bytes.Length);}
 public byte[] Read(int milliseconds){port.ReadTimeout=Math.Max(1,milliseconds);try{return new[]{(byte)port.ReadByte()};}catch(TimeoutException){return new byte[0];}}
 public void Dispose(){try{if(port.IsOpen)port.BreakState=false;}finally{port.Dispose();}}
}
// The same waveform can be driven on a separately validated ADS L output.
// No RTS/DTR-to-L mapping is assumed or enabled for unknown adapters.
internal static class Kw71Wake {
 internal static void Wave(Action<bool> breakLow,Action<int> wait,Action discardWakeEcho){
  breakLow(true);wait(200);
  for(int i=0;i<8;i++){breakLow(((0x10>>i)&1)==0);wait(200);}
  discardWakeEcho();breakLow(false);wait(200);
 }
}
internal static class Kw71Connect {
 // 10000: Online56 replay profile; 9600/4800/1200: owner-requested KKL
 // candidates, NOT established 7951 native speeds. Fresh wake per candidate.
 internal static readonly int[] Candidates={10000,9600,4800,1200};
 internal static Kw71Session Open(Func<int,IKw71Port> factory,int selectedBaud,bool idleConfirmed){
  if(!idleConfirmed)throw new InvalidDataException("IDLE_CONFIRMATION_REQUIRED");
  int[] rates=selectedBaud==0?Candidates:new[]{selectedBaud};
  if(selectedBaud!=0&&Array.IndexOf(Candidates,selectedBaud)<0)throw new InvalidDataException("KW71_BAUD");
  Exception last=null;
  foreach(int rate in rates){Kw71Session session=null;
   try{session=new Kw71Session(factory(rate));session.Start(rate,true);return session;}
   catch(Exception e){if(session!=null)session.Dispose();last=e;
    // Wrong fingerprint/counter or framing after keywords is not a baud retry.
    if(e.Message!="KW71_TIMEOUT"&&e.Message!="KW71_KEYWORDS"&&e.Message!="KW71_SYNC_NOISE")throw;
   }
  }
  throw new IOException("KW71_NO_COMPATIBLE_BAUD: "+(last==null?"none":last.Message));
 }
}
}
