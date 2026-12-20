using System;
using System.IO;
using System.Linq;
using System.Windows.Forms;

namespace MotronicNative {
internal static class OfflineBinQa {
 static int passed;
 static void Check(bool valid,string name){if(!valid)throw new Exception(name);passed++;Console.WriteLine("PASS "+name);}
 static void Reject(Action action,string caseName){
  try{action();}catch(InvalidDataException){Check(true,caseName);return;}
  throw new Exception(caseName+" accepted unexpectedly");
 }
 [STAThread] static int Main(string[] args){
  if(args.Length<2||args.Length>3||(args.Length==3&&args[2]!="--ui")){
   Console.Error.WriteLine("OfflineBinQa <root containing data/catalog.json> <exact stock B25> [--ui]");return 2;
  }
  string fixture=Path.GetFullPath(args[0]),stock=Path.GetFullPath(args[1]);
  string temp=Path.Combine(Path.GetTempPath(),"Motronic_Offline_Bin_QA_"+Guid.NewGuid().ToString("N"));
  Directory.CreateDirectory(temp);
  try{
   var cat=new Catalog(Path.Combine(fixture,"data","catalog.json"));
   var exact=cat.Open(stock);
   Check(exact.Bytes.Length==32768&&exact.Hash==Data.B25&&exact.Known&&exact.Key=="b25"&&exact.Maps.Count==99&&exact.Scalars.Count==51,"exact-B25-retains-99-maps-51-fields");
   var bytes32=(byte[])exact.Bytes.Clone();bytes32[0]^=1;bytes32[1]^=1;bytes32[16]^=4;
   string f32=Path.Combine(temp,"changed32.bin");File.WriteAllBytes(f32,bytes32);
   var changed=cat.Open(f32);
   Check(changed.Bytes.Length==32768&&!changed.Known&&changed.Maps==null&&changed.Key==null&&changed.Hash==Data.Sha(bytes32),"changed-32K-is-raw/full-sha-only");
   string f16=Path.Combine(temp,"prefix16.bin");
   File.WriteAllBytes(f16,exact.Bytes.Take(16384).ToArray());var small=cat.Open(f16);
   Check(small.Bytes.Length==16384&&!small.Known&&small.Scalars.Count==0,"16K-prefix-never-inherits-profile");
   var bytes64=new byte[65536];Array.Copy(exact.Bytes,bytes64,32768);bytes64[65535]=0xA5;
   string f64=Path.Combine(temp,"stock-plus-tail64.bin");File.WriteAllBytes(f64,bytes64);var big=cat.Open(f64);
   Check(!big.Known&&big.Bytes.Length==65536&&big.Maps==null&&big.Hash==Data.Sha(bytes64),"64K-with-exact-first-bank-stays-unmapped");
   var forward=new RawBinComparison(changed.Bytes,big.Bytes);
   var reverse=new RawBinComparison(big.Bytes,changed.Bytes);
   Check(forward.CommonBytes==32768&&forward.ChangedCommon==3&&forward.OnlyCurrentTail==0&&forward.OnlyBaseTail==32768&&forward.ChangedTotal==32771,"compare-short-to-long-counts-common-and-base-tail");
   Check(reverse.CommonBytes==32768&&reverse.ChangedCommon==3&&reverse.OnlyCurrentTail==32768&&reverse.OnlyBaseTail==0,"compare-long-to-short-counts-open-tail");
   Check(new RawBinComparison(exact.Bytes,exact.Bytes).ChangedTotal==0,"identical-B25-stays-zero");
   int last=RawBinView.PageCount(big)-1;var rows=RawBinView.Page(big,last);
   Check(last==255&&rows.Count==16&&rows[0].FileOffset=="0x0000FF00"&&rows[15].FileOffset=="0x0000FFF0"&&rows[15].Hex.EndsWith("A5"),"hex-paging-reaches-last-byte-with-file-offset");
   Reject(()=>RawBinView.Page(big,256),"page-past-end-rejected");
   string f1=Path.Combine(temp,"one-byte.bin");File.WriteAllBytes(f1,new byte[]{0x41});var tiny=cat.Open(f1);
   Check(!tiny.Known&&RawBinView.PageCount(tiny)==1&&RawBinView.Page(tiny,0).Single().Hex=="41"&&RawBinView.Page(tiny,0).Single().Ascii=="A","partial-page-single-byte-no-padding");
   string f257=Path.Combine(temp,"two-pages.bin");File.WriteAllBytes(f257,Enumerable.Repeat((byte)0x7F,257).ToArray());var odd=cat.Open(f257);
   Check(RawBinView.PageCount(odd)==2&&RawBinView.Page(odd,1).Single().FileOffset=="0x00000100"&&RawBinView.Page(odd,1).Single().Hex=="7F","partial-second-page-offset");
   string empty=Path.Combine(temp,"empty.bin");File.WriteAllBytes(empty,new byte[0]);Reject(()=>cat.Open(empty),"empty-bin-rejected");
   string large=Path.Combine(temp,"large.bin");using(var s=File.Create(large))s.SetLength(Data.OfflineBinMaxBytes+1L);
   Reject(()=>cat.Open(large),"oversize-bin-rejected");
   using(var s=File.Create(large))s.SetLength(Data.OfflineBinMaxBytes);
   Check(cat.Open(large).Bytes.Length==4*1024*1024,"exact-4MiB-limit-accepted");
   if(args.Length==3){
    Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
    using(var f=new Studio(fixture)){
     f.LoadBin(f64);Check(f.VisibleMaps==0&&f.VisibleConstants==0&&f.GridRows==16&&!f.GridWritable,"unknown-main-pane-raw-preview-not-maps");
     f.LoadBase(f32);Check(f.OfflineComparison.OnlyCurrentTail==32768&&f.BinDiff==32771,"studio-compares-different-lengths");
     using(var dlg=new OfflineBinDialog(f.Stock,f.BaseStock,f.OfflineComparison)){
      dlg.CreateControl();dlg.GoToPage(256);
      Check(dlg.IsReadOnly&&dlg.DisplayedHex.Contains("0x0000FFF0")&&dlg.DisplayedHex.Contains("A5")&&dlg.DisplayedMetadata.Contains(f.Stock.Hash),"readonly-dialog-last-page-full-sha");
      dlg.ShowBaseline();Check(dlg.PageNumber==1&&dlg.DisplayedMetadata.Contains(f.BaseStock.Hash),"dialog-selects-base-resets-page");
     }
     f.LoadBin(stock);f.SetMode("grid");
     Check(f.VisibleMaps==99&&f.VisibleConstants==51&&!f.GridWritable&&f.OfflineComparison==null,"known-B25-ui-reopens-without-stale-base");
    }
   }
   Check(Data.Sha(File.ReadAllBytes(stock))==Data.B25&&Data.Sha(File.ReadAllBytes(f64))==big.Hash,"source-files-unchanged");
   Console.WriteLine("PASS "+passed+" checks; no ECU/worker run.");
   return 0;
  }catch(Exception ex){Console.Error.WriteLine(ex);return 1;}
  finally{Directory.Delete(temp,true);}
 }
}
}
