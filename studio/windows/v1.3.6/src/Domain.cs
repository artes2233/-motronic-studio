using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

namespace MotronicNative {
internal static class Data {
 public static readonly CultureInfo Invariant=CultureInfo.InvariantCulture;
 public static readonly UTF8Encoding Utf8=new UTF8Encoding(false,true);
 public const string B25="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822";
 public const string B20="e211d46693c03002f74ff6abf4e817d5052e3d758e60141bd312881912644c44";
 public const string Cfaf="7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35";
 public const string Mask="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8";
 public const int OfflineBinMaxBytes=4*1024*1024;
 public const string Prg="e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b";
 public static JavaScriptSerializer Json() { return new JavaScriptSerializer{MaxJsonLength=1000000,RecursionLimit=32}; }
 public static byte[] Bounded(string path,int cap) {
  using(var s=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete)) {
   var length=s.Length; Need(length>=0&&length<=cap,"Размер файла вне допустимого диапазона");
   var b=new byte[(int)length]; int start=0;
   while(start<b.Length){int count=s.Read(b,start,b.Length-start);if(count==0)throw new IOException("Файл изменился при чтении");start+=count;}return b;
  }
 }
 public static byte[] ReadOfflineBin(string path) {
  using(var s=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read)) {
   long size=s.Length;
   Need(size>0&&size<=OfflineBinMaxBytes,"Для офлайн-просмотра нужен непустой BIN не более 4 МиБ");
   var b=new byte[(int)size];
   for(int at=0;at<b.Length;){int count=s.Read(b,at,b.Length-at);if(count==0)throw new IOException("BIN изменился при чтении");at+=count;}
   if(s.Length!=size||s.ReadByte()!=-1)throw new IOException("BIN изменился при чтении");
   return b;
  }
 }
 public static string Sha(byte[] b){using(var h=SHA256.Create())return BitConverter.ToString(h.ComputeHash(b)).Replace("-","").ToLowerInvariant();}
 public static Dictionary<string,object> Obj(object obj) { var d=obj as Dictionary<string,object>; Need(d!=null,"Ожидается объект JSON"); return d; }
 public static object[] Arr(object obj) { var a=obj as object[]; Need(a!=null,"Ожидается массив JSON"); return a; }
 public static string Str(Dictionary<string,object>d,string k) {object v;Need(d.TryGetValue(k,out v)&&v is string,"Неверное текстовое поле: "+k);return (string)v;}
 public static long Long(Dictionary<string,object>d,string k) {object v;Need(d.TryGetValue(k,out v)&&(v is int||v is long),"Неверное целое поле: "+k);return Convert.ToInt64(v,Invariant);}
 public static bool Bool(Dictionary<string,object>d,string k) {object v;Need(d.TryGetValue(k,out v)&&v is bool,"Неверное логическое поле: "+k);return (bool)v;}
 public static int Int(object v) {Need(v is int,"Ожидается целое"); return (int)v;}
 public static int Hex(string value) {int n;Need(Int32.TryParse(value,NumberStyles.AllowHexSpecifier,Invariant,out n),"Неверный шестнадцатеричный адрес");return n;}
 public static void Need(bool valid,string reason){if(!valid)throw new InvalidDataException(reason);}
 public static bool ShaText(string s){return Regex.IsMatch(s??"","\\A[0-9a-f]{64}\\z",RegexOptions.CultureInvariant);}
 public static string Format(long n) {return n.ToString("0",Invariant);}
}
internal sealed class Axis {
 public readonly string Tag; public readonly int[] Points;
 public Axis(string tag,int[] points){Tag=tag;Points=points;}
}
internal sealed class Map {
 public readonly string Address,Name,BodyHash,Reason,Refs,Category;
 public readonly int Index,Offset,Rows,Cols;
 public readonly int[] Expected; public readonly Axis X,Y;
 public readonly bool Synthetic;
 public Map(int index,string address,int offset,int[] cells,Axis x,Axis y,string hash,string name,string category,string reason,string refs,bool synthetic){
  Index=index;Address=address;Name=name;Offset=offset;Expected=cells;X=x;Y=y;Cols=x.Points.Length;Rows=y==null?1:y.Points.Length;BodyHash=hash;Category=category;Reason=reason;Refs=refs;Synthetic=synthetic;
 }
 public string Dims{get{return Cols.ToString()+"×"+Rows.ToString();}}
 public string Caption {get{return Name+"  ["+Address+"; "+Dims+"]";}}
}
internal sealed class Scalar {
 public string Address,Name,Role,Refs,Unit;public int Offset,Width,Expected; public bool Named; public string Group;
 public int Value(byte[] b){return Width==1?b[Offset]:b[Offset]|(b[Offset+1]<<8);}
}
internal sealed class Stock {
 public readonly byte[] Bytes;public readonly string Path,Hash,Key,Name;public readonly List<Map> Maps;public readonly List<Scalar> Scalars;
 public bool Known {get{return Maps!=null;}}
 public Stock(byte[] bytes,string path,string hash,string key,List<Map> maps,List<Scalar> scalars){
  Bytes=bytes;Path=path;Hash=hash;Key=key;Maps=maps;Scalars=scalars??new List<Scalar>();Name=key=="b25"?"M50B25 · 7951":key=="b20"?"M50B20 · 405":key=="cfaf"?"CFAF · 405":"Неизвестный BIN";
 }
 public int[] Cells(Map m){if(m.Synthetic)throw new InvalidOperationException();var a=new int[m.Rows*m.Cols];for(int i=0;i<a.Length;i++)a[i]=Bytes[m.Offset+i];return a;}
}
internal sealed class RawBinComparison {
 public readonly int CommonBytes,ChangedCommon,OnlyCurrentTail,OnlyBaseTail;
 public int ChangedTotal {get{return ChangedCommon+OnlyCurrentTail+OnlyBaseTail;}}
 internal RawBinComparison(byte[] current,byte[] baseline){
  CommonBytes=Math.Min(current.Length,baseline.Length);
  for(int i=0;i<CommonBytes;i++)if(current[i]!=baseline[i])ChangedCommon++;
  OnlyCurrentTail=current.Length-CommonBytes;OnlyBaseTail=baseline.Length-CommonBytes;
 }
 public string Summary {get{return String.Format(Data.Invariant,
  "Общая часть: {0} / {1} байт различаются. Хвост открытого: {2} байт; хвост базы: {3} байт.",
  ChangedCommon,CommonBytes,OnlyCurrentTail,OnlyBaseTail);}}
}
internal sealed class RawBinLine {
 public readonly string FileOffset,Hex,Ascii;
 public RawBinLine(byte[] bytes,int offset,int limit){
  FileOffset="0x"+offset.ToString("X8",Data.Invariant);var hex=new StringBuilder(48);var ascii=new StringBuilder(16);
  for(int i=offset;i<limit;i++){
   if(i!=offset)hex.Append(' ');hex.Append(bytes[i].ToString("X2",Data.Invariant));
   ascii.Append(bytes[i]>=32&&bytes[i]<=126?(char)bytes[i]:'.');
  }
  Hex=hex.ToString();Ascii=ascii.ToString();
 }
}
internal static class RawBinView {
 public const int PageBytes=256;
 public static int PageCount(Stock image){return (image.Bytes.Length+PageBytes-1)/PageBytes;}
 public static List<RawBinLine> Page(Stock image,int page){
  Data.Need(page>=0&&page<PageCount(image),"Страница вне границ BIN");int start=page*PageBytes,stop=Math.Min(start+PageBytes,image.Bytes.Length);
  var rows=new List<RawBinLine>(16);
  for(int offset=start;offset<stop;offset+=16)rows.Add(new RawBinLine(image.Bytes,offset,Math.Min(offset+16,stop)));
  return rows;
 }
}
internal sealed class Catalog {
 readonly Dictionary<string,List<Map>> maps=new Dictionary<string,List<Map>>(StringComparer.Ordinal);
 readonly Dictionary<string,List<Scalar>> scalars=new Dictionary<string,List<Scalar>>(StringComparer.Ordinal);
 readonly Dictionary<string,string> keys=new Dictionary<string,string>(StringComparer.Ordinal){{Data.B25,"b25"},{Data.B20,"b20"},{Data.Cfaf,"cfaf"}};
 public Catalog(string path) {
  byte[] bytes=Data.Bounded(path,250000);
  Data.Need(Data.Sha(bytes)==Release.CatalogSha,"Каталог не совпадает с проверенным выпуском");
  var v=Data.Obj(Data.Obj(Data.Json().DeserializeObject(Data.Utf8.GetString(bytes)))["variants"]);
  var history=LoadHistorical(Path.GetDirectoryName(path),Data.Sha(bytes));
  foreach(var pin in keys){
   var item=Data.Obj(v[pin.Value]); Data.Need(Data.Str(item,"rom_sha256")==pin.Key,"Подмена профиля каталога");
   var rows=Data.Arr(item["maps"]);Data.Need(rows.Length==99,"Неполный каталог карт");
   var list=new List<Map>();var addrs=new HashSet<string>(StringComparer.Ordinal);
   for(int i=0;i<rows.Length;i++){
    var m=Data.Obj(rows[i]);string addr=Data.Str(m,"header_cpu"),hash=Data.Str(m,"body_sha256");
    int index=Data.Int(m["index"]),offset=Data.Int(m["offset"]);
    var shape=Data.Arr(m["shape"]).Select(Data.Int).ToArray();
    var body=Data.Arr(m["cells_raw"]).Select(Data.Int).ToArray();
    var aa=Data.Arr(m["axes"]).Select(ParseAxis).ToArray();
    Data.Need(index==i+1&&Data.Str(m,"id")==pin.Key+":"+index&&addrs.Add(addr)&&Data.Hex(addr)>=0x8000&&offset>=0&&offset+body.Length<=32768&&body.All(x=>x>=0&&x<=255)&&!Data.Bool(m,"editable")&&Data.Str(m,"raw_type")=="uint8"&&Data.ShaText(hash)&&shape.Length==2&&body.Length==shape[0]*shape[1],"Неполный или неоднозначный дескриптор "+addr);
    Data.Need((aa.Length==1&&aa[0].Points.Length==shape[0]&&shape[1]==1)||(aa.Length==2&&aa[0].Points.Length==shape[0]&&aa[1].Points.Length==shape[1]),"Размеры осей не совпадают "+addr);
    string[] detail=pin.Key==Data.B25?Semantic(addr):null;
    if(pin.Key==Data.B25&&detail==null){
     string[] h;
     if(history.TryGetValue(addr,out h)&&h[0]==hash&&h[1]=="b25:"+index){
      detail=new[]{h[2],"Исторические подписи","Историческое назначение, проверены только геометрия и байты. Шкала и редактирование не подтверждены.","Справочник §26 · строка "+h[3]+" · 6548/7951, точная сверка по адресу"};
     }
    }
    list.Add(new Map(index,addr,offset,body,aa.Last(),aa.Length==2?aa[0]:null,hash,detail!=null?detail[0]:"Структура "+index.ToString("00"),detail!=null?detail[1]:"Остальные структуры",detail!=null?detail[2]:"Геометрия подтверждена. Назначение и шкала не установлены.",detail!=null?detail[3]:"RAW Catalog v1 · "+hash.Substring(0,12),false));
   } maps.Add(pin.Key,list);
  }
  Release.LoadScalars(Path.GetDirectoryName(path),scalars);
 }
 static Dictionary<string,string[]> LoadHistorical(string input,string catalogHash) {
  var f=Path.Combine(input,"historic_b25_labels.json");
  var result=new Dictionary<string,string[]>(StringComparer.Ordinal);
  var bytes=Data.Bounded(f,128000);
  Data.Need(Data.Sha(bytes)=="3c13b0154919e10afc264cf868fda97f14ef39d31a8bf02e97335247c6e15a2f","Исторические метки изменились");
  var d=Data.Obj(Data.Json().DeserializeObject(Data.Utf8.GetString(bytes)));
  Data.Need(Data.Str(d,"schema")=="motronic405.historical-map-overlay/v1"&&Data.Str(d,"rom_sha256")==Data.B25&&Data.Str(d,"catalog_sha256")==catalogHash,"Исторические подписи от другого профиля");
  foreach(var a in Data.Arr(d["entries"])){
   var q=Data.Obj(a);Data.Need(Data.Str(q,"confidence")=="HISTORICAL_UNVERIFIED_ROLE","Историческая гипотеза не является шкалой");
   result.Add(Data.Str(q,"header_cpu"),new[]{Data.Str(q,"body_sha256"),Data.Str(q,"map_id"),Data.Str(q,"description"),Data.Int(q["source_line"]).ToString()});
  }
  Data.Need(result.Count==67,"Историческая опись неполна");return result;
 }
 static Axis ParseAxis(object item) {
  var d=Data.Obj(item);var points=Data.Arr(d["breakpoints_raw"]).Select(Data.Int).ToArray();
  Data.Need(points.Length>0&&points.Length<=256&&points.All(x=>x>=0&&x<=255),"Недопустимая ось");
  return new Axis(Data.Str(d,"source_reg"),points);
 }
 static string[] Semantic(string a){
  if(a=="F824")return new[]{"Цель холостого хода по D4","Контур холостого хода","Доказанная программная ветвь B25: D39C и D440. Только RAW; физическая шкала и применённый выход не доказаны.","KB44 · D39C / F824 / D440 · точный B25"};
  if(a=="F7FC")return new[]{"Порог ветви при B6.2","Контур холостого хода","Порог D42E, не базовая цель ХХ. Ось и величины RAW.","KB44 · 82B6 / F7FC / D42E · точный B25"};
  if(a=="EF24")return new[]{"Табличный порог ветвления D4/CD","Контур холостого хода","R49 сравнивается с CD; не уставка оборотов. Значения RAW.","KB44 v29 · EF24 / 9772 · точный B25"};
  if(a=="F0FC")return new[]{"Множитель в расчёте топлива","Топливный расчёт","CD × D2; оба операнда RAW. Итог VM — R48 RAW Q8.8, не время впрыска.","M10 / E271 · eb63c6d2 · архивная VM"};
  if(a=="F20A")return new[]{"Коэффициент нагрузки по коду дросселя","Топливный расчёт","CD × CB, RAW. CB — обработанный код функционального канала ДПДЗ, не градусы и не проценты.","TPS01 R3 · 1348a797 · неизменённый B25"};
  if(a=="F425")return new[]{"Слагаемое расчётной цели зажигания","Угол зажигания","CD × D2, RAW. Табличное слагаемое, не градусы и не итоговый угол.","M13 · 18c97afc · архивная VM"};
  if(a=="F337")return new[]{"Температурное слагаемое расчёта зажигания","Угол зажигания","Ось D4, RAW. Вклад в модельный расчёт, без физической шкалы.","M13 / 825A · 18c97afc · архивная VM"};
  if(a=="EFB8")return new[]{"Расчёт по D0 и D4","Остальные структуры","Доказаны оси и виртуальное чтение; назначение результата не установлено.","Свидетель EFB8 · dfff8d8b · архивная VM"};
  return null;
 }
 public Stock Open(string path) {
  var b=Data.ReadOfflineBin(path);
  var sha=Data.Sha(b);List<Map> list=null;List<Scalar> ss=null;string k=null;
  // Do not infer a profile, choose a bank or look up a hash of a subimage.
  if(b.Length==32768){
   maps.TryGetValue(sha,out list);scalars.TryGetValue(sha,out ss);keys.TryGetValue(sha,out k);
  }
  if(list!=null)foreach(var m in list){var body=new byte[m.Expected.Length];Array.Copy(b,m.Offset,body,0,body.Length);Data.Need(Data.Sha(body)==m.BodyHash&&body.Select(x=>(int)x).SequenceEqual(m.Expected),"Нет точного совпадения данных "+m.Address);}
  if(ss!=null)foreach(var p in ss)Data.Need(p.Value(b)==p.Expected,"Не совпадают байты поля "+p.Address);
  return new Stock(b,path,sha,k,list,ss);
 }
}
internal sealed class Draft {
 public readonly Map Map; public readonly int[] Cells;
 readonly Stack<Edit> undo=new Stack<Edit>(),redo=new Stack<Edit>();
 struct Edit{public int Index,Bef,Aft;}
 public Draft(){ var x=Enumerable.Range(1,12).Select(i=>i*10).ToArray();int[] y={10,30,55,80,110,145,175,205,230,250};
  Cells=new int[x.Length*y.Length];for(int r=0;r<y.Length;r++)for(int c=0;c<x.Length;c++)Cells[r*x.Length+c]=(int)(35+12*r+6*c+24*Math.Sin((r+c)*.38));
  Map=new Map(0,"ДЕМО",-1,(int[])Cells.Clone(),new Axis("X",x),new Axis("Y",y),null,"Учебная поверхность","Черновик","Только локальные синтетические данные; ни один BIN не изменяется.","Синтетика (не калибровка)",true);
 }
 public bool CanUndo {get{return undo.Count>0;}} public bool CanRedo {get{return redo.Count>0;}}
 public void Set(int i,int val){Data.Need(i>=0&&i<Cells.Length&&val>=0&&val<=255,"Допустимы целые от 0 до 255");if(Cells[i]==val)return;undo.Push(new Edit{Index=i,Bef=Cells[i],Aft=val});Cells[i]=val;redo.Clear();}
 public bool Undo(){if(!CanUndo)return false;var e=undo.Pop();Cells[e.Index]=e.Bef;redo.Push(e);return true;}
 public bool Redo(){if(!CanRedo)return false;var e=redo.Pop();Cells[e.Index]=e.Aft;undo.Push(e);return true;}
 public string Export(){return Data.Json().Serialize(new{schema="motronic405.synthetic-draft/v1",source="SYNTHETIC_NOT_FOR_FLASH",columns=Map.Cols,rows=Map.Rows,x_raw=Map.X.Points,y_raw=Map.Y.Points,cells=Cells});}
}
}