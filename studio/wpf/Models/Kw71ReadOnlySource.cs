using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using Microsoft.Win32;

namespace MotronicStudio.Wpf.Models;

public enum DtcWindowStatus
{
    UNAVAILABLE,
    VERIFIED_EMPTY,
    READ
}

public sealed record Kw71DtcSnapshot(
    DtcWindowStatus Status,
    string SessionId,
    long DiagnosticEpoch,
    string RawFrameHex,
    string PayloadHex,
    string Detail,
    DateTime TimestampUtc);

/// <summary>
/// Read-only клиент KW71 (studio-v2-engine-dtc/v1) без внешних NuGet-пакетов.
/// - Поддерживает подключение к локальному 12 МГц воркеру worker_12mhz_kw71_uart (stdin/stdout)
///   и безопасное перечисление реальных COM-портов Windows через реестр.
/// - Интервал keepalive KW71_ACK по умолчанию: 900 мс (запас ниже подтверждённой границы 1,32 с на 7951 @ 12 МГц).
/// - Отсутствие ответа или таймаут НИКОГДА не трактуются как отсутствие ошибок (только UNAVAILABLE).
/// </summary>
public sealed class Kw71ReadOnlySource : IDisposable
{
    public const int RecommendedKeepaliveMs = 900; // measured 7951 @ 12MHz cutoff: 1320 ms OK, 1360 ms FAIL
    public static readonly TimeSpan KeepaliveInterval = TimeSpan.FromMilliseconds(RecommendedKeepaliveMs);

    private Process? _worker;
    private long _epoch;
    private DateTime _lastAckUtc = DateTime.MinValue;
    public bool IsConnected { get; private set; }
    public string SessionId { get; private set; } = "disconnected";
    public string IdSummary { get; private set; } = "Не подключено";
    public Kw71DtcSnapshot LastSnapshot { get; private set; } = new(
        DtcWindowStatus.UNAVAILABLE, "disconnected", 0, "", "", "Сеанс KW71 не открыт", DateTime.UtcNow);

    public static string[] ListWindowsComPorts()
    {
        try
        {
            using var key = Registry.LocalMachine.OpenSubKey(@"HARDWARE\DEVICEMAP\SERIALCOMM");
            if (key == null) return Array.Empty<string>();
            return key.GetValueNames()
                .Select(n => key.GetValue(n)?.ToString() ?? "")
                .Where(v => v.StartsWith("COM", StringComparison.OrdinalIgnoreCase))
                .Distinct(StringComparer.OrdinalIgnoreCase)
                .OrderBy(v => v, StringComparer.OrdinalIgnoreCase)
                .ToArray();
        }
        catch
        {
            return Array.Empty<string>();
        }
    }

    public Kw71DtcSnapshot ConnectWorker(string workerExePath, string romPath, string maskPath)
    {
        Disconnect();
        if (!File.Exists(workerExePath))
        {
            LastSnapshot = Unavailable("Воркер не найден: " + Path.GetFileName(workerExePath));
            return LastSnapshot;
        }

        _epoch++;
        SessionId = $"kw71-worker-{_epoch}";
        var psi = new ProcessStartInfo
        {
            FileName = workerExePath,
            Arguments = $"--quiet-wire --rom \"{romPath}\" --mask \"{maskPath}\"",
            UseShellExecute = false,
            RedirectStandardInput = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            CreateNoWindow = true
        };

        _worker = Process.Start(psi);
        if (_worker == null)
        {
            LastSnapshot = Unavailable("Не удалось запустить процесс воркера");
            return LastSnapshot;
        }

        string? ready = ReadUntilPrefix("READY", 40);
        if (ready == null)
        {
            Disconnect();
            LastSnapshot = Unavailable("Нет сигнала READY от воркера");
            return LastSnapshot;
        }

        SendLine("RUN_SLOTS 25");
        ReadUntilPrefix("SLOT_OK", 40);

        SendLine("KW71_OPEN 10");
        string? idLine = ReadUntilPrefix("KW71_ID", 80);
        if (idLine == null || !idLine.Contains("init=550081", StringComparison.OrdinalIgnoreCase))
        {
            Disconnect();
            LastSnapshot = Unavailable("KW71_OPEN не подтвердил init=550081");
            return LastSnapshot;
        }

        IsConnected = true;
        _lastAckUtc = DateTime.UtcNow;
        IdSummary = idLine;
        return ReadFaultMemory();
    }

