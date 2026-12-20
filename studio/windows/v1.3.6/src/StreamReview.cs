using System;
using System.IO;
using System.Linq;
using System.Globalization;
using System.Collections.Generic;

namespace MotronicNative {
// Response time, never request time, wall clock or nearest-neighbour interpolation.
internal sealed class ReviewKey {
 internal readonly string Source,Rom,Mask,Run;
 internal readonly long Epoch,Tick;
 internal ReviewKey(string source,string rom,string mask,string run,long epoch,long tick){
  Source=source;Rom=rom;Mask=mask;Run=run;Epoch=epoch;Tick=tick;
 }
 internal bool Matches(ReviewKey other){
  return other!=null&&Source==other.Source&&Rom==other.Rom&&Mask==other.Mask&&Run==other.Run&&Epoch==other.Epoch&&Tick==other.Tick;
 }
}
internal enum ReviewViewKind { LiveFollow, LiveHistory, ImportedArchive }
internal sealed class StreamReview {
 internal const string Origin="VIRTUAL_405_B25_CONTINUOUS_V1";
 internal StandSnapshot Buffer {get;private set;}
 internal StandSnapshot View {get;private set;}
 internal int Index {get;private set;}
 internal bool Paused {get;private set;}
 internal bool Archive {get;private set;}
 internal bool Legacy {get;private set;}
 internal ReviewViewKind Kind {get{return Archive?ReviewViewKind.ImportedArchive:Paused?ReviewViewKind.LiveHistory:ReviewViewKind.LiveFollow;}}
 internal ReviewKey LiveMapKey {
  get{
   // The serialized Origin describes how capture bytes were produced, not which
   // presentation is now attached. Identical bookmarked rows cannot drive LIVE.
   var p=Selected;
   if(Kind!=ReviewViewKind.LiveFollow||Buffer==null||!Buffer.Valid||Buffer.Failed||Buffer.Stopped||p==null||p.Native.Epoch!=Buffer.Epoch)return null;
   long age=Buffer.HostNs-p.HostNs;
   return age>=0&&age<3500000000L?Key:null;
  }
 }
 internal string SourceCaption {
  get{
   if(Archive)return Legacy?"АРХИВ CSV · без подтверждённого происхождения":"АРХИВ CSV · сохранённый виртуальный сеанс";
   if(Paused)return "ИСТОРИЯ · пауза просмотра";
   return Buffer==null?"ВИРТУАЛЬНЫЙ 405 · не подключён":"ВИРТУАЛЬНЫЙ 405";
  }
 }
 internal string LiveFeedStatus {
  get{
   if(Archive||Buffer==null)return "";
   return Buffer.Failed?"UNKNOWN · текущих данных нет":Buffer.Stopped?"Запись завершена · текущих данных нет":
    !Buffer.Valid?"Ожидание свежего кадра":Paused?"Запись продолжается":"";
  }
 }
 internal StreamReview(){Index=-1;}
 internal StandReadPoint Selected {get{return Index<0?null:View.Points[Index];}}
 internal ReviewKey Key {
  get{
   var p=Selected;
   return p==null||Legacy?null:new ReviewKey(Origin,Data.B25,Data.Mask,View.Id,p.Native.Epoch,p.Native.Response);
  }
 }
 internal StandReadPoint At(Channel c){
  var p=Selected;
  return p!=null&&p.Native.Channel==c?p:null;
 }
 internal void Update(StandSnapshot s){
  if(Archive)return;
  if(Buffer==null||s==null||s.Id!=Buffer.Id||s.Count<Buffer.Count)Paused=false;
  Buffer=s;
  if(!Paused)Follow();
 }
 void Follow(){
  View=Buffer;Index=-1;
  if(View==null||View.Points.Length==0)return;
  var last=View.Points.Last();
  long age=View.HostNs-last.HostNs;
  if(Archive||View.Valid&&!View.Failed&&!View.Stopped&&View.Epoch==last.Native.Epoch&&age>=0&&age<3500000000L)
   Index=View.Points.Length-1;
 }
 internal void Pause(){if(Selected!=null)Paused=true;}
 internal void Step(int delta){
  if(Buffer==null||Buffer.Points.Length==0||Math.Abs(delta)!=1)return;
  int i=Index<0?(delta<0?Buffer.Points.Length-1:-1):Index+delta;
  if(i<0||i>=Buffer.Points.Length)return;
  Paused=true;
  if(View==null||i>=View.Points.Length)View=Buffer;
  Index=i;
 }
 internal void Current(){Paused=false;Follow();}
 internal void Return(StandSnapshot s){Archive=false;Legacy=false;Paused=false;Update(s);}
 internal void Load(string path,R3Inputs profile){
  int pos;bool legacy;
  var s=ReviewCsv.Read(path,profile,out pos,out legacy);
  Archive=true;Legacy=legacy;View=Buffer=s;Index=pos;Paused=true;
 }
 internal void Save(string path){
  Data.Need(Key!=null,"Нет полного ответа с подтверждённым источником");
  ReviewCsv.Write(path,Buffer,Key);
 }
}
internal static class ReviewCsv {
 const string Base="run_id,epoch,slot,sequence,job,request_tick,response_tick,raw,diagnostic_display,unit,native_wire_line,host_elapsed_ns";
 const string Header=Base+",source,rom_sha256,mask_sha256,cursor_epoch,cursor_tick,point_count,session_sha256";
 static string N(long x){return x.ToString(Data.Invariant);}
 static long L(string x){
  long n;Data.Need(long.TryParse(x,NumberStyles.None,Data.Invariant,out n)&&N(n)==x,"Неверное целое в CSV");return n;
 }
 static string Hash(string[] rows){return Data.Sha(Data.Utf8.GetBytes(String.Join("\n",rows)+"\n"));}
 internal static void Write(string path,StandSnapshot s,ReviewKey k){
  Data.Need(s.Points.Count(x=>k.Matches(new ReviewKey(StreamReview.Origin,Data.B25,Data.Mask,s.Id,x.Native.Epoch,x.Native.Response)))==1,"Не найден такт курсора");
  string[] rows=s.Points.Select(x=>{
   Point p=x.Native;
   return String.Join(",",new[]{s.Id,N(p.Epoch),N(p.Slot),N(p.Sequence),p.Channel.Job,N(p.Request),N(p.Response),N(p.Raw),p.Display,p.Channel.Unit,N(x.WireLine),N(x.HostNs),StreamReview.Origin,Data.B25,Data.Mask,N(k.Epoch),N(k.Tick),N(s.Points.Length)});
  }).ToArray();
  var digest=Hash(rows);
  var content=Data.Utf8.GetBytes(Header+"\r\n"+String.Join("\r\n",rows.Select(r=>r+","+digest))+"\r\n");
  using(var f=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None))f.Write(content,0,content.Length);
 }
 internal static StandSnapshot Read(string path,R3Inputs input,out int pos,out bool legacy){
  var text=Data.Utf8.GetString(Data.Bounded(path,1048576)).TrimStart('\uFEFF').Replace("\r\n","\n");
  Data.Need(text.EndsWith("\n"),"Оборвана строка CSV");
  var lines=text.Substring(0,text.Length-1).Split('\n');
  legacy=lines[0]==Base;
  Data.Need((legacy||lines[0]==Header)&&lines.Length>=2&&lines.Length<=382,"Ожидается CSV потока Studio 1.3.1");
  var result=new List<StandReadPoint>();string id=null,meta=null;
  var codec=new R3Codec(input.Selectors,input.Ntc);
  long ep=0,seq=0,last=0,ns=0,wire=0;pos=-1;
  for(int i=1;i<lines.Length;i++){
   var f=lines[i].Split(',');
   Data.Need(f.Length==(legacy?12:19),"Неполная строка "+i);
   if(i==1)id=f[0];
   Guid g;Data.Need(Guid.TryParseExact(f[0],"N",out g)&&g.ToString("N")==id&&f[0]==id,"Чужой сеанс");
   var e=L(f[1]);var q=L(f[3]);long req=L(f[5]),tick=L(f[6]),raw=L(f[7]),line=L(f[10]),host=L(f[11]);
   int ch=Array.FindIndex(Session.Channels,x=>x.Job==f[4]);
   Data.Need(ch>=0&&L(f[2])==i-1&&line>wire&&line<=Int32.MaxValue&&host>=ns&&req>last&&tick>req&&tick<=ContinuousStand.ModelCap,"Нарушен порядок потока");
   Data.Need(e<=3&&e>=1&&q<=255&&((ep==e&&q==seq+2)||(e==ep+1&&q==3)),"Неполная эпоха или пропуск кадра");
   var c=Session.Channels[ch];
   Data.Need(raw<=(c.Encoding=="RAW8"?255:1023)&&c.Unit==f[9]&&codec.Format(ch,(int)raw)==f[8],"Неверные данные канала");
   var p=new Point{Channel=c,Slot=i-1,Epoch=e,Sequence=q,Request=req,Response=tick,Raw=raw,Display=f[8],Value=Double.Parse(f[8],Data.Invariant)};
   result.Add(new StandReadPoint(p,(int)line,host));
   if(!legacy){
    string m=String.Join(",",f.Skip(12));if(i==1)meta=m;
    Data.Need(meta==m&&f[12]==StreamReview.Origin&&f[13]==Data.B25&&f[14]==Data.Mask&&L(f[17])==lines.Length-1,"Чужой профиль или неполная запись");
    if(e==L(f[15])&&tick==L(f[16]))pos=i-1;
   }
   ep=e;seq=q;last=tick;ns=host;wire=line;
  }
  if(legacy)pos=result.Count-1;
  else Data.Need(pos>=0&&Hash(lines.Skip(1).Select(l=>l.Substring(0,l.LastIndexOf(','))).ToArray())==meta.Split(',').Last(),"Контрольная сумма или закладка не совпала");
  return new StandSnapshot{Id=id,Count=result.Count,Epoch=(int)ep,HostNs=ns,ModelTick=last,Points=result.ToArray(),Stopped=true};
 }
}
}
