using System;
using System.Collections.Generic;
using System.IO;

namespace MotronicNative {
internal enum StudioRuntimeMode { VirtualEngine, MapsVm }

internal static class StandRuntimeAdmission {
 internal const string ContinuousFile="MotronicStockR3ContinuousWorker.exe", MapsFile="MotronicMapWorker.exe";
 const string DemoBootSha="d5e428b100008d42ef50c5678189dd82809e69e4f0ba3fe6ffe2398e32424009";
 internal const string StandBootSha="416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83";
 internal static string Title(StudioRuntimeMode mode){return mode==StudioRuntimeMode.VirtualEngine?"Виртуальный двигатель":"Карты VM";}
 internal static string[] Failures(string root,StudioRuntimeMode mode,bool needsDefaultStock){
  var failures=new List<string>();
  string runtime=Path.Combine(root,"runtime-win");
  // Check each fixed member for useful errors. The normal in-memory pins and
  // AppContainer admission still run afterwards; this is not permission to run.
  Add(failures,runtime,mode==StudioRuntimeMode.VirtualEngine?ContinuousFile:MapsFile,8000000,
      mode==StudioRuntimeMode.VirtualEngine?ContinuousWorkerPin.WindowsSha:MonitorPin.Sha,"runtime-win/");
  Add(failures,runtime,"stand_zero.boot.csv",4096,StandBootSha,"runtime-win/");
  Add(failures,runtime,"scenarios.json",65536,R3Inputs.PlanSha,"runtime-win/");
  Add(failures,runtime,"demo.boot.csv",4096,DemoBootSha,"runtime-win/");
  Add(failures,runtime,"7951.bin",32768,Data.B25,"runtime-win/");
  Add(failures,runtime,"mask.bin",8192,Data.Mask,"runtime-win/");
  Add(failures,runtime,"MotronicStockR3Worker.exe",8000000,NativeWorkerPin.Sha,"runtime-win/");
  Add(failures,runtime,"DME31.prg",160000,Data.Prg,"runtime-win/");
  Add(failures,runtime,"normal_dme31.json",30000,R3Inputs.MetaSha,"runtime-win/");
  if(mode==StudioRuntimeMode.MapsVm)
   Add(failures,Path.Combine(root,"data","tracker"),"body-index.csv",64000,MapBodyIndex.Sha,"data/tracker/");
  if(mode==StudioRuntimeMode.MapsVm && needsDefaultStock)
   Add(failures,Path.Combine(root,"data"),"7951-stock.bin",32768,Data.B25,"data/");
  return failures.ToArray();
 }
 internal static void Require(string root,StudioRuntimeMode mode,bool needsDefaultStock=false){
  var issues=Failures(root,mode,needsDefaultStock);
  Data.Need(issues.Length==0,Title(mode)+": проверьте точный комплект файлов.\n"+String.Join("\n",issues));
 }
 static void Add(List<string> failures,string folder,string name,int limit,string expected,string prefix){
  var file=Path.Combine(folder,name);var label=prefix+name;
  try{
   var flags=File.GetAttributes(file);
   if((flags&(FileAttributes.Directory|FileAttributes.ReparsePoint))!=0){
    failures.Add(label+": недопустимый тип файла (каталог или ссылка)");return;
   }
   if(!Data.ShaText(expected)){failures.Add(label+": в этой сборке нет контрольной суммы");return;}
   var bytes=Data.Bounded(file,limit);var found=Data.Sha(bytes);
   if(found!=expected)failures.Add(label+": не совпал SHA-256 (ожидался "+expected+", найден "+found+")");
  }catch(FileNotFoundException){failures.Add(label+": отсутствует");}
   catch(DirectoryNotFoundException){failures.Add(label+": отсутствует");}
   catch(InvalidDataException){failures.Add(label+": недопустимый размер или содержимое");}
   catch(UnauthorizedAccessException){failures.Add(label+": нет доступа для чтения");}
   catch(IOException){failures.Add(label+": не удаётся прочитать");}
 }
}
}
