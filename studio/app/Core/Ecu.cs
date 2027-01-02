using System.Diagnostics;
using System.Globalization;

namespace MotronicApp;

/// <summary>One live ECU. The bench and, later, a real Full Online ECU implement the same contract.</summary>
public interface IEcu : IDisposable
{
    string Kind { get; }
    /// <summary>Compare current bytes with expected, write, read back. Throws and leaves the old bytes on mismatch.</summary>
    void Write(int addr, byte[] expected, byte[] next);
    byte[] Read(int addr, int length);
}

public sealed record Frame(double T, double Rpm, double Tps, double AirGs, double Afr, double Ign, double Nm, double Ect,
    double Vbat, double LoadMs, int EcuRpm, int FuelWord, bool Cut, bool Start, bool Cranking, double Pedal, double Brake,
    int Resets, string Vars, double Wide, double Net, int IdleTarget, double IdleValve,
    int[] Adc, double Iat, int DwellRaw, int PurgeRaw, string Track,
    bool Kw, int[] Out, double LambdaVolt = double.NaN, double[]? Knock = null, int? Vanos = null) // Out: idle valve drive %, purge register, heater line (0 = on), injector test pulses, last mask, last pulse word
{
    /// <summary>Of the blocks without the tracker of 405: the correction by the oxygen sensor in percent, and whether the ECU follows the sensor now; null when it was not read.</summary>
    public double Loop { get; init; } = double.NaN;
    public bool? Listens { get; init; }
    /// <summary>What the output chip of M3.3.1 multiplies the injection by because of that sensor, percent, also while the loop is open.</summary>
    public double Corr { get; init; } = double.NaN;
    /// <summary>Siemens: the injection without the opening time of the injector, us.</summary>
    public double NetUs { get; init; } = double.NaN;
    /// <summary>Road speed, km/h, as the ECU of the 405 counts it for its limiter.</summary>
    public double Speed { get; init; } = double.NaN;
    /// <summary>M3.1: how far the ECU opens the valve of the tank vent, percent. While it is open vapour comes with the air, and the ECU does not learn.</summary>
    public double Vent { get; init; } = double.NaN;
    /// <summary>The gear at the moment the road speed was read, 0 when it cannot be told.</summary>
    public int Gear { get; init; }
    /// <summary>MS41: the tables the program has read in the last second, one bit each in the order of the catalogue, in hex.</summary>
    public string Uses { get; init; } = "";
    /// <summary>Motronic 1.3 and 1.7: the whole inner RAM of the processor, 256 bytes in hex.</summary>
    public string Cells { get; init; } = "";
    /// <summary>The live corrections that were on at this moment: spark of all cylinders in degrees, earlier is plus, and fuel in percent.</summary>
    public double LiveSpark { get; init; }
    public double LiveFuel { get; init; }
    /// <summary>The working point when it does not come from the cells of the ECU but from a recording.</summary>
    [System.Text.Json.Serialization.JsonIgnore] public TuneSet.Point? Seen { get; init; }
    /// <summary>The last reading of the air meter of 405 after its table, 4 to a kg/h: the table is known, so it tells the code of the converter. -1: not read.</summary>
    public int AirNow { get; init; } = -1;
    /// <summary>The steps of the calculation in this piece of time, as the bench wrote them down. Core/Why.cs reads them.</summary>
    [System.Text.Json.Serialization.JsonIgnore] public string Notes { get; init; } = "";
    /// <summary>One RAM byte from the tracker blocks, -1 when it is not known.</summary>
    public int Ram(int addr)
    {
        int at = 0;
        foreach (var (a, n) in ZeroCalLink.Blocks)
        {
            if (addr >= a && addr < a + n) { at += addr - a; return Track.Length >= at * 2 + 2 && Track[at * 2] != '-' ? Convert.ToInt32(Track.Substring(at * 2, 2), 16) : -1; }
            at += n;
        }
        return -1;
    }
}

/// <summary>Factory code of 405, 403, 400, the 413 family, the V8 blocks or Siemens MS40 on an emulated CPU, driving the engine model.</summary>
public sealed class VirtualEcu : IEcu
{
    private readonly Process _p;
    private readonly string _dir;
    private readonly bool _ds2;
    public string Kind => "virtual";

