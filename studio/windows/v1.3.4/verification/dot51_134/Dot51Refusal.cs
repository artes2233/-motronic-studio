using System;
using System.IO;
using System.Linq;

namespace MotronicArchive {
internal static class Dot51Refusal {
 static void Check(bool b,string why){if(!b)throw new InvalidDataException(why);}
 static void Main(string[] args){
  string original=args[0],test=args[1];Directory.CreateDirectory(test);
  string[] names={Archive.JsonFile,"snapshot_read.csv","wire.csv"};
  int count=0;
  foreach(var name in names){
   foreach(var n in names)File.Copy(Path.Combine(original,n),Path.Combine(test,n),true);
   var f=Path.Combine(test,name);var b=File.ReadAllBytes(f);
   File.WriteAllBytes(f,b.Take(b.Length-2).ToArray());
   bool refused=false;
   try{Archive.Open(test);}catch(InvalidDataException){refused=true;}
   Check(refused,"Accepted a shortened pin: "+name);count++;
  }
  foreach(var n in names)File.Copy(Path.Combine(original,n),Path.Combine(test,n),true);
  File.Delete(Path.Combine(test,"wire.csv"));
  bool noFile=false;try{Archive.Open(test);}catch(IOException){noFile=true;}
  Check(noFile,"Accepted missing native wire source");count++;
  var pristine=Archive.Open(original);
  var re=new Round();
  var good=pristine.Batches[0].Code;
  Check(re.Accept(good.Frame,good.Seq)==Evidence.Record&&re.Last!=null,"Known frame fails");
  Check(re.Accept(good.Frame,good.Seq+2)==Evidence.Interrupted&&re.Last==null,"Foreign sequence must not leave current payload");
  Console.WriteLine("PASS_DOT51_ARCHIVE_NEGATIVES truncated_or_missing pinned inputs="+count+" plus wrong sequence");
 }
}
}
