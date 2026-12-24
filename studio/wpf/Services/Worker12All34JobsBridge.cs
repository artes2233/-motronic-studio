using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Threading;
using System.Threading.Tasks;

namespace MotronicStudio.Wpf.Services;

/// <summary>
/// C# bridge to worker_12mhz_coupled_m50 supporting continuous coupled 12 MHz frames
/// and all 34 DME31 KW71 jobs (01..34) over pure UART emulation (stock 7951.bin + mask.bin @ 12 MHz).
/// Preserves honest firmware states: OK / READ / ACK / REPLY / NAK_0x0A / UNAVAILABLE.
/// </summary>
public sealed class Worker12All34JobsBridge : IDisposable
{
    public sealed record Dme31JobResult(string Id, string Name, string Status, string RawLine);

    public sealed record Virtual7951Frame(
        long SlotIndex,
        long Cycles,
        double Rpm,
        double TpsPct,
        double AirGs,
        double FuelGs,
        double Afr,
        double TorqueNm,
        double EctC,
        double Vbatt,
        long EcuFrames,
        long EcuStream,
        long EcuFuelWord,
        double ResidualJ,
        long Resets,
        long WdResets,
        string RawLine,
        double IgnDeg = double.NaN,
        string EcuCmd = "0x00",
        int EcuCyl = 0,
        int EcuWordLe = 0);

    private readonly SemaphoreSlim _ioLock = new(1, 1);
    private Process? _proc;
    private StreamWriter? _stdin;
    private StreamReader? _stdout;
    private string? _lastStderr;

    public bool IsRunning => _proc is { HasExited: false };
    public string? LastStderr => Volatile.Read(ref _lastStderr);

    public void Start(string workerExePath, string romPath, string maskPath)
    {
        if (!File.Exists(workerExePath))
            throw new FileNotFoundException($"Не найден worker_12mhz_coupled_m50: {workerExePath}", workerExePath);
        if (!File.Exists(romPath))
            throw new FileNotFoundException($"Не найден ROM (7951.bin): {romPath}", romPath);
        if (!File.Exists(maskPath))
            throw new FileNotFoundException($"Не найден mask.bin: {maskPath}", maskPath);

        Stop();
        Volatile.Write(ref _lastStderr, null);

        var psi = new ProcessStartInfo
        {
            FileName = workerExePath,
            Arguments = $"--rom \"{romPath}\" --mask \"{maskPath}\"",
            UseShellExecute = false,
            RedirectStandardInput = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            CreateNoWindow = true
        };
        var proc = Process.Start(psi) ?? throw new InvalidOperationException("Failed to start worker_12mhz_coupled_m50.");
        proc.ErrorDataReceived += (_, e) =>
        {
            if (!string.IsNullOrWhiteSpace(e.Data))
                Volatile.Write(ref _lastStderr, e.Data);
        };
        proc.BeginErrorReadLine();
        _proc = proc;
        _stdin = proc.StandardInput;
        _stdin.AutoFlush = true;
        _stdout = proc.StandardOutput;
    }

    public void Stop()
    {
        try
        {
            if (_proc is { HasExited: false } && _stdin is not null)
            {
                _stdin.WriteLine("BYE");
                _proc.WaitForExit(1000);
            }
        }
        catch { }
        try { if (_proc is { HasExited: false }) _proc.Kill(entireProcessTree: true); } catch { }
        _proc?.Dispose();
        _proc = null;
        _stdin = null;
        _stdout = null;
    }

    public void Dispose() => Stop();

    public async Task<string> SendCommandAsync(string command, CancellationToken ct = default)
    {
        await _ioLock.WaitAsync(ct).ConfigureAwait(false);
        try
        {
            if (!IsRunning || _stdin is null || _stdout is null)
            {
                var err = LastStderr;
                throw new InvalidOperationException(string.IsNullOrEmpty(err)
                    ? "Worker is not running."
                    : $"Worker is not running ({err}).");
            }
            await _stdin.WriteLineAsync(command.AsMemory(), ct).ConfigureAwait(false);
            var line = await _stdout.ReadLineAsync(ct).ConfigureAwait(false);
            if (line is null)
            {
                var err = LastStderr;
                throw new EndOfStreamException(string.IsNullOrEmpty(err)
                    ? "Worker closed stdout unexpectedly."
                    : $"Worker closed stdout: {err}");
            }
            return line;
        }
        finally
        {
            _ioLock.Release();
        }
    }

