using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Diagnostics;
using System.Threading;

namespace MotronicNative {
internal static class TrackerAcceptance {
 static int negatives;
 static void Need(bool b,string title){if(!b)throw new Exception(title);}
 static void Deny(bool b,string title){Need(b,title);negatives++;}
 static MapTraceKey Key(MapTraceKey k,string run=null,int? epoch=null,int? header=null,string mask=null,string source=null){
  return new MapTraceKey(k.Source,k.Rom,mask??k.Mask,run??k.Run,epoch??k.Epoch,header??k.MapHeader,source??k.ProducerSHA);
 }
 static ObservedMapFrame Copy(ObservedMapFrame f,MapTraceKey key=null,MapAccessEvidence? kind=null,ObservedMapCell[] cells=null,int? desc=null,long? first=null){
  return new ObservedMapFrame(key??f.Key,f.Id,first??f.First,f.Last,f.ObservedNs,f.Caller,desc??f.Descriptor,f.CD,f.D2,f.Q,kind??f.Kind,cells??f.RawCells);
 }
 static MapHighlight Mounted(Stock s,MapBodyIndex i,MapTrackRoute r,MapTraceKey key,ObservedMapFrame f,long tick){
  return MapTrackGate.Verify(s,s.Maps.Single(m=>m.Address==i.Get(r.Header).MapAddress),i.Get(r.Header),r,key,f,tick);
 }
 static string Keys(MapHighlight m){return String.Join("/",m.Cells.Select(x=>x.Native.Address).Distinct().OrderBy(x=>x).Select(x=>x.ToString("X4")));}
 static void StaticProof(string root,Stock stock,MapBodyIndex ix){
  Need(ix.VerifyB25(stock)&&stock.Maps.Count==99&&stock.Scalars.Count==51,"PROFILE_INDEX_99_51");
  int mapped=0;
  foreach(var b in ix.Entries){
   var m=stock.Maps[b.Id-1];
   Need(b.Binds(m),"B25 coordinate normalization "+m.Address);
   for(int addr=b.Start;addr<b.End;addr++){
    int row,col;
    Need(b.CellAt(addr,out row,out col)&&row*m.Cols+col==addr-b.Start&&m.Expected[addr-b.Start]==stock.Bytes[addr-0x8000],"Body roundtrip "+m.Address);
    ++mapped;
   }
   int rr,cc;Deny(!b.CellAt(b.Start-1,out rr,out cc)&&!b.CellAt(b.End,out rr,out cc),"No header/axis/off-by-one");
  }
  Need(mapped==1565,"Index cell count");
  var mono=ix.Get(0xeefc);int r1,c1;
  Need(mono.CellAt(mono.Start+13,out r1,out c1)&&r1==0&&c1==13,"1D row-to-display normalization");
  var f=F425Archive.Open(root,ix);
  var route=MapTrackRoute.ArchiveF425;
  var key=MapTraceKey.ForRoute(route,F425Archive.Run,0);
  var a=f.Exact(5514472);var b2=f.Exact(7122494);
  var h1=Mounted(stock,ix,route,key,a,a.First);var h2=Mounted(stock,ix,route,key,b2,b2.First);
  Need(h1!=null&&h2!=null&&a.Q==b2.Q&&a.Q==17314&&a.D2==30&&b2.D2==38&&h1.Cells.Length==2&&h2.Cells.Length==6&&
    Keys(h1)=="F482/F48E"&&Keys(h2)=="F482/F483/F48E/F48F","F425 two actual address sets for equal Q");
  Deny(Mounted(stock,ix,route,key,a,a.First+1)==null,"Not nearest tick");
  Deny(Mounted(stock,ix,route,key,Copy(a,Key(key,"f425run-other")),a.First)==null,"Wrong run");
  Deny(Mounted(stock,ix,route,key,Copy(a,Key(key,epoch:1)),a.First)==null,"Wrong epoch");
  Deny(Mounted(stock,ix,route,key,Copy(a,Key(key,source:MapBodyIndex.Sha)),a.First)==null,"Wrong provenance source");
  Deny(Mounted(stock,ix,route,key,Copy(a,Key(key,mask:Data.B25)),a.First)==null,"Wrong mask");
  Deny(Mounted(stock,ix,route,key,Copy(a,Key(key,header:0xf0fc)),a.First)==null,"Wrong selected map");
  Deny(Mounted(stock,ix,route,key,Copy(a,desc:0x825a),a.First)==null,"Wrong descriptor");
  foreach(var type in new[]{MapAccessEvidence.GeometryOnly,MapAccessEvidence.AxisRead,MapAccessEvidence.InstructionFetch,MapAccessEvidence.MapCallOnly}){
   var c=a.RawCells[0];var fake=new ObservedMapCell(c.Tick,c.NativeOrdinal,c.PC,c.Address,c.Raw,c.Weight,c.ZeroOuter,type);
   Deny(Mounted(stock,ix,route,key,Copy(a,cells:new[]{fake}),a.First)==null,"Wrong access type "+type);
  }
  var first=a.RawCells[0];
  var wrongWord=new ObservedMapCell(first.Tick,first.NativeOrdinal,0x36a9,first.Address,first.Raw,first.Weight,false,MapAccessEvidence.NativeBodyOperandRead);
  Deny(Mounted(stock,ix,route,key,Copy(a,cells:new[]{wrongWord}),a.First)==null,"Axis load PC cannot masquerade as true body access");
  wrongWord=new ObservedMapCell(first.Tick,first.NativeOrdinal,first.PC,ix.Get(0xf425).Start-1,first.Raw,first.Weight,false,MapAccessEvidence.NativeBodyOperandRead);
  Deny(Mounted(stock,ix,route,key,Copy(a,cells:new[]{wrongWord}),a.First)==null,"Axis memory can't masquerade as true body");
  wrongWord=new ObservedMapCell(a.Last,first.NativeOrdinal,first.PC,first.Address,first.Raw,first.Weight,false,MapAccessEvidence.NativeBodyOperandRead);
  Deny(Mounted(stock,ix,route,key,Copy(a,cells:new[]{wrongWord}),a.First)==null,"Foreign tick can't masquerade as a body read");
  var b20=new Stock(stock.Bytes,"same bytes wrong profile",Data.B20,"b20",stock.Maps,stock.Scalars);
  var cfaf=new Stock(stock.Bytes,"same bytes wrong profile",Data.Cfaf,"cfaf",stock.Maps,stock.Scalars);
  Deny(Mounted(b20,ix,route,key,a,a.First)==null&&Mounted(cfaf,ix,route,key,a,a.First)==null,"No even to equivalent-byte foreign profiles");
  var liveRoute=MapTrackRoute.LiveF0FC;var live=MapTraceKey.ForRoute(liveRoute,"19ddbadbeecb4d97a255e27d2027d0d0",1);
  Deny(Mounted(stock,ix,liveRoute,live,a,a.Last)==null,"Archive cannot masquerade as live");
  Deny(MapTrackRoute.Find(MapTrackSource.LiveVirtual,0xf425)==null,"No fabricated live F425 route");
  var v=new MapReadOverlay();
  Need(v.ApplyArchive(stock,stock.Maps[57],ix.Get(0xf425),route,f,a.First)==MapTrackStatus.ArchiveRead&&v.Visible(key,0)!=null,"UI archive");
  v.InvalidateIfDifferent(live);Deny(v.Current==null&&v.Visible(key,0)==null,"UI clears archive on live/context switch");
  Need(v.ApplyArchive(stock,stock.Maps[57],ix.Get(0xf425),route,f,b2.First)==MapTrackStatus.ArchiveRead&&Keys(v.Current)==Keys(h2),"UI moves to second archive case");
  Deny(v.ApplyArchive(stock,stock.Maps[57],ix.Get(0xf425),route,f,b2.First+1)==MapTrackStatus.NoNewRead&&v.Current==null,"UI refuses nearest-case auto-fill");
  Console.WriteLine("PASS F425_ARCHIVE exact ticks "+a.First+"/"+b2.First+"; Q8.8 "+a.Q+"/"+b2.Q+"; "+Keys(h1)+" -> "+Keys(h2)+"; native rows 2/6; live route not claimed");

  string p=Path.Combine(root,"qa-tracker");
  var calls=MapBodyIndex.TextLines(File.ReadAllBytes(Path.Combine(p,"multi_map_calls.csv"))).Skip(1).Select(MapBodyIndex.Csv).ToArray();
  Need(calls.Length==56&&calls.Select(z=>z[0]).Distinct().Count()==3&&calls.All(z=>z[11]==Data.B25),"Multi-map dataset");
  foreach(var call in calls){
   string session=call[0];int pc=Data.Hex(call[5]),table=Data.Hex(call[4]);long tick=MapBodyIndex.LNumber(call[1]);
   var body=ix.Get(table);
   int i=pc-0x8000;
   int slot=0xf8ce+((stock.Bytes[i]|stock.Bytes[i+1]<<8)&0x1ffe);
   Need(call[2]=="ARCHIVE_MAP_CALL_NOT_CELL"&&body.Id==MapBodyIndex.Number(call[3])&&slot==body.Slot,"Call provenance for "+session);
   var rr=new MapTrackRoute(MapTrackSource.ArchiveVirtual,table,pc,0xa3da,call[10],"QA_MAP_CALL",MapTrackRoute.U8InterpolatingReads);
   var kk=MapTraceKey.ForRoute(rr,session,0);
   var o=new ObservedMapCell(tick+1,1,0x36f0,body.Start,stock.Bytes[body.Start-0x8000],1,false,MapAccessEvidence.NativeBodyOperandRead);
   var fr=new ObservedMapFrame(kk,1,tick,tick+2,0,0xa3da,pc,66,9,17314,MapAccessEvidence.MapCallOnly,new[]{o});
   Deny(Mounted(stock,ix,rr,kk,fr,tick)==null,"Call-only cannot be converted to a cell");
  }
  var f838=MapBodyIndex.TextLines(File.ReadAllBytes(Path.Combine(p,"F838_cells_and_decoys.csv"))).Skip(1).Select(MapBodyIndex.Csv).GroupBy(x=>x[0]).ToArray();
  Need(f838.Length==2&&ix.Get(0xf838).Conflict=="F838_8x8_vs_8x1","F838 alias explicit");
  int ord=0;
  foreach(var scenario in f838){
   var good=scenario.Where(z=>z[1]=="ARCHIVE_CELL_READ").ToArray();
   var decoys=scenario.Where(z=>z[1]=="GEOMETRY_ONLY_NEVER_DRAW_AS_READ").ToArray();
   ++ord;Need(good.Length==(ord==1?2:6)&&decoys.Length==(ord==1?2:0),"F838 selected test rows");
   var testRoute=new MapTrackRoute(MapTrackSource.ArchiveVirtual,0xf838,0x829e,0xb86f,good[0][3],"F838_TEST_ONLY",MapTrackRoute.U8InterpolatingReads);
   var tk=MapTraceKey.ForRoute(testRoute,scenario.Key,0);var body=ix.Get(0xf838);
   var ok=good.Select(x=>new ObservedMapCell(MapBodyIndex.LNumber(x[18]),MapBodyIndex.LNumber(x[16]),Data.Hex(x[17]),Data.Hex(x[11]),MapBodyIndex.Number(x[12]),1,false,MapAccessEvidence.NativeBodyOperandRead)).OrderBy(o=>o.Tick).ToArray();
   foreach(var item in good.Concat(decoys)){
    int rr,cc;int address=Data.Hex(item[11]);
    Need(body.CellAt(address,out rr,out cc)&&rr==MapBodyIndex.Number(item[9])&&cc==MapBodyIndex.Number(item[10])&&stock.Bytes[address-0x8000]==MapBodyIndex.Number(item[12]),"F838 stored addresses/geometry checked");
   }
   // Fixture contains read times, not lookup boundaries. This derived enclosing
   // window is a test-only envelope; it is never an exported archived call tick.
   long start=ok[0].Tick-1,stop=ok.Last().Tick+1;
   var real=new ObservedMapFrame(tk,1,start,stop,0,0xb86f,0x829e,33,MapBodyIndex.Number(good[0][5]),MapBodyIndex.Number(good[0][19]),MapAccessEvidence.NativeBodyOperandRead,ok);
   var f8=Mounted(stock,ix,testRoute,tk,real,start);
   Need(f8!=null&&f8.Cells.Select(z=>z.Native.Address).Distinct().Count()==(ord==1?2:4),"F838 positive 8x8 only");
   foreach(var d in decoys){
    var decoy=new ObservedMapCell(start,1,0x36f0,Data.Hex(d[11]),MapBodyIndex.Number(d[12]),0,false,MapAccessEvidence.GeometryOnly);
    Deny(Mounted(stock,ix,testRoute,tk,Copy(real,cells:new[]{decoy}),start)==null,"F838 unvisited geometry never drawn");
   }
   Deny(Mounted(stock,ix,testRoute,tk,Copy(real,desc:0x82c2),start)==null,"F838 8x1 static alias not proven");
  }
  Need(MapTrackRoute.Find(MapTrackSource.ArchiveVirtual,0xf838)==null,"F838 classified fixture, not shipped runtime source");
  Console.WriteLine("PASS 99_STRUCTURES 1565 cells 125 axes; F838 8 native/2 decoys; 56 map-call rows yielded no cells; denials="+negatives);
 }
 sealed class Pipe : IStandPipe,IStandWorkerFault {
  readonly Process p;readonly Thread err;
  public string ObservationFailure {get;private set;}
  public uint ProcessId {get{return (uint)p.Id;}}
  internal Pipe(string folder,ContinuousStand host){
   var x=new ProcessStartInfo("/usr/bin/timeout","45s /bin/bash observed_worker_guard.sh"){
    WorkingDirectory=folder,UseShellExecute=false,RedirectStandardOutput=true,RedirectStandardInput=true,RedirectStandardError=true,CreateNoWindow=true};
   p=Process.Start(x);
   err=new Thread(()=>{
    try{
     var data=new byte[271];int n,sum=0;var r=new NativeObserverFramer(host.FeedNativeError,true);
     while((n=p.StandardError.BaseStream.Read(data,0,data.Length))>0){
      sum+=n;Need(sum<=262144,"stderr cap");r.Push(data,n);
     }
    }catch(Exception x2){ObservationFailure=x2.Message;Stop();}
   }){IsBackground=true};err.Start();
  }
  public string ReadLine(){return p.StandardOutput.ReadLine();}
  public void Send(string line){p.StandardInput.WriteLine(line);p.StandardInput.Flush();}
  public uint Join(){Need(p.WaitForExit(3000)&&err.Join(2000),"Offline worker join");return (uint)p.ExitCode;}
  public void Stop(){try{p.StandardInput.Close();}catch(IOException){}try{if(!p.HasExited&&!p.WaitForExit(500))p.Kill();}catch(InvalidOperationException){}}
  public void Dispose(){Stop();p.WaitForExit(1600);err.Join(1200);p.Dispose();}
 }
 static void FreshProof(string root,string env,string outRoot,Stock stock,MapBodyIndex ix,bool observe){
  var a=R3Inputs.Open(root,"demo",false);var s=new ContinuousStand(Guid.NewGuid().ToString("N"),a.Selectors,a.Ntc,true,true,82);
  var ov=new MapReadOverlay();var route=MapTrackRoute.LiveF0FC;var map=stock.Maps[26];var body=ix.Get(0xf0fc);
  var found=new SortedDictionary<long,MapHighlight>();var applied=new SortedSet<long>();
  string path=Path.Combine(outRoot,observe?"B_with_overlay":"A_without_overlay");
  bool diag=false,crank=false,pressed=false,released=false,stop=false;
  using(var w=new Pipe(env,s)){
   bool ok=s.Execute(w,path,CancellationToken.None,(t,host)=>{
     if(t>=5120000&&!diag){host.RequestDiagnostic(true);diag=true;}
     if(t>=32000000&&!crank){host.StartCranking();crank=true;}
     if(t>=68000000&&!pressed){host.SetPedal(26);pressed=true;}
     if(t>=88000000&&!released){host.SetPedal(0);released=true;}
     if(t>=92800000&&!stop){host.Stop();stop=true;}
     var snap=host.Snapshot();
     if(snap.Valid){
      var tkey=MapTraceKey.ForRoute(route,snap.Id,snap.Epoch);
      foreach(var f in snap.TableReads){
       var g=MapTrackGate.Verify(stock,map,body,route,tkey,f,snap.ModelTick);
       Need(g!=null,"Fresh virtual F0FC rejected by common gate");
       if(!found.ContainsKey(f.Id))found.Add(f.Id,g);
      }
      if(observe&&ov.ApplyLive(snap,stock,map,body,route)==MapTrackStatus.LiveRead)applied.Add(ov.Current.Native.Id);
     }else if(observe){
      ov.ApplyLive(snap,stock,map,body,route);
      Need(ov.Current==null,"A stale read survived diagnostic loss");
     }
   });
   var end=s.Snapshot();
   Need(ok&&end.Stopped&&!end.Failed&&end.Epoch==1&&end.Count>30,"Actual stock virtual session did not close: "+w.ObservationFailure+" / "+end.Status);
   Need(found.Count>=4&&found.Values.Select(Keys).Distinct().Count()>1,"Need fresh actual cell changes in same virtual run");
   var rpm=end.Points.Where(z=>z.Native.Channel==Session.Channels[0]).ToArray();
   Need(rpm.Any(z=>z.Native.Response<32000000&&z.Native.Raw==0)&&rpm.Any(z=>z.Native.Response>32000000&&z.Native.Raw>0),"KOEO and start in same fresh epoch");
   var dp=end.Points.Where(z=>z.Native.Channel==Session.Channels[4]).ToArray();
   Need(dp.Any(z=>z.Native.Response>68000000&&z.Native.Response<88000000&&z.Native.Raw==260)&&dp.Any(z=>z.Native.Response>88000000&&z.Native.Raw==0),"Actual ECU pedal A-B-A");
   Need(!observe||applied.Count>=3,"Visible real-time selection selected >=3 live lookups before close");
   var readKey=MapTraceKey.ForRoute(route,s.Id,1);
   var f425=F425Archive.Open(root,ix);var saved=f425.Frames[0];var arc=MapTrackRoute.ArchiveF425;
   var ark=MapTraceKey.ForRoute(arc,F425Archive.Run,0);
   Need(ov.ApplyArchive(stock,stock.Maps[57],ix.Get(0xf425),arc,f425,saved.First)==MapTrackStatus.ArchiveRead&&ov.Visible(ark,0)!=null&&ov.Visible(readKey,0)==null,"Switch source exact match");
   ov.InvalidateIfDifferent(readKey);Need(ov.Current==null&&ov.Visible(ark,0)==null,"No archive stale state on reentry");
   var last=found.Values.Last();
   var tail=last.Native;
   var fence=new StandSnapshot{Id=s.Id,Epoch=1,Valid=true,ModelTick=tail.Last,HostNs=tail.ObservedNs-1,TableReads=new ObservedMapFrame[0]};
   ov.ApplyLive(fence,stock,map,body,route);
   fence.HostNs=tail.ObservedNs;fence.TableReads=new[]{tail};
   Need(ov.ApplyLive(fence,stock,map,body,route)==MapTrackStatus.LiveRead&&ov.Visible(readKey,tail.ObservedNs+999999999L)!=null&&
    ov.Visible(readKey,tail.ObservedNs+1000000000L)==null,"Native TTL 1s at display");
   var decoy=Copy(tail,Key(tail.Key,run:"99999999999999999999999999999999"));
   ov.Clear();fence.HostNs=tail.ObservedNs-1;fence.TableReads=new ObservedMapFrame[0];ov.ApplyLive(fence,stock,map,body,route);
   fence.HostNs=tail.ObservedNs;fence.TableReads=new[]{decoy};
   Need(ov.ApplyLive(fence,stock,map,body,route)==MapTrackStatus.NoNewRead&&ov.Current==null,"Foreign live source denied");
   File.WriteAllLines(Path.Combine(path,"verified-F0FC-reads.csv"),new[]{"run_id,epoch,lookup_id,call_tick,return_tick,q8,operand_ordinal,pc,raw_address,tick,raw_value,row,column,visible_before_close"}.Concat(
    found.Values.SelectMany(g=>g.Cells.Select(c=>String.Join(",",new object[]{g.Native.Key.Run,g.Native.Key.Epoch,g.Native.Id,g.Native.First,g.Native.Last,g.Native.Q,c.Native.NativeOrdinal,c.Native.PC.ToString("X4"),c.Native.Address.ToString("X4"),c.Native.Tick,c.Native.Raw,c.Row,c.Col,applied.Contains(g.Native.Id)?1:0})))),Data.Utf8);
   Console.WriteLine("PASS FRESH_LINUX_VIRTUAL "+(observe?"B":"A")+" run="+s.Id+" points="+end.Count+" verified_calls="+found.Count+" visible_calls="+applied.Count+" body_reads="+found.Values.Sum(z=>z.Cells.Length)+" unique_cells="+found.Values.SelectMany(z=>z.Cells).Select(z=>z.Native.Address).Distinct().Count()+" close="+end.ClosingTick);
  }
 }
 static int Main(string[] args){
  try {
   Need(args.Length==1||args.Length==3,"usage: TrackerAcceptance.exe APP_ROOT [WORKER_ROOT PROOF_ROOT]");
   string root=Path.GetFullPath(args[0]);var c=new Catalog(Path.Combine(root,"data/catalog.json"));var stock=c.Open(Path.Combine(root,"data/7951-stock.bin"));
   var ix=MapBodyIndex.Open(root);StaticProof(root,stock,ix);
   if(args.Length==3){FreshProof(root,args[1],args[2],stock,ix,false);FreshProof(root,args[1],args[2],stock,ix,true);}
   return 0;
  }catch(Exception e){Console.Error.WriteLine(e);return 1;}
 }
}
}
