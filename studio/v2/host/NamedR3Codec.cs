using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading;

namespace MotronicNative {
internal sealed class NamedR3Codec {
 readonly int[] ids;readonly int[] ntc;readonly int limit; readonly long anchor,gap=2000000; readonly int startSlot,epoch=1; readonly int[] exactOrder;
 readonly byte[] keywords={0x55,0,0x81};
 readonly List<int> buf=new List<int>();
 byte[] outgoing;
 const int FaultFirst=-2,FaultNext=-3;
 readonly List<byte[]> faults=new List<byte[]>();
 internal int Transactions;
 internal long FaultTick;
 internal bool FaultDone, LastWasFault;
 internal byte[][] Faults {get{return faults.Select(x=>(byte[])x.Clone()).ToArray();}}
 internal int State=0,KeyIndex,Pos,Sequence=2,Count,Consume=-1; // KEY / ID / WRITE / ANSWER / READY / CLOSE
 long deadline=19000000,time=-1;
 internal string Identity;
 internal bool WantsTerminator{get{return State==3&&buf.Count>0&&buf.Count==buf[0];}}
 internal NamedR3Codec(int[] selectors,int[] table,int count=120){Data.Need(count==120||count==127,"Неверный лимит штатного окна");ids=selectors;ntc=table;limit=count;}
 internal NamedR3Codec(int[] selectors,int[] table,int count,long wake,long spacing,int[] order,int firstSlot,int number):this(selectors,table,count){
  Data.Need(wake>=0&&(spacing==NamedDiagStand.FastGap||spacing==NamedDiagStand.StandardGap)&&order.Length>=8&&order.All(x=>x>=0&&x<8)&&firstSlot>=0&&number>=1&&number<=3,"Неверный план виртуальной эпохи");
  anchor=wake;gap=spacing;exactOrder=order;startSlot=firstSlot;epoch=number;deadline=wake+19000000;
 }
 internal int ReadByte(long t,int b,out Point p){
  p=null;Data.Need(t>time&&t<deadline&&b>=0&&b<256,"Модельный тайм-аут, порядок или повреждённый байт R3");time=t;
  if(State==5){deadline=Int64.MaxValue;return -1;}
  if(State==0){
   Data.Need(KeyIndex<keywords.Length&&b==keywords[KeyIndex++],"Не совпал виртуальный wake R3");
   if(KeyIndex==3){State=1;Wait(true);return 0x7e;}
   Wait(false);return -1;
  }
  if(State==2){
   Data.Need(b==(outgoing[Pos]^255),"Не совпало подтверждение виртуального запроса");
   Pos++;bool end=Pos==outgoing.Length-1;
   if(end&&Consume==-1){State=5;deadline=Int64.MaxValue;return outgoing[Pos];}
   if(end)State=3;Wait(end);return outgoing[Pos];
  }
  Data.Need(State==1||State==3,"Несвоевременный байт виртуальной диагностики");
  bool fault=Consume==FaultFirst||Consume==FaultNext;
  if(buf.Count==0)Data.Need(State==1?b>=3&&b<=31:fault?(b==3||b==4||b==8):b==5,"Недопустимая длина кадра R3");
  buf.Add(b);
  if(buf.Count<=buf[0]){Wait(false);return b^255;}
  Data.Need(b==3,"Терминатор виртуального кадра не совпал");
  int code=buf[2],seq=buf[1];var payload=buf.Skip(3).Take(buf.Count-4).ToArray();
  LastWasFault=false;
  if(State==1) {
   Identity=Encoding.ASCII.GetString(payload.Select(x=>(byte)x).ToArray());
   Data.Need(code==0xf6&&seq==1&&Identity=="5040021620","Не совпала идентификация виртуального стока 405");
  }else if(fault){
   Data.Need(seq==((Sequence+1)&255)&&!FaultDone,"Нарушена последовательность чтения ошибок");
   if(Consume==FaultFirst&&code==0xfc&&payload.Length==1&&payload[0]==0)FaultDone=true;
   else if(Consume==FaultNext&&code==0x09&&payload.Length==0&&faults.Count>0)FaultDone=true;
   else {
    Data.Need(code==0xfc&&payload.Length==5&&payload[0]!=0&&faults.Count<24,"Неверная запись памяти ошибок DME31");
    faults.Add(payload.Select(x=>(byte)x).ToArray());
   }
   FaultTick=t;LastWasFault=true;Transactions++;Sequence=(Sequence+2)&255;
  }else{
   Data.Need(Consume>=0&&Consume<8&&Count<limit&&seq==((Sequence+1)&255)&&payload.Length==2,"Неверная последовательность именованного ответа");
   var c=NamedDiagChannels.Channels[Consume];bool eight=c.Encoding=="RAW8";
   Data.Need(code==(eight?0xfe:0xfb),"Неверный тип ответа выбранного параметра");
   int raw=eight?payload[0]:payload[0]*256+payload[1];Data.Need(raw>=0&&raw<(eight?256:1024),"RAW вне диапазона подтверждённого параметра");
   string disp=Format(Consume,raw);p=new Point{Epoch=epoch,Slot=startSlot+Count,Sequence=seq,Request=anchor+20000000L+gap*Transactions,Response=t,Raw=raw,Channel=c,Display=disp,Value=Double.Parse(disp,Data.Invariant)};
   Count++;Transactions++;Sequence=(Sequence+2)&255;
  }
  buf.Clear();State=4;deadline=Int64.MaxValue;return -1;
 }
 static internal long Target(int i){return 20000000L+2000000L*i;}
 void Wait(bool first){deadline=time+(first?19000000:600000);}
 internal int IssueFault(bool next){
  Data.Need(State==4&&Identity=="5040021620"&&!FaultDone&&(next?faults.Count>0&&faults.Count<=24:Transactions==8&&Count==8),"Чтение памяти ошибок вне короткого теста");
  Consume=next?FaultNext:FaultFirst;Pos=0;buf.Clear();State=2;Wait(true);
  outgoing=new byte[]{3,(byte)Sequence,(byte)(next?9:7),3};
  return outgoing[0];
 }
 internal int Issue(int channel,bool manualClose=false){
  Data.Need(State==4&&Identity=="5040021620","Стоковый ответ не готов к следующему запросу");
  Consume=channel;Pos=0;buf.Clear();State=2;Wait(true);
  if(channel<0){Data.Need(Count==limit||(manualClose&&Count>=(exactOrder==null?1:0)&&Count<limit),"Не подтверждено штатное завершение");outgoing=new byte[]{3,(byte)(Sequence&255),6,3};}
  else {
   Data.Need(channel==(exactOrder==null?Count%8:exactOrder[Count%exactOrder.Length])&&channel<8&&Count<limit,"Запрос не входит в фиксированную последовательность");
   bool eight=NamedDiagChannels.Channels[channel].Encoding=="RAW8";
   var sel=(byte)ids[channel];
   outgoing=eight?new byte[]{6,(byte)Sequence,1,2,0,sel,3}:new byte[]{4,(byte)Sequence,8,sel,3};
  }
  return outgoing[0];
 }
 internal string Format(int i,int raw){
  switch(i){
   case 0:return (raw*40).ToString(Data.Invariant);
   case 1:case 2:return ntc[raw].ToString(Data.Invariant);
   case 3:return (raw*.003175m+1.899m).ToString("0.000000",Data.Invariant);
   case 4:return (raw*.005m).ToString("0.000",Data.Invariant);
   case 5:return (raw*.017025m).ToString("0.000000",Data.Invariant);
   case 6:return (78m-raw*.75m).ToString("0.00",Data.Invariant);
   case 7:return (raw*.00125m).ToString("0.00000",Data.Invariant);
  }
  throw new InvalidDataException("Шкала не входит в фиксированный профиль");
 }
}
}
