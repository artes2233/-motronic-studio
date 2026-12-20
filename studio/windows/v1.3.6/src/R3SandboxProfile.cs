using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.Principal;

namespace MotronicNative {
internal sealed class R3SandboxProfile {
 internal const string Prefix="MotronicStudio.Virtual405.Run.";
 readonly List<string> log=new List<string>();
 internal readonly string Name,Receipt;
 bool owns;
 internal bool CleanupOk{get;private set;}
 [DllImport("userenv.dll",CharSet=CharSet.Unicode)] static extern int CreateAppContainerProfile(string name,string display,string description,IntPtr caps,uint n,out IntPtr sid);
 [DllImport("userenv.dll",CharSet=CharSet.Unicode)] static extern int DeleteAppContainerProfile(string name);
 [DllImport("userenv.dll",CharSet=CharSet.Unicode)] static extern int DeriveAppContainerSidFromAppContainerName(string name,out IntPtr sid);
 [DllImport("userenv.dll",CharSet=CharSet.Unicode)] static extern int GetAppContainerFolderPath(string sid,out IntPtr path);
 [DllImport("advapi32.dll")] static extern IntPtr FreeSid(IntPtr s);
 const uint Missing=0x80070002U;
 static string Code(uint h){return "0x"+h.ToString("X8",Data.Invariant);}
 static uint Probe(string name){
  IntPtr sid=IntPtr.Zero,p=IntPtr.Zero;
  try{
   int a=DeriveAppContainerSidFromAppContainerName(name,out sid);if(a!=0)return unchecked((uint)a);
   return unchecked((uint)GetAppContainerFolderPath(new SecurityIdentifier(sid).Value,out p));
  }finally{if(p!=IntPtr.Zero)Marshal.FreeCoTaskMem(p);if(sid!=IntPtr.Zero)FreeSid(sid);}
 }
 internal R3SandboxProfile(){
  var id=Guid.NewGuid().ToString("N");Name=Prefix+id;log.Add("PROFILE_NAME="+Name);
  var audit=Path.Combine(Path.GetTempPath(),"MotronicStudio405_R3");
  Directory.CreateDirectory(audit);Receipt=Path.Combine(audit,"Profile_"+id+".txt");
  IntPtr sid=IntPtr.Zero;
  try{
   uint before=Probe(Name);log.Add("PROFILE_BEFORE="+Code(before));
   Data.Need(before==Missing,"Не проверено отсутствие временного профиля. Создание отменено.");
   uint rc=unchecked((uint)CreateAppContainerProfile(Name,"Motronic Studio: temporary virtual bench","Disposable user AppContainer for isolated virtual read-only 405.",IntPtr.Zero,0,out sid));
   log.Add("PROFILE_CREATE="+Code(rc));
   Data.Need(rc==0,"Windows отклонила создание отдельной временной изоляции: "+Code(rc));
   owns=true;
   uint during=Probe(Name);log.Add("PROFILE_DURING="+Code(during));
   Data.Need(during==0&&sid!=IntPtr.Zero,"Не подтверждена собственная изоляция");
   Save();
  }catch{
   Cleanup();throw;
  }finally{if(sid!=IntPtr.Zero)FreeSid(sid);}
 }
 void Save(){File.WriteAllLines(Receipt,log,Data.Utf8);}
 internal bool Cleanup(){
  if(!owns)return CleanupOk;
  var rc=unchecked((uint)DeleteAppContainerProfile(Name));var after=Probe(Name);
  log.Add("PROFILE_DELETE="+Code(rc));log.Add("PROFILE_AFTER="+Code(after));
  CleanupOk=rc==0&&after==Missing;
  if(CleanupOk)owns=false;
  Save();
  return CleanupOk;
 }
}
}