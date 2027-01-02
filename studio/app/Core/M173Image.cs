using System.Diagnostics;
using System.Globalization;
using System.Security.Cryptography;

namespace MotronicApp;

/// <summary>Identification from the late 64 KiB file header, kept separate from
/// exact archive admission. A header is not proof of provenance or runtime capability.</summary>
internal static class M173Image
{
    internal sealed record Info(string Hardware, string Software, string Bmw, string Identity,
        string? EngineHint, bool ExactArchive, bool CpuProbeEligible);
    private static readonly Dictionary<string,(string Hw,string Sw,string Bmw)> Qualified =
        new(StringComparer.Ordinal)
    {
        ["92307b09c3573b0b95fc925ecdabf13f4f28b5baa5565bf2eaed80a31c417daf"] = ("0261203660","1267355934","1432521"),
        ["50e30e78bf4af8ec78658d3a1c46cc979d68e56ee9a05e4c622abf59d5f0f530"] = ("0261203661","1267358788","1432060"),
        ["119440ac26873b94d871f5131676266c38193dd12895bccf5498c859e8df7a8c"] = ("0261203661","1267358788","1432060"),
    };
    internal static string Sha(byte[] d) => Convert.ToHexString(SHA256.HashData(d)).ToLowerInvariant();
    internal static Info? Inspect(byte[] d)
    {
        if(d.Length!=65536 || Block.M17Header(d) is not {} h) return null;
        bool exact=Qualified.TryGetValue(Sha(d),out var q) && q==(h.Hw,h.Sw,h.Bmw);
        // These are the nominal applications of the two verified archive
        // identity triples, not an assessment of the physical engine attached.
        string? hint=(h.Hw,h.Sw,h.Bmw) switch
        {
            ("0261203660","1267355934","1432521") => "M43 B16 (по идентификатору файла)",
            ("0261203661","1267358788","1432060") => "M43 B18 (по идентификатору файла)",
            _ => null
        };
        return new Info(h.Hw,h.Sw,h.Bmw,exact?"EXACT_ARCHIVE":"HEADER_ONLY",hint,exact,exact);
    }

    /// <summary>A one-shot CPU observation, never a coupled engine or a
    /// session telemetry frame. Only the same exact archive images the worker admits.</summary>
    internal sealed record MapCell(int Body,int Index);
    internal sealed record Coverage(string Source,string Scope,string RunId,MapCell[] Cells);

    // Coverage is from the same one-shot worker. Unknown/unsupported is null,
    // while an authenticated "NONE" from that process is a measured empty set.
    private static Coverage? ReadCoverage(string line,string sha,Info info,long? steps,long? cycles,string? stop,string run)
    {
        var parts=line.Split(' ',StringSplitOptions.RemoveEmptyEntries);
        if(parts.Length!=13 || parts[0]!="M173_MAP_READS")return null;
        var f=new Dictionary<string,string>(StringComparer.Ordinal);
        foreach(var s in parts.Skip(1)){var a=s.Split('=',2);if(a.Length!=2||!f.TryAdd(a[0],a[1]))return null;}
        string? V(string k)=>f.GetValueOrDefault(k);
        if(V("source")!="CPU_MOVC_COVERAGE" || V("scope")!="RESET_TO_STATUS" || V("sha256")!=sha
            || V("board")!=info.Hardware[^3..] || V("sw")!=info.Software || V("stop")!=stop
            || V("instructions")!=steps?.ToString(CultureInfo.InvariantCulture) || V("cycles")!=cycles?.ToString(CultureInfo.InvariantCulture)
            || V("engine")!="NOT_RUN" || V("live_cursor")!="UNAVAILABLE" || V("cells") is not {} text
            || !int.TryParse(V("count"),NumberStyles.None,CultureInfo.InvariantCulture,out int count)||count>5067)return null;
        if(text=="NONE")return count==0 ? new Coverage("CPU_MOVC_COVERAGE","RESET_TO_STATUS",run,Array.Empty<MapCell>()) : null;
        if(count==0)return null;
        var limits=Block.All.Single(b=>b.Id=="m17_660").Areas;
        var cells=new List<MapCell>();var seen=new HashSet<MapCell>();
        static bool H(string s,out int n){n=0;return s.Length is >0 and <=4 && int.TryParse(s,NumberStyles.AllowHexSpecifier,CultureInfo.InvariantCulture,out n);}
        foreach(var item in text.Split(','))
        {
            var a=item.Split(':');
            if(a.Length!=2||!H(a[0],out int body)||!H(a[1],out int index))return null;
            // All late map bodies in this catalog have one byte per cell.
            if(!(body==0x5324&&index<5) && !limits.Any(m=>m.At==body&&index<m.Len))return null;
            var cell=new MapCell(body,index);
            if(!seen.Add(cell)||seen.Count>count)return null;
            cells.Add(cell);
        }
        return cells.Count==count ? new Coverage("CPU_MOVC_COVERAGE","RESET_TO_STATUS",run,cells.ToArray()) : null;
    }

