using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;

namespace MotronicNative {
internal enum MapTrackSource { LiveVirtual, ArchiveVirtual }
internal enum MapAccessEvidence { NativeBodyOperandRead, MapCallOnly, GeometryOnly, AxisRead, InstructionFetch }
internal enum MapTrackStatus { NoMap, WrongProfile, NoConfirmedRoute, NoNewRead, InvalidSource, LiveRead, ArchiveRead }

internal sealed class MapBody {
 internal readonly int Id,Header,Slot,Start,End,Rows,Cols,CellWidth;
 internal readonly string Hash,Conflict;
 internal readonly Axis[] Axes;
 internal bool OneAxis {get{return Axes.Length==1;}}
 internal int GridRows {get{return OneAxis?1:Rows;}}
 internal int GridCols {get{return OneAxis?Rows:Cols;}}
 internal string MapAddress {get{return Header.ToString("X4",Data.Invariant);}}
 internal MapBody(int id,int header,int slot,int begin,int end,int rows,int cols,int width,string hash,Axis[] axes,string conflict){
  Id=id;Header=header;Slot=slot;Start=begin;End=end;Rows=rows;Cols=cols;CellWidth=width;Hash=hash;Axes=axes;Conflict=conflict;
 }
 internal bool CellAt(int addr,out int row,out int col){
  row=col=-1;
  if(CellWidth!=1||addr<Start||addr>=End)return false;
  int i=addr-Start;row=OneAxis?0:i/Cols;col=OneAxis?i:i%Cols;return true;
 }
 static bool Same(Axis a,Axis b){return a!=null&&b!=null&&a.Tag==b.Tag&&a.Points.SequenceEqual(b.Points);}
 internal bool Binds(Map m){
  return m!=null&&!m.Synthetic&&m.Index==Id&&m.Address==MapAddress&&m.Offset==Start-0x8000&&m.Rows==GridRows&&m.Cols==GridCols&&m.BodyHash==Hash
   &&Same(m.X,Axes.Last())&&(OneAxis?m.Y==null:Same(m.Y,Axes[0]));
 }
}
internal sealed class MapBodyIndex {
 internal const string Sha="3d8a00616bd202a1b2e58a2dd391fd4af7468f7692c60862712d479833c82736";
 readonly Dictionary<int,MapBody> byHeader;
 internal readonly MapBody[] Entries;
 MapBodyIndex(MapBody[] entries){Entries=entries;byHeader=entries.ToDictionary(x=>x.Header);}
 internal MapBody Get(int h){MapBody b;return byHeader.TryGetValue(h,out b)?b:null;}
 internal MapBody Get(Map m){return m!=null&&!m.Synthetic?Get(Data.Hex(m.Address)):null;}
 internal bool VerifyB25(Stock stock){
  if(stock==null||stock.Hash!=Data.B25||!stock.Known||stock.Maps.Count!=99||stock.Bytes.Length!=32768||Data.Sha(stock.Bytes)!=Data.B25)return false;
  foreach(var b in Entries){
   var m=stock.Maps[b.Id-1];int slot=b.Slot-0x8000;
   if(!b.Binds(m)||(stock.Bytes[slot]|stock.Bytes[slot+1]<<8)!=b.Header||
    Data.Sha(stock.Bytes.Skip(b.Start-0x8000).Take(b.End-b.Start).ToArray())!=b.Hash)return false;
  }
  return true;
 }
 internal static MapBodyIndex Open(string root){
  byte[] bytes=ReadPin(root,"body-index.csv",64000,Sha);
  string[] lines=TextLines(bytes);
  Data.Need(lines.Length==100&&lines[0]=="index,header_cpu,slot_cpu,data_start_cpu,data_end_exclusive_cpu,rows,columns,bytes_per_cell,cell_count,body_sha256,axis_evidence,axis_raw,layout_conflict,event_evidence","Неполный адресный индекс B25");
  var all=new List<MapBody>();var occupied=new HashSet<int>();
  for(int i=1;i<lines.Length;++i){
   var p=Csv(lines[i]);
   Data.Need(p.Length==14,"Повреждена строка адресного индекса");
   int n=Number(p[0]),header=Data.Hex(p[1]),slot=Data.Hex(p[2]),first=Data.Hex(p[3]),end=Data.Hex(p[4]);
   int rows=Number(p[5]),cols=Number(p[6]),width=Number(p[7]),count=Number(p[8]);
   var axes=p[11].Split(';').Select(q=>{
    var a=q.Trim().Split(':');Data.Need(a.Length==2&&a[0].Length==2,"Повреждена ось адресного индекса");
    var k=a[1].Split(',').Select(Number).ToArray();
    Data.Need(k.Length>0&&k.All(x=>x<=255),"Некорректные узлы оси");
    return new Axis(a[0],k);
   }).ToArray();
   Data.Need(n==i&&header>=0xeeFC&&slot==0xf8ce+2*i&&first>header&&end<=0xf8ce&&end>first&&rows>0&&cols>0&&width==1
    &&rows*cols==count&&end-first==count&&Data.ShaText(p[9])
    &&axes[0].Points.Length==rows&&(axes.Length==1&&cols==1||axes.Length==2&&axes[1].Points.Length==cols),"Несогласованный диапазон ячеек: "+p[1]);
   Data.Need(Enumerable.Range(first,end-first).All(x=>occupied.Add(x)),"Два тела занимают один адрес");
   all.Add(new MapBody(n,header,slot,first,end,rows,cols,width,p[9],axes,p[12]));
  }
  Data.Need(all.Select(x=>x.Header).Distinct().Count()==99&&all.Count(x=>x.OneAxis)==73&&all.Sum(x=>x.Axes.Length)==125&&occupied.Count==1565,"Состав адресного индекса изменился");
  return new MapBodyIndex(all.ToArray());
 }
 internal static byte[] ReadPin(string root,string file,int cap,string hash){
  string full=Path.Combine(Path.Combine(root,"data"),"tracker",file);
  Data.Need(File.Exists(full)&&(File.GetAttributes(full)&FileAttributes.ReparsePoint)==0,"Нет исходника трекера: "+file);
  byte[] b=Data.Bounded(full,cap);Data.Need(Data.Sha(b)==hash,"Источник трекера не совпал по SHA: "+file);return b;
 }
 internal static string[] TextLines(byte[] b){return Data.Utf8.GetString(b).TrimStart('\ufeff').Split(new[]{"\r\n","\n"},StringSplitOptions.RemoveEmptyEntries);}
 internal static int Number(string s){int x;Data.Need(Int32.TryParse(s,NumberStyles.None,Data.Invariant,out x),"Неверное число в источнике трекера");return x;}
 internal static long LNumber(string s){long x;Data.Need(Int64.TryParse(s,NumberStyles.None,Data.Invariant,out x),"Неверный такт источника трекера");return x;}
 internal static string[] Csv(string s){
  var cells=new List<string>();var one=new StringBuilder();bool quote=false;
  for(int i=0;i<s.Length;i++){
   char ch=s[i];
   if(ch=='"'){
    if(quote&&i+1<s.Length&&s[i+1]=='"'){one.Append('"');i++;}
    else quote=!quote;
   }else if(ch==','&&!quote){cells.Add(one.ToString());one.Clear();}
   else one.Append(ch);
  }
  Data.Need(!quote,"Незавершённое поле CSV");cells.Add(one.ToString());return cells.ToArray();
 }
}
internal sealed class MapTrackRoute {
 internal readonly MapTrackSource Source;
 internal readonly int Header,Descriptor,Caller;
 internal readonly string ProducerSHA,Name;
 internal readonly int[] OperandPCs;
 internal MapTrackRoute(MapTrackSource source,int header,int descriptor,int caller,string producer,string name,int[] pcs){
  Source=source;Header=header;Descriptor=descriptor;Caller=caller;ProducerSHA=producer;Name=name;OperandPCs=(int[])pcs.Clone();
 }
 internal static readonly int[] U8InterpolatingReads={0x36f0,0x36fc,0x3703,0x3710,0x3722};
 internal static readonly MapTrackRoute LiveF0FC=new MapTrackRoute(MapTrackSource.LiveVirtual,0xf0fc,0x8228,0x9a52,
  "3e9c75eaf5e18c87aba13d3d03de78b45e5427232f2cd0471b4e0c8f62127603","Нативный наблюдатель F0FC",U8InterpolatingReads);
 internal static readonly MapTrackRoute ArchiveF425=new MapTrackRoute(MapTrackSource.ArchiveVirtual,0xf425,0x8254,0xa3da,
  "6b1b1c52b4f4ff4923dece89e518f2ff6631002d2f062b4f8d9e61a211a1f093","Архив M13, нативные чтения F425",U8InterpolatingReads);
 static readonly MapTrackRoute[] Production={LiveF0FC,ArchiveF425};
 internal static MapTrackRoute Find(MapTrackSource source,int header){return Production.SingleOrDefault(r=>r.Source==source&&r.Header==header);}
}
internal sealed class MapTraceKey {
 internal readonly MapTrackSource Source;
 internal readonly string Rom,Mask,Run,ProducerSHA;
 internal readonly int Epoch,MapHeader;
 internal MapTraceKey(MapTrackSource source,string rom,string mask,string run,int epoch,int header,string producerSHA){
  Source=source;Rom=rom;Mask=mask;Run=run;Epoch=epoch;MapHeader=header;ProducerSHA=producerSHA;
 }
 internal static MapTraceKey ForRoute(MapTrackRoute route,string run,int epoch){return new MapTraceKey(route.Source,Data.B25,Data.Mask,run,epoch,route.Header,route.ProducerSHA);}
 internal bool Matches(MapTraceKey x){return x!=null&&x.Source==Source&&x.Rom==Rom&&x.Mask==Mask&&x.Run==Run&&x.Epoch==Epoch&&x.MapHeader==MapHeader&&x.ProducerSHA==ProducerSHA;}
 internal bool For(MapTrackRoute route){return route!=null&&Data.ShaText(ProducerSHA)&&Source==route.Source&&ProducerSHA==route.ProducerSHA&&MapHeader==route.Header&&Rom==Data.B25&&Mask==Data.Mask&&!String.IsNullOrEmpty(Run)&&(Source==MapTrackSource.LiveVirtual?Epoch>0:Epoch==0);}
}
internal sealed class ObservedMapCell {
 internal readonly long Tick,NativeOrdinal;
 internal readonly int PC,Address,Raw;
 internal readonly double Weight;
 internal readonly bool ZeroOuter;
 internal readonly MapAccessEvidence Kind;
 internal ObservedMapCell(long tick,long ordinal,int pc,int address,int raw,double weight,bool zeroOuter,MapAccessEvidence kind){
  Tick=tick;NativeOrdinal=ordinal;PC=pc;Address=address;Raw=raw;Weight=weight;ZeroOuter=zeroOuter;Kind=kind;
 }
}
internal sealed class ObservedMapFrame {
 internal readonly MapTraceKey Key;
 internal readonly long Id,First,Last,ObservedNs;
 internal readonly int Caller,Descriptor,CD,D2,Q;
 internal readonly ObservedMapCell[] RawCells;
 internal readonly MapAccessEvidence Kind;
 internal ObservedMapFrame(MapTraceKey key,long id,long first,long last,long observedNs,int caller,int descriptor,int cd,int d2,int q,MapAccessEvidence kind,ObservedMapCell[] cells){
  Key=key;Id=id;First=first;Last=last;ObservedNs=observedNs;Caller=caller;Descriptor=descriptor;CD=cd;D2=d2;Q=q;Kind=kind;RawCells=(ObservedMapCell[])cells.Clone();
 }
}
internal sealed class MapScreenCell {
 internal readonly ObservedMapCell Native;
 internal readonly int Row,Col;
 internal MapScreenCell(ObservedMapCell cell,int r,int c){Native=cell;Row=r;Col=c;}
}
internal sealed class MapHighlight {
 internal readonly ObservedMapFrame Native;
 internal readonly MapBody Geometry;
 internal readonly MapScreenCell[] Cells;
 internal MapHighlight(ObservedMapFrame frame,MapBody body,MapScreenCell[] cells){Native=frame;Geometry=body;Cells=cells;}
 internal MapScreenCell Primary {get{return Cells.OrderByDescending(c=>c.Native.Weight).ThenBy(c=>c.Native.Tick).FirstOrDefault();}}
}
internal static class MapTrackGate {
 internal static MapHighlight Verify(Stock stock,Map map,MapBody body,MapTrackRoute route,MapTraceKey expected,ObservedMapFrame frame,long when){
  if(frame==null||expected==null||!expected.For(route)||!expected.Matches(frame.Key)||frame.Kind!=MapAccessEvidence.NativeBodyOperandRead||
   stock==null||stock.Hash!=Data.B25||body==null||!body.Binds(map)||body.Header!=expected.MapHeader||
   frame.Caller!=route.Caller||frame.Descriptor!=route.Descriptor||frame.Id<1||frame.First<0||frame.Last<=frame.First||
   (expected.Source==MapTrackSource.LiveVirtual?frame.Last>when:frame.First!=when)||
   frame.CD<0||frame.CD>255||frame.D2<0||frame.D2>255||frame.Q<0||frame.Q>65535||frame.RawCells==null||frame.RawCells.Length==0||frame.RawCells.Length>16)
    return null;
  var cells=new List<MapScreenCell>();long last=frame.First-1,priorOrdinal=0;
  foreach(var c in frame.RawCells){
   int row,col;
   if(c==null||c.Kind!=MapAccessEvidence.NativeBodyOperandRead||c.Tick<=last||c.Tick<frame.First||c.Tick>=frame.Last||
    c.NativeOrdinal<=priorOrdinal||!route.OperandPCs.Contains(c.PC)||!body.CellAt(c.Address,out row,out col)||
    c.Raw<0||c.Raw>255||c.Address-0x8000>=stock.Bytes.Length||stock.Bytes[c.Address-0x8000]!=c.Raw||
    Double.IsNaN(c.Weight)||c.Weight<0||c.Weight>1)
    return null;
   cells.Add(new MapScreenCell(c,row,col));last=c.Tick;priorOrdinal=c.NativeOrdinal;
  }
  return new MapHighlight(frame,body,cells.ToArray());
 }
}
internal interface IArchivedMapReads {
 string RunId {get;}
 ObservedMapFrame Exact(long tick);
}
internal sealed class F425Archive : IArchivedMapReads {
 internal const string WitnessSHA="18c97afcf6ac29a1d7e2d5e862a2639866607d27c45c6b18983c5a290881cd82";
 internal const string CellsSHA="60dd2b091a3bba6a29a94d0fdac086742c5ebc5e3803d693d44a5e8f9cab9578";
 internal const string ReceiptSHA="ae38674509fc4cb9c7be452c30581d184afb1bea04d4e8958d95a62be112b34b";
 internal const string SourceAccessSHA="02b2d3a1deb5cb56394b5e0c0f6db094379595b1d544f64e2e923425826bfe95";
 internal const string Run="f425run-46cbce349aa699a2ef584e9ca954296a";
 internal readonly ObservedMapFrame[] Frames;
 F425Archive(ObservedMapFrame[] frames){Frames=frames;}
 public string RunId {get{return Run;}}
 public ObservedMapFrame Exact(long tick){return Frames.SingleOrDefault(x=>x.First==tick);}
 static int GetInt(Dictionary<string,object> m,string k){return Data.Int(m[k]);}
 internal static F425Archive Open(string root,MapBodyIndex ind){
  var f=MapBodyIndex.ReadPin(root,"witness.json",96000,WitnessSHA);
  var lines=MapBodyIndex.TextLines(MapBodyIndex.ReadPin(root,"native_cells.csv",8000,CellsSHA));
  var d=Data.Obj(Data.Json().DeserializeObject(Data.Utf8.GetString(f)));
  var route=MapTrackRoute.ArchiveF425;
  var body=ind.Get(route.Header);
  Data.Need(Data.Str(d,"schema")=="motronic405-f425-witness-report.v1"&&Data.Str(d,"status")=="PASS"&&Data.Str(d,"run_id_at_capture")==Run
   &&Data.Str(d,"raw_zip_sha256")==route.ProducerSHA&&Data.Str(d,"detached_receipt_sha256")==ReceiptSHA
   &&!Data.Bool(d,"archive_reopen_fresh_run")&&!Data.Bool(d,"cell_editability")&&Data.Bool(d,"only_model_stock_read_only")
   &&lines.Length==11&&body!=null&&body.GridRows==16&&body.GridCols==12,"Не подтверждён архив F425");
  var trackRows=lines.Skip(1).Select(MapBodyIndex.Csv).ToArray();
  Data.Need(trackRows.All(r=>r.Length==16&&r[3]=="F425"&&r[13]==SourceAccessSHA&&r[14]=="yes")&&
   trackRows.Count(r=>r[8]=="no_zero_weight"&&r[9]==""&&r[10]==""&&r[11]=="")==2,"Лента свидетельства F425 не соответствует исходнику");
  var cases=Data.Arr(d["cases"]).Select(Data.Obj).ToArray();
  Data.Need(cases.Length==2,"В архиве нужны два фиксированных чтения");
  var vars=new List<ObservedMapFrame>();
  foreach(var c in cases){
   int id=GetInt(c,"case_id");
   var chain=Data.Obj(c["first_call_route"]);var predicate=Data.Obj(c["predicate"]);
   var ret=Data.Obj(c["retired_lookup_byte"]);var math=Data.Obj(c["row_math"]);
   int q=GetInt(math,"q8_full"),cd=GetInt(predicate,"cd"),d2=GetInt(predicate,"d2");
   Data.Need(Data.Hex(Data.Str(chain,"descriptor_cpu"))==route.Descriptor&&GetInt(chain,"descriptor_word")==0x2074
    &&Data.Hex(Data.Str(chain,"pointer_slot"))==body.Slot&&Data.Hex(Data.Str(chain,"table"))==body.Header&&GetInt(ret,"returned_b49")==67&&q==17314,
    "Чужой маршрут или результат F425");
   var observed=new List<ObservedMapCell>();
   foreach(var z in Data.Arr(c["corners"]).Select(Data.Obj)){
    int addr=Data.Hex(Data.Str(z,"cpu_addr")),raw=GetInt(z,"raw_stock"),row,col;
    var w=Data.Obj(z["combined_geometric_weight"]);
    int num=GetInt(w,"numerator"),den=GetInt(w,"denominator");
    Data.Need(den>0&&num>=0&&num<=den&&body.CellAt(addr,out row,out col)&&row==GetInt(z,"row_zero_based")&&col==GetInt(z,"column_zero_based"),"Геометрия F425 не совпала с нативными строками");
    foreach(var op in Data.Arr(z["actual_operand_reads"]).Select(Data.Obj)){
     long seq=MapBodyIndex.LNumber(Data.Str(op,"seq")),tick=MapBodyIndex.LNumber(Data.Str(op,"tick"));
     int pc=Data.Hex(Data.Str(op,"pc"));
     Data.Need(Data.Str(op,"kind")=="R"&&Data.Str(op,"phase")=="OP"&&Data.Hex(Data.Str(op,"requested_addr"))==addr&&
      Data.Hex(Data.Str(op,"cpu_addr"))==addr&&MapBodyIndex.Number(Data.Str(op,"value_raw"))==raw&&
      trackRows.Count(r=>r[0]==id.ToString(Data.Invariant)&&r[8]=="yes"&&Data.Hex(r[6])==addr&&Data.Hex(r[10])==pc&&
       MapBodyIndex.Number(r[1])==cd&&MapBodyIndex.Number(r[2])==d2&&MapBodyIndex.Number(r[7])==raw&&MapBodyIndex.LNumber(r[9])==seq&&MapBodyIndex.LNumber(r[11])==tick)==1,
      "Неподтверждённый операнд чтения F425");
     observed.Add(new ObservedMapCell(tick,seq,pc,addr,raw,num/(double)den,false,MapAccessEvidence.NativeBodyOperandRead));
    }
   }
   Data.Need(observed.Count==GetInt(c,"observed_cell_read_count")&&observed.Count==(id==1?2:6),"Неполные нативные чтения F425");
   vars.Add(new ObservedMapFrame(MapTraceKey.ForRoute(route,Run,0),id,Data.Long(c,"lookup_tick"),Data.Long(ret,"tick"),0,
    route.Caller,route.Descriptor,cd,d2,q,MapAccessEvidence.NativeBodyOperandRead,observed.OrderBy(x=>x.Tick).ToArray()));
  }
  Data.Need(vars[0].First==5514472&&vars[1].First==7122494&&vars[0].D2==30&&vars[1].D2==38,"Выбраны не те два вызова F425");
  return new F425Archive(vars.ToArray());
 }
}
}
