using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Globalization;
using System.Collections.Generic;
using System.Security.Cryptography;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace MotronicArchive {
 internal enum Evidence { Unknown, Record, EndAfterRecords, Interrupted }
 internal sealed class Round {
  internal Evidence State=Evidence.Unknown;
  internal int Count,Ends;
  internal byte[] Last;
  internal Evidence Accept(byte[] b,int seq){
   Last=null;
   if(State==Evidence.Interrupted || b==null || b.Length<4 || b[0]!=b.Length-1 || b[1]!=seq || b[b.Length-1]!=3)
    return State=Evidence.Interrupted;
   if(b.Length==4 && b[2]==9){
    Ends++;
    return State=Count>0?Evidence.EndAfterRecords:Evidence.Unknown;
   }
   if(b.Length!=9 || b[2]!=252 || Ends!=0)return State=Evidence.Interrupted;
   Last=b.Skip(3).Take(5).ToArray();Count++;return State=Evidence.Record;
  }
 }
 internal sealed class Item {
  internal long Tick;
  internal int Line,First,Last,Seq;
  internal byte[] Frame;
  internal string Payload {get{return Archive.Hex(Frame.Skip(3).Take(5));}}
  internal bool Active {get{return (Frame[4]&64)!=0;}}
  internal bool Latched {get{return (Frame[4]&128)!=0;}}
  internal string Where {get{return "snapshot_read.csv : "+Line+"     /     wire.csv : "+First+"–"+Last;}}
 }
 internal sealed class Batch {
  internal Item Code;
  internal readonly List<Item> All=new List<Item>();
  internal Item[] End {get{return All.Skip(4).ToArray();}}
 }
 internal sealed class Archive {
  internal const string JsonFile="Motronic405_DOT51_DTC29_UI_fixture.json";
  internal const string Hash="8c29fe080f2c1240ad9f63a75529df01a0a7e7a9e8bed1f35c56a6ca51582c64";
  internal const string Zip="8683c731ddb2bdc6288a9c9b57294fccc9383a5323c783596ce69661cd291fe3";
  internal const string Folder="coord51/final/b25/";
  internal readonly List<Batch> Batches=new List<Batch>();
  internal string LibraryId;
  internal static string Hex(IEnumerable<byte> data){return String.Join(" ",data.Select(x=>x.ToString("X2")));}
  static void Need(bool ok){if(!ok)throw new InvalidDataException("Архив DOT51 повреждён или не совпадает с профилем B25.");}
  static string Read(string path,string hash){
   Need(new FileInfo(path).Length<64000);
   var b=File.ReadAllBytes(path);
   using(var h=SHA256.Create())Need(BitConverter.ToString(h.ComputeHash(b)).Replace("-","").ToLowerInvariant()==hash);
   return new UTF8Encoding(false,true).GetString(b);
  }
  static string[] Lines(string s){return s.Split(new[]{'\n'},StringSplitOptions.RemoveEmptyEntries);}
  internal static Archive Open(string dir){
   var a=new Archive();
   var json=Read(Path.Combine(dir,JsonFile),Hash);
   var meta=new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(json);
   a.LibraryId=(string)meta["source_library_file_id"];
   Need((string)meta["zip_sha256"]==Zip && !(bool)meta["physical_data"] && !(bool)meta["cleaner_or_writer"]);
   var entries=((System.Collections.IEnumerable)meta["observed_dtc_29"]).Cast<Dictionary<string,object>>().ToArray();
   var snap=Lines(Read(Path.Combine(dir,"snapshot_read.csv"),"6dc15d7e05afa035e801cd7697dcf837f7ac9616e9638b37997d4bdd804917c8"));
   var wire=Lines(Read(Path.Combine(dir,"wire.csv"),"d763dd269d7a7f933a0bdac29ac3599f222997edeed2e0004e1c980b1ada1421"));
   Need(entries.Length==5 && snap.Length==31);
   int pos=18,records=0,ends=0; // header, keywords and identity
   for(int i=0;i<entries.Length;i++){
    var group=new Batch();var state=new Round();var row=entries[i];
    for(int j=0;j<6;j++){
     int q=1+6*i+j;
     var r=snap[q].Trim().Split(';');
     int seq=Convert.ToInt32(r[3],16);
     Need(seq==2*q+1 && r[1]==(j==0?"7":"9"));
     pos+=3; // complement acknowledgements before the archived response
     int length=j<4?9:4;
     var f=new Item{Tick=long.Parse(r[0]),Line=q+1,First=pos+1,Last=pos+length,Seq=seq};
     f.Frame=wire.Skip(pos).Take(length).Select(x=>{
      var b=x.Trim().Split(';');Need(b[7]=="OK"&&b[5]==b[6]);return byte.Parse(b[5]);
     }).ToArray();
     pos+=length;
     var kind=state.Accept(f.Frame,seq);
     Need(kind==(j<4?Evidence.Record:Evidence.EndAfterRecords));
     if(j<4){
      records++;
      Need(state.Last.SequenceEqual(r[4].Split(' ').Select(x=>Convert.ToByte(x,16))));
      if(state.Last[0]==0x29){
       Need(group.Code==null && (int)row["ordinal"]==i+1 && (int)row["archive_cycle"]==f.Tick &&
         (string)row["payload_hex"]==f.Payload && (bool)row["active"]==f.Active && (bool)row["latched"]==f.Latched &&
         (int)row["freeze_cd_raw"]==f.Frame[5] && (int)row["freeze_cb_raw"]==f.Frame[6] && (int)row["fifth_byte_raw"]==f.Frame[7]);
       group.Code=f;
      }
     }else{ends++;Need(r[4]=="");}
     group.All.Add(f);
    }
    Need(group.Code!=null);a.Batches.Add(group);
   }
   Need(pos==wire.Length && records==(int)meta["full_b25_data_records"] && ends==(int)meta["continuation_ack_only_frames"]);
   return a;
  }
  internal string Details(int index){
   var g=Batches[index];var b=new StringBuilder();
   b.AppendLine("DOT51  /  B25 · 7951  /  выдача "+(index+1)+"  /  архив виртуального 405");
   b.AppendLine(JsonFile+"   observed_dtc_29["+index+"]");
   b.AppendLine("SHA-256 JSON   "+Hash);
   b.AppendLine("Motronic_405_DOT51_Native_DTC_Lifecycle.zip   "+Folder);
   b.AppendLine("SHA-256 ZIP    "+Zip);b.AppendLine("Library ID     "+LibraryId);
   b.AppendLine("ROM B25        57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822");
   b.AppendLine("Маска          5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8");
   foreach(var f in g.All)b.AppendLine(f.Tick+"   "+f.Where+"   "+Hex(f.Frame)+"   "+(f.Frame[2]==9?"Конец непустой выдачи":"Архивная запись"));
   return b.ToString();
  }
 }
}
namespace MotronicArchive {
 internal static class HistoryPage {
  internal const int Width=972,Height=632,Top=149,Step=42;
  static readonly Color Ink=Color.FromArgb(22,44,68),Muted=Color.FromArgb(69,92,115),Blue=Color.FromArgb(19,84,165),Teal=Color.FromArgb(0,101,90);
  static void Box(Graphics g,Color color,int x,int y,int w,int h){
   using(var b=new SolidBrush(color))g.FillRectangle(b,x,y,w,h);
  }
  static void Text(Graphics g,string s,int x,int y,int size,Color color,bool bold=false,bool mono=false){
   using(var f=new Font(mono?"Consolas":"Segoe UI",size,bold?FontStyle.Bold:FontStyle.Regular,GraphicsUnit.Pixel))
   using(var b=new SolidBrush(color))g.DrawString(s,f,b,x,y,StringFormat.GenericTypographic);
  }
  internal static void Paint(Graphics g,Archive a,int ix){
   g.TextRenderingHint=System.Drawing.Text.TextRenderingHint.AntiAliasGridFit;
   Box(g,Color.FromArgb(240,245,250),0,0,Width,Height);
   Box(g,Ink,0,0,Width,76);
   Text(g,"История ошибок",24,11,24,Color.White,true);
   Text(g,"DOT51    /    Виртуальный Bosch 405    /    B25 · 7951",25,47,14,Color.FromArgb(192,215,241));
   Text(g,"АРХИВ    •    ТОЛЬКО ЧТЕНИЕ",713,28,14,Color.FromArgb(135,230,207),true);
   Text(g,"Код 0x29",24,86,19,Ink,true);
   Text(g,"5 наблюдений  ·  такты модели  ·  сохранённые условия в RAW",161,90,15,Muted);
   int[] x={24,84,220,343,488,565,641,755};
   string[] title={"№","Такт ответа","Активна","Зафиксирована","CD","CB","5-й байт","Данные HEX"};
   for(int i=0;i<title.Length;i++)Text(g,title[i],x[i],123,14,Muted,true);
   for(int j=0;j<a.Batches.Count;j++){
    var f=a.Batches[j].Code;int y=Top+j*Step;
    Box(g,j==ix?Color.FromArgb(212,232,255):Color.White,16,y,Width-32,Step-2);
    if(j==ix)Box(g,Blue,16,y,4,Step-2);
    var fields=new[]{(j+1).ToString(),f.Tick.ToString(),f.Active?"Да":"Нет",f.Latched?"Да":"Нет",f.Frame[5].ToString(),f.Frame[6].ToString(),f.Frame[7].ToString(),f.Payload};
    for(int k=0;k<x.Length;k++)Text(g,fields[k],x[k],y+10,16,k==2&&f.Active?Color.FromArgb(153,53,19):k==3&&f.Latched?Teal:Ink,k==2||k==3,k==7);
   }
   var batch=a.Batches[ix];var item=batch.Code;
   Box(g,Color.White,16,369,Width-32,126);
   Text(g,"Архивная запись  "+(ix+1)+" / 5",28,381,17,Blue,true);
   Text(g,"Статус 0x"+item.Frame[4].ToString("X2")+"     ·     SEQ 0x"+item.Seq.ToString("X2")+"     ·     такт "+item.Tick,320,383,15,Ink);
   Text(g,"Ответ FC     "+Archive.Hex(item.Frame),29,412,16,Ink,true,true);
   Text(g,"DOT51  /  "+Archive.Folder+"     "+item.Where,29,441,14,Muted);
   Text(g,"JSON   observed_dtc_29["+ix+"]     ·     значения CD, CB и пятого байта показаны без пересчёта",29,466,14,Muted);
   Box(g,Color.FromArgb(221,241,237),16,505,Width-32,66);
   Text(g,"Конец непустой выдачи",28,514,16,Teal,true);
   Text(g,"4 записи, затем 2 подтверждения без данных ошибки",317,515,15,Teal);
   Text(g,String.Join("      /      ",batch.End.Select(z=>"Такт "+z.Tick+"   "+Archive.Hex(z.Frame))),29,542,15,Ink,false,true);
   Text(g,"Пустой журнал не подтверждён",25,588,16,Ink,true);
   Text(g,"По ответу 09 после записей нельзя судить об отсутствии ошибок.",331,589,15,Muted);
  }
 }
 public sealed class Dot51History : UserControl {
  readonly Archive source;
  readonly Panel surface;
  readonly Button previous,next;
  int selected;
  sealed class Sheet:Panel {internal Sheet(){DoubleBuffered=true;}}
  public Dot51History():this(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"data","DOT51")){}
  public Dot51History(string folder){
   Dock=DockStyle.Fill;BackColor=Color.FromArgb(240,245,250);
   try{source=Archive.Open(folder);}
   catch(Exception e){
    Controls.Add(new Label{Dock=DockStyle.Fill,Padding=new Padding(24),ForeColor=Color.Maroon,Text="История недоступна. Источник не подтверждён.\r\n"+e.Message});
    return;
   }
   var layout=new TableLayoutPanel{Dock=DockStyle.Fill,RowCount=2,ColumnCount=1,Margin=Padding.Empty};
   layout.RowStyles.Add(new RowStyle(SizeType.Percent,100));layout.RowStyles.Add(new RowStyle(SizeType.Absolute,48));
   var scroll=new Panel{Dock=DockStyle.Fill,AutoScroll=true,Margin=Padding.Empty};
   surface=new Sheet{Width=HistoryPage.Width,Height=HistoryPage.Height};
   scroll.Controls.Add(surface);layout.Controls.Add(scroll,0,0);
   scroll.Resize+=(s,e)=>surface.Left=Math.Max(0,(scroll.ClientSize.Width-surface.Width)/2);
   surface.Paint+=(s,e)=>HistoryPage.Paint(e.Graphics,source,selected);
   surface.MouseDown+=(s,e)=>{
    if(e.Y>=HistoryPage.Top&&e.Y<HistoryPage.Top+5*HistoryPage.Step)Choose((e.Y-HistoryPage.Top)/HistoryPage.Step);
   };
   var bar=new FlowLayoutPanel{Dock=DockStyle.Fill,Padding=new Padding(12,3,0,0),WrapContents=false};
   previous=ActionButton("← Назад",105,()=>Choose(selected-1));
   next=ActionButton("Вперёд →",105,()=>Choose(selected+1));
   bar.Controls.AddRange(new Control[]{previous,next,ActionButton("Происхождение кадров…",230,ShowOrigin)});
   layout.Controls.Add(bar,0,1);Controls.Add(layout);Choose(0);
  }
  static Button ActionButton(string text,int width,Action a){
   var b=new Button{Text=text,Width=width,Height=32,FlatStyle=FlatStyle.System};
   b.Click+=(s,e)=>a();return b;
  }
  void Choose(int n){
   selected=Math.Max(0,Math.Min(4,n));previous.Enabled=selected>0;next.Enabled=selected<4;surface.Invalidate();
  }
  void ShowOrigin(){
   using(var f=new Form{Text="Происхождение кадров · DOT51",StartPosition=FormStartPosition.CenterParent,ClientSize=new Size(1060,430)}){
    var box=new TextBox{ReadOnly=true,Multiline=true,WordWrap=false,ScrollBars=ScrollBars.Both,Dock=DockStyle.Fill,Font=new Font(FontFamily.GenericMonospace,10),BackColor=Color.White,Text=source.Details(selected)};
    f.Controls.Add(box);box.Select(0,0);f.ShowDialog(this);
   }
  }
  public static void OpenWindow(Form owner){
   var f=new Form{Text="История ошибок · DOT51",StartPosition=FormStartPosition.CenterParent,ClientSize=new Size(992,696),MinimumSize=new Size(610,440),AutoScaleMode=AutoScaleMode.None,Font=new Font("Segoe UI",9f)};
   f.Controls.Add(new Dot51History());f.Show(owner);
  }
 }
}