    public Kw71DtcSnapshot SendKeepaliveIfDue()
    {
        if (!IsConnected || _worker == null || _worker.HasExited) return LastSnapshot;
        if (DateTime.UtcNow - _lastAckUtc < KeepaliveInterval) return LastSnapshot;

        SendLine("RUN_SLOTS 5");
        ReadUntilPrefix("SLOT_OK", 40);
        SendLine("KW71_ACK");
        string? ack = ReadUntilPrefix("KW71_ACK", 40);
        _lastAckUtc = DateTime.UtcNow;

        if (ack == null || !ack.Contains("status=OK", StringComparison.OrdinalIgnoreCase))
        {
            IsConnected = false;
            LastSnapshot = Unavailable("Потерян keepalive KW71_ACK (таймаут сеанса)");
        }
        return LastSnapshot;
    }

    public Kw71DtcSnapshot ReadFaultMemory()
    {
        if (!IsConnected || _worker == null || _worker.HasExited)
        {
            LastSnapshot = Unavailable("Сеанс KW71 не активен");
            return LastSnapshot;
        }

        SendLine("KW71_FS_LESEN");
        string? line = ReadUntilPrefix("KW71_FS", 60);
        _lastAckUtc = DateTime.UtcNow;
        if (line == null)
        {
            LastSnapshot = Unavailable("Таймаут ответа на KW71_FS_LESEN");
            return LastSnapshot;
        }

        string raw = MatchGroup(line, @"raw=([0-9a-fA-F]+)");
        string payload = MatchGroup(line, @"payload=([0-9a-fA-F]+)");

        if (line.Contains("status=READ", StringComparison.OrdinalIgnoreCase) && raw.StartsWith("08", StringComparison.OrdinalIgnoreCase))
        {
            LastSnapshot = new Kw71DtcSnapshot(DtcWindowStatus.READ, SessionId, _epoch, raw, payload,
                "Подтверждённое чтение 0xFC/0x03 (READ)", DateTime.UtcNow);
        }
        else if (line.Contains("status=VERIFIED_EMPTY", StringComparison.OrdinalIgnoreCase))
        {
            LastSnapshot = new Kw71DtcSnapshot(DtcWindowStatus.VERIFIED_EMPTY, SessionId, _epoch, raw, "",
                "Память неисправностей чиста (VERIFIED_EMPTY)", DateTime.UtcNow);
        }
        else
        {
            LastSnapshot = Unavailable("Ответ не квалифицирован: " + line);
        }
        return LastSnapshot;
    }

    public void Disconnect()
    {
        IsConnected = false;
        if (_worker != null)
        {
            try
            {
                if (!_worker.HasExited)
                {
                    _worker.StandardInput.WriteLine("BYE");
                    _worker.StandardInput.Flush();
                    _worker.WaitForExit(500);
                }
            }
            catch { }
            try { if (!_worker.HasExited) _worker.Kill(); } catch { }
            _worker.Dispose();
            _worker = null;
        }
    }

    private Kw71DtcSnapshot Unavailable(string reason)
        => new(DtcWindowStatus.UNAVAILABLE, SessionId, _epoch, "", "", reason, DateTime.UtcNow);

    private void SendLine(string cmd)
    {
        if (_worker == null) return;
        _worker.StandardInput.WriteLine(cmd);
        _worker.StandardInput.Flush();
    }

    private string? ReadUntilPrefix(string prefix, int maxLines)
    {
        if (_worker == null) return null;
        for (int i = 0; i < maxLines; i++)
        {
            string? line = _worker.StandardOutput.ReadLine();
            if (line == null) return null;
            if (line.StartsWith(prefix, StringComparison.Ordinal)) return line;
        }
        return null;
    }

    private static string MatchGroup(string text, string pattern)
    {
        var m = Regex.Match(text, pattern);
        return m.Success ? m.Groups[1].Value : "";
    }

    public void Dispose() => Disconnect();
}