    /// <param name="car">The file as it was opened: the sensors and the idle valve of the bench are those it was made for (MS41, Motronic 1.3 and 1.7).</param>
    public VirtualEcu(byte[] image, Block block, byte[]? car = null)
    {
        string worker = Res.Unpack("worker", OperatingSystem.IsWindows() ? "ecu7951.exe" : "ecu7951");
        string mask = block.M17 == null ? Res.Unpack("mask.bin", "mask.bin") : Res.Unpack("mask17.bin", "mask17.bin");
        _dir = Path.Combine(Path.GetTempPath(), "MotronicStudio-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(_dir);
        string rom = Path.Combine(_dir, "image.bin");
        File.WriteAllBytes(rom, image);
        var i = new ProcessStartInfo(worker) { UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = true, RedirectStandardOutput = true };
        foreach (var a in new[] { "--rom", rom, "--mask", mask, "--meter", block.Meter.ToString("X4") }) i.ArgumentList.Add(a);
        if (block.Proto is { Tele: "404" }) i.ArgumentList.Add("--v8");
        if (block.Siemens) i.ArgumentList.Add("--ms40");
        else if (!block.Ms41 && block.Proto?.Knock is { } k) foreach (var a in new[] { "--knock", k.Zone.ToString("X"), k.Jump.ToString("X") }) i.ArgumentList.Add(a);
        if (block.M17 is { } m) { i.ArgumentList.Add("--m17"); i.ArgumentList.Add(FormattableString.Invariant($"{m.Of(car ?? image)},{block.Start:X},{block.End:X},{m.Meter:X},{m.Dead:X},{m.Kind}")); }
        if ((block.Ms41 || block.M17 != null) && car != null) { string own = Path.Combine(_dir, "car.bin"); File.WriteAllBytes(own, car); i.ArgumentList.Add("--car"); i.ArgumentList.Add(own); }
        _ds2 = block.Ms41 || block.OnTable; _p = Process.Start(i) ?? throw new InvalidOperationException("Виртуальный ЭБУ не запустился.");
    }

    /// <summary>MS41, Motronic 1.3 and 1.7: the bench is told where the tables lie and answers in every frame which of them the program has read in the last second.</summary>
    public void Watch(Block block) { if ((block.Ms41 || block.M17 != null) && Command("MAPS" + string.Concat(block.Areas.Select(a => $" {a.At:X} {a.Len}"))) is var r && !r.StartsWith("SET_OK", StringComparison.Ordinal)) throw new IOException(r); }
    public string Command(string text)
    {
        _p.StandardInput.Write(text + "\n");
        _p.StandardInput.Flush();
        return _p.StandardOutput.ReadLine() ?? throw new IOException("Виртуальный ЭБУ остановился.");
    }

    public byte[] Read(int addr, int length)
    {
        if (Live != null) return Live.Read(addr, length);
        if (Link is FrameBench fb) return fb.Read(addr, length, Wait);
        if (Link is ZeroCalLink z) return z.Read(addr - Firmware.CalStart + ZeroCalLink.Window, length, Wait);
        string r = Command(FormattableString.Invariant($"READ_CAL {addr:X4} {length}"));
        return r.StartsWith("CAL ", StringComparison.Ordinal) ? Convert.FromHexString(r[4..]) : throw new IOException(r);
    }

    public void Write(int addr, byte[] expected, byte[] next)
    {
        if (Live != null) { Live.Write(addr, expected, next); return; }
        if (Link is FrameBench fb) { fb.Write(addr, expected, next, Wait); return; }
        if (Link is ZeroCalLink z) { z.Write(addr - Firmware.CalStart + ZeroCalLink.Window, expected, next, Wait); return; }
        string hex = Convert.ToHexString(next).ToLowerInvariant();
        string r = Command($"WRITE_CAL {addr:X4} {Convert.ToHexString(expected).ToLowerInvariant()} {hex}");
        if (r != "WROTE " + hex) throw new IOException("ЭБУ не подтвердил запись: " + r);
    }

    /// <summary>Full Online online: R3-R6 of 405, 403 and 400, or the frame Full Online of MS40, 413, 506 and the V8 (FrameBench).</summary>
    public ILiveLink? Link { get; private set; }
    /// <summary>MS41 with our addition: edits go into the copies in RAM and the cells of the tracker come out over the emulated line.</summary>
    public Ds2Bench? Live { get; private set; }
    public Action<Frame>? OnNotes { get; set; } // every piece with notes, none is left out
    /// <summary>Ask the bench to write down how it comes to every spark and injection. False: not known for this program.</summary>
    /// <param name="tables">MS41: the tables whose cells are wanted, places in the calibration in hex.</param>
    public bool Explain(string tables = "") => Command("WHY 1" + tables).StartsWith("SET_OK", StringComparison.Ordinal);
    private Frame Told(string line) { var f = Parse(line); if (f.Notes.Length > 0) OnNotes?.Invoke(f); return f; }
    public Action<Frame>? OnFrame { get; set; } // every piece of engine life, also the ones spent waiting for the wire

    public Frame Run(int slots)
    {
        if (Link != null) for (; slots > 1; slots--) Run(1); // look at the wire every 40 ms
        string line = Command("RUN_SLOTS " + slots);
        var f = Told(line); if (Live != null) { Live.Take(f.T, Sent(line)); if (Live.Track != "") f = f with { Track = Live.Track }; } // the tracker knows what came over the wire
        if (Link != null)
        {
            Link.Tick(f.T, Sent(line)); (Link as ZeroCalLink)?.Points.Clear();
            (Link as FrameBench)?.Keep(f.T, Wait);
            f = f with { Track = Link.Snapshot(f.T) }; // from here on the tracker knows only what came over the wire
        }
        return f;
    }
    /// <summary>MS41: one question of the workshop tester over the emulated line, DS2. The body of the answer, null when there is none or its sum is wrong. With Full Online the stream stops for it and goes on.</summary>
    public byte[]? Ds2(byte[] body)
    {
        if (Live != null) return Live.Question(body);
        string r = Command($"DS2 {Convert.ToHexString(body).ToLowerInvariant()}"); if (!r.StartsWith("DS2 12", StringComparison.Ordinal)) return null;
        var a = Convert.FromHexString(r[4..].Trim()); return a.Length > 3 && a[1] == a.Length ? a[2..^1] : null;
    }
    /// <summary>Same as Run, but an open workshop session is kept alive the way DIS does it: one acknowledge after another.</summary>
    public Frame Hold(int slots) => _ds2 ? Run(slots) : Told(Command("KW71_HOLD " + slots));
    internal static byte[] Sent(string line)
    {
        int i = line.IndexOf(" line=", StringComparison.Ordinal);
        if (i < 0) return Array.Empty<byte>();
        int end = line.IndexOf(' ', i + 6);
        return Convert.FromHexString(end < 0 ? line[(i + 6)..] : line[(i + 6)..end]);
    }
    private (double, byte[]) Wait()
    {
        string line = Command("RUN_SLOTS 1");
        var f = Told(line);
        OnFrame?.Invoke(f with { Track = Link?.Snapshot(f.T) ?? f.Track });
        return (f.T, Sent(line));
    }
    /// <summary>Switch the running Full Online image to online mode over the emulated K-line.</summary>
    public void GoOnline(Block block, int baud)
    {
        if (block.Ms41) { Live = new Ds2Bench(block, Command); return; }
        long bit = 120_000_000L / baud;
        if (block.Proto != null) // the frame Full Online: MS40, 413, 506 and the V8 on this bench
        {
            var f = new FrameBench(block, baud, b => { string r = Command($"KSEND {Convert.ToHexString(b).ToLowerInvariant()} {bit} 0"); if (r != "KSENT") throw new IOException(r); });
            f.Enter(Wait); Link = f; return;
        }
        ZeroCalLink link = null!;
        link = new ZeroCalLink(block, baud, b =>
        {
            int gap = link.SlowBytes ? 48_000 : 0;
            string r = Command($"KSEND {Convert.ToHexString(b).ToLowerInvariant()} {bit} {gap}");
            if (r != "KSENT") throw new IOException(r);
        }) { Stream = Environment.GetEnvironmentVariable("MOTRONIC_STREAM") == "1" };
        link.Enter(Wait);
        Link = link;
    }

    internal static Frame Parse(string line)
    {
        if (!line.StartsWith("FRAME ", StringComparison.Ordinal)) throw new IOException("Неожиданный ответ ЭБУ: " + line);
        var f = new Dictionary<string, string>();
        foreach (var t in line.Split(' ')) { int e = t.IndexOf('='); if (e > 0) f[t[..e]] = t[(e + 1)..]; }
        double N(string k) => double.TryParse(f.GetValueOrDefault(k), NumberStyles.Float, CultureInfo.InvariantCulture, out var v) ? v : double.NaN;
        int I(string k) => double.IsFinite(N(k)) ? (int)N(k) : 0;
        return new Frame(N("t") / 12e6, N("rpm"), N("tps"), N("air_gs"), N("afr"), N("ign"), N("nm"), N("ect"), N("vbatt"),
            N("ecu_load_ms"), I("ecu_rpm"), I("ecu_fuel_word"), I("ecu_cut") == 1, I("ecu_start") == 1, I("starter") == 1,
            N("pedal"), N("brake"), I("resets"), f.GetValueOrDefault("vars", ""), N("lambda_afr"), N("net"), I("idle_target"), N("iac"),
            f.GetValueOrDefault("adc", "").Split(',').Select(x => int.TryParse(x, out var v) ? v : 0).ToArray(), N("iat"), I("dwell_raw"), I("purge_raw"), f.GetValueOrDefault("trk", ""),
            I("kw") == 1, f.GetValueOrDefault("out", "").Split(',').Select(x => int.TryParse(x, out var v) ? v : 0).ToArray()) { Notes = f.GetValueOrDefault("why", ""), Uses = f.GetValueOrDefault("uses", ""), Cells = f.GetValueOrDefault("cells", ""), Knock = f.TryGetValue("knock", out var kn) ? kn.Split(',').Select(x => int.Parse(x, CultureInfo.InvariantCulture) * .375).ToArray() : null, Vanos = f.ContainsKey("vanos") ? I("vanos") : null, Corr = N("fuel_corr"), NetUs = N("fuel_net"), Listens = f.ContainsKey("listens") ? I("listens") == 1 : null, Loop = I("listens") == 1 ? N("fuel_corr") : double.NaN };
    }

    public void Dispose()
    {
        try { _p.StandardInput.Write("BYE\n"); _p.StandardInput.Flush(); if (!_p.WaitForExit(500)) _p.Kill(true); } catch { try { _p.Kill(true); } catch { } }
        _p.Dispose();
        try { Directory.Delete(_dir, true); } catch { }
    }
}
