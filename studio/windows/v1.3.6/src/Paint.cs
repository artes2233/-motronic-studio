using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Linq;
using System.Windows.Forms;

namespace MotronicNative {
internal static class Theme {
 public static readonly Color Chrome=Color.FromArgb(239,242,246), Surface=Color.FromArgb(248,249,251), Border=Color.FromArgb(160,174,188),
  Blue=Color.FromArgb(25,81,131), Amber=Color.FromArgb(191,121,16), Text=Color.FromArgb(27,35,42), Muted=Color.FromArgb(82,96,110);
 public static Color Heat(double f){
  f=Math.Max(0,Math.Min(1,f));
  var p=new[]{Color.FromArgb(191,217,235),Color.FromArgb(218,235,222),Color.FromArgb(252,242,185),Color.FromArgb(247,188,179)};
  int t=Math.Min(2,(int)(f*3));double u=f*3-t;
  return Color.FromArgb((int)(p[t].R+(p[t+1].R-p[t].R)*u),(int)(p[t].G+(p[t+1].G-p[t].G)*u),(int)(p[t].B+(p[t+1].B-p[t].B)*u));
 }
 public static Bitmap Icon(string kind, Color tint){
  var im=new Bitmap(35,31);using(var g=Graphics.FromImage(im))
  using(var p=new Pen(tint,2.5f))using(var b=new SolidBrush(tint)){g.SmoothingMode=SmoothingMode.AntiAlias;
   if(kind=="grid"){for(int i=0;i<3;i++)for(int j=0;j<3;j++)g.FillRectangle(b,5+9*i,3+9*j,7,7);}
   else if(kind=="bin"){
    g.FillPolygon(b,new[]{new PointF(5,11),new PointF(12,11),new PointF(15,14),new PointF(30,14),new PointF(28,25),new PointF(5,25)});g.DrawLine(p,5,10,15,10);g.DrawLine(p,15,10,18,12);
   } else if(kind=="play"){g.FillPolygon(b,new[]{new PointF(11,7),new PointF(27,15),new PointF(11,24)});}
   else if(kind=="pause"){g.FillRectangle(b,11,7,4,18);g.FillRectangle(b,20,7,4,18);}
   else if(kind=="stop"){g.FillRectangle(b,10,8,15,15);}
   else if(kind=="find"){g.DrawEllipse(p,7,5,16,16);g.DrawLine(p,21,18,29,25);}
   else if(kind=="lock"){g.DrawArc(p,11,4,13,16,180,180);g.FillRectangle(b,9,13,17,12);}
   else if(kind=="undo"){g.DrawArc(p,8,8,20,16,200,230);g.FillPolygon(b,new[]{new PointF(5,14),new PointF(13,7),new PointF(14,16)});}
   else if(kind=="chip"){g.DrawRectangle(p,11,7,14,15);for(int i=0;i<4;i++){g.DrawLine(p,7,9+4*i,11,9+4*i);g.DrawLine(p,25,9+4*i,28,9+4*i);}}
   else if(kind=="curve"){g.DrawLines(p,new[]{new PointF(5,23),new PointF(11,18),new PointF(15,22),new PointF(20,10),new PointF(25,16),new PointF(31,8)});}
   else {g.DrawEllipse(p,8,5,20,20);g.DrawLines(p,new[]{new PointF(12,14),new PointF(17,19),new PointF(25,10)});}
  }return im;
 }
}
internal sealed class Frame : Panel {
 public readonly Label Title;public readonly Panel Body;
 public Frame(string title){
  Dock=DockStyle.Fill;Margin=new Padding(2);Padding=new Padding(1);BackColor=Theme.Border;
  Body=new Panel{Dock=DockStyle.Fill,BackColor=Theme.Surface,Padding=new Padding(7,5,7,5)};
  Title=new Label{Text=title,Dock=DockStyle.Fill,TextAlign=ContentAlignment.MiddleLeft,Padding=new Padding(7,0,2,0),ForeColor=Theme.Text,BackColor=Color.Transparent,AutoEllipsis=true};
  var bar=new Panel{Dock=DockStyle.Top,Height=25};bar.Paint+=(s,e)=>{using(var b=new LinearGradientBrush(bar.ClientRectangle,Color.FromArgb(207,222,235),Color.FromArgb(181,199,217),90f))e.Graphics.FillRectangle(b,bar.ClientRectangle);};bar.Controls.Add(Title);
  Controls.Add(Body);Controls.Add(bar);
 }
}
internal sealed class MapPlot : Control {
 internal Map Map;internal int[] Values;internal bool Is3d;internal int Selection=-1;
 public MapPlot(){DoubleBuffered=true;BackColor=Color.White;Dock=DockStyle.Fill;}
 protected override void OnPaint(PaintEventArgs e){
  base.OnPaint(e);var g=e.Graphics;g.SmoothingMode=SmoothingMode.AntiAlias;g.Clear(Color.White);
  if(Map==null||Values==null){g.DrawString("Выберите структуру или учебную карту.",Font,Brushes.DimGray,12,10);return;}
  var r=new RectangleF(52,20,Math.Max(24,Width-90),Math.Max(38,Height-54));
  int low=Values.Min(),high=Values.Max();float span=Math.Max(1,high-low);var x=Map.X.Points;var y=Map.Y==null?new[]{0}:Map.Y.Points;
  Func<int,float> ux=c=>x.Length<2?.5f:(x[c]-x.Min())/(float)Math.Max(1,x.Max()-x.Min());
  Func<int,float> uy=i=>y.Length<2?.5f:(y[i]-y.Min())/(float)Math.Max(1,y.Max()-y.Min());
  if(Is3d&&Map.Rows>1&&Map.Cols>1){
   Func<int,int,PointF> pt=(i,c)=>new PointF(r.Left+r.Width*(.09f+ux(c)*.72f+uy(i)*.18f),r.Top+r.Height*(.7f+.23f*(1-uy(i))-.66f*(Values[i*Map.Cols+c]-low)/span));
   using(var p=new Pen(Color.FromArgb(105,122,139),.8f))
    for(int i=Map.Rows-2;i>=0;i--)for(int c=0;c<Map.Cols-1;c++){
     var z=new[]{pt(i,c),pt(i+1,c),pt(i+1,c+1),pt(i,c+1)};
     using(var b=new SolidBrush(Theme.Heat((Values[i*Map.Cols+c]-low)/span)))g.FillPolygon(b,z);
     g.DrawPolygon(p,z);
    }
   if(Selection>=0&&Selection<Values.Length){var m=pt(Selection/Map.Cols,Selection%Map.Cols);g.FillEllipse(Brushes.Navy,m.X-3,m.Y-3,6,6);}
   g.DrawString("Поверхность RAW  ·  X "+Map.X.Tag+"  /  Y "+Map.Y.Tag+"  /  Z значение",Font,Brushes.DimGray,r.Left,r.Bottom+7);
   return;
  }
  if(Is3d){g.DrawString("Одна ось: показан линейный срез.",Font,Brushes.DimGray,r.Left,r.Top-15);}
  using(var p=new Pen(Color.FromArgb(224,228,232))){
   for(int i=0;i<=4;i++){float yy=r.Top+r.Height*i/4;g.DrawLine(p,r.Left,yy,r.Right,yy);g.DrawString((high-(int)Math.Round((high-low)*i/4.0)).ToString(),Font,Brushes.DimGray,8,yy-7);}
   for(int i=0;i<=10;i++){float xx=r.Left+r.Width*i/10;g.DrawLine(p,xx,r.Top,xx,r.Bottom);}
  }
  for(int row=0;row<Map.Rows;row++){
   using(var p=new Pen(Map.Rows==1?Theme.Blue:Theme.Heat(row/(float)Math.Max(1,Map.Rows-1)),2)){
    var points=Enumerable.Range(0,Map.Cols).Select(c=>new PointF(r.Left+r.Width*ux(c),r.Bottom-r.Height*(Values[row*Map.Cols+c]-low)/span)).ToArray();
    if(points.Length>1)g.DrawLines(p,points);
    if(points.Length==1)g.DrawEllipse(p,points[0].X-2,points[0].Y-2,4,4);
   }
  }
  g.DrawString("X "+Map.X.Tag+" RAW  ·  "+x.First()+"…"+x.Last()+(Map.Y!=null?"   |   Срезы Y "+Map.Y.Tag:""),Font,Brushes.DimGray,r.Left,r.Bottom+7);
 }
}
internal sealed class Trend : Control {
 internal bool StandMode;
 internal StandSnapshot Stand;
 static readonly bool[] MainChannels={true,false,false,false,true,false,false,false};
 internal Session Primary,Reference; internal bool Current,Archive;
 public Trend(){DoubleBuffered=true;BackColor=Color.White;Dock=DockStyle.Fill;MinimumSize=new Size(120,96);}
 protected override void OnPaint(PaintEventArgs e){
  base.OnPaint(e);var g=e.Graphics;g.Clear(Color.White);g.SmoothingMode=SmoothingMode.AntiAlias;
  if(StandMode&&Stand==null){g.DrawString("Виртуальный B25 · нет текущих данных",Font,Brushes.DimGray,8,8);return;}
  if(Stand!=null){ReviewPlot.Draw(g,Font,Width,Height,Stand,null,MainChannels);return;}
  var rect=new RectangleF(39,29,Math.Max(18,Width-88),Math.Max(18,Height-55));
  using(var pen=new Pen(Color.FromArgb(218,225,232))){for(int i=0;i<=5;i++){float y=rect.Top+rect.Height*i/5;g.DrawLine(pen,rect.Left,y,rect.Right,y);}
   for(int i=0;i<=6;i++){float x=rect.Left+rect.Width*i/6;g.DrawLine(pen,x,rect.Top,x,rect.Bottom);}g.DrawRectangle(pen,rect.X,rect.Y,rect.Width,rect.Height);}
  if(Primary==null||Primary.Points.Count==0){g.DrawString("Выберите архив R3 или файл растущего потока.",Font,Brushes.DimGray,rect.Left+7,rect.Top+10);return;}
  long lo=20000000, hi=Math.Max(lo+2000000,Primary.Points.Last().Response);
  if(Reference!=null&&Reference.Points.Count>0)hi=Math.Max(hi,Reference.Points.Last().Response);
  var all=Reference==null?Primary.Points:Primary.Points.Concat(Reference.Points).ToList();
  var rMax=Math.Max(1,all.Where(p=>p.Channel==Session.Channels[0]).Select(p=>p.Value).DefaultIfEmpty(1).Max());
  var lMax=Math.Max(.1,all.Where(p=>p.Channel==Session.Channels[7]).Select(p=>p.Value).DefaultIfEmpty(.1).Max());
  Color rpm=Primary.Failure?Theme.Muted:Theme.Blue, lambda=Primary.Failure?Color.Gray:Theme.Amber;
  if(Reference!=null){Trace(g,rect,Reference,Session.Channels[0],lo,hi,rMax,Theme.Blue,true);Trace(g,rect,Reference,Session.Channels[7],lo,hi,lMax,Theme.Amber,true);}
  Trace(g,rect,Primary,Session.Channels[0],lo,hi,rMax,rpm,false);Trace(g,rect,Primary,Session.Channels[7],lo,hi,lMax,lambda,false);
  using(var b=new SolidBrush(rpm))g.DrawString("— Обороты",Font,b,rect.Left,5);
  using(var b=new SolidBrush(lambda))g.DrawString("— Лямбда-зонд, В",Font,b,rect.Left+91,5);
  if(Reference!=null)g.DrawString("┄ сравнение B",Font,Brushes.DimGray,rect.Left+231,5);
  g.DrawString(rMax.ToString("0",Data.Invariant),Font,Brushes.DimGray,1,rect.Top-6);g.DrawString(lMax.ToString("0.00",Data.Invariant)+" В",Font,Brushes.DimGray,rect.Right+4,rect.Top-6);
  g.DrawString("0",Font,Brushes.DimGray,rect.Left+2,rect.Bottom+2);
  string end=((hi-lo)/8000000d).ToString("0.0",Data.Invariant)+" с модели";
  g.DrawString(end,Font,Brushes.DimGray,Math.Max(rect.Left+20,rect.Right-79),rect.Bottom+2);
 }
 static void Trace(Graphics g,RectangleF r,Session s,Channel c,long lo,long hi,double hiVal,Color color,bool dashed){
  var points=s.Points.Where(a=>a.Channel==c).Select(a=>new PointF(r.Left+r.Width*(float)((a.Response-lo)/(double)(hi-lo)),r.Bottom-r.Height*(float)Math.Max(0,Math.Min(1,a.Value/hiVal)))).ToArray();
  using(var p=new Pen(color,dashed?1.2f:1.8f)){if(dashed)p.DashStyle=DashStyle.Dash;if(points.Length>1)g.DrawLines(p,points);}
  if(!dashed&&points.Length>0){var end=points.Last();using(var b=new SolidBrush(color))g.FillEllipse(b,end.X-3,end.Y-3,6,6);}
 }
}
}