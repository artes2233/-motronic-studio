using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading;

namespace MotronicNative {
internal sealed class R3Codec {
 readonly int[] ids;readonly int[] ntc;readonly int limit; readonly long anchor,gap=2000000; readonly int startSlot,epoch=1; readonly int[] exactOrder;
 readonly byte[] keywords={0x55,0,0x81};
 readonly List<int> buf=new List<int>();
 byte[] outgoing;
 internal int State=0,KeyIndex,Pos,Sequence=2,Count,Consume=-1; // KEY / ID / WRITE / ANSWER / READY / CLOSE
 long deadline=19000000,time=-1;
 internal string Identity;
 internal bool WantsTerminator{get{return State==3&&buf.Count>0&&buf.Count==buf[0];}}
 internal R3Codec(int[] selectors,int[] table,int count=120){Data.Need(count==120||count==127,"Неверный лимит штатного окна");ids=selectors;ntc=table;limit=count;}
 internal R3Codec(int[] selectors,int[] table,int count,long wake,long spacing,int[] order,int firstSlot,int number):this(selectors,table,count){
  Data.Need(wake>=0&&(spacing==ContinuousStand.FastGap||spacing==ContinuousStand.StandardGap)&&order.Length>=8&&order.All(x=>x>=0&&x<8)&&firstSlot>=0&&number>=1&&number<=3,"Неверный план виртуальной эпохи");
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
   if(end&&Consume<0){State=5;deadline=Int64.MaxValue;return outgoing[Pos];}
   if(end)State=3;Wait(end);return outgoing[Pos];
  }
  Data.Need(State==1||State==3,"Несвоевременный байт виртуальной диагностики");
  if(buf.Count==0)Data.Need(State==1?b>=3&&b<=31:b==5,"Недопустимая длина кадра R3");
  buf.Add(b);
  if(buf.Count<=buf[0]){Wait(false);return b^255;}
  Data.Need(b==3,"Терминатор виртуального кадра не совпал");
  int code=buf[2],seq=buf[1];var payload=buf.Skip(3).Take(buf.Count-4).ToArray();
  if(State==1) {
   Identity=Encoding.ASCII.GetString(payload.Select(x=>(byte)x).ToArray());
   Data.Need(code==0xf6&&seq==1&&Identity=="5040021620","Не совпала идентификация виртуального стока 405");
  }else{
   Data.Need(Consume>=0&&Consume<8&&Count<limit&&seq==Sequence+1&&payload.Length==2,"Неверная последовательность именованного ответа");
   var c=Session.Channels[Consume];bool eight=c.Encoding=="RAW8";
   Data.Need(code==(eight?0xfe:0xfb),"Неверный тип ответа выбранного параметра");
   int raw=eight?payload[0]:payload[0]*256+payload[1];Data.Need(raw>=0&&raw<(eight?256:1024),"RAW вне диапазона подтверждённого параметра");
   string disp=Format(Consume,raw);p=new Point{Epoch=epoch,Slot=startSlot+Count,Sequence=seq,Request=anchor+20000000L+gap*Count,Response=t,Raw=raw,Channel=c,Display=disp,Value=Double.Parse(disp,Data.Invariant)};
   Count++;Sequence+=2;
  }
  buf.Clear();State=4;deadline=Int64.MaxValue;return -1;
 }
 static internal long Target(int i){return 20000000L+2000000L*i;}
 void Wait(bool first){deadline=time+(first?19000000:600000);}
 internal int Issue(int channel,bool manualClose=false){
  Data.Need(State==4&&Identity=="5040021620","Стоковый ответ не готов к следующему запросу");
  Consume=channel;Pos=0;buf.Clear();State=2;Wait(true);
  if(channel<0){Data.Need(Count==limit||(manualClose&&Count>=(exactOrder==null?1:0)&&Count<limit),"Не подтверждено штатное завершение");outgoing=new byte[]{3,(byte)(Sequence&255),6,3};}
  else {
   Data.Need(channel==(exactOrder==null?Count%8:exactOrder[Count%exactOrder.Length])&&channel<8&&Count<limit,"Запрос не входит в фиксированную последовательность");
   bool eight=Session.Channels[channel].Encoding=="RAW8";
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
internal sealed class R3Inputs {
 internal const string PlanSha="5bb1f2e7e2321a0a8281befa2ed1a063286a20247b7b048233c60a0c8f69e6b9";
 internal const string MetaSha="fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60";
 static readonly string[] RowNames={"Motordrehzahl","Motortemperatur","Ansauglufttemp","LMM_V","DKP_V","Ubatt","ZW","L_Sonde"};
 internal string Scenario,SourceHash;
 internal byte[] Boot,Rom,Mask,Exe;
 internal long[][] Plan;
 internal int[] Selectors,Ntc;
 internal static R3Inputs Open(string r,string scenario,bool manual=false){
  Data.Need(scenario=="demo"||scenario=="bench_load_targets","Сценарий не входит в подтверждённый набор");
  var asset=Path.Combine(r,"runtime-win");var i=new R3Inputs{Scenario=scenario};
  var plan=Pin(asset,"scenarios.json",65536,PlanSha);
  var d=Data.Obj(Data.Json().DeserializeObject(Data.Utf8.GetString(plan)));
  Data.Need(Data.Str(d,"schema")=="motronic405.fixed-model-r3-inputs/v1"&&Data.Str(d,"rom_sha256")==Data.B25&&Data.Str(d,"mask_sha256")==Data.Mask&&Data.Str(d,"model_sha256")==Session.Model,"Не совпал профиль сценария");
  var pick=Data.Obj(Data.Obj(d["cases"])[scenario]);i.SourceHash=Data.Str(pick,"source_run_sha256");
  Data.Need(Data.ShaText(i.SourceHash)&&Data.Str(pick,"boot_member")==scenario+".boot.csv"&&Data.Str(pick,"input_role")=="FIXED_SCENARIO_STIMULUS_ONLY_NOT_PREVIOUS_REPLIES","Неверная роль входного сценария");
  var a=Data.Arr(pick["plan"]);Data.Need(a.Length==120,"Сценарий неполон");
  i.Plan=new long[120][];
  for(int j=0;j<a.Length;j++){
   var row=Data.Arr(a[j]);Data.Need(row.Length==10,"Неверная ширина сценария");
   var t=row.Select(x=>(long)Data.Int(x)).ToArray();
   Data.Need(t[0]==j&&t[1]==R3Codec.Target(j)-320000&&t[2]>=0&&t[2]<=6800000&&t.Skip(3).Take(6).All(x=>x>=0&&x<=1023)&&(t[9]==0||t[9]==1),"Исходный сценарий выходит за разрешённые рамки");
   i.Plan[j]=t;
  }
  i.Boot=Pin(asset,scenario+".boot.csv",4096,Data.Str(pick,"boot_sha256"));
  i.Rom=Pin(asset,"7951.bin",32768,Data.B25);i.Mask=Pin(asset,"mask.bin",8192,Data.Mask);
  i.Exe=Pin(asset,manual?"MotronicStockR3PacedWorker.exe":"MotronicStockR3Worker.exe",8000000,manual?NativeWorkerPin.PacedSha:NativeWorkerPin.Sha);
  if(manual)i.Plan=new long[ManualM50.MaxSlots][];
  Pin(asset,"DME31.prg",160000,Data.Prg);
  var meta=Data.Obj(Data.Json().DeserializeObject(Data.Utf8.GetString(Pin(asset,"normal_dme31.json",30000,MetaSha))));
  Data.Need(Data.Str(meta,"sha256")==Data.Prg,"Декодер не относится к точному PRG");
  i.Ntc=Data.Arr(meta["ntc"]).Select(Data.Int).ToArray();Data.Need(i.Ntc.Length==1024,"Неполная шкала температуры");
  var matrix=Data.Obj(meta["matrix"]);i.Selectors=new int[8];
  int[] expected={0xcd,8,7,0,2,3,0xae,6};
  for(int j=0;j<8;j++){
   var field=Data.Obj(matrix[RowNames[j]]);string text=Data.Str(field,"ZELLE");int id=Data.Hex(text.StartsWith("0x",StringComparison.Ordinal)?text.Substring(2):text);
   Data.Need(id==expected[j]&&Data.Str(field,"EINH")==Session.Channels[j].Unit,"Имя, селектор или шкала не совпали с проверенным профилем");i.Selectors[j]=id;
  }return i;
 }
 static byte[] Pin(string r,string name,int limit,string expected){
  var path=Path.Combine(r,name);
  Data.Need(File.Exists(path)&&(File.GetAttributes(path)&FileAttributes.ReparsePoint)==0,"Недоступен точный файл: "+name);
  var b=Data.Bounded(path,limit);Data.Need(Data.Sha(b)==expected,"Не совпал SHA файла: "+name);return b;
 }
 internal void Stage(string to){
  Directory.CreateDirectory(to);
  foreach(var f in new[]{Tuple.Create("7951.bin",Rom),Tuple.Create("mask.bin",Mask),Tuple.Create("MotronicStockR3Worker.exe",Exe),Tuple.Create("boot.csv",Boot)})File.WriteAllBytes(Path.Combine(to,f.Item1),f.Item2);
 }
 internal static string FormatPlan(long[] row){return String.Join(" ",row.Skip(2).Select(Data.Format));}
}
}