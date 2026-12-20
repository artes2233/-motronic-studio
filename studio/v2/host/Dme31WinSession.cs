using System;
using System.IO;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;

namespace MotronicNative {
internal sealed class Dme31WinSession {
 internal const string ContinuousPin="2c5f146bfdd50247e12eab3161b8f6d1131632f6f4124d380d296f17dfa3c372";
 internal readonly string Id=Guid.NewGuid().ToString("N");
 readonly NamedDiagStand stand;
 readonly CancellationTokenSource cancel=new CancellationTokenSource();
 readonly Task execute;
 volatile string error;
 internal bool Active{get{return !execute.IsCompleted;}}
 static byte[] Pin(string dir,string name,int max,string hash){
  string p=Path.Combine(dir,name);Data.Need(File.Exists(p),"Отсутствует "+name);
  Data.Need((File.GetAttributes(p)&FileAttributes.ReparsePoint)==0,"Ожидался обычный файл "+name);
  var b=Data.Bounded(p,max);Data.Need(Data.Sha(b)==hash,"Не совпадает сборка DME31: "+name);return b;
 }
 internal Dme31WinSession(string root,string sandboxProfile){
  var dir=Path.Combine(root,"runtime-win");
  var rom=Pin(dir,"7951.bin",32768,Data.B25);var mask=Pin(dir,"mask.bin",8192,Data.Mask);
  var boot=Pin(dir,"stand_zero.boot.csv",4096,"416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83");
  var exe=Pin(dir,"MotronicStockR3ContinuousWorker.exe",8000000,ContinuousPin);
  Pin(dir,"DME31.prg",160000,Data.Prg);
  Pin(dir,"scenarios.json",65536,"5bb1f2e7e2321a0a8281befa2ed1a063286a20247b7b048233c60a0c8f69e6b9");
  Pin(dir,"demo.boot.csv",4096,"d5e428b100008d42ef50c5678189dd82809e69e4f0ba3fe6ffe2398e32424009");
  var meta=Data.Obj(Data.Json().DeserializeObject(Data.Utf8.GetString(Pin(dir,"normal_dme31.json",30000,"fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60"))));
  Data.Need(Data.Str(meta,"sha256")==Data.Prg,"Профиль PRG не совпал");
  var ntc=Data.Arr(meta["ntc"]).Select(Data.Int).ToArray();Data.Need(ntc.Length==1024,"Некорректная NTC");
  var rows=new[]{"Motordrehzahl","Motortemperatur","Ansauglufttemp","LMM_V","DKP_V","Ubatt","ZW","L_Sonde"};var matrix=Data.Obj(meta["matrix"]);var want=new[]{0xcd,8,7,0,2,3,0xae,6};var ids=new int[8];
  for(int j=0;j<8;j++){
   var field=Data.Obj(matrix[rows[j]]);string sel=Data.Str(field,"ZELLE");ids[j]=Data.Hex(sel.StartsWith("0x",StringComparison.Ordinal)?sel.Substring(2):sel);
   Data.Need(ids[j]==want[j]&&Data.Str(field,"EINH")==NamedDiagChannels.Channels[j].Unit,"Несовместимая шкала DME31");
  }
  stand=new NamedDiagStand(Id,ids,ntc,false,true,82,true);
  stand.StartCranking();stand.RequestDiagnostic(true);
  execute=Task.Factory.StartNew(()=>{
   var log=Path.Combine(Path.GetTempPath(),"MotronicStudio2DME31_"+Id);var work=Path.Combine(log,"isolated");
   var names=new[]{"7951.bin","mask.bin","boot.csv","MotronicStockR3Worker.exe"};var bytes=new[]{rom,mask,boot,exe};
   try{
    Directory.CreateDirectory(work);for(int i=0;i<names.Length;i++)using(var output=new FileStream(Path.Combine(work,names[i]),FileMode.CreateNew,FileAccess.Write))output.Write(bytes[i],0,bytes[i].Length);
    using(var pipe=new IsolatedWorker(work,cancel.Token,sandboxProfile,stand.FeedNativeError,true)){
     Data.Need(pipe.IsolationConfirmed,"Изоляция DME31 не подтверждена");stand.Execute(pipe,log,cancel.Token);
    }
   }catch(Exception e){error=e.GetBaseException().Message;}
   finally{try{foreach(string f in names)File.Delete(Path.Combine(work,f));Directory.Delete(work);}catch(IOException){}catch(UnauthorizedAccessException){}}
  },CancellationToken.None,TaskCreationOptions.LongRunning,TaskScheduler.Default);
 }
 internal void End(){stand.Stop();}
 internal void Dispose(){End();if(!execute.Wait(1800)){cancel.Cancel();execute.Wait();}cancel.Dispose();}
 internal static object Unavailable(string reason){return new{run=(string)null,status="UNAVAILABLE",reason,kind="NONE",source="NONE",identity=(object)null,samples=new object[0],dtc=Dtc(),nativeCloseTick=(long?)null};}
 static object Dtc(){return new{status="UNAVAILABLE",reason="NO_VERIFIED_LIVE_DTC_PROVIDER",records=new object[0]};}
 object FaultView(StandSnapshot s,bool open){
  if(!open)return Dtc();
  if(!s.FaultDone)return new{status="PENDING",reason="Ожидается полный ответ короткого теста",records=new object[0],run=Id,epoch=s.Epoch};
  var records=s.FaultRecords.Select(x=>new{code=x[0],raw=String.Join(" ",x.Select(b=>b.ToString("X2",Data.Invariant)))}).ToArray();
  return new{status=records.Length==0?"VERIFIED_EMPTY":"READ",reason=(string)null,records=records,run=Id,epoch=s.Epoch,responseTick=s.FaultTick,readId=Id+":"+s.Epoch};
 }
 internal object View(){
  var s=stand.Snapshot();bool ended=s.Stopped;bool failed=s.Failed||error!=null||(!Active&&!ended);bool open=!failed&&!ended&&!s.Stopping&&Active;
  var pts=open&&s.Valid?s.Points.Where(x=>x.RunId==Id&&x.Native.Epoch==s.Epoch&&x.AppliedTick>=0&&x.Native.Request-x.AppliedTick<=640000&&x.AppliedTick<x.Native.Request&&x.Native.Request<x.Native.Response&&s.HostNs-x.HostNs>=0&&s.HostNs-x.HostNs<850000000L).GroupBy(x=>x.Native.Channel.Job).Select(g=>g.Last()).ToArray():new StandReadPoint[0];
  return new{run=Id,status=failed?"FAILED":ended?"CLOSED":s.Stopping?"CLOSING":pts.Length>0?"LIVE":s.Identity!=null?"IDENTIFIED":"OPENING",reason=failed?error??s.Status:null,capabilities=new{readDtc=open,readDtcMode="AUTOMATIC"},kind="DME31_VM",source="STOCK_B25_DME31_WINDOWS",identity=open&&s.Identity!=null?new{value=s.Identity,modelTick=s.IdentityTick,wireLine=s.IdentityLine}:null,
   samples=pts.Select(x=>new{job=x.Native.Channel.Job,run=Id,slot=x.AppliedSlot,sequence=x.Native.Slot,epoch=x.Native.Epoch,appliedTick=x.AppliedTick,requestTick=x.Native.Request,responseTick=x.Native.Response,wireLine=x.WireLine,raw=x.Native.Raw,encoding=x.Native.Channel.Encoding,display=x.Native.Display,unit=x.Native.Channel.Unit,fresh=true}).ToArray(),dtc=FaultView(s,open),nativeCloseTick=ended&&s.ClosingTick>0?(long?)s.ClosingTick:null};
 }
}
}
