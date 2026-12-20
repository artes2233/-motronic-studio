using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Web.Script.Serialization;
using MotronicNative;
using D=System.Collections.Generic.Dictionary<string,object>;
using Mode=MotronicNative.RomComparison.Scope;

class RomCompareTests {
 static void Assert(bool ok,string message){if(!ok)throw new Exception(message);}
 static string Slice(byte[] bank,int a,int b){return RomComparison.Hash(bank.Skip(a-32768).Take(b-a).ToArray());}
 static void Segments(D src,RomDifference m,byte[] rom){
  int h=Convert.ToInt32(m.Address,16);
  Assert(Slice(rom,h,m.Body)==(string)src["header_axis_sha256"],"axis SHA");
  Assert(Slice(rom,m.Body,m.End)==(string)src["body_sha256"],"body SHA");
  Assert(Slice(rom,m.Slot,m.Slot+2)==(string)src["pointer_slot_sha256"],"slot SHA");
 }
 static string[] Lines(string s){return s.Split(new[]{"\r\n"},StringSplitOptions.RemoveEmptyEntries);}
 static void Main(string[] args){
  var src=File.ReadAllBytes(args[0]);
  Assert(RomComparison.Hash(src)=="ec29b0618f3f105fc47bb57cb451ffdc431f3521d7d3d465cfb55245642c8efe","QA sha");
  var doc=new JavaScriptSerializer().Deserialize<D>(System.Text.Encoding.UTF8.GetString(src));
  var banks=new Dictionary<string,byte[]>();string folder=args[1],output=args[2];
  Directory.CreateDirectory(output);
  foreach(var kv in (D)doc["profiles"]){
   string path=Path.Combine(folder,kv.Key+".bin");
   if(!File.Exists(path))continue;
   var bytes=File.ReadAllBytes(path);
   Assert(RomComparison.Hash(bytes)==(string)((D)kv.Value)["rom_sha256"],kv.Key+" hash");banks.Add(kv.Key,bytes);
  }
  int passed=0;
  foreach(D test in (System.Collections.IEnumerable)doc["cases"]){
   D l=(D)test["left"],r=(D)test["right"],e=(D)test["expected"];
   string id=(string)test["case_id"],x=(string)l["profile_id"],y=(string)r["profile_id"];
   var c=RomComparison.Compare(x,banks[x],y,banks[y]);
   string addr=(string)test["map_header_cpu"];
   var m=c.Filter("0x"+addr,false,Mode.MapsOnly).Single();
   Assert(m.Address==addr&&m.Index==(int)test["map_index"]&&m.Rows==(int)test["rows_b25"]&&m.Columns==(int)test["columns_b25"],id+" layout");
   Segments(l,m,banks[x]);Segments(r,m,banks[y]);
   Assert(m.SameAxes==(bool)e["same_header_and_axes"]&&m.SameBody==(bool)e["same_body"]&&m.SameSlot==(bool)e["same_directory_slot"]&&c.SameRom==(bool)e["same_full_rom"],id);
   Assert(m.CellChanges.HasValue==(m.SameAxes==true&&m.SameSlot==true),id+" delta gate");
   var csv=Lines(c.Csv(addr,false,Mode.MapsOnly));
   Assert(csv.Length==2&&csv[1].Split(';')[17]==m.CellChanges.ToString(),id+" cell CSV");
   if(id=="N01")Assert(!m.CellChanges.HasValue&&m.SameBody&&m.Changed,"EF60");
   if(id=="N02")Assert(m.CellChanges==0&&!m.Changed&&!c.SameRom,"F0FC");
   Console.WriteLine("PASS {0} {1}/{2} {3} ROM={4} axes={5} body={6} slot={7} delta={8}",id,x,y,addr,c.SameRom,m.SameAxes,m.SameBody,m.SameSlot,m.CellChanges.HasValue?m.CellChanges.ToString():"SKIP");
   passed++;
  }
  Assert(passed==7,"missing cases");
  foreach(var pair in banks){
   var a=banks["B25"];var b=pair.Value;
   var c=RomComparison.Compare("B25",a,pair.Key,b);
   D e=(D)((D)doc["against_b25"])[pair.Key];
   var rows=c.Items;
   Assert(rows.Count==150&&rows.Count(m=>m.Map)==99&&rows.Count(m=>!m.Map)==51,"counts");
   Assert(c.Filter("",false,Mode.Axes).Length==(int)e["maps_different_header_or_axes"]&&c.Filter("",false,Mode.Contents).Length==(int)e["maps_different_cell_body"]&&c.Filter("",true,Mode.MapsOnly).Length==(int)e["maps_different_header_or_body"]&&rows.Count(m=>m.SameSlot==false)==(int)e["map_pointer_slots_different"],pair.Key+" totals");
   foreach(var m in rows){
    int n=m.Body-32768,w=m.End-m.Body;
    if(m.Map){
     if(m.SameAxes==false)Assert(m.CellChanges==null,"not comparable");
     else Assert(m.CellChanges==Enumerable.Range(n,w).Count(j=>a[j]!=b[j]),"delta");
    }else{
     foreach(var sample in new[]{Tuple.Create(a,m.LeftRaw),Tuple.Create(b,m.RightRaw)})
      Assert(sample.Item2=="0x"+String.Concat(sample.Item1.Skip(n).Take(w).Reverse().Select(v=>v.ToString("X2"))),"LE raw");
     Assert(m.SameBody==(m.LeftRaw==m.RightRaw)&&m.CellChanges==null,"scalar gate");
    }
   }
   string filename=Path.Combine(output,"B25_"+pair.Key+".csv");
   c.SaveCsv(filename,"",false,Mode.All);
   Assert(Lines(File.ReadAllText(filename)).Length==151&&Lines(c.Csv("",true,Mode.All)).All(line=>line.Split(';').Length==21),"CSV");
   Assert(c.Filter("",true,Mode.ScalarsOnly).All(m=>!m.Map&&m.Changed),"filter");
   Console.WriteLine("B25/{0}: bytes {1}, maps {2}, scalars {3}",pair.Key,c.ByteChanges,rows.Count(m=>m.Map&&m.Changed),rows.Count(m=>!m.Map&&m.Changed));
  }
  var stock=banks["B25"];var edited=(byte[])stock.Clone();edited[0]^=1;
  foreach(var b in new[]{edited,stock.Take(32767).ToArray(),stock.Concat(new byte[]{0}).ToArray()}){
   var u=RomComparison.Compare("=a",stock,"B25.bin",b);
   Assert(!u.Known&&u.Items.Count==0&&u.ByteChanges==1&&!u.SameRom,"unknown fallback");
   string csv=u.Csv("",false,Mode.All);
   Assert(Lines(csv).Length==2&&!csv.Contains("same_body")&&csv.Contains("'=a"),"unknown CSV");
  }
  var same=RomComparison.Compare("u",edited,"u",edited);
  Assert(same.SameRom&&!same.Known&&same.Items.Count==0,"unknown identical");
  Console.WriteLine("PASS 7 cases, "+banks.Count+" profiles, filter, export, unknown x4");
 }
}
