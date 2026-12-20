// Motronic Studio. Offline comparison of two immutable snapshots. C# 5 / .NET Framework.
using System;
using System.IO;
using System.Linq;
using System.Drawing;
using System.Text;
using System.Collections.Generic;
using System.Security.Cryptography;
using System.Windows.Forms;

namespace MotronicNative {
 public sealed class RomDifference {
  public string Address,Kind,Field,LeftRaw,RightRaw;
  public int Index,Rows,Columns,Body,End,Slot;
  public bool Map,SameBody;
  public bool? SameAxes,SameSlot;
  public int? CellChanges;
  public bool Changed {get{return !SameBody||SameAxes==false||SameSlot==false;}}
  public string State {get{
   if(!Changed)return "Совпадает";
   if(!Map)return "Значение";
   var s=new List<string>();if(SameAxes==false)s.Add("Оси");if(!SameBody)s.Add("Данные");if(SameSlot==false)s.Add("Указатель");
   return String.Join(" + ",s);
  }}
  public string DeltaText {get{return !Map?"—":CellChanges.HasValue?CellChanges.ToString():"Не сравнивать";}}
 }
 public sealed class RomComparison {
  // Source geometry: Studio Native 1.3.1 catalog.json SHA-256 15c46538f3a0f9ddac892ad341e17bf49ec5a4355d49c46788faaa8ea9e76e41.
  // Scalar storage: stock-scalars.json SHA-256 19b5805252ebe3491e7d6e89827d3aba4b2b7dc68b78307f3c177fb913a2749c.
  // Allowlist: B25_ROM_Compare_QA_v1.json. No embedded expected comparison results.
  static readonly Dictionary<string,string> Profiles=new Dictionary<string,string>{
   {"57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822","B25"},
   {"e211d46693c03002f74ff6abf4e817d5052e3d758e60141bd312881912644c44","B20"},
   {"7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35","CFAF"},
   {"fab4965ede3be8028f94838d48d96c44d546641b4fd0d97e0a05609f36f33a38","P951_32"},
   {"ea5d14971f8326f72561d24806ce66854095454e7f301b36fb4aae7e3331b9d2","FAST"},
   {"64f0c0b340ff19ec6d5b01d2682ffe4352328645f54487a9cfa07299eea66802","UDK_2400"},
   {"49c34962977f11c71847304665268c4fc8beee913a15b40f64f107321dd01c52","UDK_14400"},
   {"c8008ba468a6c365d914183d7013f04ea240faf5e13103da68ddac272351d58c","STAND_2400"},
   {"755d9b7b5962e2db579f3b3387b2bdda245bc16e13659e3718b23a638112d0aa","OLD_7951"},
   {"c05d962f9d6848a089c8ebc38ed2948d7f9b7aa78324137aab9ad090b7f8f4dc","PERSONAL_7951"},
  };
  // header,first cell,exclusive end,pointer slot,rows,columns (CPU addresses)
  static readonly int[,] Maps={
   {0xEEFC,0xEF0D,0xEF1C,0xF8D0,15,1},
   {0xEF1C,0xEF21,0xEF24,0xF8D2,3,1},
   {0xEF24,0xEF2A,0xEF2E,0xF8D4,4,1},
   {0xEF2E,0xEF32,0xEF34,0xF8D6,2,1},
   {0xEF34,0xEF3E,0xEF46,0xF8D8,8,1},
   {0xEF46,0xEF50,0xEF58,0xF8DA,8,1},
   {0xEF58,0xEF5D,0xEF60,0xF8DC,3,1},
   {0xEF60,0xEF66,0xEF6A,0xF8DE,4,1},
   {0xEF6A,0xEF71,0xEF76,0xF8E0,5,1},
   {0xEF76,0xEF84,0xEF9C,0xF8E2,4,6},
   {0xEF9C,0xEFA4,0xEFAA,0xF8E4,6,1},
   {0xEFAA,0xEFB2,0xEFB8,0xF8E6,6,1},
   {0xEFB8,0xEFC4,0xEFD4,0xF8E8,4,4},
   {0xEFD4,0xEFE5,0xF00D,0xF8EA,8,5},
   {0xF00D,0xF015,0xF01B,0xF8EC,6,1},
   {0xF01B,0xF022,0xF027,0xF8EE,5,1},
   {0xF027,0xF033,0xF043,0xF8F0,4,4},
   {0xF043,0xF053,0xF077,0xF8F2,6,6},
   {0xF077,0xF07F,0xF085,0xF8F4,6,1},
   {0xF085,0xF08B,0xF08F,0xF8F6,4,1},
   {0xF08F,0xF095,0xF099,0xF8F8,4,1},
   {0xF099,0xF0A1,0xF0A7,0xF8FA,6,1},
   {0xF0A7,0xF0AD,0xF0B1,0xF8FC,4,1},
   {0xF0B1,0xF0B7,0xF0BB,0xF8FE,4,1},
   {0xF0BB,0xF0C8,0xF0DA,0xF900,6,3},
   {0xF0DA,0xF0EC,0xF0FC,0xF902,16,1},
   {0xF0FC,0xF11C,0xF1DC,0xF904,16,12},
   {0xF1DC,0xF1E2,0xF1E6,0xF906,4,1},
   {0xF1E6,0xF1EB,0xF1EE,0xF908,3,1},
   {0xF1EE,0xF1F3,0xF1F6,0xF90A,3,1},
   {0xF1F6,0xF1FC,0xF200,0xF90C,4,1},
   {0xF200,0xF206,0xF20A,0xF90E,4,1},
   {0xF20A,0xF21B,0xF245,0xF910,6,7},
   {0xF245,0xF251,0xF261,0xF912,4,4},
   {0xF261,0xF268,0xF26D,0xF914,5,1},
   {0xF26D,0xF279,0xF289,0xF916,4,4},
   {0xF289,0xF28F,0xF293,0xF918,4,1},
   {0xF293,0xF29F,0xF2AF,0xF91A,4,4},
   {0xF2AF,0xF2BB,0xF2CB,0xF91C,4,4},
   {0xF2CB,0xF2D1,0xF2D5,0xF91E,4,1},
   {0xF2D5,0xF2DB,0xF2DF,0xF920,4,1},
   {0xF2DF,0xF2E5,0xF2E9,0xF922,4,1},
   {0xF2E9,0xF2EF,0xF2F3,0xF924,4,1},
   {0xF2F3,0xF2F9,0xF2FD,0xF926,4,1},
   {0xF2FD,0xF303,0xF307,0xF928,4,1},
   {0xF307,0xF30D,0xF311,0xF92A,4,1},
   {0xF311,0xF316,0xF319,0xF92C,3,1},
   {0xF319,0xF31E,0xF321,0xF92E,3,1},
   {0xF321,0xF327,0xF32B,0xF930,4,1},
   {0xF32B,0xF332,0xF337,0xF932,5,1},
   {0xF337,0xF33F,0xF345,0xF934,6,1},
   {0xF345,0xF34C,0xF351,0xF936,5,1},
   {0xF351,0xF357,0xF35B,0xF938,4,1},
   {0xF35B,0xF36B,0xF38F,0xF93A,6,6},
   {0xF38F,0xF399,0xF3A1,0xF93C,8,1},
   {0xF3A1,0xF3A7,0xF3AB,0xF93E,4,1},
   {0xF3AB,0xF3C5,0xF425,0xF940,16,6},
   {0xF425,0xF445,0xF505,0xF942,16,12},
   {0xF505,0xF510,0xF51C,0xF944,3,4},
   {0xF51C,0xF531,0xF56D,0xF946,12,5},
   {0xF56D,0xF57F,0xF58F,0xF948,16,1},
   {0xF58F,0xF5A6,0xF5FA,0xF94A,12,7},
   {0xF5FA,0xF602,0xF608,0xF94C,6,1},
   {0xF608,0xF618,0xF63C,0xF94E,6,6},
   {0xF63C,0xF644,0xF64A,0xF950,6,1},
   {0xF64A,0xF652,0xF658,0xF952,6,1},
   {0xF658,0xF65E,0xF662,0xF954,4,1},
   {0xF662,0xF669,0xF66E,0xF956,5,1},
   {0xF66E,0xF675,0xF67A,0xF958,5,1},
   {0xF67A,0xF68A,0xF6AE,0xF95A,6,6},
   {0xF6AE,0xF6BC,0xF6D4,0xF95C,4,6},
   {0xF6D4,0xF6E2,0xF6FA,0xF95E,4,6},
   {0xF6FA,0xF708,0xF720,0xF960,4,6},
   {0xF720,0xF728,0xF72E,0xF962,6,1},
   {0xF72E,0xF734,0xF738,0xF964,4,1},
   {0xF738,0xF73E,0xF742,0xF966,4,1},
   {0xF742,0xF748,0xF74C,0xF968,4,1},
   {0xF74C,0xF752,0xF756,0xF96A,4,1},
   {0xF756,0xF766,0xF78A,0xF96C,6,6},
   {0xF78A,0xF798,0xF7B0,0xF96E,4,6},
   {0xF7B0,0xF7B6,0xF7BA,0xF970,4,1},
   {0xF7BA,0xF7C0,0xF7C4,0xF972,4,1},
   {0xF7C4,0xF7CA,0xF7CE,0xF974,4,1},
   {0xF7CE,0xF7D6,0xF7DC,0xF976,6,1},
   {0xF7DC,0xF7E8,0xF7F2,0xF978,10,1},
   {0xF7F2,0xF7F8,0xF7FC,0xF97A,4,1},
   {0xF7FC,0xF802,0xF806,0xF97C,4,1},
   {0xF806,0xF80C,0xF810,0xF97E,4,1},
   {0xF810,0xF816,0xF81A,0xF980,4,1},
   {0xF81A,0xF820,0xF824,0xF982,4,1},
   {0xF824,0xF82A,0xF82E,0xF984,4,1},
   {0xF82E,0xF834,0xF838,0xF986,4,1},
   {0xF838,0xF84C,0xF88C,0xF988,8,8},
   {0xF88C,0xF894,0xF89A,0xF98A,6,1},
   {0xF89A,0xF8A0,0xF8A4,0xF98C,4,1},
   {0xF8A4,0xF8AA,0xF8AE,0xF98E,4,1},
   {0xF8AE,0xF8B4,0xF8B8,0xF990,4,1},
   {0xF8B8,0xF8BF,0xF8C4,0xF992,5,1},
   {0xF8C4,0xF8CA,0xF8CE,0xF994,4,1},
  };
  // CPU address, byte width. Interpretation of roles does not transfer between profiles.
  static readonly int[,] Scalars={
   {0xEA16,2},
   {0xEA18,2},
   {0xEA1A,2},
   {0xEA1C,2},
   {0xEA1E,2},
   {0xEA20,2},
   {0xEA22,2},
   {0xEA24,2},
   {0xEA26,2},
   {0xEA28,2},
   {0xEA2A,2},
   {0xEA49,1},
   {0xEA4A,1},
   {0xEA4B,1},
   {0xEA4C,1},
   {0xEA62,1},
   {0xEA6B,1},
   {0xEABF,1},
   {0xEAC0,1},
   {0xEAC1,1},
   {0xEAC2,1},
   {0xEAC3,1},
   {0xEAC4,1},
   {0xEAC5,1},
   {0xEAC6,1},
   {0xEAC7,1},
   {0xEAC8,1},
   {0xEAC9,1},
   {0xEACA,1},
   {0xEACB,1},
   {0xEACC,1},
   {0xEACD,1},
   {0xEACE,1},
   {0xEACF,1},
   {0xEAD0,1},
   {0xEAD1,1},
   {0xEAD2,1},
   {0xEAD3,1},
   {0xEAD4,1},
   {0xEAD5,1},
   {0xEAD8,1},
   {0xEBB4,2},
   {0xEBB6,2},
   {0xEBB8,2},
   {0xEBBA,2},
   {0xEBBC,2},
   {0xEBC0,2},
   {0xEBC2,2},
   {0xEBC4,2},
   {0xEBD4,1},
   {0xEBD5,1},
  };
  public string LeftName,RightName,LeftSha,RightSha,LeftProfile,RightProfile;
  public int LeftSize,RightSize,ByteChanges;
  public bool SameRom {get{return ByteChanges==0;}}
  public bool Known {get{return LeftProfile!=null&&RightProfile!=null;}}
  readonly List<RomDifference> items=new List<RomDifference>();
  public IList<RomDifference> Items {get{return items.AsReadOnly();}}
  RomComparison(){}
  public static string Hash(byte[] b){using(var h=SHA256.Create())return BitConverter.ToString(h.ComputeHash(b)).Replace("-","").ToLowerInvariant();}
  static string Name(string sha){string s;return Profiles.TryGetValue(sha,out s)?s:null;}
  static bool Equal(byte[] a,byte[] b,int start,int end){
   for(int j=start-0x8000;j<end-0x8000;j++)if(a[j]!=b[j])return false;
   return true;
  }
  static string Raw(byte[] a,int address,int width){int k=address-0x8000;return "0x"+(a[k]+(width==2?256*a[k+1]:0)).ToString(width==2?"X4":"X2");}
  public static RomComparison Compare(string nameA,byte[] left,string nameB,byte[] right){
   if(left==null||right==null)throw new ArgumentNullException("BIN");
   byte[] a=(byte[])left.Clone(),b=(byte[])right.Clone();
   var c=new RomComparison{LeftName=nameA??"A",RightName=nameB??"B",LeftSha=Hash(a),RightSha=Hash(b),LeftSize=a.Length,RightSize=b.Length,ByteChanges=Math.Abs(a.Length-b.Length)};
   for(int j=0;j<Math.Min(a.Length,b.Length);j++)if(a[j]!=b[j])c.ByteChanges++;
   c.LeftProfile=Name(c.LeftSha);c.RightProfile=Name(c.RightSha);
   if(!c.Known)return c;
   for(int i=0;i<Maps.GetLength(0);i++){
    int h=Maps[i,0],p=Maps[i,1],end=Maps[i,2],slot=Maps[i,3],r=Maps[i,4],col=Maps[i,5];
    bool axes=Equal(a,b,h,p),pointer=Equal(a,b,slot,slot+2);
    var m=new RomDifference{Index=i+1,Map=true,Address=h.ToString("X4"),Field=r+" × "+col,Body=p,End=end,Slot=slot,Rows=r,Columns=col,
     Kind="Карта",SameAxes=axes,SameSlot=pointer,SameBody=Equal(a,b,p,end)};
    if(axes&&pointer){
     int count=0;
     for(int j=p-32768;j<end-32768;j++)if(a[j]!=b[j])count++;
     m.CellChanges=count;
    }
    c.items.Add(m);
   }
   for(int i=0;i<Scalars.GetLength(0);i++){
    int p=Scalars[i,0],w=Scalars[i,1];
    c.items.Add(new RomDifference{Index=i+1,Address=p.ToString("X4"),Kind="Константа",Field=w==2?"RAW16 LE":"RAW8",Body=p,End=p+w,
      SameBody=Equal(a,b,p,p+w),LeftRaw=Raw(a,p,w),RightRaw=Raw(b,p,w)});
   }
   return c;
  }
  public enum Scope {All,MapsOnly,ScalarsOnly,Axes,Contents}
  public RomDifference[] Filter(string query,bool changesOnly,Scope mode){
   string s=(query??"").Trim();
   if(s.StartsWith("0x",StringComparison.OrdinalIgnoreCase))s=s.Substring(2);
   return items.Where(m=>(!changesOnly||m.Changed)&&
    (mode==Scope.All||(mode==Scope.MapsOnly&&m.Map)||(mode==Scope.ScalarsOnly&&!m.Map)||(mode==Scope.Axes&&m.SameAxes==false)||(mode==Scope.Contents&&m.Map&&!m.SameBody))&&
    String.Join(" ",new[]{m.Address,m.Kind,m.Field,m.State,m.LeftRaw,m.RightRaw}).IndexOf(s,StringComparison.OrdinalIgnoreCase)>=0).ToArray();
  }
  static string Flag(bool? b){return !b.HasValue?"":b.Value?"1":"0";}
  static string SafeName(string s){
   s=s.Replace("\r"," ").Replace("\n"," ").Replace("\t"," ");
   if(s.TrimStart().Length>0&&"=+-@".IndexOf(s.TrimStart()[0])>=0)s="'"+s;
   return "\""+s.Replace("\"","\"\"")+"\"";
  }
  public string Csv(string query,bool changesOnly,Scope mode){
   var t=new StringBuilder();
   string header="left_file;right_file;left_sha256;right_sha256;left_profile;right_profile;left_size;right_size;same_full_rom;changed_bytes";
   string prefix=String.Join(";",new[]{SafeName(LeftName),SafeName(RightName),LeftSha,RightSha,LeftProfile??"UNKNOWN",RightProfile??"UNKNOWN",LeftSize.ToString(),RightSize.ToString(),Flag(SameRom),ByteChanges.ToString()});
   if(!Known)return header+"\r\n"+prefix+"\r\n";
   t.Append(header+";kind;index;cpu_hex;format;same_header_and_axes;same_body;same_directory_slot;changed_cells;left_raw;right_raw;changed\r\n");
   var rows=Filter(query,changesOnly,mode);
   if(rows.Length==0)t.Append(prefix+";SUMMARY;;;;;;;;;;\r\n");
   foreach(var r in rows)t.Append(prefix+";"+String.Join(";",new[]{r.Map?"MAP":"SCALAR",r.Index.ToString(),"0x"+r.Address,r.Field,Flag(r.SameAxes),Flag(r.SameBody),Flag(r.SameSlot),r.CellChanges.ToString(),r.LeftRaw,r.RightRaw,Flag(r.Changed)})+"\r\n");
   return t.ToString();
  }
  public void SaveCsv(string path,string query,bool changesOnly,Scope mode){
   using(var f=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None))
   using(var w=new StreamWriter(f,new UTF8Encoding(true)))w.Write(Csv(query,changesOnly,mode));
  }
 }

 public sealed class RomCompareView:UserControl {
  readonly DataGridView grid=new DataGridView();
  readonly CheckBox changes=new CheckBox{Text="Только изменения",AutoSize=true,Checked=true,Margin=new Padding(8,8,4,0)};
  readonly ComboBox mode=new ComboBox{Width=178,DropDownStyle=ComboBoxStyle.DropDownList};
  readonly TextBox filter=new TextBox{Width=165,Margin=new Padding(3,5,3,0)};
  readonly Label[] names={LabelFor("A"),LabelFor("B")};
  readonly Label status=LabelFor("Откройте два файла для сравнения"),detail=LabelFor("Исходные файлы доступны только для чтения.");
  readonly Button export;
  readonly byte[][] data=new byte[2][];
  readonly string[] paths=new string[2];
  RomComparison result;
  static readonly Color Navy=Color.FromArgb(22,45,71);
  static Label LabelFor(string s){return new Label{Text=s,Dock=DockStyle.Fill,AutoEllipsis=true,TextAlign=ContentAlignment.MiddleLeft,Padding=new Padding(9,0,5,0)};}
  static Button Btn(string name,Action act){
   var b=new Button{Text=name,Width=134,Height=30,Margin=new Padding(3,1,3,1)};
   b.Click+=(o,e)=>{try{act();}catch(Exception x){MessageBox.Show(b,x.Message,"Сводка различий BIN",MessageBoxButtons.OK,MessageBoxIcon.Warning);}};return b;
  }
  public RomCompareView(){
   Dock=DockStyle.Fill;Font=new Font("Segoe UI",9);BackColor=Color.FromArgb(240,244,249);ForeColor=Navy;
   var panel=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=1,RowCount=8,Padding=new Padding(8)};
   foreach(int n in new[]{44,36,36,40,41,0,40,30})panel.RowStyles.Add(new RowStyle(n==0?SizeType.Percent:SizeType.Absolute,n==0?100:n));
   var title=LabelFor("Сводка различий BIN     /     Bosch 405");title.BackColor=Navy;title.ForeColor=Color.White;title.Font=new Font("Segoe UI",13,FontStyle.Bold);
   panel.Controls.Add(title,0,0);
   for(int j=0;j<2;j++){
    int i=j;var row=new TableLayoutPanel{Dock=DockStyle.Fill,Margin=Padding.Empty,ColumnCount=2,RowCount=1};
    row.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,145));row.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
    row.Controls.Add(Btn(i==0?"A   Открыть…":"B   Открыть…",()=>Choose(i)),0,0);
    row.Controls.Add(names[i],1,0);panel.Controls.Add(row,0,1+i);
   }
   status.BackColor=Color.White;status.Font=new Font(Font,FontStyle.Bold);panel.Controls.Add(status,0,3);
   var nav=new FlowLayoutPanel{Dock=DockStyle.Fill,WrapContents=false,AutoScroll=true};
   mode.Items.AddRange(new object[]{"Все поля","Карты","Константы","Различаются оси","Различаются данные"});mode.SelectedIndex=0;
   mode.SelectedIndexChanged+=(o,e)=>RefreshRows();filter.TextChanged+=(o,e)=>RefreshRows();changes.CheckedChanged+=(o,e)=>RefreshRows();
   export=Btn("Экспорт CSV…",Save);export.Enabled=false;
   nav.Controls.AddRange(new Control[]{mode,changes,new Label{Text="Поиск",AutoSize=true,Margin=new Padding(14,8,2,0)},filter,export});
   panel.Controls.Add(nav,0,4);
   grid.Dock=DockStyle.Fill;grid.RowHeadersVisible=false;grid.AllowUserToAddRows=false;grid.AllowUserToDeleteRows=false;grid.ReadOnly=true;
   grid.BackgroundColor=Color.White;grid.BorderStyle=BorderStyle.None;grid.SelectionMode=DataGridViewSelectionMode.FullRowSelect;grid.MultiSelect=false;
   grid.GridColor=Color.FromArgb(219,228,238);grid.RowTemplate.Height=27;grid.ColumnHeadersHeight=38;
   grid.DefaultCellStyle.SelectionBackColor=Color.FromArgb(209,231,255);grid.DefaultCellStyle.SelectionForeColor=Navy;
   grid.AlternatingRowsDefaultCellStyle.BackColor=Color.FromArgb(245,249,253);
   string[] cols={"Тип","CPU","Размер","Оси¹","Данные","Указатель","Δ ячеек","A · RAW","B · RAW","Результат"};
   int[] widths={100,65,87,83,83,94,121,82,82,145};
   for(int i=0;i<cols.Length;i++){var c=grid.Columns[grid.Columns.Add("c"+i,cols[i])];c.Width=widths[i];c.SortMode=DataGridViewColumnSortMode.NotSortable;}
   panel.Controls.Add(grid,0,5);panel.Controls.Add(detail,0,6);
   panel.Controls.Add(LabelFor("¹ Заголовок и оси сравниваются вместе. Данные — байты тела. Δ ячеек доступна при одинаковых осях и указателе."),0,7);
   Controls.Add(panel);RefreshRows();
  }
  void Choose(int i){
   using(var d=new OpenFileDialog{Filter="Банки (*.bin, *.dat)|*.bin;*.dat|Все файлы|*.*"}){
    if(d.ShowDialog(this)!=DialogResult.OK)return;
    if(new FileInfo(d.FileName).Length>67108864)throw new IOException("Файл больше 64 МиБ.");
    var b=File.ReadAllBytes(d.FileName);paths[i]=d.FileName;data[i]=b;Rebuild();
   }
  }
  public void SetFiles(string nameA,byte[] a,string nameB,byte[] b){
   if(a==null||b==null)throw new ArgumentNullException("BIN");
   data[0]=(byte[])a.Clone();data[1]=(byte[])b.Clone();paths[0]=nameA??"A";paths[1]=nameB??"B";Rebuild();
  }
  void Rebuild(){
   result=data[0]==null||data[1]==null?null:RomComparison.Compare(paths[0],data[0],paths[1],data[1]);
   for(int i=0;i<2;i++)if(data[i]!=null){
    string profile=result==null?"":(i==0?result.LeftProfile:result.RightProfile)??"Неизвестный BIN";
    names[i].Text=profile+"    "+Path.GetFileName(paths[i])+"    ·    "+data[i].Length+" Б    ·    SHA-256  "+RomComparison.Hash(data[i]);
   }
   RefreshRows();
  }
  RomComparison.Scope Mode{get{return (RomComparison.Scope)mode.SelectedIndex;}}
  static string Yes(bool? x){return x.HasValue?(x.Value?"Равны":"Разные"):"—";}
  void RefreshRows(){
   grid.Rows.Clear();export.Enabled=result!=null;
   bool known=result!=null&&result.Known;
   mode.Enabled=filter.Enabled=changes.Enabled=known;grid.Visible=known;
   if(result==null)return;
   string rom=(result.SameRom?"ROM идентичны":"ROM различаются")+"   ·   различий по байтам: "+result.ByteChanges;
   if(!known){status.Text=rom+"   ·   Неизвестный профиль. Только побайтовый итог.";detail.Text="Разметка карт и констант отключена.";return;}
   var items=result.Items;
   status.Text=rom+"    |    Изменены карты "+items.Count(x=>x.Map&&x.Changed)+"/99    ·    оси "+items.Count(x=>x.SameAxes==false)+"    ·    данные "+items.Count(x=>x.Map&&!x.SameBody)+"    |    Константы "+items.Count(x=>!x.Map&&x.Changed)+"/51";
   var rows=result.Filter(filter.Text,changes.Checked,Mode);
   foreach(var x in rows){
    int n=grid.Rows.Add(x.Kind,x.Address,x.Field,Yes(x.SameAxes),Yes(x.SameBody),Yes(x.SameSlot),x.DeltaText,x.LeftRaw??"—",x.RightRaw??"—",x.State);
    if(x.SameAxes==false)grid.Rows[n].Cells[3].Style.ForeColor=Color.SaddleBrown;
   }
   detail.Text="Строк в выборке: "+rows.Length+" из 150    ·    CSV учитывает фильтр. Для поиска совпадающих карт снимите отметку «Только изменения».";
  }
  void Save(){
   using(var d=new SaveFileDialog{Filter="CSV (*.csv)|*.csv",FileName="ROM_compare.csv",OverwritePrompt=false}){
    if(d.ShowDialog(this)==DialogResult.OK)result.SaveCsv(d.FileName,filter.Text,changes.Checked,Mode);
   }
  }
 }
}
