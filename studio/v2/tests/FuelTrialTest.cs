using System;
using System.Collections.Generic;
using System.Linq;
using System.IO;
namespace MotronicNative {
internal sealed class FuelTrialTest {
 static void Check(bool ok,string m){if(!ok)throw new Exception(m);}
 sealed class Pipe:IStandPipe{
  internal int mode;internal int slot;internal bool off;internal List<string> inputs=new List<string>();
  readonly Queue<string> q=new Queue<string>();
  public uint ProcessId{get;private set;}
  internal Pipe(uint id,int shape){ProcessId=id;mode=shape;}
  public string ReadLine(){return q.Dequeue();}
  public uint Join(){return off?0u:1u;}
  public void Dispose(){}public void Stop(){}
  public void Send(string line){
   var f=line.Split(' ');int start=slot*480000,end=start+480000;
   if(f[0]=="0"){off=true;q.Enqueue("OFF "+slot+" "+start);return;}
   Check(f[0]==ProcessId.ToString()&&q.Count==0,"wrong pipe");
   inputs.Add(line.Substring(2));
   var w=slot+" "+start+" "+end;
   bool changed=slot>=150&&slot<250&&ProcessId==3;
   int word=changed&&mode!=1?1700:1600;
   q.Enqueue("J1 "+w+" 0 0 0 0 0 0 0 0 0 0 0 0 0 0");
   q.Enqueue("L5 "+(changed&&mode==3?"2":f[0])+" "+slot+" "+(slot<75?0:start+100));
   if(slot>=75)q.Enqueue("H 27 1 "+(start+100)+" 8000 61724 "+(changed?136:128));
   int t=start+(mode==2&&changed?40:200);
   if(mode==4&&slot==175&&changed)q.Enqueue("J2 "+w+" 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0");
   else q.Enqueue("J2 "+w+" 1 "+(t+33)+" "+(t+32)+" "+t+" 0 0 0 "+(word%256)+" "+(word/256)+" 0 0 0 0 0 0 0 0");
   q.Enqueue("S "+w+" "+(slot+1)+" "+f[1]+" "+(slot<75?0:1)+" 0 0 0 0 0 0 0 0");
   slot++;
  }
 }
 public static void Main(){
  for(int mode=0;mode<=5;mode++){
   var c=new Pipe(2,0);var t=new Pipe(3,mode);
   var f=new FuelTrial(Guid.NewGuid().ToString("N"));
   try{f.Execute(c,t,Enumerable.Repeat((byte)128,32768).ToArray(),new int[1024],()=>mode==5&&t.slot==170,()=>{});}
   catch(InvalidDataException){if(mode==3)continue;throw;}
   Check(mode!=3,"foreign role accepted");
   Check(c.inputs.SequenceEqual(t.inputs)&&c.off&&t.off&&f.Complete==(mode!=5),"pair alignment");
   var data=Data.Obj(Data.Json().DeserializeObject(Data.Json().Serialize(f.View(true))));
   var rows=Data.Arr(data["rows"]).Select(x=>Data.Obj(x)).ToArray();
   if(mode==5){Check(rows.Length==170,"cancel");continue;}
   Check(rows.Length==350&&Convert.ToDouble(rows[150]["scale"])==1,"scheduler");
   if(mode==2)Check(rows[151]["scale"]==null,"early output");
   if(mode==4)Check(rows[176]["scale"]==null&&rows[177]["scale"]!=null,"gap");
   if(mode==0){
    Check(Math.Abs(Convert.ToDouble(rows[151]["scale"])-1.0625)<1e-8,"ratio");
    Check(Convert.ToDouble(rows[151]["deltaAfr"])<0&&Convert.ToDouble(rows[151]["deltaTorque"])>0,"model");
    Check(Convert.ToDouble(rows[251]["scale"])==1&&Convert.ToDouble(rows[251]["deltaAfr"])==0,"return");
    File.WriteAllText("synthetic-fuel.json",Data.Json().Serialize(f.View(true)));
    Console.WriteLine("SYNTHETIC trial slot 151 AFR change {0}, torque change {1}",rows[151]["deltaAfr"],rows[151]["deltaTorque"]);
   }
   if(mode==1)Check(rows.All(r=>Convert.ToDouble(r["deltaAfr"])==0),"sham");
  }
  Console.WriteLine("PASS paired controller synthetic only: same inputs, A/B/A, sham, early ACK, foreign role, missing, cancel and OFF");
 }
}
}
