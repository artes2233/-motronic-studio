using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
namespace MotronicNative {
internal static class KlineConnectionTest {
 static string pack;static byte[] stock,rom;static BootwinProfile profile;static int cases;
 static void Check(bool ok,string label){if(!ok)throw new Exception(label);}
 static void Case(string name,Action action){action();cases++;Console.WriteLine("PASS "+name);}
 static void Fails<T>(Action action) where T:Exception {try{action();}catch(T){return;}throw new Exception("Expected "+typeof(T).Name);}
 static Dictionary<string,object> Obj(object value){return Data.Obj(Data.Json().DeserializeObject(Data.Json().Serialize(value)));}
 // An IKlinePort fake, not a COM port. RAM requests go to PR #4's ECU model;
 // ROM replies come from pinned BIN. No device APIs are used by these tests.
 sealed class FakeSerial : IKlinePort {
  internal BootwinVirtualWire ecu=new BootwinVirtualWire(profile,stock);
  internal bool Echo=true,Noise=true,Closed,Timeout,Unplug,WrongRom;
  internal int Writes,Reads,DropFirstRom,RomRequests,Fragment=7,ReadDelayMs;
  readonly Queue<byte> bytes=new Queue<byte>();
  public void Write(byte[] request) {
   if(Closed)throw new IOException("UNPLUGGED");
   if(Echo)foreach(byte b in request)bytes.Enqueue(b);
   if(request.Length>0&&request[0]=='R'&&request.Length==5&&(request[2]&0x80)!=0) {
    RomRequests++;
    if(Timeout||DropFirstRom-->0)return;
    int address=request[1]+256*request[2];
    var data=rom.Skip(address-0x8000).Take(request[3]).ToArray();
    if(WrongRom)data[0]^=1;
    var reply=new List<byte>{0x5B,request[1],request[2],request[3]};reply.AddRange(data);
    reply.Add(BootwinCodec.Sum(reply.Skip(1)));
    if(Noise){bytes.Enqueue(0);bytes.Enqueue(0x7F);}
    foreach(byte b in reply)bytes.Enqueue(b);
    return;
   }
   ecu.Send(request);
   if(request.Length>0&&(request[0]=='B'||request[0]=='W')) {
    Writes++;
    if(Unplug){Closed=true;throw new IOException("UNPLUG_MID_WRITE");}
   }
   if(request.Length>0&&request[0]=='R')Reads++;
   byte[] chunk;
   while((chunk=ecu.Read(1)).Length>0)foreach(byte b in chunk)bytes.Enqueue(b);
  }
  public byte[] Read(int ms) {
   if(ReadDelayMs>0)System.Threading.Thread.Sleep(ReadDelayMs);
   if(Closed)throw new IOException("UNPLUGGED");
   var chunk=new List<byte>();
   while(bytes.Count>0&&chunk.Count<Fragment)chunk.Add(bytes.Dequeue());
   return chunk.ToArray();
  }
  public void Dispose(){Closed=true;ecu.Close();}
 }
 static KlineConnection Service(FakeSerial fake){return new KlineConnection(pack,stock,(n,b)=>fake);}
 static void Connect(KlineConnection svc,bool online){svc.Dispatch(new[]{"connect","ecu","com999","14400",online?"online":"ro","echo","user"});}
 public static void Main(string[] args) {
  pack=args.Length==0?"firmware/7951":args[0];
  stock=File.ReadAllBytes(Path.Combine(pack,"7951.bin"));
  rom=File.ReadAllBytes(Path.Combine(pack,"7951_B25_DUAL_KLINE_BOOTWIN_ZERO_CAL.bin"));
  profile=BootwinProfile.Load(Path.Combine(pack,"zero_cal_manifest.json"),14400,BootwinProfile.Sha(rom));
  Case("CH340 USB and FTDI VCP registry hints",()=>{
   Check(KlineWire.AdapterHint("VID_1A86&PID_7523").StartsWith("CH340"),"CH340");
   Check(KlineWire.AdapterHint("VID_0403+PID_6001+SERIAL").StartsWith("FT232"),"FTDIBUS");
   Check(KlineWire.AdapterHint("VID_1234&PID_5678")==null,"unknown");
  });
  Case("constructor/state never opens a device",()=>{
   int opens=0;using(var svc=new KlineConnection(pack,stock,(n,b)=>{opens++;throw new Exception();})) {
    Check((string)Obj(svc.View())["state"]=="DISCONNECTED"&&opens==0,"no autoconnect");
   }
  });
  Case("echo fragmented + noise full ROM SHA read + RAM snapshot",()=>{
   var fake=new FakeSerial{Fragment=1};using(var svc=Service(fake)) {
    Connect(svc,false);var v=Obj(svc.View());
    Check((bool)v["patch_read_verified"]&&fake.RomRequests==1024,"ROM evidence");
    Check((int)v["differs"]==0&&(string)v["native_profile"]=="VERIFIED_ZERO_CAL_ROM_HARDWARE_UNTESTED","RAM and gate");
   }Check(fake.Closed,"clean close");
  });
  Case("read-only rejects writes before transport",()=>{
   var fake=new FakeSerial();using(var svc=Service(fake)) {
    Connect(svc,false);
    Fails<InvalidOperationException>(()=>svc.Dispatch(new[]{"write","1",new string('0',30)}));
    Check(fake.Writes==0,"read only");
   }
  });
  Case("one-map write read-back compare rollback diff project",()=>{
   var fake=new FakeSerial();using(var svc=Service(fake)) {
    Connect(svc,true);svc.Dispatch(new[]{"write","1",new string('0',30)});
    Check((int)Obj(svc.View())["differs"]>0&&fake.Writes==1,"written verified");
    var project=Obj(svc.Dispatch(new[]{"project"}));
    Check((string)project["format"]=="Studio2/B25/1"&&Data.Arr(project["patch"]).Length>0,"diff");
    svc.Dispatch(new[]{"rollback"});Check((int)Obj(svc.View())["differs"]==0,"restored");
   }
  });
  Case("explicit apply shares real-source edit path, stale run/preimage cannot write",()=>{
   var fake=new FakeSerial();using(var svc=Service(fake)) {
    Connect(svc,true);string run=(string)Obj(svc.View())["run"];
    string before=string.Concat(Data.Arr(Obj(svc.Dispatch(new[]{"map","1"}))["data"]).Select(v=>Data.Int(v).ToString("x2")));
    Fails<InvalidOperationException>(()=>svc.Dispatch(new[]{"apply","old","1",before,new string('0',30),"user"}));
    Fails<InvalidOperationException>(()=>svc.Dispatch(new[]{"apply",run,"1",new string('0',30),before,"user"}));
    Check(fake.Writes==0,"stale requests do not write");
    svc.Dispatch(new[]{"apply",run,"1",before,new string('0',30),"user"});
    Check(fake.Writes==1&&(bool)Obj(svc.View())["can_apply"],"user apply readback");
    svc.Dispatch(new[]{"rollback"});
    Check((int)Obj(svc.View())["differs"]==0,"user undo");
   }
  });
  Case("all 99 whitelist bodies accepted, invalid ID/length blocked",()=>{
   var fake=new FakeSerial();using(var svc=Service(fake)) {
    Connect(svc,true);
    for(int id=1;id<=99;id++) {
     var map=Obj(svc.Dispatch(new[]{"map",id.ToString()}));
     var hex=string.Concat(Data.Arr(map["data"]).Select(v=>Data.Int(v).ToString("x2")));
     svc.Dispatch(new[]{"write",id.ToString(),hex});
    }
    int before=fake.Writes;
    Fails<InvalidDataException>(()=>svc.Dispatch(new[]{"write","100","00"}));
    Fails<InvalidDataException>(()=>svc.Dispatch(new[]{"write","1","00"}));
    Check(fake.Writes==before,"whitelist preflight");
   }
  });
  Case("idempotent ROM retry once, no reopen",()=>{
   var fake=new FakeSerial{DropFirstRom=1};using(var svc=Service(fake)) {
    Connect(svc,false);Check(fake.RomRequests==1025,"one retry");
   }
  });
  Case("full ROM verification has a bounded total deadline",()=>{
   var fake=new FakeSerial{ReadDelayMs=5};var wire=new KlineWire(fake,true);
   try{Fails<TimeoutException>(()=>wire.Verify(profile,1));}finally{wire.Close();}
   Check(fake.Closed&&fake.Writes==0,"deadline closes without writes");
  });
  Case("ROM timeout closes port leaves native blocked",()=>{
   var fake=new FakeSerial{Timeout=true};using(var svc=Service(fake)) {
    Fails<TimeoutException>(()=>Connect(svc,true));
    Check(fake.Closed&&!svc.Active&&fake.RomRequests==2,"closed bounded retry");
   }
  });
  Case("wrong patch/SHA never permits session or write",()=>{
   var fake=new FakeSerial{WrongRom=true};using(var svc=Service(fake)) {
    Fails<InvalidDataException>(()=>Connect(svc,true));Check(fake.Writes==0&&fake.Closed&&!svc.Active,"identity");
   }
  });
  Case("echo mismatch fails closed",()=>{
   var fake=new FakeSerial{Echo=false};using(var svc=Service(fake)) {
    Fails<InvalidDataException>(()=>Connect(svc,true));Check(fake.Closed,"echo");
   }
  });
  Case("unplug after write acceptance uncertain, no write retry or rollback",()=>{
   var fake=new FakeSerial();using(var svc=Service(fake)) {
    Connect(svc,true);fake.Unplug=true;
    Fails<IOException>(()=>svc.Dispatch(new[]{"write","1",new string('0',30)}));
    var view=Obj(svc.View());
    Check(fake.Writes==1&&(bool)view["uncertain"]&&!(bool)view["rollback"]&&!svc.Active,"terminal uncertain");
    Fails<InvalidOperationException>(()=>svc.Dispatch(new[]{"rollback"}));
   }
  });
  Case("batched AA55 frames keep sequence, monotonic observation and no physical units",()=>{
   var fake=new FakeSerial();using(var svc=Service(fake)) {
    Connect(svc,false);
    for(int i=0;i<2;i++){var frame=new byte[26];frame[0]=0xAA;frame[1]=0x55;frame[2]=(byte)i;frame[25]=(byte)i;fake.ecu.Inject(frame);}
    fake.Write(new byte[0]);var v=Obj(svc.Dispatch(new[]{"state"}));var frames=Data.Arr(v["frames"]);
    Check(frames.Length==2,"all accepted frames");
    var first=Data.Obj(frames[0]);var second=Data.Obj(frames[1]);
    Check(Data.Int(second["sequence"])>Data.Int(first["sequence"])&&Data.Int(second["observed_ms"])>=Data.Int(first["observed_ms"]),"sequence and clock");
   }
  });
  Case("disconnect clears telemetry, diff and log",()=>{
   var fake=new FakeSerial();using(var svc=Service(fake)) {
    Connect(svc,true);svc.Dispatch(new[]{"disconnect"});
    var v=Obj(svc.View());Check(v["telemetry"]==null&&v["differs"]==null&&Data.Arr(svc.Dispatch(new[]{"log"})).Length==0,"cleared");
   }
  });
  Case("virtual bench never creates serial port",()=>{
   using(var svc=new KlineConnection(pack,stock,(n,b)=>{throw new Exception("Must not open");})) {
    svc.Dispatch(new[]{"connect","bench","none","14400","online","echo","user"});
    var v=Obj(svc.View());Check((bool)v["model_profile"]&&!(bool)v["patch_read_verified"],"source separation");
   }
  });
  Console.WriteLine("PASS KlineConnectionTest: "+cases+" cases; fake serial / MODEL only; 0 physical ports");
 }
}
}
