using System;
using System.ComponentModel;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Text;
using System.Threading;
using Microsoft.Win32.SafeHandles;

namespace MotronicNative {
internal sealed class IsolatedWorker : IStandPipe, IStandWorkerFault {
 const uint Suspended=4, NoWindow=0x08000000, Ext=0x00080000, UnicodeEnv=0x00000400, NeedStd=0x100;
 const int TokenQuery=8, IsContainer=29, Capabilities=30;
 const uint ParentNotInherited=1, WaitOk=0, WaitTimeout=258, WaitUnknown=UInt32.MaxValue;
 static readonly UIntPtr HandleListAttr=new UIntPtr(0x00020002);
 static readonly UIntPtr CapAttr=new UIntPtr(0x00020009);

 [StructLayout(LayoutKind.Sequential)] struct SecAttr {public uint Size;public IntPtr Desc;[MarshalAs(UnmanagedType.Bool)]public bool Inherit;}
 [StructLayout(LayoutKind.Sequential)] struct SecCaps {public IntPtr Sid,Caps;public uint Count,Reserved;}
 [StructLayout(LayoutKind.Sequential)] struct JobsBasic {
  public long Time,Total; public uint Flags; public UIntPtr MinWS,MaxWS;public uint Active;public UIntPtr Affinity;public uint Priority,Schedule;
 }
 [StructLayout(LayoutKind.Sequential)] struct JobIO {public ulong Ro,Wo,Oo,Rb,Wb,Ob;}
 [StructLayout(LayoutKind.Sequential)] struct JobLimits {public JobsBasic Basic;public JobIO IO;public UIntPtr Process,Job,PeakProcess,PeakJob;}
 [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)] struct Start {
  public uint Size;public string Reserved,Desktop,Title;public uint X,Y,XS,YS,XC,YC,Fill,Flags;public ushort Show,Reserved2;
  public IntPtr Extra,StdIn,StdOut,StdErr;
 }
 [StructLayout(LayoutKind.Sequential)] struct StartEx { public Start Start;public IntPtr Attr; }
 [StructLayout(LayoutKind.Sequential)] struct Proc {public IntPtr Process,Thread;public uint Id,Tid;}

 [DllImport("kernel32.dll",SetLastError=true)] static extern bool CreatePipe(out IntPtr read,out IntPtr write,ref SecAttr attributes,uint buffer);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool SetHandleInformation(IntPtr handle,uint mask,uint flags);
 [DllImport("kernel32.dll",SetLastError=true)] static extern IntPtr CreateJobObjectW(IntPtr sa,IntPtr name);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool SetInformationJobObject(IntPtr ob,int cls,ref JobLimits lim,uint size);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool AssignProcessToJobObject(IntPtr ob,IntPtr proc);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool TerminateJobObject(IntPtr ob,uint exit);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool TerminateProcess(IntPtr proc,uint exit);
 [DllImport("kernel32.dll",SetLastError=true)] static extern uint ResumeThread(IntPtr thr);
 [DllImport("kernel32.dll",SetLastError=true)] static extern uint WaitForSingleObject(IntPtr handle,uint ms);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool GetExitCodeProcess(IntPtr handle,out uint status);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool CloseHandle(IntPtr h);
 [DllImport("advapi32.dll",SetLastError=true)] static extern IntPtr FreeSid(IntPtr h);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool InitializeProcThreadAttributeList(IntPtr list,int count,uint flags,ref IntPtr size);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool UpdateProcThreadAttribute(IntPtr list,uint f,UIntPtr id,IntPtr value,UIntPtr size,IntPtr prev,IntPtr ret);
 [DllImport("kernel32.dll")] static extern void DeleteProcThreadAttributeList(IntPtr list);
 [DllImport("kernel32.dll",SetLastError=true,CharSet=CharSet.Unicode)] static extern bool CreateProcessW(string app,StringBuilder cmd,IntPtr pa,IntPtr ta,bool inherit,uint flags,IntPtr env,string cwd,ref StartEx si,out Proc proc);
 [DllImport("userenv.dll",CharSet=CharSet.Unicode)] static extern int DeriveAppContainerSidFromAppContainerName(string name,out IntPtr sid);
 [DllImport("userenv.dll",CharSet=CharSet.Unicode)] static extern int GetAppContainerFolderPath(string sid,out IntPtr path);
 [DllImport("advapi32.dll",SetLastError=true)] static extern bool OpenProcessToken(IntPtr p,int access,out IntPtr token);
 [DllImport("advapi32.dll",SetLastError=true)] static extern bool GetTokenInformation(IntPtr t,int cls,IntPtr data,int size,out int used);

