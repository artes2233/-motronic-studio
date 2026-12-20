using System;
using System.IO;
using System.Linq;
using System.Drawing;
using System.Drawing.Imaging;
namespace MotronicArchive {
 static class ArchiveTest {
  static void Check(bool ok,string label){if(!ok)throw new Exception(label);Console.WriteLine("PASS "+label);}
  static void Main(string[] args){
   var a=Archive.Open(args[0]);
   var first=a.Batches[0].Code;var second=a.Batches[1].Code;var third=a.Batches[2].Code;
   Check(a.Batches.Count==5&&first.Active&&!first.Latched&&first.Tick==22918062&&first.Payload=="29 72 21 23 32","first active");
   Check(!second.Active&&second.Latched&&second.Tick==29725302&&second.Payload=="29 B2 21 23 32","stored B2");
   Check(third.Active&&third.Latched&&third.Tick==36598704&&third.Payload=="29 F2 21 23 33","stored F2");
   var d=a.Batches[3].Code;var e=a.Batches[4].Code;
   Check(d.Payload==e.Payload&&d.Tick!=e.Tick&&d.First!=e.First&&d.Line!=e.Line,"duplicate retained");
   var r=new Round();
   Check(r.Accept(second.Frame,19)==Evidence.Record&&r.Last[1]==178,"complete response");
   Check(r.Accept(third.Frame.Take(8).ToArray(),31)==Evidence.Interrupted&&r.Last==null,"truncated frame UNKNOWN, no stale data");
   Check(r.Accept(third.Frame,31)==Evidence.Interrupted&&r.Last==null,"no reuse after interruption");
   var end=a.Batches[0].End[0];
   var blank=new Round();
   Check(blank.Accept(end.Frame,end.Seq)==Evidence.Unknown&&blank.Last==null,"ACK alone cannot prove empty");
   var interrupted=new Round();
   foreach(var z in a.Batches[0].All.Take(4))interrupted.Accept(z.Frame,z.Seq);
   Check(interrupted.Accept(end.Frame.Take(3).ToArray(),end.Seq)==Evidence.Interrupted&&interrupted.Last==null,"truncated ACK is not end");
   foreach(var b in a.Batches){
    var t=new Round();
    foreach(var z in b.All)t.Accept(z.Frame,z.Seq);
    Check(t.State==Evidence.EndAfterRecords&&t.Count==4&&t.Ends==2&&t.Last==null,"4 records + 2 ACK at "+b.Code.Tick);
   }
   for(int i=0;i<5;i++){
    File.WriteAllText(Path.Combine(args[1],"origin"+(i+1)+".txt"),a.Details(i));
    using(var bmp=new Bitmap(HistoryPage.Width,HistoryPage.Height)){
     using(var g=Graphics.FromImage(bmp))HistoryPage.Paint(g,a,i);
     bmp.Save(Path.Combine(args[1],"state"+(i+1)+".png"),ImageFormat.Png);
    }
   }
  }
 }
}
