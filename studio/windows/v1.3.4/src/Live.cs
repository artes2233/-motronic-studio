using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;

namespace MotronicNative {
internal sealed class Channel {
 public readonly string Job,Name,Unit,UiUnit,Encoding;
 public Channel(string job,string name,string unit,string ui,string encoding){Job=job;Name=name;Unit=unit;UiUnit=ui;Encoding=encoding;}
}
internal sealed class Point {
 public long Epoch,Slot,Sequence,Request,Response,Raw;
 public Channel Channel;
 public string Display;
 public double Value;
}
internal sealed class Session {
 public const string Schema="motronic405.r3-live-logger/v1",Kind="VIRTUAL_DME31_FRESH",Clock="R3_MODEL_RESPONSE_TICK",Quality="CONFIRMED_COMPLETE_REPLY";
 public const string Matrix="b23f7b7919959330cc9d405a494cbde6deb833bc4cdbed1756d0b7a12882528a",Bridge="018cd09359277cfc18ad6c99873430b4a075f8bc04c14eed090e2c4e916d9aa7",Model="e207798d99fc1e13588d67573ec08ef3b211e23665013b5ba96fb96c45b8520d";
 public static readonly Channel[] Channels={
  new Channel("STATUS_MOTORDREHZAHL","Обороты","1/min","об/мин","RAW8"),
  new Channel("STATUS_MOTORTEMPERATUR","ОЖ (диагн.)","Grad C","°C","RAW10"),
  new Channel("STATUS_AN_LUFTTEMPERATUR","Впуск (диагн.)","Grad C","°C","RAW10"),
  new Channel("STATUS_LMM_VOLT","ДМРВ","V","В","RAW10"),
  new Channel("STATUS_DKP_VOLT","Дроссель","V","В","RAW10"),
  new Channel("STATUS_UBATT","Питание","V","В","RAW10"),
  new Channel("STATUS_ZUENDWINKEL","Угол (диагн.)","Grad KW","° коленвала","RAW8"),
  new Channel("STATUS_L_SONDE","Лямбда-зонд","V","В","RAW10")
 };
 const string Header="run_id,source_kind,clock,quality,epoch,slot,sequence,job,request_tick,response_tick,raw,raw_encoding,diagnostic_display,diagnostic_unit\n";
 public string Id="",Status="WAITING",Reason="",CsvHash="";
 public int Declared=120;public bool Manual;public bool TestRefusal;public string ObservedIdentity;
 public long CloseTick;
 public readonly List<Point> Points=new List<Point>();
 public bool Closed {get{return Status=="CLOSED";}}
 public bool Failure {get{return Status=="UNKNOWN"||Status=="INVALID";}}
 public static Session Parse(byte[] snapshot){
  var s=new Session();
  int length=Array.LastIndexOf<byte>(snapshot,10)+1;
  if(length==0)return s;
  var j=Data.Json(); long lastElapsed=-1,lastResponse=-1;int i=0;
  var lines=Data.Utf8.GetString(snapshot,0,length).Split('\n');
  Data.Need(lines.Length<=132,"Слишком много событий");
  for(int idx=0;idx<lines.Length-1;idx++){
   string line=lines[idx];Data.Need(line.Length>0&&line.Length<=4096&&!s.Closed&&!s.Failure,"Избыточное, пустое или слишком длинное событие");
   var o=Data.Obj(j.DeserializeObject(line));string t=Data.Str(o,"event"),id=Data.Str(o,"run_id");
   var elapsed=Data.Long(o,"host_elapsed_ns");
   Data.Need(Data.Str(o,"schema")==Schema&&Data.Str(o,"source_kind")==Kind&&Data.Str(o,"clock")==Clock&&
    Data.Long(o,"event_seq")==i&&elapsed>=0&&elapsed>=lastElapsed,"Сбой схемы, порядка или часов потока");
   lastElapsed=elapsed;
   if(i==0){
    string scenario=Data.Str(o,"scenario");
    bool ownerNative=o.ContainsKey("runner");
    if(ownerNative){
      s.Manual=Data.Str(o,"runtime_scope")==R3LocalRun.InteractiveScope;
      s.Declared=s.Manual?127:120;
      Data.Need(NativeWorkerPin.Available&&Data.Str(o,"runner")==R3LocalRun.Runner&&
       (s.Manual||Data.Str(o,"runtime_scope")==R3LocalRun.TestBackend)&&Data.Str(o,"worker_sha256")==(s.Manual?NativeWorkerPin.PacedSha:NativeWorkerPin.Sha)&&
       Data.Str(o,"input_sha256")==R3Inputs.PlanSha&&(s.Manual?scenario=="manual":scenario=="demo"||scenario=="bench_load_targets"),
       "Не совпали входы нативного виртуального 405");
     }
    else Data.Need(scenario=="demo","Несовместимый архив R3");
    Data.Need(t=="STARTING"&&Regex.IsMatch(id,@"\A[0-9a-f]{32}\z")&&Data.Str(o,"rom_sha256")==Data.B25&&Data.Str(o,"mask_sha256")==Data.Mask&&Data.Str(o,"prg_sha256")==Data.Prg&&
     Data.Str(o,"matrix_sha256")==Matrix&&Data.Str(o,"r3_bridge_sha256")==Bridge&&Data.Str(o,"model_host_source_sha256")==Model&&
     Data.Str(o,"wake_kind")=="SYNTHETIC_VIRTUAL_TAPE"&&Channels.Any(c=>c.Job==Data.Str(o,"selected_job")),"Не совпадает профиль/происхождение R3");
    s.Id=id;s.Status="READING";s.TestRefusal=Data.Bool(o,"test_refusal");
   } else {
    Data.Need(s.Id==id,"Смешение разных run_id");
    if(t=="POINT") {
     var row=Data.Obj(o["point"]);int count=s.Points.Count;Data.Need(count<s.Declared,"Лишний ответ");
     var c=Channels[count%Channels.Length];
     var p=new Point{Epoch=Data.Long(row,"epoch"),Slot=Data.Long(row,"slot"),Sequence=Data.Long(row,"sequence"),Request=Data.Long(row,"request_tick"),
      Response=Data.Long(row,"response_tick"),Raw=Data.Long(row,"raw"),Display=Data.Str(row,"diagnostic_display"),Channel=c};
     if(o.ContainsKey("native_identity")){
      string idn=Data.Str(o,"native_identity");Data.Need(idn=="5040021620"&&(s.ObservedIdentity==null||s.ObservedIdentity==idn),"Неверный или изменённый DME31 ID");s.ObservedIdentity=idn;
     }
     Data.Need(Data.Str(o,"quality")==Quality&&Data.Bool(o,"native_worker_alive")&&p.Epoch==1&&p.Slot==count&&p.Sequence==2*count+3&&p.Request==20000000+2000000L*count&&
      p.Response>p.Request&&p.Response>lastResponse&&p.Response<p.Request+2000000&&Data.Str(row,"job")==c.Job&&Data.Str(row,"raw_encoding")==c.Encoding&&
      p.Raw>=0&&p.Raw<(c.Encoding=="RAW8"?256:1024)&&Data.Str(row,"diagnostic_unit")==c.Unit&&
      Regex.IsMatch(p.Display,@"\A-?[0-9]{1,8}(?:\.[0-9]{1,8})?\z")&&Double.TryParse(p.Display,NumberStyles.AllowLeadingSign|NumberStyles.AllowDecimalPoint,Data.Invariant,out p.Value),"Неполный или несогласованный именованный ответ");
     lastResponse=p.Response;s.Points.Add(p);
    } else if(t=="CLOSED"){
     s.CloseTick=Data.Long(o,"native_close_tick");s.CsvHash=Data.Str(o,"csv_sha256");
     Data.Need(!s.TestRefusal&&s.CloseTick>lastResponse&&(s.Points.Count==s.Declared||(s.Manual&&s.Points.Count>0&&Data.Bool(o,"normal_stop")))&&Data.Long(o,"csv_rows")==s.Points.Count&&Data.Long(o,"native_exit_code")==0&&Data.ShaText(s.CsvHash)&&
      Data.Sha(s.CsvBytes())==s.CsvHash&&idx==lines.Length-2&&length==snapshot.Length,"Закрытие или контрольная сумма отчёта не подтверждены");
     s.Status="CLOSED";
    } else if(t=="UNKNOWN"){
     Data.Need(Data.Long(o,"confirmed_prefix")==s.Points.Count&&!Data.Bool(o,"csv_available")&&o.ContainsKey("native_close_tick")&&o["native_close_tick"]==null&&idx==lines.Length-2&&length==snapshot.Length,
      "Несогласованный статус незавершённой сессии");
     s.Reason=Data.Str(o,"reason");s.Status="UNKNOWN";
    } else throw new InvalidDataException("Неподдерживаемое событие");
   }
   i++;
  }
  return s;
 }
 public byte[] CsvBytes(){
  var csv=new StringBuilder(Header);
  foreach(var p in Points){var v=new[]{Id,Kind,Clock,Quality,Data.Format(p.Epoch),Data.Format(p.Slot),Data.Format(p.Sequence),p.Channel.Job,
    Data.Format(p.Request),Data.Format(p.Response),Data.Format(p.Raw),p.Channel.Encoding,p.Display,p.Channel.Unit};
   csv.Append(String.Join(",",v));csv.Append('\n');}
  return Data.Utf8.GetBytes(csv.ToString());
 }
 public void Export(string path){Data.Need(Closed&&Data.Sha(CsvBytes())==CsvHash,"CSV разрешён только для полностью закрытого сеанса");using(var outFile=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None)){var b=CsvBytes();outFile.Write(b,0,b.Length);}}
}
internal sealed class Feed {
 byte[] previous=new byte[0];DateTime last;
 public readonly string Path;public bool Archive{get;private set;}
 public bool HasGrowth{get;private set;} public bool Failed{get;private set;}
 public Session Session{get;private set;}
 public string Error{get;private set;}
 public DateTime LastUpdate{get{return last;}}
 public Feed(string path,bool archive){Path=path;Archive=archive;Session=new Session();last=DateTime.UtcNow;Poll(true);}
 public bool Current{get{return !Archive&&HasGrowth&&!Failed&&Session.Status=="READING"&&(DateTime.UtcNow-last).TotalSeconds<8;}}
 public bool Poll(bool initial){
  if(Failed||(!initial&&Archive))return false;
  try{
   byte[] now=Data.Bounded(Path,262144);
   if(!initial&&previous.SequenceEqual(now))return false;
   if(!Archive)Data.Need(now.Length>=previous.Length&&previous.SequenceEqual(now.Take(previous.Length)),"Поток был заменён или переписан. Подключите новый файл явно.");
   var parsed=Session.Parse(now);
   if(!initial&&parsed.Points.Count>Session.Points.Count&&!parsed.Closed&&!parsed.Failure)HasGrowth=true;
   if(initial&&parsed.Closed)Archive=true;
   previous=now;Session=parsed;last=DateTime.UtcNow;return true;
  } catch(Exception error) {
   if(!(error is InvalidDataException||error is IOException||error is UnauthorizedAccessException||error is ArgumentException||error is InvalidOperationException||error is KeyNotFoundException))throw;
   Error=error.Message;Failed=true;
   Session.Status="INVALID";return true;
  }
 }
}
}