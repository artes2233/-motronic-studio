using System;
using System.IO;
using System.Linq;
namespace MotronicNative {
 internal static class ReceiptTests {
  static void Check(bool ok,string label){
   Data.Need(ok,label);Console.WriteLine("PASS "+label);
  }
  internal static void Test(StreamReview r,R3Inputs input,string temp){
   var key=r.Key;var buffer=r.Buffer;int index=r.Index;
   string root="qa/fixtures/",csv=root+"closed/live.csv",other=root+"other/live.receipt.json";
   using(var x=new AbReviewStudioBridge(r,input)){
    var a=x.A;
    x.SelectB(csv);
    Check(x.Receipt!=null&&x.Receipt.Epochs==2&&x.Receipt.OffTick==277440012&&x.B.Count==142&&
     x.B.Points[0].Response==21460486&&x.B.Points[141].Response==276180502,"verified_closed ACCEPT_CLOSED 142 points / 2 epochs / POWER_OFF 277440012");
    var b=x.B;var proof=x.Receipt;var result=x.Result;
    Action<string,string,string,string> reject=(path,receipt,reason,name)=>{
     try{x.SelectB(path,null,receipt);throw new Exception("False accept "+name);}
     catch(InvalidDataException e){
      Check(e.Message.Contains(reason)&&x.A==a&&x.B==b&&x.Receipt==proof&&x.Result==result&&r.Buffer==buffer&&r.Key.Matches(key)&&r.Index==index,
       name+" | "+e.Message+" | KEEP_A_B_JOURNAL");
     }
    };
    reject(root+"unknown/live.csv",null,"UNKNOWN","actual_unknown NOT_CLOSED_NO_CSV");
    Check(AbCompletionReceipt.Load(other,input).OffTick==35520002,"other receipt valid in isolation");
    reject(csv,other,"run_id","valid_receipt_for_wrong_run REJECT_MISMATCH_KEEP_A");
    string f=Path.Combine(temp,"copy.csv");
    File.WriteAllBytes(f,File.ReadAllBytes(csv).Take(512).ToArray());
    reject(f,root+"closed/live.receipt.json","Оборвана","interrupted CSV");
    string d=Path.Combine(temp,"mutated");Directory.CreateDirectory(d);
    foreach(var file in Directory.GetFiles(root+"closed"))File.Copy(file,Path.Combine(d,Path.GetFileName(file)));
    string rc=Path.Combine(d,"live.receipt.json"),ev=Path.Combine(d,"events.jsonl");
    var msg=Data.Obj(Data.Json().DeserializeObject(File.ReadAllText(rc)));
    var events=File.ReadAllLines(ev);
    Action<string[]> replace=lines=>{
     File.WriteAllLines(ev,lines,Data.Utf8);
     var m=Data.Obj(Data.Obj(msg["files"])["events.jsonl"]);
     m["sha256"]=Data.Sha(File.ReadAllBytes(ev));m["bytes"]=new FileInfo(ev).Length;
     File.WriteAllText(rc,Data.Json().Serialize(msg));
    };
    File.AppendAllText(ev," ");
    reject(csv,rc,"SHA-256","damaged events");
    var altered=(string[])events.Clone();
    altered[4]=altered[4].Replace("21460486","21460487");
    replace(altered);
    reject(csv,rc,"POINT 0","changed response tick with updated hash");
    replace(events);
    msg["closes"]=Data.Arr(msg["closes"]).Take(1).ToArray();
    File.WriteAllText(rc,Data.Json().Serialize(msg));
    reject(csv,rc,"закрытие эпохи","missing second close");
    File.WriteAllText(f,File.ReadAllText(csv).Replace("2694886800","2694886801"));
    reject(f,root+"closed/live.receipt.json","SHA исходного","changed CSV with matching run");
    int pos;bool old;
    var s=ReviewCsv.Read(csv,input,out pos,out old);
    string review=Path.Combine(temp,"full.csv");
    ReviewCsv.Write(review,s,new ReviewKey(StreamReview.Origin,Data.B25,Data.Mask,s.Id,1,s.Points[10].Native.Response));
    x.SelectB(review);
    Check(x.Receipt==null&&x.Completion=="Завершение не подтверждено"&&x.Export().Contains(x.Completion),"intact ReviewCsv without receipt UNKNOWN completion");
    x.SelectB(review,null,root+"closed/live.receipt.json");
    Check(x.Receipt!=null&&x.BBookmark.Tick==s.Points[10].Native.Response,"all source rows match with independent Review bookmark");
    Check(x.A==a&&r.Buffer==buffer&&r.Key.Matches(key),"journal preserved");
   }
  }
 }
}