    internal sealed record PinLatch(long Edges,long CompleteLow,long ZeroWidth,bool OpenLow);
    internal sealed record PortObservation(string Source,string Scope,string RunId,PinLatch P12,PinLatch P13,PinLatch P15,
        string S500,string PhysicalSpark);
    static PortObservation? ReadPortObservation(string line,string sha,Info info,long? steps,long? cycles,string? stop,string run)
    {
        var p=line.Split(' ',StringSplitOptions.RemoveEmptyEntries);
        if(p.Length!=15||p[0]!="M173_PORT_OBS")return null;
        var f=new Dictionary<string,string>(StringComparer.Ordinal);
        foreach(var s in p.Skip(1)){var a=s.Split('=',2);if(a.Length!=2||!f.TryAdd(a[0],a[1]))return null;}
        string? V(string key)=>f.GetValueOrDefault(key);
        if(V("source")!="CPU_PIN_LATCH"||V("scope")!="RESET_TO_STATUS"||V("sha256")!=sha||
            V("board")!=info.Hardware[^3..]||V("sw")!=info.Software||V("stop")!=stop||
            V("instructions")!=steps?.ToString(CultureInfo.InvariantCulture)||V("cycles")!=cycles?.ToString(CultureInfo.InvariantCulture)||
            V("engine")!="NOT_RUN"||V("s500")!="UNAVAILABLE"||V("physical_spark")!="UNAVAILABLE")return null;
        PinLatch? Parse(string key)
        {
            var a=V(key)?.Split('/');
            if(a is not {Length:4})return null;
            var n=new long[4];
            for(int i=0;i<4;i++)if(!long.TryParse(a[i],NumberStyles.None,CultureInfo.InvariantCulture,out n[i])||n[i]<0||n[i]>1_000_000)return null;
            if(n[3]>1||n[0]!=2*(n[1]+n[2])+n[3])return null;
            return new PinLatch(n[0],n[1],n[2],n[3]==1);
        }
        var p12=Parse("p12");var p13=Parse("p13");var p15=Parse("p15");
        if(p12==null||p13==null||p15==null)return null;
        return new("CPU_PIN_LATCH","RESET_TO_STATUS",run,p12,p13,p15,"UNAVAILABLE","UNAVAILABLE");
    }

    internal sealed record Report(string Status, string Source, string Engine, string? Reason,
        string? Sha256, string? Hardware, string? Software, int Revision,
        long? Instructions=null, long? Cycles=null, string? Stop=null,
        long? AdcSamples=null, string? Rom=null, string? ClockoutHz=null, string? RunId=null, Coverage? MapReads=null, PortObservation? PortReads=null);

    internal static Report Missing(string reason, int revision, string? sha=null, Info? info=null) =>
        new("UNAVAILABLE","NONE","NOT_RUN",reason,sha,info?.Hardware,info?.Software,revision);

