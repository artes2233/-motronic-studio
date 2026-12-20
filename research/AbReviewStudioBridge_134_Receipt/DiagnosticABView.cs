using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Security.Cryptography;
using System.Globalization;
using System.Text;
using System.Web.Script.Serialization;
using System.Drawing;
using System.Windows.Forms;

namespace MotronicAB {
 internal sealed class Sample {
  internal string Id,Job,Unit,Encoding,Display;
  internal int Epoch,Slot,Raw,Sequence,Pedal,Intake;
  internal long Request,Response,Applied;
  internal decimal Value {get{return decimal.Parse(Display,CultureInfo.InvariantCulture);}}
 }
 internal sealed class Run {
  internal string Id,Role,Rom,Mask,Prg,Worker,Source,Clock,Input,Csv;
  internal int Count;
  internal Dictionary<int,Sample> Points=new Dictionary<int,Sample>();
  internal bool SameProfile(Run b){
   return Rom==b.Rom&&Mask==b.Mask&&Prg==b.Prg&&Worker==b.Worker&&Source==b.Source&&Clock==b.Clock&&Input==b.Input;
  }
  internal string Pedals {
   get{
    var s=new List<int>();
    foreach(var x in Points.OrderBy(p=>p.Key).Select(p=>p.Value.Pedal))if(s.Count==0||s.Last()!=x)s.Add(x);
    return String.Join(" → ",s);
   }
  }
  internal Run Copy(){var r=(Run)MemberwiseClone();r.Points=new Dictionary<int,Sample>(Points);return r;}
  internal static void Need(bool ok,string s){if(!ok)throw new InvalidDataException(s);}
  internal static string Hash(byte[] b){using(var sha=SHA256.Create())return BitConverter.ToString(sha.ComputeHash(b)).Replace("-","").ToLowerInvariant();}
  internal static string Text(string path,string expected){
   Need(new FileInfo(path).Length<=2000000,"Слишком большой файл");
   byte[] b=File.ReadAllBytes(path);
   Need(expected==null||Hash(b)==expected,"SHA-256 не совпал: "+Path.GetFileName(path));
   return new UTF8Encoding(false,true).GetString(b).TrimStart('\uFEFF');
  }
  static string[][] Rows(string path,string hash){
   return Text(path,hash).TrimEnd('\r','\n').Replace("\r","").Split('\n').Skip(1).Select(l=>l.Split(',')).ToArray();
  }
  internal static Run Read(string dir,bool manual){
   string role=manual?"MANUAL":"CONTROL",prefix=Path.Combine(dir,role+"_");
   var meta=new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(Text(prefix+"session.json",manual?
    "7a4e19eb53d1443cb232e782f34b0a81ded53e336b0e850c4307af5caf82ef89":"a914de6665749fef2109e0305f36c3c616db0881938dfe70ea04252e523de038"));
   Func<string,string> S=k=>(string)meta[k];
   var r=new Run{Role=role,Id=S("run_id"),Rom=S("rom_sha256"),Mask=S("mask_sha256"),Prg=S("prg_sha256"),Worker=S("worker_sha256"),Input=S("input_sha256"),Source=S("scope"),Csv=S("csv_sha256"),Count=(int)meta["prefix"],Clock="R3_MODEL_RESPONSE_TICK"};
   Need(S("status")=="CLOSED"&&S("identity")=="5040021620"&&!(bool)meta["physical_io"],"Нет подтверждения закрытия");
   var live=Rows(prefix+"live.csv",r.Csv);
   var model=Rows(prefix+"model_inputs.csv",manual?"220a367c6a484104303b7a04ed8c183a038b1dce0064bb92b2df6315fb7e4c52":"8423026d29f7b0f808c73c41913e692171543b5aa731e6d34ddd12e43c826613");
   var wire=Rows(prefix+"native-wire.csv",manual?"41acbcc5af1365438a3f7f43af291496c5bfb3efceb5f1bc25554733bd309753":"2ac7885de8f92523de40203ad7a22ffa6f253fec8d7bc17464028d5265ae429d");
   Need(live.Length==r.Count&&model.Length==r.Count,"Журнал неполон");
   long prev=0;
   for(int i=0;i<r.Count;i++){
    var f=live[i];var m=model[i];
    Need(f.Length==14&&m.Length==19&&f[0]==r.Id&&m[0]==r.Id&&f[1]=="VIRTUAL_DME31_FRESH"&&f[2]==r.Clock&&f[3]=="CONFIRMED_COMPLETE_REPLY","Качество кадра");
    var s=new Sample{Id=r.Id,Slot=int.Parse(f[5]),Epoch=int.Parse(f[4]),Sequence=int.Parse(f[6]),Job=f[7],Request=long.Parse(f[8]),Response=long.Parse(f[9]),Raw=int.Parse(f[10]),Encoding=f[11],Display=f[12],Unit=f[13],Pedal=int.Parse(m[4]),Intake=int.Parse(m[7]),Applied=long.Parse(m[9])};
    Need(s.Epoch==1&&s.Slot==i&&s.Sequence==3+2*i&&s.Request>prev&&s.Response>s.Request&&s.Applied<=s.Request,"Нарушен порядок");
    Need(m[1]==f[5]&&m[14]==s.Job&&m[15]==f[9]&&m[16]==f[10]&&m[17]==s.Display&&m[18]==s.Unit,"Нет связи с входом модели");
    int k=Array.FindIndex(wire,x=>x[0]==f[9])-5;
    Need(k>=0,"Нет кадра UART");
    var frame=wire.Skip(k).Take(6).Select(x=>int.Parse(x[1])).ToArray();
    bool one=s.Encoding=="RAW8";
    Need(frame[0]==5&&frame[1]==s.Sequence&&frame[2]==(one?254:251)&&frame[5]==3&&s.Raw==(one?frame[3]:frame[3]*256+frame[4]),"Неполный ответ");
    for(int j=0;j<5;j++)Need(int.Parse(wire[k+j][2])==255-frame[j],"Подтверждение байта");
    r.Points.Add(i,s);prev=s.Response;
   }
   Need(prev<Convert.ToInt64(meta["native_close_tick"]),"Такт закрытия");
   return r;
  }
 }
 internal sealed class Mark {
  internal string Name,RunId,Role,Kind;
  internal int Epoch,First,End;
  internal long Anchor;
  internal static List<Mark> Load(string path,Run a,Run b){
   string[] lines=Run.Text(path,null).Replace("\r","").TrimEnd('\n').Split('\n');
   Run.Need(lines[0]=="stage,role,run_id,epoch,start_slot,end_exclusive,applied_tick,annotation","Заголовок разметки");
   var marks=new List<Mark>();
   foreach(string l in lines.Skip(1)){
    var f=l.Split(',');
    Run.Need(f.Length==8&&System.Text.RegularExpressions.Regex.IsMatch(f[0],"^[A-Za-z0-9_]{1,24}$"),"Имя стадии");
    var m=new Mark{Name=f[0],Role=f[1],RunId=f[2],Epoch=int.Parse(f[3]),First=int.Parse(f[4]),End=int.Parse(f[5]),Anchor=long.Parse(f[6]),Kind=f[7]};
    var r=m.Role==a.Role?a:b;
    Run.Need(r.Role==m.Role&&r.Id==m.RunId&&m.Epoch==1&&m.First>=0&&m.End>m.First&&m.End<=r.Count&&r.Points[m.First].Applied==m.Anchor,"Чужая или неверная метка");
    Run.Need(m.Kind==(r==a?"APPLIED_INPUT":"REFERENCE_WINDOW"),"Тип стадии");
    Run.Need(!marks.Any(z=>z.RunId==m.RunId&&(z.Name==m.Name||z.First<m.End&&m.First<z.End)),"Повтор или пересечение стадий");
    marks.Add(m);
   }
   return marks;
  }
 }
 internal sealed class Pair {
  internal string Stage,Job,Reason; internal int Offset;
  internal Sample A,B;internal Mark MA,MB;
  internal int? RawDiff;internal decimal? Diff;
  internal string Delta {get{return Diff.HasValue?Diff.Value.ToString("0.######",CultureInfo.InvariantCulture):"";}}
 }
 internal sealed class Comparison {
  internal Run A,B;
  internal readonly List<Pair> Rows=new List<Pair>();
  internal Comparison(Run a,Run b,List<Mark> marks){
   Run.Need(a.Id!=b.Id,"Нужны разные run_id");A=a;B=b;
   var used=new HashSet<Sample>();
   foreach(var stage in marks.GroupBy(x=>x.Name)){
    var l=stage.SingleOrDefault(m=>m.RunId==a.Id);
    var r=stage.SingleOrDefault(m=>m.RunId==b.Id);
    int n=Math.Max(l==null?0:l.End-l.First,r==null?0:r.End-r.First);
    for(int i=0;i<n;i++){
     Sample x=Get(a,l,i),y=Get(b,r,i);
     if(x!=null)used.Add(x);if(y!=null)used.Add(y);
     if(x!=null&&y!=null&&x.Job!=y.Job){
      Add(stage.Key,i,l,r,x,null);Add(stage.Key,i,l,r,null,y);
     }else if(x!=null||y!=null)Add(stage.Key,i,l,r,x,y);
    }
   }
   foreach(var p in a.Points.Values.Concat(b.Points.Values).Where(x=>!used.Contains(x)).OrderBy(x=>x.Slot))
    Add("",-1,null,null,p.Id==a.Id?p:null,p.Id==b.Id?p:null);
  }
  static Sample Get(Run r,Mark m,int offset){
   Sample s;
   if(m==null||m.Role!=r.Role||m.First+offset>=m.End||!r.Points.TryGetValue(m.First+offset,out s))return null;
   return s.Id==m.RunId&&s.Epoch==m.Epoch&&s.Slot==m.First+offset?s:null;
  }
  void Add(string name,int offset,Mark ma,Mark mb,Sample x,Sample y){
   var p=new Pair{A=x,B=y,Stage=name,Job=(x??y).Job,Offset=offset,MA=ma,MB=mb};
   if(!A.SameProfile(B))p.Reason="PROFILE_MISMATCH";
   else if(ma==null||mb==null)p.Reason="UNMARKED";
   else if(x==null||y==null)p.Reason=x==null?"MISSING_A":"MISSING_B";
   else if(x.Unit!=y.Unit||x.Encoding!=y.Encoding)p.Reason="UNIT_MISMATCH";
   else{p.RawDiff=x.Raw-y.Raw;p.Diff=x.Value-y.Value;p.Reason="OK";}
   Rows.Add(p);
  }
  static string Data(Run r,Mark m,Sample s){
   string prefix=String.Join(";",new[]{r.Id,r.Rom,r.Mask,r.Prg,r.Worker,r.Input,r.Source,r.Clock,r.Csv,m==null?"":m.Kind,m==null?"":m.Anchor.ToString()});
   return prefix+";"+(s==null?new string(';',11):String.Join(";",new[]{s.Epoch.ToString(),s.Slot.ToString(),s.Sequence.ToString(),s.Applied.ToString(),s.Request.ToString(),s.Response.ToString(),s.Pedal.ToString(),s.Intake.ToString(),s.Raw.ToString(),s.Encoding,s.Display,s.Unit}));
  }
  internal string Csv(){
   var t=new StringBuilder("stage;relative_slot;job");
   foreach(string side in new[]{"A","B"})foreach(var field in "run_id rom_sha256 mask_sha256 prg_sha256 worker_sha256 input_sha256 source_scope clock csv_sha256 mark_kind stage_tick epoch slot sequence applied_tick request_tick response_tick pedal_pct intake_model_C raw encoding display unit".Split(' '))t.Append(";"+side+"_"+field);
   t.AppendLine(";delta_raw_A_minus_B;delta_A_minus_B;status");
   foreach(var p in Rows)t.AppendLine(String.Join(";",new[]{p.Stage,p.Offset<0?"":p.Offset.ToString(),p.Job,Data(A,p.MA,p.A),Data(B,p.MB,p.B),p.RawDiff.ToString(),p.Delta,p.Reason}));
   return t.ToString();
  }
 }
}

