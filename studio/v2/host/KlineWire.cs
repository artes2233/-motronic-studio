// Serial ownership lives in StudioHost. No constructor enumerates or opens a port.
using System;
using System.IO;
using System.IO.Ports;
using System.Linq;
using System.Collections.Generic;
using System.Diagnostics;
using System.Text.RegularExpressions;
using Microsoft.Win32;

namespace MotronicNative {
internal sealed class KlineWire : IBootwinWire {
 readonly IKlinePort port;readonly bool echo;
 readonly Queue<byte> pending=new Queue<byte>();
 bool closed;
 public string Source{get{return "ECU_KLINE";}}
 public string FirmwareSha{get;private set;}
 internal bool Verified{get;private set;}
 internal KlineWire(IKlinePort p,bool stripEcho){port=p;echo=stripEcho;}
 public void Send(byte[] bytes) {
  if(closed)throw new IOException("DISCONNECTED");
  if(echo) {
   // Drain already-arrived telemetry/replies before starting this echo epoch.
   // Never search arbitrary payload for an echo-shaped subsequence.
   byte[] old;
   while((old=port.Read(1)).Length>0) {
    foreach(byte b in old)pending.Enqueue(b);
    if(pending.Count>8192)throw new InvalidDataException("KLINE_RX_BACKLOG");
   }
  }
  port.Write(bytes);
  if(echo) {
   int index=0;var timer=Stopwatch.StartNew();
   while(index<bytes.Length&&timer.ElapsedMilliseconds<500) {
    var raw=port.Read(Math.Max(1,500-(int)timer.ElapsedMilliseconds));
    if(raw.Length==0)break;
    foreach(byte b in raw) {
     if(index<bytes.Length) {
      if(b!=bytes[index++])throw new InvalidDataException("KLINE_ECHO_MISMATCH_CHECK_ECHO_SETTING");
     } else pending.Enqueue(b);
    }
   }
   if(index!=bytes.Length)throw new TimeoutException("KLINE_ECHO_TIMEOUT");
  }
 }
 public byte[] Read(int waitMilliseconds) {
  if(pending.Count==0)return port.Read(waitMilliseconds);
  var result=pending.ToArray();pending.Clear();return result;
 }
 // Full ROM identity read is deliberately outside the RAM-only session codec.
 // R has no address guard in the pinned patch. Read is idempotent: at most one
 // retry of the same address, never retry W/B or silently reopen a connection.
 internal void Verify(BootwinProfile profile,int totalTimeoutMs=300000) {
  if(totalTimeoutMs<1)throw new ArgumentOutOfRangeException("totalTimeoutMs");
  var overall=Stopwatch.StartNew();
  Send(new byte[]{0xA5});
  var parser=new BootwinParser();var rom=new byte[32768];
  for(int offset=0;offset<rom.Length;offset+=32) {
   if(overall.ElapsedMilliseconds>=totalTimeoutMs)throw new TimeoutException("PROFILE_TOTAL_DEADLINE");
   int address=0x8000+offset;bool found=false;
   for(int attempt=0;attempt<2&&!found;attempt++) {
    var request=new byte[]{(byte)'R',(byte)address,(byte)(address>>8),32,0};
    request[4]=BootwinCodec.Xor(request.Take(4));Send(request);
    var timer=Stopwatch.StartNew();
    while(timer.ElapsedMilliseconds<750&&!found) {
     var bytes=Read(Math.Max(1,750-(int)timer.ElapsedMilliseconds));
     if(bytes.Length==0)break;
     foreach(var packet in parser.Feed(bytes))
      if(packet.Kind==0x5B&&packet.Address==address&&packet.Data.Length==32) {
       Array.Copy(packet.Data,0,rom,offset,32);found=true;
      }
    }
   }
   if(!found)throw new TimeoutException("PROFILE_ROM_READ_TIMEOUT");
  }
  if(BootwinProfile.Sha(rom)!=profile.FirmwareSha)throw new InvalidDataException("ROM_SHA_OR_PATCH_MISMATCH");
  FirmwareSha=profile.FirmwareSha;Verified=true;
 }
 public void Close(){if(!closed){closed=true;Verified=false;pending.Clear();port.Dispose();}}
 internal static string AdapterHint(string device) {
  if(Regex.IsMatch(device,@"VID_1A86[&+]PID_7523",RegexOptions.IgnoreCase))return "CH340 · 1A86:7523";
  if(Regex.IsMatch(device,@"VID_0403[&+]PID_6001",RegexOptions.IgnoreCase))return "FT232 · 0403:6001";
  return null;
 }
 internal static object[] Ports() {
  // Registry metadata only: FTDI VCP PortName commonly lives under FTDIBUS.
  var hints=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
  try {
   foreach(string bus in new[]{"USB","FTDIBUS"})
    using(var usb=Registry.LocalMachine.OpenSubKey(@"SYSTEM\CurrentControlSet\Enum\"+bus)) {
     if(usb==null)continue;
     foreach(var device in usb.GetSubKeyNames()) {
      string hint=AdapterHint(device);if(hint==null)continue;
      using(var key=usb.OpenSubKey(device)) {
       if(key==null)continue;
       foreach(var instance in key.GetSubKeyNames())
        using(var parameters=key.OpenSubKey(instance+@"\Device Parameters")) {
         var name=parameters==null?null:parameters.GetValue("PortName") as string;
         if(name!=null)hints[name]=hint;
        }
      }
     }
    }
  }catch(System.Security.SecurityException){}catch(UnauthorizedAccessException){}
  return SerialPort.GetPortNames().OrderBy(n=>n).Select(n=>(object)new{name=n,hint=hints.ContainsKey(n)?hints[n]:"USB VID/PID неизвестен"}).ToArray();
 }
}
}
