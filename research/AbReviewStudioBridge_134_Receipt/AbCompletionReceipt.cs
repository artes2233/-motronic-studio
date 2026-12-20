using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using Obj = System.Collections.Generic.Dictionary<string,object>;

namespace MotronicNative {
 internal sealed class AbCompletionReceipt {
  internal readonly string CsvSha,ReceiptSha;
  internal readonly long OffTick;
  internal readonly int Epochs;
  internal readonly byte[] Source;
  internal readonly string RunId;
  AbCompletionReceipt(byte[] source,string receiptSha,string id,int epochs,long off){
   Source=source;CsvSha=Data.Sha(source);ReceiptSha=receiptSha;RunId=id;Epochs=epochs;OffTick=off;
  }
  static void Require(bool ok,string field){
   Data.Need(ok,"Квитанция B не подтверждена · "+field);
  }
  static Obj Json(string s){return Data.Obj(Data.Json().DeserializeObject(s));}
  static byte[] Member(string folder,Obj files,string name){
   var f=Data.Obj(files[name]);
   var bytes=Data.Bounded(Path.Combine(folder,name),1048576);
   Require(bytes.Length==Data.Long(f,"bytes")&&Data.Sha(bytes)==Data.Str(f,"sha256"),name+" SHA-256");
   return bytes;
  }
  // The QA 'source' object carries exact copies of these events, plus line number.
  static void Match(Obj e,Obj copy,int line){
   Require(Data.Long(copy,"line")==line&&copy.Count==e.Count+1&&
     e.All(x=>copy.ContainsKey(x.Key)&&Object.Equals(copy[x.Key],x.Value)),"событие "+line);
  }
  internal static AbCompletionReceipt Load(string path,R3Inputs input){
   try{return Verify(path,input);}
   catch(KeyNotFoundException){throw new InvalidDataException("В квитанции отсутствуют обязательные поля.");}
   catch(ArgumentException){throw new InvalidDataException("Повреждён JSON квитанции или журнала событий.");}
   catch(InvalidOperationException){throw new InvalidDataException("Неверная структура квитанции.");}
  }
  static AbCompletionReceipt Verify(string path,R3Inputs input){
   var bytes=Data.Bounded(path,131072);
   var receipt=Json(Data.Utf8.GetString(bytes).TrimStart('\uFEFF'));
   var folder=Path.GetDirectoryName(Path.GetFullPath(path));
   var files=Data.Obj(receipt["files"]);
   string id=Data.Str(receipt,"run_id");
   var log=Data.Utf8.GetString(Member(folder,files,"events.jsonl")).TrimStart('\uFEFF').Replace("\r\n","\n");
   Require(log.EndsWith("\n",StringComparison.Ordinal),"обрыв events.jsonl");
   var events=log.Substring(0,log.Length-1).Split('\n').Select(Json).ToArray();
   Require(events.Length>=3,"нет событий");
   var first=events[0];var last=events.Last();
   Match(first,Data.Obj(receipt["starts"]),1);Match(last,Data.Obj(receipt["terminal"]),events.Length);
   Require(Data.Str(first,"event")=="STARTING"&&Data.Str(first,"profile_rom")==Data.B25&&
    Data.Str(first,"profile_mask")==Data.Mask&&Data.Bool(first,"virtual_only")&&
    Data.Str(first,"source")=="ACTUAL_VIRTUAL_DME31_FRAME","источник или профиль");
   long pid=Data.Long(first,"worker_pid"),ns=-1;
   for(int i=0;i<events.Length;i++){
    var e=events[i];
    Require(Data.Str(e,"schema")=="motronic405.continuous-stock-virtual/v1"&&Data.Long(e,"event_seq")==i&&
     Data.Str(e,"run_id")==id&&Data.Long(e,"worker_pid")==pid&&Data.Long(e,"host_elapsed_ns")>=ns,"run_id или порядок");
    ns=Data.Long(e,"host_elapsed_ns");
   }
   if(Data.Str(last,"event")=="UNKNOWN")
    throw new InvalidDataException("NOT_CLOSED_NO_CSV · UNKNOWN · Завершение не подтверждено");
   Require(Data.Str(last,"event")=="POWER_OFF"&&!Data.Bool(last,"actual_readings_available"),"нет POWER_OFF");
   var source=Member(folder,files,"live.csv");
   Member(folder,files,"native-wire.csv");
   int pos;bool legacy;
   var s=AbReviewStudioBridge.ReadBytes(source,input,out pos,out legacy);
   var ticks=Data.Arr(receipt["first_last_point_ticks"]);
   Require(s.Id==id&&Data.Long(receipt,"points")==s.Count&&ticks.Length==2&&
     Object.Equals(ticks[0],(int)s.Points[0].Native.Response)&&Object.Equals(ticks[1],(int)s.ModelTick),"прогон, число или границы точек");
   var closes=Data.Arr(receipt["closes"]);
   int epoch=0,n=0,start=0;long t=0;
   Require(Data.Str(events[1],"event")=="POWERED"&&Data.Bool(events[1],"powered"),"POWERED");
   string state="closed";
   for(int i=2;i<events.Length-1;i++){
    var e=events[i];string kind=Data.Str(e,"event");
    if(kind=="EPOCH_OPEN"){
     Require(state=="closed"&&Data.Long(e,"native_wake_tick")>t,"начало эпохи");
     epoch++;start=n;state="open";t=Data.Long(e,"native_wake_tick");
    }else if(kind=="IDENTITY"){
     Require(state=="open"&&Data.Str(e,"identity")=="5040021620"&&Data.Long(e,"native_model_tick")>t,"IDENTITY");
     state="identified";t=Data.Long(e,"native_model_tick");
    }else if(kind=="POINT"){
     Require(state=="identified"&&n<s.Count&&Data.Bool(e,"native_worker_alive"),"вне эпохи");
     var row=s.Points[n++];var p=row.Native;
     Require(p.Epoch==epoch&&Data.Long(e,"slot")==p.Slot&&Data.Long(e,"sequence")==p.Sequence&&
      Data.Long(e,"native_wire_line")==row.WireLine&&Data.Str(e,"job")==p.Channel.Job&&
      Data.Str(e,"diagnostic_display")==p.Display&&Data.Str(e,"unit")==p.Channel.Unit&&
      Data.Long(e,"raw")==p.Raw&&Data.Long(e,"request_tick")==p.Request&&
      Data.Long(e,"response_tick")==p.Response&&p.Request>t,"POINT "+p.Slot);
     t=p.Response;
    }else if(kind=="EPOCH_END"){
     Require(state=="identified"&&n>start&&epoch<=closes.Length&&Data.Long(e,"cpu_reset")==0&&
      !Data.Bool(e,"current_valid")&&Data.Long(e,"native_close_tick")>t,"закрытие эпохи");
     Match(e,Data.Obj(closes[epoch-1]),i+1);t=Data.Long(e,"native_close_tick");state="closed";
    }else throw new InvalidDataException("Недопустимое событие B · "+kind);
    Require(Data.Long(e,"epoch")==epoch,"номер эпохи");
   }
   long off=Data.Long(last,"model_tick");
   Require(state=="closed"&&n==s.Count&&epoch==s.Epoch&&epoch==closes.Length&&off>=t&&off<=ContinuousStand.ModelCap,"неполное завершение");
   return new AbCompletionReceipt(source,Data.Sha(bytes),id,epoch,off);
  }
  internal void Bind(byte[] selected,StandSnapshot s,bool legacy,R3Inputs input){
   Require(s.Id==RunId,"чужой run_id");
   if(legacy){Require(Data.Sha(selected)==CsvSha,"SHA исходного CSV");return;}
   int pos;bool old;
   var original=AbReviewStudioBridge.ReadBytes(Source,input,out pos,out old);
   Require(original.Count==s.Count,"неполная копия");
   for(int i=0;i<s.Count;i++){
    var a=original.Points[i];var b=s.Points[i];var x=a.Native;var y=b.Native;
    Require(a.HostNs==b.HostNs&&a.WireLine==b.WireLine&&x.Epoch==y.Epoch&&x.Slot==y.Slot&&
     x.Sequence==y.Sequence&&x.Request==y.Request&&x.Response==y.Response&&x.Raw==y.Raw&&
     x.Display==y.Display&&x.Channel.Job==y.Channel.Job&&x.Channel.Unit==y.Channel.Unit,"снимок "+i);
   }
  }
 }
}
