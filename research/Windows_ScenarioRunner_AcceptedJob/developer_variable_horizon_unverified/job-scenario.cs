using System;
using System.ComponentModel;
using System.Runtime.InteropServices;
using System.Text;
public static class MotronicScenarioJob {
    const uint Suspended=4, NoWindow=0x08000000, Timeout=258;
    [StructLayout(LayoutKind.Sequential)] struct Basic {
        public long ProcessTime,JobTime; public uint Flags; public UIntPtr MinWS,MaxWS;
        public uint Active; public UIntPtr Affinity; public uint Priority,Scheduling;
    }
    [StructLayout(LayoutKind.Sequential)] struct IOCounters {
        public ulong Rops,Wops,Oops,RBytes,WBytes,OBytes;
    }
    [StructLayout(LayoutKind.Sequential)] struct Extended {
        public Basic Limit; public IOCounters IO; public UIntPtr Process,Job,PeakProcess,PeakJob;
    }
    [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)] struct Start {
        public uint cb; public string Reserved,Desktop,Title; public uint X,Y,XS,YS,XC,YC,Fill,Flags;
        public ushort Show,Reserved2; public IntPtr ReservedBytes,StdIn,StdOut,StdErr;
    }
    [StructLayout(LayoutKind.Sequential)] struct Proc {
        public IntPtr Process,Thread; public uint Id,Tid;
    }
    [DllImport("kernel32",SetLastError=true)] static extern IntPtr CreateJobObjectW(IntPtr a,IntPtr name);
    [DllImport("kernel32",SetLastError=true)] static extern bool SetInformationJobObject(IntPtr j,int c,ref Extended e,uint n);
    [DllImport("kernel32",CharSet=CharSet.Unicode,SetLastError=true)] static extern bool CreateProcessW(string app,StringBuilder line,IntPtr pa,IntPtr ta,bool inherit,uint flags,IntPtr env,string cwd,ref Start si,out Proc pi);
    [DllImport("kernel32",SetLastError=true)] static extern bool AssignProcessToJobObject(IntPtr j,IntPtr p);
    [DllImport("kernel32",SetLastError=true)] static extern uint ResumeThread(IntPtr t);
    [DllImport("kernel32",SetLastError=true)] static extern uint WaitForSingleObject(IntPtr h,uint ms);
    [DllImport("kernel32",SetLastError=true)] static extern bool GetExitCodeProcess(IntPtr h,out uint code);
    [DllImport("kernel32",SetLastError=true)] static extern bool TerminateProcess(IntPtr h,uint code);
    [DllImport("kernel32")] static extern bool CloseHandle(IntPtr h);
    static Exception Fail(){return new Win32Exception(Marshal.GetLastWin32Error());}
    static string Q(string path){
        if(path.IndexOfAny(new char[]{'"','\r','\n','\0'})>=0 || path.EndsWith("\\"))throw new ArgumentException("invalid argument");
        return "\"" + path + "\"";
    }
    public static uint RunPinned(string exe,string rom,string mask,string tape,string output,int duration){
        if(duration<2000000 || duration>80000000)throw new ArgumentOutOfRangeException("duration");
        // All arguments fixed by the caller's hash-pinned staged fixture, never web inputs.
        if(IntPtr.Size!=8)throw new PlatformNotSupportedException("AMD64 PowerShell required");
        IntPtr job=CreateJobObjectW(IntPtr.Zero,IntPtr.Zero);
        if(job==IntPtr.Zero)throw Fail();
        Proc p=new Proc(); bool assigned=false;
        try {
            Extended e=new Extended();
            e.Limit.Flags=0x2|0x8|0x100|0x2000; // PROCESS_TIME|ACTIVE_PROCESS|PROCESS_MEMORY|KILL_ON_JOB_CLOSE
            e.Limit.ProcessTime=120000000L;e.Limit.Active=1;e.Process=new UIntPtr(768u*1024u*1024u);
            if(!SetInformationJobObject(job,9,ref e,(uint)Marshal.SizeOf(typeof(Extended))))throw Fail();
            Start s=new Start();s.cb=(uint)Marshal.SizeOf(typeof(Start));
            var line=new StringBuilder(Q(exe)+" "+Q(rom)+" "+Q(mask)+" "+Q(tape)+" "+Q(output)+" "+duration.ToString(System.Globalization.CultureInfo.InvariantCulture));
            if(!CreateProcessW(exe,line,IntPtr.Zero,IntPtr.Zero,false,Suspended|NoWindow,IntPtr.Zero,output,ref s,out p))throw Fail();
            if(!AssignProcessToJobObject(job,p.Process))throw Fail();
            assigned=true;
            if(ResumeThread(p.Thread)==UInt32.MaxValue)throw Fail();
            var wait=WaitForSingleObject(p.Process,16000);
            if(wait==Timeout)throw new TimeoutException("16 s wall timeout");
            if(wait!=0)throw Fail();
            uint exit;if(!GetExitCodeProcess(p.Process,out exit))throw Fail();
            return exit;
        } finally {
            if(!assigned && p.Process!=IntPtr.Zero) TerminateProcess(p.Process,125);
            CloseHandle(job); // kills assigned worker even on error/timeout
            if(p.Thread!=IntPtr.Zero)CloseHandle(p.Thread);
            if(p.Process!=IntPtr.Zero){WaitForSingleObject(p.Process,1000);CloseHandle(p.Process);}
        }
    }
}
