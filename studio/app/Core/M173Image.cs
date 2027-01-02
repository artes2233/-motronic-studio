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
    internal sealed record Report(string Status, string Source, string Engine, string? Reason,
        string? Sha256, string? Hardware, string? Software, int Revision,
        long? Instructions=null, long? Cycles=null, string? Stop=null,
        long? AdcSamples=null, string? Rom=null, string? ClockoutHz=null);

    internal static Report Missing(string reason, int revision, string? sha=null, Info? info=null) =>
        new("UNAVAILABLE","NONE","NOT_RUN",reason,sha,info?.Hardware,info?.Software,revision);

    internal static async Task<Report> Probe(byte[] image, int revision)
    {
        var sha=Sha(image); var info=Inspect(image);
        if(info is not { CpuProbeEligible: true }) return Missing("UNQUALIFIED_IMAGE",revision,sha,info);
        string dir=Path.Combine(Path.GetTempPath(),"MotronicM173Cpu-"+Guid.NewGuid().ToString("N"));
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
                await p.StandardInput.WriteAsync("RUN_CPU_STEPS 64\nBYE\n");
                p.StandardInput.Close();
                await p.WaitForExitAsync(timeout.Token);
                string stdout=await output; _=await error;
                if(p.ExitCode!=0 || !File.ReadAllBytes(rom).AsSpan().SequenceEqual(image))
                    return Missing("WORKER_REJECTED",revision,sha,info);
                var lines=stdout.Split('\n').Select(x=>x.Trim()).Where(x=>x.Length>0).ToArray();
                if(lines.Length!=3 || lines[2]!="BYE" || !lines[0].StartsWith("M173_CPU_STATUS ",StringComparison.Ordinal)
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
                    steps,cycles,stop,adc,V("ROM"),V("clockout_hz"));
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
        byte[] image; int revision; string sha; M173Image.Info? info;
        lock(_gate)
        {
            revision=_fw.Revision;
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
                return _fw.Block.Id=="m17_660" && _fw.Revision==revision && _fw.Sha==sha && _ecu==null && _car==null
                    ? report : M173Image.Missing("SESSION_CHANGED",revision,sha,info);
        }
        finally { Interlocked.Exchange(ref _m173ProbeRunning,0); }
    }
}
