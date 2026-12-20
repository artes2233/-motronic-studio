using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Linq;
using System.Windows.Forms;

namespace MotronicNative {
internal sealed class OwnerBayLayout {
 internal Rectangle Photo;
 internal Rectangle[] Labels;
 internal PointF[] Anchors;
 internal bool SingleRail;
 static Rectangle Contain(Rectangle area,int w,int h){
  double z=Math.Min(area.Width/(double)w,area.Height/(double)h);
  int x=Math.Max(1,(int)Math.Floor(z*w)),y=Math.Max(1,(int)Math.Floor(z*h));
  return new Rectangle(area.Left+(area.Width-x)/2,area.Top+(area.Height-y)/2,x,y);
 }
 internal static OwnerBayLayout Measure(Rectangle box,float dpi){
  int pad=7,wide=box.Width,high=box.Height;float scale=Math.Min(1.5f,Math.Max(1f,dpi/96f));
  bool compact=wide<(int)(680*scale)||high<(int)(266*scale);
  int rail=Math.Min((int)(164*scale),Math.Max(95,(int)(wide*(compact?.37:.20))));
  int usable=Math.Max(1,wide-2*pad-(compact?rail:2*rail));
  var central=new Rectangle(box.X+pad+(compact?0:rail),box.Y+pad,usable,Math.Max(1,high-2*pad));
  var r=new OwnerBayLayout{Photo=Contain(central,1120,893),Labels=new Rectangle[6],Anchors=new PointF[6],SingleRail=compact};
  float[] x={.536f,.811f,.680f,.535f,.374f,.491f},y={.840f,.623f,.454f,.373f,.325f,.819f};
  int stride=(high-2*pad)/(compact?6:3);
  int card=Math.Max(3,Math.Min((int)(57*scale),stride-3));
  for(int i=0;i<6;i++){
   int col=compact?1:(i<3?0:1),row=compact?i:i%3;
   int px=col==0?box.Left+pad:box.Right-pad-rail;
   int py=box.Top+pad+stride*row+(stride-card)/2;
   r.Labels[i]=new Rectangle(px,py,rail-3,card);
   r.Anchors[i]=new PointF(r.Photo.X+r.Photo.Width*x[i],r.Photo.Y+r.Photo.Height*y[i]);
  }
  return r;
 }
}
internal static class OwnerBayPaint {
 internal static readonly string[] Keys={"crank","maf","throttle","injector","coil","coolant"};
 internal static readonly string[] Names={"ДПКВ","ДМРВ","Дроссель","Форсунки","Катушки","Температура ОЖ"};
 internal static string Fit(Graphics g,string s,Font f,float width){
  if(String.IsNullOrEmpty(s))return "";
  if(g.MeasureString(s,f).Width<=width)return s;
  if(width<8)return "";
  string u=s;
  while(u.Length>0&&g.MeasureString(u+"…",f).Width>width)u=u.Substring(0,u.Length-1);
  return u.Length==0?"":u+"…";
 }
 internal static OwnerBayLayout Render(Graphics g,Rectangle area,Image photo,string[] values,string[] provenance){
  g.Clear(Color.FromArgb(232,238,243));g.SmoothingMode=SmoothingMode.AntiAlias;
  var layout=OwnerBayLayout.Measure(area,g.DpiY);
  if(area.Width<300||area.Height<132)return layout;
  if(photo!=null){
   g.InterpolationMode=InterpolationMode.HighQualityBicubic;
   g.DrawImage(photo,layout.Photo,new Rectangle(0,0,photo.Width,photo.Height),GraphicsUnit.Pixel);
  }else g.DrawString("Фото отсутствует или не совпало.\nФайл: data/M50_Owner_Reference.png",SystemFonts.MenuFont,Brushes.DimGray,layout.Photo);
  using(var linePen=new Pen(Color.FromArgb(193,214,227),1.1f)){
   for(int i=0;i<6;i++){
    if(photo==null||layout.SingleRail)continue;
    var b=layout.Labels[i];var at=layout.Anchors[i];
    var edge=new PointF(i<3?b.Right:b.Left,b.Top+b.Height*.5f);
    g.DrawLine(linePen,edge,at);
    g.FillEllipse(Brushes.White,at.X-2,at.Y-2,4,4);
   }
  }
  using(var heading=new Font("Segoe UI",9.0f,FontStyle.Bold))
  using(var body=new Font("Segoe UI",8.0f))
  using(var labelInk=new SolidBrush(Color.FromArgb(31,55,76)))
  using(var inactive=new SolidBrush(Color.FromArgb(80,94,104)))
  using(var plate=new SolidBrush(Color.FromArgb(247,251,254)))
  using(var border=new Pen(Color.FromArgb(162,182,198))){
   for(int i=0;i<6;i++){
    var b=layout.Labels[i];
    g.FillRectangle(plate,b);g.DrawRectangle(border,b);
    var before=g.Save();g.SetClip(new Rectangle(b.X+2,b.Y+2,b.Width-4,b.Height-4));
    string text=String.IsNullOrEmpty(values[i])?"Нет наблюдения":values[i];
    float need=heading.GetHeight(g)+body.GetHeight(g)+5;
    float w=b.Width-10;
    if(b.Height>=need){
     g.DrawString(Fit(g,Names[i],heading,w),heading,labelInk,b.X+5,b.Y+3);
     g.DrawString(Fit(g,text,body,w),body,String.IsNullOrEmpty(values[i])?inactive:labelInk,b.X+5,b.Y+4+heading.GetHeight(g));
     if(b.Height>=need+13&&!String.IsNullOrEmpty(provenance[i]))
      g.DrawString(Fit(g,provenance[i],body,w),body,inactive,b.X+5,b.Y+5+heading.GetHeight(g)+body.GetHeight(g));
    }else g.DrawString(Fit(g,Names[i]+": "+text,body,w),body,labelInk,b.X+5,b.Y+(b.Height-body.GetHeight(g))/2);
    g.Restore(before);
   }
  }
  return layout;
 }
}
internal sealed class VirtualM50BayView : Control {
 const string PhotoSha="a58e6ab7e30a491b5a31047777d335e6326e9988fefe00a38886673b45fd82bd";
 readonly string[] values=new string[6],provenance=new string[6];
 readonly Image image;
 readonly ToolTip detail;
 internal VirtualM50BayView(){
  SetStyle(ControlStyles.AllPaintingInWmPaint|ControlStyles.UserPaint|ControlStyles.OptimizedDoubleBuffer|ControlStyles.ResizeRedraw,true);
  Dock=DockStyle.Fill;
  detail=new ToolTip{ShowAlways=true};
  try {
   byte[] b=Data.Bounded(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"data","M50_Owner_Reference.png"),1860000);
   if(Data.Sha(b)==PhotoSha)using(var s=new MemoryStream(b))using(var raw=Image.FromStream(s,true,true))if(raw.Width==1120&&raw.Height==893)image=new Bitmap(raw);
  }catch(IOException){}catch(InvalidDataException){}
  MouseMove+=(o,e)=>{
   var r=OwnerBayLayout.Measure(ClientRectangle,DpiForLayout());
   for(int i=0;i<r.Labels.Length;i++)if(r.Labels[i].Contains(e.Location)){
    string text=OwnerBayPaint.Names[i]+": "+(values[i]??"нет наблюдения")+(String.IsNullOrEmpty(provenance[i])?"":"\n"+provenance[i]);
    if(detail.GetToolTip(this)!=text)detail.SetToolTip(this,text);return;
   }
   if(!String.IsNullOrEmpty(detail.GetToolTip(this)))detail.SetToolTip(this,"");
  };
 }
 float DpiForLayout(){using(var g=CreateGraphics())return g.DpiY;}
 internal void SetReading(string key,string display,string source){
  int n=Array.IndexOf(OwnerBayPaint.Keys,key);
  if(n<0)return;
  var show=String.IsNullOrWhiteSpace(display)||String.IsNullOrWhiteSpace(source)?null:display.Trim();
  if(show==values[n]&&source==provenance[n])return;
  values[n]=show;provenance[n]=show==null?null:source;Invalidate();
 }
 internal void ClearReadings(){Array.Clear(values,0,values.Length);Array.Clear(provenance,0,provenance.Length);Invalidate();}
 protected override void OnPaint(PaintEventArgs e){base.OnPaint(e);OwnerBayPaint.Render(e.Graphics,ClientRectangle,image,values,provenance);}
 protected override void Dispose(bool disposing){if(disposing){if(detail!=null)detail.Dispose();if(image!=null)image.Dispose();}base.Dispose(disposing);}
}
}