    public async Task<Dme31JobResult> RunJobAsync(string idOrName, CancellationToken ct = default)
    {
        var line = await SendCommandAsync($"KW71_JOB {idOrName}", ct).ConfigureAwait(false);
        string id = ParseField(line, "id") ?? idOrName;
        string name = ParseField(line, "name") ?? idOrName;
        string status = ParseField(line, "status") ?? "UNKNOWN";
        return new Dme31JobResult(id, name, status, line);
    }

    public async Task<IReadOnlyList<Dme31JobResult>> RunAll34JobsAsync(CancellationToken ct = default)
    {
        var results = new List<Dme31JobResult>(34);
        for (int i = 1; i <= 34; i++)
        {
            ct.ThrowIfCancellationRequested();
            string id = i.ToString("D2");
            results.Add(await RunJobAsync(id, ct).ConfigureAwait(false));
        }
        return results;
    }

    public Task<string> StopEngineAsync(CancellationToken ct = default) => SendCommandAsync("STOP_ENGINE", ct);
    public Task<string> RunSlotsAsync(int slots = 25, CancellationToken ct = default) => SendCommandAsync($"RUN_SLOTS {Math.Clamp(slots, 1, 500)}", ct);
    public Task<string> SetPedalAsync(double pct, CancellationToken ct = default) => SendCommandAsync($"SET_PEDAL {pct.ToString("F2", CultureInfo.InvariantCulture)}", ct);
    public Task<string> SetLoadAsync(double nm, CancellationToken ct = default) => SendCommandAsync($"SET_LOAD {nm.ToString("F2", CultureInfo.InvariantCulture)}", ct);

    public Task<string> PokeRomAsync(ushort calOffset, byte value, CancellationToken ct = default)
    {
        if (calOffset < 0x6A00 || calOffset > 0x799B)
            throw new ArgumentOutOfRangeException(nameof(calOffset), $"CAL offset 0x{calOffset:X4} вне диапазона 0x6A00..0x799B.");
        return SendCommandAsync($"POKE_ROM {calOffset:X4} {value:X2}", ct);
    }

    public async Task<Virtual7951Frame?> RunSlotsFrameAsync(int slots = 5, CancellationToken ct = default)
    {
        var line = await RunSlotsAsync(slots, ct).ConfigureAwait(false);
        return ParseFrameLine(line);
    }

    public static Virtual7951Frame? ParseFrameLine(string line)
    {
        if (string.IsNullOrWhiteSpace(line) || !line.StartsWith("FRAME ", StringComparison.Ordinal))
            return null;

        return new Virtual7951Frame(
            SlotIndex: ParseLong(line, "idx"),
            Cycles: ParseLong(line, "t"),
            Rpm: ParseDouble(line, "rpm"),
            TpsPct: ParseDouble(line, "tps"),
            AirGs: ParseDouble(line, "air_gs"),
            FuelGs: ParseDouble(line, "fuel_gs"),
            Afr: ParseDouble(line, "afr"),
            TorqueNm: ParseDouble(line, "nm"),
            EctC: ParseDouble(line, "ect"),
            Vbatt: ParseDouble(line, "vbatt"),
            EcuFrames: ParseLong(line, "ecu_frames"),
            EcuStream: ParseLong(line, "ecu_stream"),
            EcuFuelWord: ParseLong(line, "ecu_fuel_word"),
            ResidualJ: ParseDouble(line, "res_j"),
            Resets: ParseLong(line, "resets"),
            WdResets: ParseLong(line, "wd_resets"),
            RawLine: line,
            IgnDeg: ParseDouble(line, "ign"),
            EcuCmd: ParseField(line, "ecu_cmd") ?? "0x00",
            EcuCyl: (int)ParseLong(line, "ecu_cyl"),
            EcuWordLe: (int)ParseLong(line, "ecu_wle"));
    }

    private static string? ParseField(string line, string key)
    {
        var token = key + "=";
        int idx = line.IndexOf(token, StringComparison.Ordinal);
        if (idx < 0) return null;
        int start = idx + token.Length;
        int end = line.IndexOf(' ', start);
        return end < 0 ? line[start..] : line[start..end];
    }

    private static double ParseDouble(string line, string key)
    {
        var s = ParseField(line, key);
        return double.TryParse(s, NumberStyles.Float, CultureInfo.InvariantCulture, out var v) ? v : double.NaN;
    }

    private static long ParseLong(string line, string key)
    {
        var s = ParseField(line, key);
        return long.TryParse(s, NumberStyles.Integer, CultureInfo.InvariantCulture, out var v) ? v : 0;
    }
}
