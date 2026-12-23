using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Web.Script.Serialization;

namespace MotronicNative {
internal static class BootwinProtocolTest {
 static int count;static string pack,manifest;static byte[] stock;static BootwinProfile profile;
 static void Check(bool ok,string label){if(!ok)throw new Exception(label);}
 static void Case(string label,Action action){action();count++;Console.WriteLine("PASS "+label);}
 static void Fails<T>(Action action) where T:Exception {
  try{action();}catch(T){return;}throw new Exception("Expected "+typeof(T).Name);
 }
 static byte[] Hex(string hex){return Enumerable.Range(0,hex.Length/2).Select(i=>Convert.ToByte(hex.Substring(i*2,2),16)).ToArray();}
 static void Equal(byte[] a,byte[] b){Check(a.SequenceEqual(b),BitConverter.ToString(a)+" != "+BitConverter.ToString(b));}
 static BootwinVirtualWire Wire(){return new BootwinVirtualWire(profile,stock);}
 static BootwinSession Session(BootwinVirtualWire w){var s=new BootwinSession(profile,w);s.Enter();return s;}
 static byte[] Request(char c,int a,int n,params byte[] data){return BootwinCodec.Request(profile,c,a,n,data);}
 static byte[] Reply(int address,params byte[] data) {
  var p=new List<byte>{0x5B,(byte)address,(byte)(address>>8),(byte)data.Length};
  p.AddRange(data);p.Add(BootwinCodec.Sum(p.Skip(1)));return p.ToArray();
 }
 static byte[] Telemetry() {
  var a=new byte[26];a[0]=0xAA;a[1]=0x55;
  for(int i=2;i<25;i++)a[i]=(byte)i;
  a[25]=BootwinCodec.Sum(a.Skip(2).Take(23));return a;
 }
 sealed class UnqualifiedWire:IBootwinWire {
  public string Source{get{return "SERIAL";}}
  public string FirmwareSha{get{return profile.FirmwareSha;}}
  public void Send(byte[] b){throw new Exception("Must not send");}
  public byte[] Read(int t){throw new Exception("Must not read");}
  public void Close(){}
 }
 public static void Main(string[] args) {
  pack=args.Length==0?"firmware/7951":args[0];manifest=Path.Combine(pack,"zero_cal_manifest.json");
  stock=File.ReadAllBytes(Path.Combine(pack,"7951.bin"));
  profile=BootwinProfile.Load(manifest,14400,BootwinProfile.Sha(File.ReadAllBytes(Path.Combine(pack,"7951_B25_DUAL_KLINE_BOOTWIN_ZERO_CAL.bin"))));
  Case("golden W XOR",()=>Equal(Request('W',0x571C,1,0x51),Hex("571c57514d")));
  Case("golden B XOR",()=>Equal(Request('B',0x571C,3,1,2,3),Hex("421c57030102030a")));
  Case("golden R XOR",()=>Equal(Request('R',0x571C,3),Hex("521c57031a")));
  Case("golden C RAM",()=>Equal(Request('C',1,0),Hex("43010042")));
  Case("golden C ROM",()=>Equal(Request('C',2,0),Hex("43020041")));
  Case("Q forbidden before wire",()=>Fails<InvalidOperationException>(()=>Request('Q',0,0)));
  Case("C3..5 side effects forbidden",()=>{
   for(int mode=3;mode<=5;mode++){int m=mode;Fails<InvalidOperationException>(()=>Request('C',m,0));}
  });
  Case("wrong baud/profile rejected",()=>Fails<InvalidDataException>(()=>BootwinProfile.Load(manifest,2400,profile.FirmwareSha)));
  Case("unknown profile rejected",()=>Fails<InvalidDataException>(()=>BootwinProfile.Load(manifest,14400,new string('0',64))));
  Case("tampered manifest rejected",()=>{
   string f=Path.GetTempFileName();try{File.WriteAllText(f,File.ReadAllText(manifest)+" ");
    Fails<InvalidDataException>(()=>BootwinProfile.Load(f,14400,profile.FirmwareSha));}finally{File.Delete(f);}
  });
  Case("physical adapter fails closed",()=>Fails<InvalidOperationException>(()=>new BootwinSession(profile,new UnqualifiedWire())));
  Case("read window and length",()=>{
   foreach(var a in new[]{0x4FFF,0x5F9C})Fails<ArgumentOutOfRangeException>(()=>Request('R',a,1));
   Fails<ArgumentOutOfRangeException>(()=>Request('R',0x5000,33));
   Fails<ArgumentOutOfRangeException>(()=>Request('R',0x5F9B,2));
   Fails<ArgumentOutOfRangeException>(()=>Request('R',0x5000,0));
  });
  Case("write outside manifest and fields",()=>{
   Fails<InvalidOperationException>(()=>Request('W',0x5016,1,0x42));
   Fails<InvalidOperationException>(()=>Request('W',0x5000,1,0x42));
   Fails<ArgumentOutOfRangeException>(()=>Request('W',0x5ECE,1,0x42));
  });
  Case("block host limit and crossing body",()=>{
   Fails<ArgumentOutOfRangeException>(()=>Request('B',0x571C,17,new byte[17]));
   Fails<ArgumentOutOfRangeException>(()=>Request('B',0x5ECD,2,new byte[2]));
   Fails<InvalidOperationException>(()=>Request('B',0x551B,2,new byte[2]));
  });
  Case("read reply SUM excludes 5B",()=>{
   Equal(Reply(0x571C,1,2,3),Hex("5b1c57030102037c"));
   var p=new BootwinParser();var packets=p.Feed(Hex("5b1c57030102037c"));
   Check(packets.Count==1&&packets[0].Address==0x571C,"reply");Equal(packets[0].Data,new byte[]{1,2,3});
  });
  Case("all fragmentation boundaries",()=>{
   byte[] all=Telemetry().Concat(Reply(0x571C,0xAA,0x55,0x5B)).ToArray();
   for(int i=0;i<=all.Length;i++){
    var p=new BootwinParser();var got=p.Feed(all.Take(i).ToArray());got.AddRange(p.Feed(all.Skip(i).ToArray()));
    Check(got.Count==2&&p.Buffered==0,"split "+i);
   }
  });
  Case("noise checksum recovery telemetry and reply",()=>{
   var p=new BootwinParser();var bad=Telemetry();bad[25]^=1;
   var r=Reply(0x571C,1);r[r.Length-1]^=1;
   var packets=p.Feed(new byte[]{0,0xAA,0,0x5B,0,0,255}.Concat(bad).Concat(r).Concat(Telemetry()).Concat(Reply(0x571C,1)).ToArray());
   Check(packets.Count==2&&p.BadChecksums>=2,"corrupt accepted");Check(p.Buffered==0,"buffer");
  });
  Case("bounded noisy stream",()=>{
   var p=new BootwinParser();p.Feed(Enumerable.Repeat((byte)0x5B,100000).ToArray());
   Check(p.Buffered<37,"unbounded");
  });
  Case("requires enter intent",()=>{
   using(var s=new BootwinSession(profile,Wire()))Fails<InvalidOperationException>(()=>s.Read(0x571C,1,100));
  });
  Case("model W/R A B A readback",()=>{
   var w=Wire();using(var s=Session(w)){
    var a=s.Read(0x571C,1,100);byte b=(byte)(a[0]^1);
    s.Write(0x571C,new byte[]{b},100);Equal(s.Read(0x571C,1,100),new byte[]{b});
    s.Write(0x571C,a,100);Equal(s.Read(0x571C,1,100),a);Check(!s.Uncertain,"uncertain");
   }
  });
  Case("all99 model protocol body read-write-restore",()=>{
   var layout=new JavaScriptSerializer().Deserialize<BootwinProfile.Layout>(File.ReadAllText(manifest));
   var w=Wire();using(var s=Session(w)){
    foreach(var m in layout.maps)for(int off=0;off<m.size_bytes;off+=16){
     int n=Math.Min(16,m.size_bytes-off),a=m.ram_address+off;
     var before=s.Read(a,n,100);
     Equal(before,stock.Skip(a+0x1A00).Take(n).ToArray());
     var after=before.Select(b=>(byte)(b^1)).ToArray();
     s.Write(a,after,100);Equal(s.Read(a,n,100),after);
     s.Write(a,before,100);Equal(s.Read(a,n,100),before);
    }
   }
  });
  Case("model ignores bad request checksum",()=>{
   var w=Wire();using(var s=Session(w)){
    var before=s.Read(0x571C,1,100);var req=Request('W',0x571C,1,(byte)(before[0]^1));req[4]^=1;
    w.Send(req);Equal(s.Read(0x571C,1,100),before);
   }
  });
  Case("model firmware guard rejects 5ECE",()=>{
   var w=Wire();using(var s=Session(w)){
    var before=s.Read(0x5ECE,1,100);byte value=(byte)(before[0]^1);
    var req=new byte[]{(byte)'W',0xCE,0x5E,value,0};req[4]=BootwinCodec.Xor(req.Take(4));
    w.Send(req);Equal(s.Read(0x5ECE,1,100),before);
   }
  });
  Case("C mode has no acknowledgement",()=>{
   var w=Wire();using(var s=Session(w)){s.SetBank(2);Check(w.Bank==2,"ROM");s.SetBank(1);Check(w.Bank==1,"RAM");}
  });
  Case("bad response checksum times out",()=>{
   var w=Wire();using(var s=Session(w)){w.CorruptReplies=true;Fails<TimeoutException>(()=>s.Read(0x571C,1,100));}
  });
  Case("timeout poisons session and rejects late response",()=>{
   var w=Wire();using(var s=Session(w)){
    w.DropReplies=true;Fails<TimeoutException>(()=>s.Read(0x571C,1,100));
    w.Inject(Reply(0x571C,0));Fails<InvalidOperationException>(()=>s.Read(0x571C,1,100));
   }
  });
  Case("lost write reply is uncertain and no retry",()=>{
   var w=Wire();using(var s=Session(w)){
    w.DropReplies=true;Fails<TimeoutException>(()=>s.Write(0x571C,new byte[]{4},100));
    Check(s.Uncertain&&w.Requests==2,"blind retry or false success");
    Fails<InvalidOperationException>(()=>s.Write(0x571C,new byte[]{4},100));
   }
  });
  Case("write readback mismatch is uncertain",()=>{
   var w=Wire();using(var s=Session(w)){
    w.Inject(Reply(0x571C,99));
    Fails<InvalidDataException>(()=>s.Write(0x571C,new byte[]{4},100));
    Check(s.Uncertain,"false verified write");
    Fails<InvalidOperationException>(()=>s.Read(0x571C,1,100));
   }
  });
  Case("foreign address and telemetry not read evidence",()=>{
   var w=Wire();using(var s=Session(w)){
    w.Inject(Telemetry().Concat(Reply(0x5600,3)).ToArray());
    Equal(s.Read(0x571C,1,100),stock.Skip(0x711C).Take(1).ToArray());
   }
  });
  Case("late A5 after boot window cannot connect",()=>{
   var w=Wire();w.ExpireBootWindow();using(var s=Session(w))Fails<TimeoutException>(()=>s.Read(0x571C,1,100));
  });
  Case("model boot-window silence or noise falls back KW71",()=>{
   foreach(var noise in new[]{new byte[0],new byte[]{0,0xFF,0x51,0xAA,0x55}}){
    var w=Wire();w.Send(noise);Check(w.Mode==0,"premature online");
    w.ExpireBootWindow();Check(w.Mode==2,"not KW71");
    w.Send(new byte[]{0xA5});Check(w.Mode==2,"late trigger accepted");
   }
  });
  Case("model A5 enters MODE1 telemetry and locked W endpoints",()=>{
   var w=Wire();w.Send(new byte[]{0xA5});Check(w.Mode==1,"not MODE1");
   w.FragmentSize=64;var packets=new BootwinParser().Feed(w.Read(100));
   Check(packets.Count==1&&packets[0].Kind==0xAA&&packets[0].Data.Length==23,"AA55 SUM8");
   w.Send(Request('W',0x5ECD,1,0x51));
   w.Send(Request('R',0x5ECD,1));
   packets=new BootwinParser().Feed(w.Read(100));
   Equal(packets[0].Data,new byte[]{0x51});
   // Direct malformed-host request deliberately bypasses manifest to test ROM guard.
   byte[] req=Hex("57ce5e5100");req[4]=BootwinCodec.Xor(req.Take(4));w.Send(req);
   w.Send(Request('R',0x5ECD,1));packets=new BootwinParser().Feed(w.Read(100));
   Equal(packets[0].Data,new byte[]{0x51});
   w.Close();
  });
  Case("disconnect and old session rejected",()=>{
   var w=Wire();var s=Session(w);s.Dispose();Fails<InvalidOperationException>(()=>s.Read(0x571C,1,100));
   using(var fresh=Session(Wire()))Equal(fresh.Read(0x571C,1,100),stock.Skip(0x711C).Take(1).ToArray());
  });
  Case("2400 same protocol separate identity",()=>{
   var p=BootwinProfile.Load(manifest,2400,BootwinProfile.Sha(File.ReadAllBytes(Path.Combine(pack,"7951_B25_DUAL_KLINE_BOOTWIN_ZERO_CAL_2400.bin"))));
   using(var s=new BootwinSession(p,new BootwinVirtualWire(p,stock))){s.Enter();Equal(s.Read(0x571C,1,100),stock.Skip(0x711C).Take(1).ToArray());}
   Fails<InvalidOperationException>(()=>new BootwinSession(profile,new BootwinVirtualWire(p,stock)));
  });
  Console.WriteLine("PASS BootwinProtocolTest: "+count+" cases; VIRTUAL_MODEL only; "+BootwinProfile.NativeStatus);
 }
}
}