    internal static async Task<Report> Probe(byte[] image, int revision)
    {
        var sha=Sha(image); var info=Inspect(image);
        if(info is not { CpuProbeEligible: true }) return Missing("UNQUALIFIED_IMAGE",revision,sha,info);
        string run=Guid.NewGuid().ToString("N");
        string dir=Path.Combine(Path.GetTempPath(),"MotronicM173Cpu-"+run);
        try
        {
            if(!Res.Has("worker") || !Res.Has("mask17.bin")) return Missing("WORKER_UNAVAILABLE",revision,sha,info);
            string worker=Res.Unpack("worker",OperatingSystem.IsWindows()?"ecu7951.exe":"ecu7951");
            string mask=Res.Unpack("mask17.bin","mask17.bin");
            Directory.CreateDirectory(dir);
            string rom=Path.Combine(dir,"image.bin");
            File.WriteAllBytes(rom,image);
            var start=new ProcessStartInfo(worker)
            {
                UseShellExecute=false, CreateNoWindow=true, RedirectStandardInput=true,
                RedirectStandardOutput=true, RedirectStandardError=true, WorkingDirectory=dir
            };
            foreach(string a in new[]{"--rom",rom,"--mask",mask,"--m173-board",info.Hardware[^3..]})start.ArgumentList.Add(a);
            using var p=Process.Start(start);
            if(p==null)return Missing("WORKER_UNAVAILABLE",revision,sha,info);
            try
            {
                var output=p.StandardOutput.ReadToEndAsync();
                var error=p.StandardError.ReadToEndAsync();
                using var timeout=new CancellationTokenSource(TimeSpan.FromSeconds(8));
                // Fixed diagnostic only. No mutable CPU input, start, map, or transport command.
                await p.StandardInput.WriteAsync("RUN_CPU_STEPS 64\nM173_MAP_READS\nM173_PORT_OBS\nBYE\n");
                p.StandardInput.Close();
                await p.WaitForExitAsync(timeout.Token);
                string stdout=await output; _=await error;
                if(p.ExitCode!=0 || !File.ReadAllBytes(rom).AsSpan().SequenceEqual(image))
                    return Missing("WORKER_REJECTED",revision,sha,info);
                var lines=stdout.Split('\n').Select(x=>x.Trim()).Where(x=>x.Length>0).ToArray();
                if(lines.Length!=5 || lines[4]!="BYE" || !lines[0].StartsWith("M173_CPU_STATUS ",StringComparison.Ordinal)
                   || !lines[1].StartsWith("M173_CPU_STATUS ",StringComparison.Ordinal))
                    return Missing("UNQUALIFIED_STATUS",revision,sha,info);
                var fields=lines[1].Split(' ',StringSplitOptions.RemoveEmptyEntries).Skip(1)
                    .Select(x=>x.Split('=',2)).ToArray();
                if(fields.Any(x=>x.Length!=2)||fields.Select(x=>x[0]).Distinct().Count()!=fields.Length)
                    return Missing("UNQUALIFIED_STATUS",revision,sha,info);
                var kv=fields.ToDictionary(x=>x[0],x=>x[1],StringComparer.Ordinal);
                string? V(string k)=>kv.TryGetValue(k,out var value)?value:null;
                long? L(string k)=>long.TryParse(V(k),NumberStyles.None,CultureInfo.InvariantCulture,out var n)&&n>=0?n:null;
                string? stop=V("stop"); var steps=L("instructions"); var cycles=L("cycles"); var adc=L("adc_samples");
                if(V("board")!=info.Hardware[^3..] || V("sw")!=info.Software || V("cpu")!="SAB80C535"
                    || V("source")!="CPU_ONLY" || V("engine")!="NOT_RUN" || V("ROM")!="UNCHANGED"
                    || steps is null or >64 || cycles is null || adc is null
                    || stop is not ("READY" or "EXTERNAL_OUTPUT_UNMODELED" or "EXTERNAL_INPUT_UNAVAILABLE"
                        or "RAM_UNAVAILABLE" or "ADC_UNAVAILABLE" or "SERIAL_UNAVAILABLE" or "SFR_UNAVAILABLE"
                        or "WATCHDOG_RESET" or "CPU_UNAVAILABLE"))
                    return Missing("UNQUALIFIED_STATUS",revision,sha,info);
                return new Report("OBSERVED","CPU_ONLY","NOT_RUN",null,sha,info.Hardware,info.Software,revision,
                    steps,cycles,stop,adc,V("ROM"),V("clockout_hz"),run,ReadCoverage(lines[2],sha,info,steps,cycles,stop,run),ReadPortObservation(lines[3],sha,info,steps,cycles,stop,run));
            }
            catch(OperationCanceledException) { return Missing("WORKER_TIMEOUT",revision,sha,info); }
            finally { if(!p.HasExited) try { p.Kill(entireProcessTree:true); } catch(InvalidOperationException) {} }
        }
        catch(Exception e) when(e is IOException or InvalidOperationException or UnauthorizedAccessException or System.ComponentModel.Win32Exception)
        {
            return Missing("WORKER_UNAVAILABLE",revision,sha,info);
        }
        finally { try { if(Directory.Exists(dir)) Directory.Delete(dir,true); } catch(IOException) {} catch(UnauthorizedAccessException) {} }
    }
}

public sealed partial class Session
{
    private int _m173ProbeRunning;

    /// <summary>One read-only CPU reset-prefix observation from the current
    /// untouched image. It is isolated from frames and never starts the engine.
    /// Neither the initial nor the returned result can survive a changed project.</summary>
    internal async Task<object> ProbeM173Cpu()
    {
        byte[] image; int revision; long generation; string sha; M173Image.Info? info;
        lock(_gate)
        {
            revision=_fw.Revision; generation=_fw.OpenGeneration;
            if(_fw.Block.Id!="m17_660")return M173Image.Missing("WRONG_PROFILE",revision);
            image=_fw.Original(); sha=M173Image.Sha(image); info=M173Image.Inspect(image);
            if(_ecu!=null || _car!=null)return M173Image.Missing("SESSION_ACTIVE",revision,sha,info);
            if(_fw.Sha!=sha)return M173Image.Missing("IMAGE_CHANGED",revision,_fw.Sha,info);
            if(info is not {CpuProbeEligible:true})return M173Image.Missing("UNQUALIFIED_IMAGE",revision,sha,info);
            if(Interlocked.CompareExchange(ref _m173ProbeRunning,1,0)!=0)return M173Image.Missing("BUSY",revision,sha,info);
        }
        try
        {
            var report=await M173Image.Probe(image,revision);
            lock(_gate)
                return _fw.OpenGeneration==generation && _fw.Block.Id=="m17_660" && _fw.Revision==revision && _fw.Sha==sha && _ecu==null && _car==null
                    ? report : M173Image.Missing("SESSION_CHANGED",revision,sha,info);
        }
        finally { Interlocked.Exchange(ref _m173ProbeRunning,0); }
    }
}
