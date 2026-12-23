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
internal sealed class KlineConnection : IDisposable {
 readonly string pack;readonly byte[] stock;
 readonly Func<string,int,IKlinePort> createPort;
 BootwinSession session;BootwinProfile profile;
 BootwinProfile.Layout layout;
 byte[] ram,undo;int undoMap=-1;
 bool online,uncertain;string source="",state="DISCONNECTED",error="",run;
 BootwinPacket last;readonly Stopwatch clock=Stopwatch.StartNew();long lastAt;
 readonly Queue<object> log=new Queue<object>();
 readonly Queue<object> fresh=new Queue<object>();long sequence;
 internal bool Active{get{return session!=null;}}
 internal KlineConnection(string root) {
  pack=Path.Combine(root,"firmware","7951");
  // Defer all file and device access until an explicit operation.
  stock=null;createPort=(name,baud)=>new SystemKlinePort(name,baud);
 }
 internal KlineConnection(string packPath,byte[] stockBytes,Func<string,int,IKlinePort> factory) {
  pack=packPath;stock=stockBytes;createPort=factory;
 }
 byte[] Stock(){return stock??File.ReadAllBytes(Path.Combine(pack,"7951.bin"));}
 internal object Dispatch(string[] args) {
  string op=args.Length==0?"state":args[0];
  if(op=="ports")return KlineWire.Ports();
  if(op=="disconnect"){Dispose();return View();}
  if(op=="connect") {
   if(args.Length!=7||Active)throw new InvalidOperationException("CONNECT_ARGUMENTS_OR_ALREADY_CONNECTED");
   bool model=args[1]=="bench";
   if(!model&&args[1]!="ecu")throw new InvalidDataException("SOURCE");
   int baud=int.Parse(args[3]);
   if(args[4]!="ro"&&args[4]!="online"||args[5]!="echo"&&args[5]!="noecho"||args[6]!="user")
    throw new InvalidDataException("EXPLICIT_USER_CONNECT_REQUIRED");
   var layoutBytes=File.ReadAllBytes(Path.Combine(pack,"zero_cal_manifest.json"));
   if(BootwinProfile.Sha(layoutBytes)!=BootwinProfile.ManifestSha)throw new InvalidDataException("MANIFEST_IDENTITY");
   layout=Data.Json().Deserialize<BootwinProfile.Layout>(System.Text.Encoding.UTF8.GetString(layoutBytes));
   if(baud!=14400&&baud!=2400)throw new InvalidDataException("SUPPORTED_PROFILE_BAUD_14400_OR_2400");
   profile=BootwinProfile.Load(Path.Combine(pack,"zero_cal_manifest.json"),baud,layout.baud_variants[baud.ToString()]);
   if(BootwinProfile.Sha(Stock())!=profile.StockSha)throw new InvalidDataException("WRONG_STOCK");
   IBootwinWire wire=null;
   try {
    source=model?"VIRTUAL_MODEL":"ECU_KLINE";online=args[4]=="online";uncertain=false;error="";
    if(model)wire=new BootwinVirtualWire(profile,Stock());
    else {
     var serial=new KlineWire(createPort(args[2].ToUpperInvariant(),baud),args[5]=="echo");
     wire=serial;state="VERIFYING_ROM";serial.Verify(profile);
    }
    run=Guid.NewGuid().ToString("N");
    session=new BootwinSession(profile,wire);
    session.Telemetry=Receive;
    // Native Verify already sent A5; duplicate A5 is ignored by online patch.
    session.Enter();ram=Read(0x5000,3996);
    undo=null;undoMap=-1;state=online?"ONLINE":"READ_ONLY";
   }catch(Exception ex){if(wire!=null)wire.Close();Fault(ex);throw;}
   return View();
  }
  if(op=="state"){if(Active)try{session.Poll(10);}catch(Exception ex){Fault(ex);}return View();}
  if(op=="log")return log.ToArray();
  if(!Active)throw new InvalidOperationException("NOT_CONNECTED");
  try {
   if(op=="refresh"){ram=Read(0x5000,3996);return View();}
   if(op=="map"&&args.Length==2) {
    var map=Map(int.Parse(args[1]));var data=Read(map.ram_address,map.size_bytes);
    Array.Copy(data,0,ram,map.ram_address-0x5000,data.Length);return new{data=data.Select(b=>(int)b).ToArray()};
   }
   // apply is the session-bound, compare-before-write interface shared by editors.
   // A stale run or stale preimage must fail before a single write reaches the wire.
   if(op=="apply"&&args.Length==6) {
    if(args[1]!=run||args[5]!="user")throw new InvalidOperationException("STALE_SESSION_OR_USER_APPLY_REQUIRED");
    var target=Map(int.Parse(args[2]));
    if(!online)throw new InvalidOperationException("READ_ONLY");
    var before=Read(target.ram_address,target.size_bytes);
    string actual=BitConverter.ToString(before).Replace("-","").ToLowerInvariant();
    if(args[3]!=actual)throw new InvalidOperationException("STALE_MAP_READ_AGAIN");
    return Dispatch(new[]{"write",args[2],args[4]});
   }
   if((op=="write"&&args.Length==3)||(op=="rollback"&&args.Length==1)) {
    if(!online)throw new InvalidOperationException("READ_ONLY");
    int id=op=="write"?int.Parse(args[1]):undoMap;var map=Map(id);
    byte[] data;
    if(op=="write") {
     if(args[2].Length!=map.size_bytes*2||!Regex.IsMatch(args[2],"^[0-9a-f]+$"))
      throw new InvalidDataException("WHOLE_MAP_HEX_REQUIRED");
     data=Enumerable.Range(0,map.size_bytes).Select(i=>Convert.ToByte(args[2].Substring(i*2,2),16)).ToArray();
     undo=Read(map.ram_address,map.size_bytes);undoMap=id;
    } else {if(undo==null)throw new InvalidOperationException("NO_ROLLBACK");data=undo;}
    uncertain=true;
    for(int i=0;i<data.Length;i+=16)session.Write(map.ram_address+i,data.Skip(i).Take(16).ToArray(),750);
    if(!Read(map.ram_address,data.Length).SequenceEqual(data))throw new InvalidDataException("WHOLE_MAP_COMPARE");
    Array.Copy(data,0,ram,map.ram_address-0x5000,data.Length);uncertain=false;
    if(op=="rollback"){undo=null;undoMap=-1;}
    return View();
   }
   if(op=="project") {
    ram=Read(0x5000,3996);var baseline=Stock();
    var allowed=new HashSet<int>(layout.maps.SelectMany(m=>Enumerable.Range(m.ram_address-0x5000,m.size_bytes)));
    // Export only whitelist bodies, not axes/scalars or any arbitrary RAM.
    var diff=Enumerable.Range(0,ram.Length).Where(i=>allowed.Contains(i)&&ram[i]!=baseline[0x6A00+i])
     .Select(i=>new[]{0x6A00+i,(int)ram[i]}).ToArray();
    return new{format="Studio2/B25/1",sha=profile.StockSha,patch=diff};
   }
   throw new InvalidDataException("KLINE_OPERATION");
  }catch(Exception ex) {
   // Validation errors happen before I/O; a possibly partial write is terminal.
   if(uncertain||ex is IOException||ex is TimeoutException)Fault(ex);
   throw;
  }
 }
 BootwinProfile.Region Map(int id) {
  if(id<1||id>99)throw new InvalidDataException("MAP_ID");
  var map=layout.maps[id-1];
  if(map.access!="ALLOWED_MAP_BODY")throw new InvalidDataException("MAP_WHITELIST");
  return map;
 }
 byte[] Read(int address,int length) {
  var bytes=new List<byte>();
  for(int i=0;i<length;i+=32)bytes.AddRange(session.Read(address+i,Math.Min(32,length-i),750));
  return bytes.ToArray();
 }
 void Receive(BootwinPacket packet) {
  last=packet;lastAt=clock.ElapsedMilliseconds;
  var sample=new{run=run,source=source,observed_ms=lastAt,sequence=++sequence,quality="AA55_SUM8_RAW_UNITS_UNQUALIFIED",raw=packet.Data.Select(b=>(int)b).ToArray()};
  log.Enqueue(sample);fresh.Enqueue(sample);while(fresh.Count>512)fresh.Dequeue();
  while(log.Count>12000)log.Dequeue();
 }
 internal object View() {
  var baseline=Active?Stock():null;
  var frames=fresh.ToArray();fresh.Clear();
  return new{state=state,error=error,source=source,run=run,native_profile=Active?(source=="ECU_KLINE"?"VERIFIED_ZERO_CAL_ROM_HARDWARE_UNTESTED":"MODEL_ONLY"):BootwinProfile.NativeStatus,
   can_apply=Active&&online&&!uncertain,apply_warning="RAM_WRITE_NON_ATOMIC_HARDWARE_UNTESTED",
   clockMs=clock.ElapsedMilliseconds,frames=frames,
   profile_sha=Active?profile.FirmwareSha:null,patch_read_verified=Active&&source=="ECU_KLINE",
   model_profile=Active&&source=="VIRTUAL_MODEL",uncertain=uncertain,rollback=Active&&undo!=null,
   differs=Active&&ram!=null?(int?)Enumerable.Range(0,ram.Length).Count(i=>ram[i]!=baseline[0x6A00+i]):null,
   telemetry=Active&&last!=null&&clock.ElapsedMilliseconds-lastAt<850?new{observed_ms=lastAt,raw=last.Data.Select(b=>(int)b).ToArray(),quality="AA55_SUM8_RAW_UNITS_UNQUALIFIED"}:null};
 }
 void Fault(Exception ex){error=ex.Message;Dispose();state="FAULT";}
 public void Dispose() {
  if(session!=null){session.Dispose();session=null;}
  last=null;ram=null;undo=null;undoMap=-1;source="";run=null;log.Clear();fresh.Clear();state="DISCONNECTED";
 }
}
}
