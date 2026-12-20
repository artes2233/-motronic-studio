using System;
using System.IO;
using System.Drawing;
using System.Text;
using System.Linq;
using System.Collections.Generic;
using System.Windows.Forms;
using MotronicAB;
class DiagnosticABTests {
 static int n;
 static void Check(bool ok,string label){
  if(!ok)throw new Exception(label);
  Console.WriteLine("PASS "+(++n)+" "+label);
 }
 static void Reject(Action f,string label){
  try{f();}catch(InvalidDataException){Check(true,label);return;}
  throw new Exception(label);
 }
 [STAThread] static void Main(string[] args){
  Directory.SetCurrentDirectory(AppDomain.CurrentDomain.BaseDirectory);
  Directory.CreateDirectory("proof");
  var a=Run.Read("samples",true);var b=Run.Read("samples",false);
  string path="samples/stages.csv";
  var marks=Mark.Load(path,a,b);
  Check(a.Id!=b.Id&&a.SameProfile(b)&&a.Count==107&&b.Count==127,"234 confirmed replies, distinct runs");
  Check(a.Pedals=="0 → 26 → 0"&&b.Pedals=="0","MANUAL 0-26-0 / CONTROL 0");
  var free=new Comparison(a,b,new List<Mark>());
  Check(free.Rows.Count==234&&free.Rows.All(p=>p.Reason=="UNMARKED"&&!p.Diff.HasValue),"no implicit alignment");
  var one=new Comparison(a,b,marks.Where(m=>m.Name!="S2"||m.Role=="MANUAL").ToList());
  Check(one.Rows.Where(p=>p.Stage=="S2").Count(p=>!p.Diff.HasValue)==33,"no unilateral alignment");
  var c=new Comparison(a,b,marks);
  Check(c.Rows.Count==127&&c.Rows.Count(p=>p.Reason=="OK")==107&&c.Rows.Skip(107).All(p=>p.A==null&&p.B!=null&&p.Reason=="MISSING_A"&&p.Delta==""),"107 pairs + 20 unmatched CONTROL");
  var rpm=c.Rows[32];
  Check(rpm.Stage=="S2"&&rpm.Offset==10&&rpm.A.Response==85165730&&rpm.B.Response==85144252&&rpm.A.Unit=="1/min"&&rpm.RawDiff==99&&rpm.Diff==3960,"RPM, distinct response ticks, RAW and unit");
  Check(c.Rows.Count(p=>p.Stage=="S2"&&p.Job=="STATUS_DKP_VOLT"&&p.RawDiff==260&&p.Diff==1.300m&&p.B.Display=="0.000"&&p.A.Unit=="V")==4,"four DKP pairs");
  var bad=b.Copy();bad.Mask="different";
  Check(new Comparison(a,bad,marks).Rows.All(p=>p.Reason=="PROFILE_MISMATCH"&&!p.Diff.HasValue&&!p.RawDiff.HasValue),"different mask blocks both deltas");
  bad=b.Copy();bad.Prg="other";
  Check(new Comparison(a,bad,marks).Rows.All(p=>p.Delta==""),"different PRG");
  var gap=a.Copy();gap.Points.Remove(32);
  var g=new Comparison(gap,b,marks);
  Check(g.Rows[32].A==null&&g.Rows[32].B==rpm.B&&g.Rows[32].Delta==""&&g.Rows[24].A==a.Points[24]&&g.Rows[40].A==a.Points[40],"internal RPM gap, no interpolation or shift");
  var y=b.Points[32];string unit=y.Unit;y.Unit="other";
  Check(new Comparison(a,b,marks).Rows[32].Reason=="UNIT_MISMATCH","incompatible units");y.Unit=unit;
  y.Epoch++;
  Check(new Comparison(a,b,marks).Rows.All(p=>p.B!=y||!p.Diff.HasValue),"epoch break");y.Epoch--;
  var tmp=Path.GetTempFileName();
  try{
   File.WriteAllText(tmp,File.ReadAllText(path).Replace(b.Id,a.Id));
   Reject(()=>Mark.Load(tmp,a,b),"foreign marker");
   File.WriteAllText(tmp,File.ReadAllText(path)+Environment.NewLine+File.ReadAllLines(path)[1]);
   Reject(()=>Mark.Load(tmp,a,b),"invalid stage list");
  }finally{File.Delete(tmp);}
  var csv=c.Csv();
  File.WriteAllText("proof/AB.csv",csv,new UTF8Encoding(true));
  var lines=File.ReadAllLines("proof/AB.csv").Select(l=>l.Split(';')).ToArray();
  Check(lines.Length==128&&lines.All(l=>l.Length==52)&&lines[33][3]==a.Id&&lines[33][26]==b.Id&&lines[33][19]=="85165730"&&lines[33][42]=="85144252"&&lines[108][19]==""&&lines[108][49]==""&&lines[108][50]=="","CSV shape, IDs, ticks and blanks");
  foreach(var model in new[]{c,g}){
   using(var img=new Bitmap(1190,215))using(var gr=Graphics.FromImage(img))using(var font=new Font("DejaVu Sans",10)){
    Plot.Draw(gr,new Rectangle(0,0,img.Width,img.Height),font,model.Rows.Where(p=>p.Job==rpm.Job).ToList());
    img.Save(model==c?"proof/RPM.png":"proof/RPM_gap.png",System.Drawing.Imaging.ImageFormat.Png);
    Check(Enumerable.Range(0,800).Any(x=>img.GetPixel(x,107).ToArgb()==Color.Orange.ToArgb())==(model==g),"chart gap marker "+(model==g?"on":"off"));
   }
  }
  if(args.Contains("--ui")){
   Application.EnableVisualStyles();
   using(var form=new Form{Width=1250,Height=830}){
    var view=new DiagnosticABView{Dock=DockStyle.Fill};form.Controls.Add(view);form.Show();Application.DoEvents();
    var layout=(TableLayoutPanel)view.Controls[0];
    var flow=(FlowLayoutPanel)layout.GetControlFromPosition(0,3);
    Check(view.ExportCsv()==free.Csv(),"UI starts unaligned");
    ((CheckBox)flow.Controls[2]).Checked=true;
    ((ComboBox)flow.Controls[1]).SelectedItem="S2";
    ((ComboBox)flow.Controls[0]).SelectedItem="STATUS_DKP_VOLT";
    Application.DoEvents();
    Check(view.ExportCsv()==csv&&((DataGridView)layout.GetControlFromPosition(0,5)).Rows.Count==4,"UI filters and full export");
   }
  }
 }
}
