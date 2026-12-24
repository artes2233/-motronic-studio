using System.Diagnostics;
using System.Globalization;

namespace MotronicApp;

/// <summary>One live ECU. The bench and, later, a real Zero Cal ECU implement the same contract.</summary>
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
    int[] Adc, double Iat, int DwellRaw, int PurgeRaw);

/// <summary>Stock 7951 code on the emulated 12 MHz CPU, driving the M50B25 model.</summary>
public sealed class VirtualEcu : IEcu
{
    private readonly Process _p;
    private readonly string _dir;
    public string Kind => "virtual";

    public VirtualEcu(byte[] image)
    {
        string worker = Res.Unpack("worker", OperatingSystem.IsWindows() ? "ecu7951.exe" : "ecu7951");
        string mask = Res.Unpack("mask.bin", "mask.bin");
        _dir = Path.Combine(Path.GetTempPath(), "MotronicStudio-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(_dir);
        string rom = Path.Combine(_dir, "image.bin");
        File.WriteAllBytes(rom, image);
        var i = new ProcessStartInfo(worker) { UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = true, RedirectStandardOutput = true };
        foreach (var a in new[] { "--rom", rom, "--mask", mask }) i.ArgumentList.Add(a);
        _p = Process.Start(i) ?? throw new InvalidOperationException("Виртуальный ЭБУ не запустился.");
    }

    public string Command(string text)
    {
        _p.StandardInput.Write(text + "\n");
        _p.StandardInput.Flush();
        return _p.StandardOutput.ReadLine() ?? throw new IOException("Виртуальный ЭБУ остановился.");
    }

    public byte[] Read(int addr, int length)
    {
        string r = Command(FormattableString.Invariant($"READ_CAL {addr:X4} {length}"));
        return r.StartsWith("CAL ", StringComparison.Ordinal) ? Convert.FromHexString(r[4..]) : throw new IOException(r);
    }

    public void Write(int addr, byte[] expected, byte[] next)
    {
        string hex = Convert.ToHexString(next).ToLowerInvariant();
        string r = Command($"WRITE_CAL {addr:X4} {Convert.ToHexString(expected).ToLowerInvariant()} {hex}");
        if (r != "WROTE " + hex) throw new IOException("ЭБУ не подтвердил запись: " + r);
    }

    public Frame Run(int slots) => Parse(Command("RUN_SLOTS " + slots));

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
            f.GetValueOrDefault("adc", "").Split(',').Select(x => int.TryParse(x, out var v) ? v : 0).ToArray(), N("iat"), I("dwell_raw"), I("purge_raw"));
    }

    public void Dispose()
    {
        try { _p.StandardInput.Write("BYE\n"); _p.StandardInput.Flush(); if (!_p.WaitForExit(500)) _p.Kill(true); } catch { try { _p.Kill(true); } catch { } }
        _p.Dispose();
        try { Directory.Delete(_dir, true); } catch { }
    }
}
