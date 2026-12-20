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
}
