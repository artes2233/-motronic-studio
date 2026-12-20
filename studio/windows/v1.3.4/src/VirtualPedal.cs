using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Forms;

namespace MotronicNative {
internal sealed class StandPedalMotion {
 object holder;
 double target,current;
 internal int Percent {get{return (int)Math.Round(current);}}
 internal int Target {get{return (int)Math.Round(target);}}
 internal bool Held {get{return holder!=null;}}
 internal event Action<int> Changed;
 internal void Press(object source,double percent){
  Data.Need(source!=null&&percent>=0&&percent<=100,"Недопустимое нажатие педали");
  if(holder!=null&&holder!=source)return;
  holder=source;target=percent;
 }
 internal bool IsHeld(object source){return holder==source;}
 internal void Release(object source){if(source==null||holder==source){holder=null;target=0;}}
 internal void Reset(){int old=Percent;target=current=0;holder=null;if(old!=0)Notify(0);}
 internal void Advance(double dt){
  int old=Percent;
  double seconds=Math.Max(0,Math.Min(.12,dt));double step=(target>current?180.0:290.0)*seconds;
  current=target>current?Math.Min(target,current+step):Math.Max(target,current-step);
  if(old!=Percent)Notify(Percent);
 }
 void Notify(int value){var f=Changed;if(f!=null)f(value);}
}
internal static class PedalCanvas {
 internal static void Render(Graphics g,Rectangle rect,int value,bool compact,bool focused,bool held,Font font){
  float w=rect.Width,h=rect.Height;
  if(w<50||h<19)return;
  var prior=g.Save();g.SetClip(rect,CombineMode.Intersect);g.SmoothingMode=SmoothingMode.AntiAlias;
  var r=RectangleF.Inflate(rect,-2,-2);
  using(var a=new SolidBrush(Color.FromArgb(focused?213:229,focused?231:238,248)))g.FillRectangle(a,r);
  using(var p=new Pen(Color.FromArgb(105,125,150)))g.DrawRectangle(p,r.X,r.Y,r.Width-1,r.Height-1);
  float x=rect.X+(compact?7:12),inset=compact?3:7,y=rect.Y+inset,pw=compact?34:Math.Min(56,w*.42f),ph=h-inset*2;
  float tilt=value*.085f;
  var footprint=new[]{new PointF(x+7+tilt*.25f,y),new PointF(x+pw-1+tilt*.28f,y+2),new PointF(x+pw-4-tilt*.08f,y+ph-2),new PointF(x+tilt*.15f,y+ph),new PointF(x-1,y+ph-6)};
  using(var b=new LinearGradientBrush(new PointF(x,y),new PointF(x+pw,y+ph),held?Color.FromArgb(85,118,148):Color.FromArgb(90,102,117),Color.FromArgb(37,49,65)))g.FillPolygon(b,footprint);
  using(var p=new Pen(Color.FromArgb(42,54,70),1.2f))g.DrawPolygon(p,footprint);
  using(var p=new Pen(Color.FromArgb(182,198,214),1.4f)){
   int ribs=compact?3:5;
   for(int i=1;i<=ribs;i++){float y2=y+ph*i/(ribs+1);g.DrawLine(p,x+8+tilt*.1f,y2,x+pw-9,y2);}
  }
  string label=value.ToString()+"%";float tx=x+pw+9;
  using(var ink=new SolidBrush(Color.FromArgb(26,62,91))){
   if(compact)g.DrawString(label,font,ink,tx,rect.Y+Math.Max(1,(h-font.GetHeight(g))/2));
   else {
    using(var big=new Font(font.FontFamily,Math.Max(13,font.Size+3),FontStyle.Bold))g.DrawString(label,big,ink,tx,rect.Y+Math.Max(2,(h<53?2:5)));
    float room=rect.Right-tx-4;
    string hint=room>=g.MeasureString("выше — глубже",font).Width?"выше — глубже":"↑ глубже";
    if(h>45&&room>=g.MeasureString(hint,font).Width)g.DrawString(hint,font,ink,tx,rect.Y+Math.Max(21,h-font.GetHeight(g)-4));
   }
  }
  g.Restore(prior);
 }
}
internal sealed class VirtualPedal : Control {
 readonly StandPedalMotion motion;
 readonly bool compact;
 bool mouse,space,arrow;
 int keyboard=30;
 internal VirtualPedal(StandPedalMotion drive,bool shortMode){
  motion=drive;compact=shortMode;TabStop=true;AccessibleName="Педаль газа";
  AccessibleDescription="Удерживайте мышь и меняйте глубину высотой указателя. Пробел удерживает; стрелки меняют глубину. Отпускание возвращает в ноль.";
  SetStyle(ControlStyles.UserPaint|ControlStyles.AllPaintingInWmPaint|ControlStyles.OptimizedDoubleBuffer|ControlStyles.ResizeRedraw|ControlStyles.Selectable,true);
  Size=new Size(shortMode?108:165,shortMode?28:54);Cursor=Cursors.Hand;
  motion.Changed+=DrawChange;
  EnabledChanged+=(o,e)=>{if(!Enabled)Abort();};
 }
 void DrawChange(int p){if(!IsDisposed)Invalidate();}
 double At(int y){return Math.Max(0,Math.Min(100,(1.0-(y-3)/Math.Max(1.0,Height-6))*100));}
 protected override void OnPaint(PaintEventArgs e){base.OnPaint(e);PedalCanvas.Render(e.Graphics,ClientRectangle,motion.Percent,compact,Focused,motion.IsHeld(this),Font);}
 protected override void OnMouseDown(MouseEventArgs e){
  base.OnMouseDown(e);if(e.Button!=MouseButtons.Left||!Enabled)return;Focus();mouse=true;Capture=true;motion.Press(this,At(e.Y));Invalidate();
 }
 protected override void OnMouseMove(MouseEventArgs e){
  base.OnMouseMove(e);if(mouse&&Capture&&motion.IsHeld(this))motion.Press(this,At(e.Y));
 }
 protected override void OnMouseUp(MouseEventArgs e){base.OnMouseUp(e);if(e.Button==MouseButtons.Left)Abort();}
 protected override void OnMouseCaptureChanged(EventArgs e){base.OnMouseCaptureChanged(e);if(mouse&&!Capture)Abort();}
 protected override void OnLostFocus(EventArgs e){base.OnLostFocus(e);Abort();}
 protected override bool IsInputKey(Keys k){var x=k&Keys.KeyCode;return x==Keys.Up||x==Keys.Down||x==Keys.Home||x==Keys.Space||base.IsInputKey(k);}
 protected override void OnKeyDown(KeyEventArgs e){
  if(e.KeyCode==Keys.Space){space=true;motion.Press(this,keyboard);e.Handled=true;}
  else if(e.KeyCode==Keys.Up||e.KeyCode==Keys.Down){arrow=true;keyboard=Math.Max(5,Math.Min(100,keyboard+(e.KeyCode==Keys.Up?5:-5)));motion.Press(this,keyboard);e.Handled=true;}
  else if(e.KeyCode==Keys.Escape||e.KeyCode==Keys.Home){Abort();e.Handled=true;}
  base.OnKeyDown(e);
 }
 protected override void OnKeyPress(KeyPressEventArgs e){if(e.KeyChar==' ')e.Handled=true;base.OnKeyPress(e);}
 protected override void OnKeyUp(KeyEventArgs e){
  if(e.KeyCode==Keys.Space){space=false;if(!arrow&&!mouse)motion.Release(this);}
  if(e.KeyCode==Keys.Up||e.KeyCode==Keys.Down){arrow=false;if(!space&&!mouse)motion.Release(this);}
  if(e.KeyCode==Keys.Space||e.KeyCode==Keys.Up||e.KeyCode==Keys.Down){e.Handled=true;}
  base.OnKeyUp(e);Invalidate();
 }
 internal void Abort(){mouse=space=arrow=false;if(Capture)Capture=false;motion.Release(this);Invalidate();}
 protected override void Dispose(bool disposing){if(disposing){motion.Changed-=DrawChange;Abort();}base.Dispose(disposing);}
}
}

