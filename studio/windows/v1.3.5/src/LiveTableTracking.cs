using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Linq;
using System.Windows.Forms;

namespace MotronicNative {
internal sealed class MapReadOverlay {
 internal const long TTL=1000000000L;
 readonly List<MapHighlight> points=new List<MapHighlight>();
 MapTraceKey activeKey;
 long cutoff,now;
 internal bool History=true;
 internal MapHighlight Current {get{return points.Count==0?null:points[points.Count-1];}}
 internal int FrameCount {get{return points.Count;}}
 internal void Clear(){points.Clear();activeKey=null;cutoff=0;now=0;}
 internal void InvalidateIfDifferent(MapTraceKey key){if(activeKey!=null&&!activeKey.Matches(key))Clear();}
 internal MapTrackStatus ApplyLive(StandSnapshot s,Stock stock,Map map,MapBody body,MapTrackRoute route){
  if(s==null||s.Epoch<1||!s.Valid||s.Failed||s.Stopped){Clear();return MapTrackStatus.NoNewRead;}
  var expected=MapTraceKey.ForRoute(route,s.Id,s.Epoch);
  now=s.HostNs;
  if(activeKey==null||!activeKey.Matches(expected)){
   points.Clear();activeKey=expected;cutoff=now;
  }
  points.RemoveAll(f=>f.Native.ObservedNs+TTL<=now);
  foreach(var f in s.TableReads??new ObservedMapFrame[0]){
   if(f==null||f.ObservedNs<cutoff||f.ObservedNs+TTL<=now||f.ObservedNs>now||
    points.Any(t=>t.Native.Id==f.Id)||points.Count>0&&points.Last().Native.Last>=f.Last)continue;
   var verified=MapTrackGate.Verify(stock,map,body,route,expected,f,s.ModelTick);
   if(verified!=null)points.Add(verified);
  }
  if(points.Count>80)points.RemoveRange(0,points.Count-80);
  return Current==null?MapTrackStatus.NoNewRead:MapTrackStatus.LiveRead;
 }
 internal MapTrackStatus ApplyArchive(Stock stock,Map map,MapBody body,MapTrackRoute route,IArchivedMapReads archive,long requestedLookupTick){
  Clear();
  if(archive==null)return MapTrackStatus.InvalidSource;
  var expected=MapTraceKey.ForRoute(route,archive.RunId,0);
  var mark=MapTrackGate.Verify(stock,map,body,route,expected,archive.Exact(requestedLookupTick),requestedLookupTick);
  if(mark==null)return MapTrackStatus.NoNewRead;
  activeKey=expected;points.Add(mark);
  return MapTrackStatus.ArchiveRead;
 }
 internal MapHighlight Visible(MapTraceKey active,long currentHostNs){
  var hit=Current;
  if(hit==null||activeKey==null||!activeKey.Matches(active))return null;
  if(activeKey.Source==MapTrackSource.LiveVirtual&&(currentHostNs<hit.Native.ObservedNs||currentHostNs-hit.Native.ObservedNs>=TTL))return null;
  return hit;
 }
 internal void PaintGrid(DataGridView grid,Graphics g,MapTraceKey active,long currentHostNs){
  var mark=Visible(active,currentHostNs);
  if(mark==null||grid.Rows.Count!=mark.Geometry.GridRows||grid.Columns.Count!=mark.Geometry.GridCols)return;
  Rectangle bounds=new Rectangle(grid.RowHeadersWidth+1,grid.ColumnHeadersHeight+1,Math.Max(0,grid.ClientSize.Width-grid.RowHeadersWidth-2),Math.Max(0,grid.ClientSize.Height-grid.ColumnHeadersHeight-2));
  if(bounds.Width<2||bounds.Height<2)return;
  var old=g.Save();
  g.SmoothingMode=SmoothingMode.AntiAlias;g.SetClip(bounds);
  try{
   if(History&&active.Source==MapTrackSource.LiveVirtual){
    MapHighlight previous=null;
    foreach(var f in points){
     int alpha=Fade(currentHostNs,f.Native.ObservedNs);if(alpha<=0){previous=null;continue;}
     var a=Cell(grid,f.Primary);
     if(previous!=null){
      var b=Cell(grid,previous.Primary);
      int segment=Math.Min(alpha,Fade(currentHostNs,previous.Native.ObservedNs));
      if(segment>0&&b.Width>0&&a.Width>0&&a!=b)
       using(var pen=new Pen(Color.FromArgb(segment,22,83,177),2f)){pen.EndCap=LineCap.ArrowAnchor;g.DrawLine(pen,Center(b),Center(a));}
     }
     if(a.Width>0){var p=Center(a);using(var br=new SolidBrush(Color.FromArgb(alpha,29,97,171)))g.FillEllipse(br,p.X-2,p.Y-2,4,4);}
     previous=f;
    }
   }
   int main=mark.Primary.Native.Address;
   bool archive=active.Source==MapTrackSource.ArchiveVirtual;
   foreach(var q in mark.Cells.GroupBy(z=>z.Native.Address).Select(z=>z.OrderByDescending(y=>y.Native.Weight).First())){
    var r=Cell(grid,q);if(r.Width<=3||r.Height<=3)continue;
    bool primary=q.Native.Address==main,zero=q.Native.ZeroOuter||q.Native.Weight<=0;
    r.Inflate(-2,-2);
    if(!zero){using(var fill=new SolidBrush(archive?Color.FromArgb(primary?48:28,224,131,24):Color.FromArgb(primary?30:17,24,115,219)))g.FillRectangle(fill,r);}
    var color=zero?Color.FromArgb(60,95,99):archive?Color.FromArgb(186,102,18):primary?Color.FromArgb(23,60,180):Color.FromArgb(0,125,170);
    using(var p=new Pen(color,primary?3:2)){if(zero)p.DashStyle=DashStyle.Dot;g.DrawRectangle(p,r.X,r.Y,r.Width-1,r.Height-1);}
   }
  }finally{g.Restore(old);}
 }
 internal static int Fade(long now,long since){return (int)(174*Math.Max(0,Math.Min(1,1-(now-since)/(double)TTL)));}
 static Rectangle Cell(DataGridView g,MapScreenCell x){return x==null?Rectangle.Empty:g.GetCellDisplayRectangle(x.Col,x.Row,true);}
 static PointF Center(Rectangle r){return new PointF(r.X+r.Width*.5f,r.Y+r.Height*.5f);}
}
}
