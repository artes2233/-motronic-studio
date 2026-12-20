using System;
using System.IO;
using System.Linq;
namespace MotronicNative {
internal static class Dme31ShortTest {
 static void Need(bool condition,string reason){if(!condition)throw new Exception(reason);}
 static long t;
 static int Feed(NamedR3Codec c,int b){Point p;return c.ReadByte(t+=100,b,out p);}
 static void Answer(NamedR3Codec c,params int[] frame){
  for(int i=0;i<frame.Length-1;i++)Need(Feed(c,frame[i])==(frame[i]^255),"guest frame complement");
  Need(Feed(c,frame.Last())==-1,"guest frame terminator");
 }
 static void Ack(NamedR3Codec c,int first,params int[] frame){
  Need(first==frame[0],"host frame length");
  for(int i=0;i<frame.Length-1;i++)Need(Feed(c,frame[i]^255)==frame[i+1],"host frame ordering");
 }
 static NamedR3Codec Open(){
  var c=new NamedR3Codec(new[]{0xcd,8,7,0,2,3,0xae,6},new int[1024]);
  t=0;
  Need(Feed(c,0x55)==-1&&Feed(c,0)==-1&&Feed(c,0x81)==0x7e,"wake");
  Answer(c,new[]{13,1,0xf6}.Concat("5040021620".Select(x=>(int)x)).Concat(new[]{3}).ToArray());
  for(int i=0;i<8;i++){
   int q=c.Sequence;bool eight=NamedDiagChannels.Channels[i].Encoding=="RAW8";
   int[] ids={0xcd,8,7,0,2,3,0xae,6};
   Ack(c,c.Issue(i),eight?new[]{6,q,1,2,0,ids[i],3}:new[]{4,q,8,ids[i],3});
   Answer(c,5,q+1,eight?0xfe:0xfb,0,0,3);
  }
  return c;
 }
 static void Reject(Action call){
  try{call();}catch(InvalidDataException){return;}catch(InvalidOperationException){return;}
  throw new Exception("malformed DTC accepted");
 }
 static void Main(){
  var x=Open();Ack(x,x.IssueFault(false),3,18,7,3);Answer(x,4,19,0xfc,0,3);
  Need(x.LastWasFault&&x.FaultDone&&x.Faults.Length==0&&x.Transactions==9&&x.Count==8,"empty FIRST must be FC 00");
  Need(x.FaultTick==t&&x.Sequence==20,"bound completion");
  Ack(x,x.Issue(0),6,20,1,2,0,0xcd,3);Answer(x,5,21,0xfe,0,0,3);Need(x.Count==9&&!x.LastWasFault,"parameters resume");
  x=Open();Ack(x,x.IssueFault(false),3,18,7,3);Answer(x,8,19,0xfc,29,1,2,3,4,3);
  Need(!x.FaultDone&&x.Faults.Length==1,"record is not a complete read");
  Ack(x,x.IssueFault(true),3,20,9,3);Answer(x,3,21,9,3);Need(x.FaultDone&&x.Faults[0][0]==29,"terminal ACK completes nonempty read");
  x=Open();Ack(x,x.IssueFault(false),3,18,7,3);Reject(()=>Answer(x,3,19,9,3));Need(!x.FaultDone,"ACK09 must not be interpreted as empty FIRST");
  x=Open();Ack(x,x.IssueFault(false),3,18,7,3);Reject(()=>Answer(x,4,21,0xfc,0,3));Need(!x.FaultDone,"wrong sequence");
  x=Open();Ack(x,x.IssueFault(false),3,18,7,3);Reject(()=>Answer(x,4,19,0xfc,1,3));Need(!x.FaultDone,"unexpected short record");
  Console.WriteLine("PASS empty FC00, nonempty FC5 + terminal ACK, resume, reject fake empty");
 }
}
}