 IntPtr job, proc;
 WorkerStopOrigin stopOrigin;bool stopSucceeded,stopSawRunning,shutdownTimedOut;
 FileStream rx,err;
 StreamWriter tx;
 Thread drain;
 Timer wall;
 CancellationTokenRegistration cancelled;
 readonly object sync=new object();readonly Action<string> observer;
 byte[] errorBytes=new byte[0];
 const int ErrorCap=262144;
 public bool ErrorOverflow{get;private set;}
 volatile string observationFailure;
 public string ObservationFailure{get{return observationFailure;}}
 public uint ProcessId {get;private set;}
 public bool IsolationConfirmed {get;private set;}
 public string NativeErrorText{get{return Encoding.ASCII.GetString(errorBytes);}}
 static UIntPtr Size(int n){return new UIntPtr((uint)n);}
 static void Windows(bool check,string step){if(!check)throw new Win32Exception(Marshal.GetLastWin32Error(),step+" ("+Marshal.GetLastWin32Error()+")");}
 static void Drop(ref IntPtr h){if(h!=IntPtr.Zero){CloseHandle(h);h=IntPtr.Zero;}}
 static string Quote(string path){Data.Need(path.IndexOfAny(new[]{'"','\r','\n','\0'})<0&&!path.EndsWith("\\"),"Недопустимый путь VM");return "\""+path+"\"";}
 static void VerifyToken(IntPtr child) {
  IntPtr token=IntPtr.Zero,buf=IntPtr.Zero;
  try{
   Windows(OpenProcessToken(child,TokenQuery,out token),"OpenProcessToken");
   buf=Marshal.AllocHGlobal(4);int used;
   Windows(GetTokenInformation(token,IsContainer,buf,4,out used),"TokenIsAppContainer");
   Data.Need(Marshal.ReadInt32(buf)==1,"Рабочий процесс не AppContainer");
   Marshal.FreeHGlobal(buf);buf=IntPtr.Zero;
   GetTokenInformation(token,Capabilities,IntPtr.Zero,0,out used);
   Data.Need(used>=4&&used<=4096,"Недопустимый TokenCapabilities");
   buf=Marshal.AllocHGlobal(used);
   Windows(GetTokenInformation(token,Capabilities,buf,used,out used),"TokenCapabilities");
   Data.Need(Marshal.ReadInt32(buf)==0,"Контейнер не должен иметь дополнительных возможностей");
  }finally{if(buf!=IntPtr.Zero)Marshal.FreeHGlobal(buf);Drop(ref token);}
 }
 static void GrantOnlyStageRead(string work,IntPtr packageSid){
  var s=new SecurityIdentifier(packageSid);
  var di=new DirectoryInfo(work);var ds=di.GetAccessControl();
  ds.AddAccessRule(new FileSystemAccessRule(s,FileSystemRights.ReadAndExecute,InheritanceFlags.None,PropagationFlags.None,AccessControlType.Allow));
  di.SetAccessControl(ds);
  foreach(string n in new[]{"MotronicStockR3Worker.exe","7951.bin","mask.bin","boot.csv"}) {
   var full=Path.Combine(work,n);Data.Need(File.Exists(full)&&(File.GetAttributes(full)&FileAttributes.ReparsePoint)==0,"Нет неизменяемого файла стадии VM");
   var fi=new FileInfo(full);var fs=fi.GetAccessControl();
   fs.AddAccessRule(new FileSystemAccessRule(s,FileSystemRights.ReadAndExecute,AccessControlType.Allow));fi.SetAccessControl(fs);
  }
 }
 public IsolatedWorker(string work,CancellationToken token,string containerName,Action<string> observer=null){
  this.observer=observer;
  IntPtr sid=IntPtr.Zero,list=IntPtr.Zero,handleData=IntPtr.Zero,caps=IntPtr.Zero,env=IntPtr.Zero;
  IntPtr inR=IntPtr.Zero,inW=IntPtr.Zero,outR=IntPtr.Zero,outW=IntPtr.Zero,errR=IntPtr.Zero,errW=IntPtr.Zero;
  Proc p=new Proc();bool listInited=false,assigned=false,ok=false;
  try{
   Data.Need(Environment.OSVersion.Platform==PlatformID.Win32NT&&IntPtr.Size==8,"Требуется Windows x64");
   token.ThrowIfCancellationRequested();
   Data.Need(System.Text.RegularExpressions.Regex.IsMatch(containerName,@"\AMotronicStudio\.Virtual405\.Run\.[0-9a-f]{32}\z"),"Не является временной изоляцией Studio");
   int hr=DeriveAppContainerSidFromAppContainerName(containerName,out sid);
   Data.Need(hr==0&&sid!=IntPtr.Zero,"Не удалось получить SID изолированного процесса");
   GrantOnlyStageRead(work,sid);
   var sc=new SecAttr{Size=(uint)Marshal.SizeOf(typeof(SecAttr)),Inherit=true};
   Windows(CreatePipe(out inR,out inW,ref sc,4096),"Pipe input");
   Windows(CreatePipe(out outR,out outW,ref sc,4096),"Pipe output");
   Windows(CreatePipe(out errR,out errW,ref sc,4096),"Pipe observer");
   foreach(IntPtr h in new[]{inW,outR,errR})Windows(SetHandleInformation(h,ParentNotInherited,0),"Non-inheritable parent pipe");
   handleData=Marshal.AllocHGlobal(IntPtr.Size*3);Marshal.WriteIntPtr(handleData,0,inR);Marshal.WriteIntPtr(handleData,IntPtr.Size,outW);Marshal.WriteIntPtr(handleData,IntPtr.Size*2,errW);
   caps=Marshal.AllocHGlobal(Marshal.SizeOf(typeof(SecCaps)));Marshal.StructureToPtr(new SecCaps{Sid=sid},caps,false);
   IntPtr size=IntPtr.Zero;InitializeProcThreadAttributeList(IntPtr.Zero,2,0,ref size);
   Data.Need(size.ToInt64()>0&&size.ToInt64()<1000000,"Некорректный список разрешённых дескрипторов");
   list=Marshal.AllocHGlobal(size);Windows(InitializeProcThreadAttributeList(list,2,0,ref size),"InitializeProcThreadAttributeList");listInited=true;
   Windows(UpdateProcThreadAttribute(list,0,HandleListAttr,handleData,Size(IntPtr.Size*3),IntPtr.Zero,IntPtr.Zero),"Only three anonymous pipe handles");
   Windows(UpdateProcThreadAttribute(list,0,CapAttr,caps,Size(Marshal.SizeOf(typeof(SecCaps))),IntPtr.Zero,IntPtr.Zero),"AppContainer without capabilities");
   job=CreateJobObjectW(IntPtr.Zero,IntPtr.Zero);Windows(job!=IntPtr.Zero,"CreateJobObject");
   var limits=new JobLimits();
   limits.Basic.Flags=0x2|0x8|0x100|0x2000;limits.Basic.Time=350000000L;limits.Basic.Active=1;limits.Process=new UIntPtr(256u*1024u*1024u);
   Windows(SetInformationJobObject(job,9,ref limits,(uint)Marshal.SizeOf(typeof(JobLimits))),"Set Job: 35 s CPU, 256 MiB, one process");
   var exe=Path.Combine(work,"MotronicStockR3Worker.exe");var rw=new StringBuilder(Quote(exe)+" boot.csv");
   var start=new StartEx{Start=new Start{Size=(uint)Marshal.SizeOf(typeof(StartEx)),Flags=NeedStd,StdIn=inR,StdOut=outW,StdErr=errW},Attr=list};
   var sysroot=Environment.GetEnvironmentVariable("SystemRoot");
   Data.Need(!String.IsNullOrEmpty(sysroot),"Нет пути Windows");
   var local=Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
   var user=Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
   IntPtr folder=IntPtr.Zero;
   try{
    int result=GetAppContainerFolderPath(new SecurityIdentifier(sid).Value,out folder);
    Data.Need(result==0&&folder!=IntPtr.Zero,"Нет папки разрешённого временного профиля Windows");
    var ac=Marshal.PtrToStringUni(folder);Data.Need(!String.IsNullOrEmpty(ac)&&!String.IsNullOrEmpty(local)&&!String.IsNullOrEmpty(user),"Не определены обязательные пути изоляции");
    var t=Path.Combine(ac,"Temp");
    var envFields=new[]{"LOCALAPPDATA="+local,"SystemDrive="+Path.GetPathRoot(sysroot).TrimEnd('\\'),"SystemRoot="+sysroot,"TEMP="+t,"TMP="+t,"USERPROFILE="+user,"WINDIR="+sysroot};
    env=Marshal.StringToHGlobalUni(String.Join("\0",envFields)+"\0\0");
   }finally{if(folder!=IntPtr.Zero)Marshal.FreeCoTaskMem(folder);}
   Windows(CreateProcessW(exe,rw,IntPtr.Zero,IntPtr.Zero,true,Suspended|NoWindow|Ext|UnicodeEnv,env,work,ref start,out p),"CreateProcessW suspended AppContainer");
   Windows(AssignProcessToJobObject(job,p.Process),"AssignProcessToJobObject before resume");
   assigned=true; proc=p.Process; p.Process=IntPtr.Zero; ProcessId=p.Id;
   VerifyToken(proc);IsolationConfirmed=true;
   Drop(ref inR);Drop(ref outW);Drop(ref errW);
   rx=new FileStream(new SafeFileHandle(outR,true),FileAccess.Read,4096,false);outR=IntPtr.Zero;
   err=new FileStream(new SafeFileHandle(errR,true),FileAccess.Read,4096,false);errR=IntPtr.Zero;
   tx=new StreamWriter(new FileStream(new SafeFileHandle(inW,true),FileAccess.Write,4096,false),Encoding.ASCII){AutoFlush=true,NewLine="\n"};inW=IntPtr.Zero;
   drain=new Thread(Drain){IsBackground=true};drain.Start();
   wall=new Timer(_=>StopFor(WorkerStopOrigin.WallDeadline),null,45000,Timeout.Infinite);cancelled=token.Register(()=>StopFor(WorkerStopOrigin.UserCancellation));
   token.ThrowIfCancellationRequested();
   Windows(ResumeThread(p.Thread)!=UInt32.MaxValue,"ResumeThread");
   ok=true;
  }finally{
   if(!ok) {
    if(!assigned&&p.Process!=IntPtr.Zero)TerminateProcess(p.Process,125);
    Dispose();
   }
   Drop(ref p.Thread);Drop(ref p.Process);Drop(ref inR);Drop(ref inW);Drop(ref outR);Drop(ref outW);Drop(ref errR);Drop(ref errW);
   if(env!=IntPtr.Zero)Marshal.FreeHGlobal(env);
   if(listInited)DeleteProcThreadAttributeList(list);
   if(list!=IntPtr.Zero)Marshal.FreeHGlobal(list);
   if(caps!=IntPtr.Zero)Marshal.FreeHGlobal(caps);
   if(handleData!=IntPtr.Zero)Marshal.FreeHGlobal(handleData);
   if(sid!=IntPtr.Zero)FreeSid(sid);
  }
 }
 // Only the map monitor renews its budget after a full, verified block.
 // Job restrictions remain in force between renewals, including hangs.
 [DllImport("kernel32.dll",SetLastError=true)]
 static extern bool GetProcessTimes(IntPtr h,out long a,out long b,out long kernel,out long user);
 internal void ProgressBudget(){
  long a,b,k,u;
  Windows(GetProcessTimes(proc,out a,out b,out k,out u),"Read worker CPU");
  var next=new JobLimits();
  next.Basic.Flags=0x2|0x8|0x100|0x2000;next.Basic.Active=1;
  next.Process=new UIntPtr(256u*1024u*1024u);
  next.Basic.Time=checked(u+350000000L);
  Windows(SetInformationJobObject(job,9,ref next,(uint)Marshal.SizeOf(typeof(JobLimits))),"Renew verified map window");
  wall.Change(45000,Timeout.Infinite);
 }
 public string ReadLine(){
  using(var s=new MemoryStream()){
   while(s.Length<256){int q=rx.ReadByte();if(q<0){if(s.Length==0)return null;throw new InvalidDataException("Неполная строка от VM");}
    if(q=='\n')return Encoding.ASCII.GetString(s.ToArray()).TrimEnd('\r');
    if(q!='\r'&&(q<32||q>126))throw new InvalidDataException("Некорректные байты от VM");s.WriteByte((byte)q);
   }throw new InvalidDataException("Строка VM сверх лимита");
  }
 }
 public void Send(string frame){Data.Need(frame.Length<200,"Строка входа сверх предела");tx.WriteLine(frame);}
 void Drain(){
  using(var dst=new MemoryStream())try{
   var b=new byte[4096];var parser=observer==null?null:new NativeObserverFramer(observer,observer.Target is ContinuousStand);
   int n;while((n=err.Read(b,0,b.Length))>0){
    if(dst.Length+n>ErrorCap){observationFailure="Превышен общий объём журнала VM";ErrorOverflow=true;StopFor(WorkerStopOrigin.ErrorLogCap);break;}
    dst.Write(b,0,n);if(parser!=null)parser.Push(b,n);
   }
  }catch(IOException){}catch(ObjectDisposedException){}catch(InvalidDataException x){observationFailure=x.Message;ErrorOverflow=true;StopFor(WorkerStopOrigin.ErrorLogFraming);}finally{errorBytes=dst.ToArray();}
 }
 void StopFor(WorkerStopOrigin origin){
  lock(sync){if(job!=IntPtr.Zero){
   bool active=proc!=IntPtr.Zero&&WaitForSingleObject(proc,0)==WaitTimeout;
   bool ok=TerminateJobObject(job,126);
   // Retain the first observed active+successful stop; later Dispose must not relabel it.
   if(stopOrigin==WorkerStopOrigin.None||(!(stopSucceeded&&stopSawRunning)&&ok&&active)){
    stopOrigin=origin;stopSucceeded=ok;stopSawRunning=active;
   }
  }}
 }
 public void Stop(){StopFor(WorkerStopOrigin.Other);}
 internal WorkerExitSnapshot PeekExit(){
  lock(sync){
   uint wait=proc==IntPtr.Zero?WaitUnknown:WaitForSingleObject(proc,0);
   uint status=0;bool have=wait==WaitOk&&GetExitCodeProcess(proc,out status);
   return new WorkerExitSnapshot{Pid=ProcessId,IsolationConfirmed=IsolationConfirmed,PollResult=wait,
    State=wait==WaitOk?WorkerHandleState.Exited:wait==WaitTimeout?WorkerHandleState.Running:WorkerHandleState.Unknown,
    NativeStatus=status,HasExitCode=have,Origin=stopOrigin,StopSucceeded=stopSucceeded,
    StopSawRunning=stopSawRunning,ShutdownTimedOut=shutdownTimedOut};
  }
 }
 public uint Join(){
  uint wait=WaitForSingleObject(proc,3000);
  lock(sync){shutdownTimedOut=wait==WaitTimeout;}
  Windows(wait==WaitOk,"Worker did not exit");
  uint code;Windows(GetExitCodeProcess(proc,out code),"GetExitCodeProcess");
  Data.Need(drain.Join(2000)&&!ErrorOverflow,"Некорректное завершение журнала VM");
  return code;
 }
 public void Dispose(){
  if(wall!=null){wall.Dispose();wall=null;}
  cancelled.Dispose();StopFor(WorkerStopOrigin.Dispose);
  if(proc!=IntPtr.Zero)WaitForSingleObject(proc,1500);
  if(drain!=null)drain.Join(1200);
  if(tx!=null){try{tx.Dispose();}catch(IOException){}tx=null;}
  if(rx!=null){rx.Dispose();rx=null;}if(err!=null){err.Dispose();err=null;}
  lock(sync){Drop(ref proc);Drop(ref job);}
 }
}
}