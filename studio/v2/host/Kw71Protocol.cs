// Read-only stock 405 family. Port of Online50/DME31 + Online56/AdsLink.
// No arbitrary telegram, memory address, actuator, clear, programming or write API.
using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Collections.Generic;
namespace MotronicNative {
internal interface IKw71Port : IKlinePort {
 long NowMs { get; }
 bool Echo { get; }
 void Wait(int milliseconds);
 void Wake(byte address, int baud);
}
internal sealed class Kw71Sample {
 public string source="STOCK_KW71",provenance="DME31.prg",quality="DME31_PRG_DISPLAY_UNCALIBRATED";
 public string key,unit,payloadHex; public int sequence,raw; public long timeMs; public double value;
 internal object View(){return new{source,provenance,quality,key,unit,payloadHex,sequence,raw,timeMs,value};}
}
internal sealed class Kw71Session : IDisposable {
 readonly IKw71Port port; readonly Queue<byte> rx=new Queue<byte>();
 readonly List<Kw71Sample> samples=new List<Kw71Sample>();
 readonly List<string> faults=new List<string>();
 internal readonly string Run=Guid.NewGuid().ToString("N");
 internal string State="DISCONNECTED",Error="",Identity; internal int Baud;
 bool faultsRead,faultsComplete;long? faultsTimeMs;
 int sequence=2,completed,index;long lastRequest,lastClock=-1;bool disposed,started;
 internal bool Active{get{return State=="READ_ONLY";}}
 internal Kw71Session(IKw71Port port){if(port==null)throw new ArgumentNullException("port");this.port=port;}
 long Now(){long t=port.NowMs;if(t<lastClock)throw new InvalidDataException("NON_MONOTONIC_CLOCK");lastClock=t;return t;}
 static void Need(bool ok,string why){if(!ok)throw new InvalidDataException(why);}
 byte Read(int timeout){
  long deadline=Now()+timeout;
  while(rx.Count==0){
   int left=(int)(deadline-Now());if(left<=0)throw new IOException("KW71_TIMEOUT");
   byte[] batch=port.Read(left);Need(batch!=null&&batch.Length<=256,"KW71_RX_OVERFLOW");
   if(batch.Length==0)throw new IOException("KW71_TIMEOUT");
   Need(Now()<deadline,"KW71_LATE_BYTE");foreach(byte b in batch)rx.Enqueue(b);
  }
  return rx.Dequeue();
 }
 void Send(byte b){port.Write(new[]{b});if(port.Echo)Need(Read(100)==b,"KW71_ECHO_MISMATCH");}
 void Ack(byte b){port.Wait(1);Send((byte)(b^255));}
 byte[] Frame(int expectedSequence,int type,int size){
  var data=new List<byte>();byte length=Read(500);
  Need(length>=3&&length<=31&&(size<0||length==size+3),"KW71_FRAME_LENGTH");data.Add(length);Ack(length);
  for(int i=1;i<=length;i++){byte b=Read(100);data.Add(b);if(i<length)Ack(b);}
  Need(data[length]==3,"KW71_TERMINATOR");Need(data[1]==expectedSequence,"KW71_COUNTER");
  Need(type<0||data[2]==type,"KW71_REPLY_TYPE");return data.ToArray();
 }
 internal void Start(int baud,bool idleConfirmed){
  Need(!started&&!disposed,"KW71_SINGLE_USE_PORT");started=true;
  Need(idleConfirmed,"IDLE_CONFIRMATION_REQUIRED");
  try{
   State="INITIALIZING";Baud=baud;port.Wake(0x10,baud);
   // USB receive timestamps cannot resolve the bits of one 55 byte. Physical path
   // uses explicit baud candidates; edge-based measurement is a separate capability.
   int skipped=0;while(Read(500)!=0x55)Need(++skipped<=16,"KW71_SYNC_NOISE");
   Need(Read(100)==0&&Read(100)==0x81,"KW71_KEYWORDS");port.Wait(1);Send(0x7e);
   byte[] ident=Frame(1,0xf6,-1);Identity=Encoding.ASCII.GetString(ident,3,ident.Length-4);
   Need(Identity=="5040021620","KW71_UNSUPPORTED_IDENTITY");
   // F6 is a compatible-family fingerprint, not a unique 405/7951 attestation.
   State="READ_ONLY";lastRequest=Now();
  }catch(Exception e){Fail(e);throw;}
 }
 byte[] Request(byte command,int address,int size,int reply){
  Need(Active,"KW71_NOT_CONNECTED");
  if(completed>=127){Dispose();State="RECONNECT_REQUIRED";throw new IOException("KW71_127_REQUEST_CAP");}
  try{
   port.Wait((int)Math.Max(0,25-(Now()-lastRequest)));
   byte[] request=command==1?new byte[]{6,(byte)sequence,1,(byte)size,(byte)(address>>8),(byte)address,3}:
    command==8?new byte[]{4,(byte)sequence,8,(byte)address,3}:new byte[]{3,(byte)sequence,command,3};
   for(int i=0;i<request.Length;i++){
    Send(request[i]);if(i<request.Length-1)Need(Read(100)==(byte)(request[i]^255),"KW71_REQUEST_ACK");
   }
   byte[] frame=Frame(sequence+1,reply,size);
   sequence+=2;completed++;lastRequest=Now();return frame;
  }catch(Exception e){Fail(e);throw;}
 }
 void Fail(Exception e){Error=e.Message;if(State!="RECONNECT_REQUIRED")State="FAULTED";rx.Clear();try{DisposePort();}catch{} }
 void DisposePort(){if(!disposed){disposed=true;port.Dispose();}}
 internal Kw71Sample ReadLive(string key){
  var q=Kw71Scales.Get(key); // Only a closed read whitelist can reach Request.
  var f=Request(q.Command,q.Address,2,q.Command==1?0xfe:0xfb);
  int raw=q.Command==1?f[3]:(f[3]<<8)|f[4];
  try{
   if(q.Command==8)Need(raw<=1023,"KW71_ADC_RANGE");
   var s=new Kw71Sample{key=key,unit=q.Unit,raw=raw,value=q.Scale(raw),sequence=f[1],timeMs=Now(),payloadHex=BitConverter.ToString(f.Skip(3).Take(2).ToArray()).Replace("-","").ToLowerInvariant()};
   samples.Add(s);return s;
  }catch(Exception e){Fail(e);throw;}
 }
 internal void Tick(){
  if(!Active)return;
  try{if(Now()-lastRequest>=250){ReadLive(Kw71Scales.Keys[index++%Kw71Scales.Keys.Length]);}}
  catch(Exception e){Fail(e);}
 }
 internal void ReadFaults(){
  if(Active)Error="";faults.Clear();faultsRead=true;faultsComplete=false;faultsTimeMs=Now();
  // Cursor is exhausted within this call; live reads cannot retain DTC authority.
  for(int n=0;n<16;n++){
   byte[] f=Request((byte)(n==0?7:9),0,n==0?5:-1,n==0?0xfc:-1);
   if(n>0&&f[2]==9&&f.Length==4){faultsComplete=true;return;}
   if(f[2]!=0xfc||f.Length!=9){var e=new InvalidDataException("KW71_DTC_SHAPE");Fail(e);throw e;}
   faults.Add(BitConverter.ToString(f.Skip(3).Take(5).ToArray()).Replace("-","").ToLowerInvariant());
  }
  // Partial bounded list, not a successful complete fault scan.
  Error="DTC_PAGE_CAP_PARTIAL";
 }
 internal object View(){return new{source="STOCK_KW71",state=State,error=Error,runId=Run,identity=Identity,baud=Baud,
  clockMs=Now(),clock="host monotonic ms; reception, not sensor publication",hardware="UNVERIFIED_ON_HARDWARE",profile="bosch_405_verified_family",
  samples=samples.Select(s=>s.View()).ToArray(),faults=faults.ToArray(),faultsComplete=faultsRead?(bool?)faultsComplete:null,faultsTimeMs=faultsTimeMs,requests=completed};}
 internal object Export(){return new{schema="studio-stock-kw71/v1",source="STOCK_KW71",run=Run,clock="host monotonic ms",hardware="UNVERIFIED_ON_HARDWARE",identity=Identity,faults=faults.ToArray(),faultsTimeMs=faultsTimeMs,faultsComplete=faultsRead?(bool?)faultsComplete:null,samples=samples.Select(s=>s.View()).ToArray()};}
 internal Kw71Sample[] Samples{get{return samples.ToArray();}}
 public void Dispose(){if(Active||State=="INITIALIZING")State="DISCONNECTED";rx.Clear();DisposePort();}
 // Acquisition-level measurement, never inferred from a USB byte arrival timestamp.
 internal static int DetectBaud(long[] edges,long hz,int[] rates){
  Need(edges!=null&&edges.Length==10&&hz>0,"KW71_NEED_55_EDGES");
  double[] widths=edges.Skip(1).Select((x,i)=>(double)(x-edges[i])).ToArray();
  double median=widths.OrderBy(x=>x).ElementAt(4);Need(median>0&&widths.All(x=>Math.Abs(x-median)<=.15*median),"KW71_UNSTABLE_55");
  var hits=rates.Where(r=>r>0&&Math.Abs(hz/median-r)/r<=.035).ToArray();Need(hits.Length==1,"KW71_AMBIGUOUS_BAUD");return hits[0];
 }
}
}