namespace MotronicAB {
 internal static class Plot {
  internal static void Draw(Graphics g,Rectangle box,Font font,List<Pair> data){
   g.Clear(Color.FromArgb(21,34,53));
   var pts=data.Where(p=>p.Offset>=0).ToList();
   if(pts.Count==0||box.Width<100||box.Height<90){
    g.DrawString("Для сравнения выберите явную разметку стадий",font,Brushes.White,14,14);return;
   }
   float zero=box.Height/2f, h=zero-50;
   decimal cap=pts.Max(p=>Math.Abs(p.Diff??0));
   var valid=pts.FirstOrDefault(p=>p.Diff.HasValue);
   g.DrawString(valid==null?"Нет сопоставимых значений":"Δ A − B   ·   "+valid.A.Unit+"     |Δ| max  "+cap.ToString(CultureInfo.InvariantCulture)+"      ×  пропуск",font,Brushes.White,12,5);
   g.DrawLine(Pens.SlateGray,10,zero,box.Width-10,zero);
   var groups=pts.GroupBy(p=>p.Stage).ToArray();
   float dx=(box.Width-24f)/groups.Sum(z=>z.Max(p=>Math.Max(p.MA==null?0:p.MA.End-p.MA.First,p.MB==null?0:p.MB.End-p.MB.First))+3),left=12;
   foreach(var group in groups){
    g.DrawString(group.Key,font,Brushes.LightSteelBlue,left,box.Height-24);
    g.DrawLine(Pens.SlateGray,left,30,left,box.Height-28);
    foreach(var p in group){
     float x=left+(p.Offset+1.5f)*dx;
     if(!p.Diff.HasValue){
      g.DrawLine(Pens.Orange,x-4,zero-4,x+4,zero+4);
      g.DrawLine(Pens.Orange,x-4,zero+4,x+4,zero-4);continue;
     }
     float y=zero-(cap==0?0:(float)(p.Diff.Value/cap)*h);
     var brush=p.Diff<0?Brushes.Salmon:Brushes.Turquoise;
     g.FillRectangle(brush,x-3,Math.Min(y,zero),6,Math.Max(2,Math.Abs(y-zero)));
     g.FillEllipse(brush,x-4,y-4,8,8);
     if(dx>=4)g.DrawString(p.Delta,font,brush,Math.Max(1,Math.Min(box.Width-g.MeasureString(p.Delta,font).Width,x-12)),y<zero?y-19:y+4);
    }
    left+=(group.Max(p=>Math.Max(p.MA==null?0:p.MA.End-p.MA.First,p.MB==null?0:p.MB.End-p.MB.First))+3)*dx;
   }
  }
 }
 public sealed class DiagnosticABView:UserControl {
  readonly Run a,b;
  readonly List<Mark> marks;
  readonly CheckBox align=new CheckBox{Text="Применить стадии",AutoSize=true,Margin=new Padding(10,7,10,0)};
  readonly ComboBox channel=new ComboBox{Width=245,DropDownStyle=ComboBoxStyle.DropDownList};
  readonly ComboBox stage=new ComboBox{Width=130,DropDownStyle=ComboBoxStyle.DropDownList};
  readonly DataGridView grid=new DataGridView{Dock=DockStyle.Fill,ReadOnly=true,AllowUserToAddRows=false,AllowUserToDeleteRows=false,RowHeadersVisible=false,SelectionMode=DataGridViewSelectionMode.FullRowSelect,BackgroundColor=Color.White,BorderStyle=BorderStyle.None};
  readonly Panel chart=new Panel{Dock=DockStyle.Fill};
  readonly Label status=new Label{Dock=DockStyle.Fill,TextAlign=ContentAlignment.MiddleLeft};
  Comparison current;
  List<Pair> shown=new List<Pair>();
  public DiagnosticABView():this(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"samples")){}
  public DiagnosticABView(string folder){
   a=Run.Read(folder,true);b=Run.Read(folder,false);
   marks=Mark.Load(Path.Combine(folder,"stages.csv"),a,b);
   Font=new Font("Segoe UI",10);BackColor=Color.FromArgb(238,243,248);ForeColor=Color.FromArgb(24,46,70);
   AutoScroll=true;
   var layout=new TableLayoutPanel{Dock=DockStyle.Fill,MinimumSize=new Size(970,620),ColumnCount=1,RowCount=7,Padding=new Padding(14)};
   Controls.Add(layout);
   foreach(int height in new[]{38,52,62,44,215,0,34})
    layout.RowStyles.Add(height==0?new RowStyle(SizeType.Percent,100):new RowStyle(SizeType.Absolute,height));
   layout.Controls.Add(new Label{Text="A/B     Диагностика 405     /     Виртуальный архив 1.2",Font=new Font(Font.FontFamily,16,FontStyle.Bold),Dock=DockStyle.Fill},0,0);
   layout.Controls.Add(new Label{Dock=DockStyle.Fill,Text="A    MANUAL     "+a.Id+"      •      "+a.Count+" ответов      •      Педаль  "+a.Pedals+" %\nB    CONTROL   "+b.Id+"      •      "+b.Count+" ответов      •      Педаль  "+b.Pedals+" %"},0,1);
   Func<Run,string> bounds=r=>String.Join("    ",marks.Where(m=>m.RunId==r.Id).Select(m=>m.Name+"  "+m.First+"–"+(m.End-1)));
   layout.Controls.Add(new Label{Dock=DockStyle.Fill,Text="A    Слоты команд модели      "+bounds(a)+"\nB    Окна сравнения                "+bounds(b)+"\nВ CONTROL стадии размечены вручную для сравнения. Педаль оставалась на 0 %."},0,2);
   var bar=new FlowLayoutPanel{Dock=DockStyle.Fill};
   var save=new Button{Text="CSV · все каналы",AutoSize=true};
   bar.Controls.AddRange(new Control[]{channel,stage,align,save});layout.Controls.Add(bar,0,3);
   layout.Controls.Add(chart,0,4);layout.Controls.Add(grid,0,5);layout.Controls.Add(status,0,6);
   foreach(var title in new[]{"Стадия","+ слот","A · такт","RAW A","A · значение","B · такт","RAW B","B · значение","Δ RAW","Δ A − B","Статус"}){
    var col=grid.Columns[grid.Columns.Add(title,title)];
    col.SortMode=DataGridViewColumnSortMode.NotSortable;col.Width=title.Contains("такт")?115:title.Contains("значение")?128:title=="Статус"?165:78;
   }
   grid.AlternatingRowsDefaultCellStyle.BackColor=Color.AliceBlue;
   channel.Items.AddRange(a.Points.Values.OrderBy(p=>p.Slot).Select(p=>p.Job).Distinct().ToArray());
   stage.Items.Add("Все стадии");stage.Items.AddRange(marks.Select(m=>m.Name).Distinct().ToArray());
   channel.SelectedIndex=stage.SelectedIndex=0;
   chart.Paint+=(s,e)=>Plot.Draw(e.Graphics,chart.ClientRectangle,Font,shown);
   chart.Resize+=delegate{chart.Invalidate();};
   align.CheckedChanged+=delegate{RefreshRows();};channel.SelectedIndexChanged+=delegate{RefreshRows();};stage.SelectedIndexChanged+=delegate{RefreshRows();};
   save.Click+=delegate{
    using(var d=new SaveFileDialog{FileName="405_AB.csv",Filter="CSV|*.csv"}){
     if(d.ShowDialog(this)!=DialogResult.OK)return;
     try{File.WriteAllText(d.FileName,ExportCsv(),new UTF8Encoding(true));}
     catch(Exception ex){MessageBox.Show(this,ex.Message,"Ошибка экспорта");}
    }
   };
   RefreshRows();
  }
  public string ExportCsv(){return current.Csv();}
  static string Value(Sample p){return p==null?"—":p.Display+" "+p.Unit;}
  void RefreshRows(){
   stage.Enabled=align.Checked;
   current=new Comparison(a,b,align.Checked?marks:new List<Mark>());
   shown=current.Rows.Where(p=>p.Job==(string)channel.SelectedItem&&(!align.Checked||stage.SelectedIndex==0||p.Stage==(string)stage.SelectedItem)).ToList();
   grid.Rows.Clear();
   foreach(var p in shown){
    var x=p.A;var y=p.B;
    grid.Rows.Add(p.Stage,p.Offset<0?"":p.Offset.ToString(),x==null?"—":x.Response.ToString(),x==null?"—":x.Raw.ToString(),Value(x),y==null?"—":y.Response.ToString(),y==null?"—":y.Raw.ToString(),Value(y),p.RawDiff.ToString(),p.Delta,p.Reason);
   }
   status.Text=(!a.SameProfile(b)?"Разные профили":align.Checked?"Стадия + смещение в слотах + канал":"Без совмещения")+"     •     На экране "+shown.Count+" строк     •     С разницей "+shown.Count(p=>p.Diff.HasValue)+"     •     CSV включает все стадии и каналы";
   chart.Invalidate();
  }
 }
}
