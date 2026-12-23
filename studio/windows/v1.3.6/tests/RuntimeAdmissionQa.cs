using System;
using System.IO;
using System.Linq;
namespace MotronicNative {
internal static class RuntimeAdmissionQa {
 static int checks;
 static void Need(bool ok,string text){
  if(!ok)throw new Exception(text);checks++;Console.WriteLine("PASS "+text);
 }
 static bool Includes(string[] rows,string path,string state){return rows.Any(r=>r.StartsWith(path+":",StringComparison.Ordinal)&&r.Contains(state));}
 public static int Main(string[] args){
  var root=args[0];var folder=Path.Combine(root,"runtime-win");Directory.CreateDirectory(folder);
  var eng=StudioRuntimeMode.VirtualEngine;var maps=StudioRuntimeMode.MapsVm;
  var e=StandRuntimeAdmission.Failures(root,eng,false);var m=StandRuntimeAdmission.Failures(root,maps,true);
  const string continuous="runtime-win/MotronicStockR3ContinuousWorker.exe",map="runtime-win/MotronicMapWorker.exe";
  Need(Includes(e,continuous,"отсутствует")&&!e.Any(r=>r.StartsWith(map)), "engine names only its own missing worker");
  Need(Includes(m,map,"отсутствует")&&!m.Any(r=>r.StartsWith(continuous)), "maps names only its own missing worker");
  Need(new[]{"runtime-win/7951.bin","runtime-win/mask.bin","runtime-win/normal_dme31.json","data/7951-stock.bin"}.All(n=>Includes(m,n,"отсутствует")), "all missing B25 dependencies named");
  Need(!StandRuntimeAdmission.Failures(root,maps,false).Any(r=>r.StartsWith("data/7951-stock.bin:")), "explicit B25 selection does not require duplicate data alias");
  File.WriteAllText(Path.Combine(folder,StandRuntimeAdmission.ContinuousFile),"synthetic bytes only");
  e=StandRuntimeAdmission.Failures(root,eng,false);
  Need(Includes(e,continuous,"не совпал SHA-256")&&Includes(e,continuous,ContinuousWorkerPin.WindowsSha), "wrong worker named and both SHA reported");
  Directory.CreateDirectory(Path.Combine(folder,StandRuntimeAdmission.MapsFile));
  m=StandRuntimeAdmission.Failures(root,maps,true);
  Need(Includes(m,map,"недопустимый тип файла"), "directory rejected as worker");
  bool failed=false;
  try{StandRuntimeAdmission.Require(root,eng);}catch(InvalidDataException x){
   failed=x.Message.StartsWith("Виртуальный двигатель:")&&x.Message.Contains(continuous)&&x.Message.Contains("runtime-win/mask.bin");
  }
  Need(failed,"mode fails closed with aggregated paths, before a worker starts");
  Console.WriteLine("TOTAL="+checks+" WORKER_EXECUTIONS=0");return 0;
 }
}
}
