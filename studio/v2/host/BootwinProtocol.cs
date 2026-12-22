// Shared BOOTWIN codec/session/model; explicit serial qualification: KlineWire.cs.
// ROM evidence and deliberately narrower host policy: ZERO_CAL_PROFILE_RU.md.
using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Collections.Generic;
using System.Diagnostics;
using System.Security.Cryptography;
using System.Web.Script.Serialization;

namespace MotronicNative {
internal sealed class BootwinProfile {
 internal const string ManifestSha = "091216e9938973234c79055a8d83ea443a70abd5554ef553c5e902612eb093ba";
 internal const string NativeStatus = "BLOCKED_NATIVE_PROFILE";
 internal sealed class Region {
  public Region(){}
  public int ram_address {get;set;} public int size_bytes {get;set;}
  public string access {get;set;}
 }
 internal sealed class Layout {
  public Layout(){}
  public string schema {get;set;} public string profile {get;set;}
  public string stock_sha256 {get;set;} public string target_sha256 {get;set;}
  public Dictionary<string,string> baud_variants {get;set;}
  public Region[] maps {get;set;} public Region[] fields {get;set;}
 }
 readonly Region[] maps;
 internal readonly string FirmwareSha, StockSha;
 internal readonly int Baud;
 BootwinProfile(Layout layout,int baud) {
  Baud=baud;FirmwareSha=layout.baud_variants[baud.ToString()];
  StockSha=layout.stock_sha256;maps=layout.maps;
 }
 internal static string Sha(byte[] bytes) {
  using(var h=SHA256.Create())return BitConverter.ToString(h.ComputeHash(bytes)).Replace("-","").ToLowerInvariant();
 }
 internal static BootwinProfile Load(string path,int baud,string firmwareSha) {
  var bytes=File.ReadAllBytes(path);
  if(Sha(bytes)!=ManifestSha)throw new InvalidDataException("MANIFEST_IDENTITY");
  var layout=new JavaScriptSerializer().Deserialize<Layout>(Encoding.UTF8.GetString(bytes));
  if(layout.schema!="motronic.zero_cal.layout.v1"||layout.profile!="ZERO_CAL"||
     layout.maps.Length!=99||layout.fields.Length!=51||
     (baud!=2400&&baud!=14400)||layout.baud_variants[baud.ToString()]!=firmwareSha)
   throw new InvalidDataException("WRONG_PROFILE");
  return new BootwinProfile(layout,baud);
 }
 internal void Range(int address,int length,bool write) {
  if(length<1||length>(write?16:32)||address<0x5000||
     address>(write?0x5ECD:0x5F9B)-length+1)
   throw new ArgumentOutOfRangeException("address","Outside host ZeroCal window/length");
  if(write&&!maps.Any(m=>m.access=="ALLOWED_MAP_BODY"&&address>=m.ram_address&&
                        address+length<=m.ram_address+m.size_bytes))
   throw new InvalidOperationException("WRITE_OUTSIDE_MANIFEST_MAP_BODY");
 }
}

// Adapter seam: Read must return within waitMilliseconds; empty means deadline
// or disconnect. KlineWire owns echo and requires full pinned ROM read identity.
internal interface IBootwinWire {
 string Source {get;}
 string FirmwareSha {get;}
 void Send(byte[] bytes);
 byte[] Read(int waitMilliseconds);
 void Close();
}

internal sealed class BootwinPacket {
 internal readonly byte Kind;
 internal readonly int Address;
 internal readonly byte[] Data;
 internal BootwinPacket(byte kind,int address,byte[] data){Kind=kind;Address=address;Data=data;}
}

internal static class BootwinCodec {
 internal static byte Xor(IEnumerable<byte> bytes){byte x=0;foreach(byte b in bytes)x^=b;return x;}
 internal static byte Sum(IEnumerable<byte> bytes){return (byte)(bytes.Sum(b=>(int)b)&255);}
 // C low/high is a selector, not a memory address. Only RAM/ROM are exposed.
 internal static byte[] Request(BootwinProfile profile,char command,int address,int length,byte[] data) {
  if(command=='Q')throw new InvalidOperationException("Q_FORBIDDEN_ZERO_CAL");
  var payload=new List<byte>();payload.Add((byte)command);
  if(command=='C') {
   if((address!=1&&address!=2)||length!=0||data.Length!=0)
    throw new InvalidOperationException("C_SIDE_EFFECT_COMMAND_FORBIDDEN");
   payload.Add((byte)address);payload.Add(0);
  } else {
   if(command!='R'&&command!='W'&&command!='B')throw new InvalidOperationException("UNKNOWN_COMMAND");
   bool write=command!='R';profile.Range(address,length,write);
   if((command=='W'&&(length!=1||data.Length!=1))||
      (command=='B'&&data.Length!=length)||(command=='R'&&data.Length!=0))
    throw new ArgumentException("INVALID_PAYLOAD");
   payload.Add((byte)address);payload.Add((byte)(address>>8));
   if(command=='W')payload.Add(data[0]);
   else {payload.Add((byte)length);if(command=='B')payload.AddRange(data);}
  }
  payload.Add(Xor(payload));return payload.ToArray();
 }
}

// A single streaming parser handles interleaved AA55 and 5B, with bounded state.
internal sealed class BootwinParser {
 readonly List<byte> buffer=new List<byte>();
 internal int BadChecksums {get;private set;}
 internal int Buffered {get{return buffer.Count;}}
 internal void Clear(){buffer.Clear();}
 internal List<BootwinPacket> Feed(byte[] bytes) {
  var packets=new List<BootwinPacket>();
  foreach(byte b in bytes) {
   buffer.Add(b);
   while(buffer.Count>0) {
    int size;
    if(buffer[0]==0xAA) {
     if(buffer.Count<2)break;
     if(buffer[1]!=0x55){buffer.RemoveAt(0);continue;}
     size=26;
    } else if(buffer[0]==0x5B) {
     if(buffer.Count<4)break;
     if(buffer[3]<1||buffer[3]>32){buffer.RemoveAt(0);continue;}
     size=buffer[3]+5;
    } else {buffer.RemoveAt(0);continue;}
    if(buffer.Count<size)break;
    var raw=buffer.Take(size).ToArray();bool telemetry=raw[0]==0xAA;
    if(BootwinCodec.Sum(raw.Skip(telemetry?2:1).Take(size-(telemetry?3:2)))!=raw[size-1]) {
     BadChecksums++;buffer.RemoveAt(0);continue;
    }
    packets.Add(new BootwinPacket(raw[0],telemetry?-1:raw[1]+256*raw[2],
     raw.Skip(telemetry?2:4).Take(telemetry?23:raw[3]).ToArray()));
    buffer.RemoveRange(0,size);
   }
  }
  return packets;
 }
}

// Synchronous single-owner queue: concurrent requests serialize, reentry fails.
// Timeout/verification loss poisons the session; there is no blind write retry.
// The protocol has NO wire request id/epoch/ROM SHA authentication.
internal sealed class BootwinSession : IDisposable {
 readonly BootwinProfile profile;readonly IBootwinWire wire;
 readonly BootwinParser parser=new BootwinParser();readonly object gate=new object();
 bool busy,closed,entered,faulted;
 internal bool Uncertain {get;private set;}
 internal Action<BootwinPacket> Telemetry;
 internal void Poll(int timeoutMs) {
  lock(gate){Need();var timer=Stopwatch.StartNew();
   while(timer.ElapsedMilliseconds<timeoutMs) {
    var bytes=wire.Read(Math.Max(1,timeoutMs-(int)timer.ElapsedMilliseconds));if(bytes.Length==0)break;
    foreach(var packet in parser.Feed(bytes))if(packet.Kind==0xAA&&Telemetry!=null)Telemetry(packet);
   }
  }
 }
 internal BootwinSession(BootwinProfile p,IBootwinWire w) {
  if((w.Source!="VIRTUAL_MODEL"&&!(w is KlineWire&&((KlineWire)w).Verified))||p.FirmwareSha!=w.FirmwareSha)
   throw new InvalidOperationException("BLOCKED_NATIVE_PROFILE_OR_WRONG_PROFILE");
  profile=p;wire=w;
 }
 void Need(){if(closed||faulted||busy)throw new InvalidOperationException("SESSION_CLOSED_FAULTED_OR_BUSY");}
 void Online(){if(!entered)throw new InvalidOperationException("NOT_ONLINE");}
 byte[] ReadCore(int address,int length,int timeoutMs) {
  if(timeoutMs<1)throw new ArgumentOutOfRangeException("timeoutMs");
  profile.Range(address,length,false);
  // Parser does not promote telemetry or an unmatched R reply to read evidence.
  wire.Send(BootwinCodec.Request(profile,'R',address,length,new byte[0]));
  var timer=Stopwatch.StartNew();
  while(timer.ElapsedMilliseconds<timeoutMs) {
   var bytes=wire.Read(Math.Max(1,timeoutMs-(int)timer.ElapsedMilliseconds));
   if(bytes.Length==0)break;
   foreach(var packet in parser.Feed(bytes)) {
    if(packet.Kind==0xAA&&Telemetry!=null)Telemetry(packet);
    if(packet.Kind==0x5B&&packet.Address==address&&packet.Data.Length==length)return packet.Data;
   }
  }
  faulted=true;throw new TimeoutException("BOOTWIN_READ_TIMEOUT_NEW_SESSION_REQUIRED");
 }
 internal void Enter() {
  lock(gate){Need();if(entered)throw new InvalidOperationException("ALREADY_ENTERED");
   wire.Send(new byte[]{0xA5});entered=true; // intent only, not proof of connection
  }
 }
 internal byte[] Read(int address,int length,int timeoutMs) {
  lock(gate){Need();Online();busy=true;try{return ReadCore(address,length,timeoutMs);}catch{faulted=true;throw;}finally{busy=false;}}
 }
 internal void Write(int address,byte[] bytes,int timeoutMs) {
  lock(gate) {
   Need();Online();
   if(timeoutMs<1)throw new ArgumentOutOfRangeException("timeoutMs");
   var request=BootwinCodec.Request(profile,bytes.Length==1?'W':'B',address,bytes.Length,bytes);
   busy=true;Uncertain=true;
   try {
    wire.Send(request);
    if(!ReadCore(address,bytes.Length,timeoutMs).SequenceEqual(bytes)) {
     faulted=true;throw new InvalidDataException("WRITE_READBACK_MISMATCH");
    }
    Uncertain=false;
   } catch {faulted=true;throw;} finally{busy=false;}
  }
 }
 internal void SetBank(int bank) {
  lock(gate){Need();Online();
   // No acknowledgement in the patch: no assertion that this became active.
   wire.Send(BootwinCodec.Request(profile,'C',bank,0,new byte[0]));
  }
 }
 public void Dispose(){lock(gate){if(!closed)wire.Close();closed=true;entered=false;parser.Clear();}}
}

// Deliberately a protocol-level ECU MODEL, not an executing 80C196 VM or engine.
// It independently consumes request bytes according to the pinned ROM grammar.
// Unlike host policy the ROM accepts B up to 32 and R has no address guard.
internal sealed class BootwinVirtualWire : IBootwinWire {
 readonly byte[] memory=new byte[65536];readonly List<byte> rx=new List<byte>();
 readonly Queue<byte> tx=new Queue<byte>();bool closed,online,bootWindow=true;
 internal int Bank=1,FragmentSize=3,Requests;
 internal bool DropReplies,CorruptReplies;
 public string Source {get{return "VIRTUAL_MODEL";}}
 public string FirmwareSha {get;private set;}
 internal BootwinVirtualWire(BootwinProfile p,byte[] stock) {
  if(BootwinProfile.Sha(stock)!=p.StockSha)throw new InvalidDataException("WRONG_STOCK");
  FirmwareSha=p.FirmwareSha;
  Array.Copy(stock,0x6A00,memory,0x5000,3996);
 }
 internal int Mode {get{return online?1:bootWindow?0:2;}}
 internal void ExpireBootWindow(){bootWindow=false;}
 public void Send(byte[] bytes) {
  if(closed)throw new IOException("DISCONNECTED");
  foreach(byte b in bytes) {
   if(!online){
    if(bootWindow&&b==0xA5){
     online=true;
     // Synthetic telemetry only: no engine/VM signal values are fabricated.
     var telemetry=new byte[26];telemetry[0]=0xAA;telemetry[1]=0x55;
     telemetry[22]=(byte)Bank;telemetry[25]=(byte)Bank;
     foreach(byte v in telemetry)tx.Enqueue(v);
    }
    continue;
   }
   if(rx.Count==0&&b!='W'&&b!='B'&&b!='R'&&b!='C')continue;
   rx.Add(b);if(rx.Count<4)continue;
   int size=rx[0]=='C'?4:rx[0]=='B'?rx[3]+5:5;
   if(rx.Count<size)continue;
   var raw=rx.ToArray();rx.Clear();Requests++;
   byte x=0;for(int i=0;i<raw.Length-1;i++)x^=raw[i];
   if(x!=raw[raw.Length-1])continue;
   int a=raw[1]+256*raw[2],n=raw[3];
   if(raw[0]=='R') {
    n=Math.Min(n,32);if(n==0)continue;
    var reply=new List<byte>{0x5B,raw[1],raw[2],(byte)n};
    for(int i=0;i<n;i++)reply.Add(memory[(a+i)&65535]);
    int sum=0;for(int i=1;i<reply.Count;i++)sum+=reply[i];
    reply.Add((byte)(sum&255));
    if(CorruptReplies)reply[reply.Count-1]^=1;
    if(!DropReplies)foreach(byte v in reply)tx.Enqueue(v);
   } else if(raw[0]=='C') {
    if(raw[1]==1||raw[1]==2)Bank=raw[1];
    // C3..5 intentionally not modeled: never emitted by product.
   } else {
    n=raw[0]=='W'?1:n;
    if(n<1||n>32||a<0x5000||a+n-1>0x5ECD)continue;
    Array.Copy(raw,raw[0]=='W'?3:4,memory,a,n);
   }
  }
 }
 internal void Inject(byte[] bytes){foreach(byte b in bytes)tx.Enqueue(b);}
 public byte[] Read(int waitMilliseconds) {
  if(closed)throw new IOException("DISCONNECTED");
  var result=new List<byte>();
  while(tx.Count>0&&result.Count<Math.Max(1,FragmentSize))result.Add(tx.Dequeue());
  return result.ToArray();
 }
 public void Close(){closed=true;rx.Clear();tx.Clear();}
}
}
