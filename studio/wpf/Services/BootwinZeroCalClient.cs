using System;
using System.IO.Ports;
using System.Threading;
using System.Threading.Tasks;

namespace MotronicStudio.Wpf.Services;

/// <summary>
/// Pure C# client for BOOTWIN_ZERO_CAL MODE_1 (BMW E34 M50B25 / Bosch M3.1 405 SW 7951).
/// Wire format matches m31_bootwin_q_client.py:
///   - Baud: 14400 (0x69E0=0x0C) or 2400 (0x69E0=0x4D)
///   - Boot window: send 0xA5 during KL15 power-on to enter MODE_1; silence falls through to stock KW71
///   - Telemetry frame: 26 bytes, header AA 55, SUM8(frame[2..24]) == frame[25]
///   - RAM read:  0x5000..0x5F9B (1..32 bytes)
///   - RAM write: 0x5000..0x5ECD (1 byte 'W' or 1..16 bytes 'B'); >= 0x5ECE is LOCKED
/// </summary>
public sealed class BootwinZeroCalClient : IDisposable
{
    public const ushort RamBase = 0x5000;
    public const ushort RamWriteMax = 0x5ECD;
    public const ushort RamReadMax = 0x5F9B;
    public const int RamBackupSize = RamWriteMax - RamBase + 1; // 3790 bytes
    public const int TelemetryFrameSize = 26;
    public const int DefaultBaud = 14400;
    public const int FallbackBaud = 2400;

    private readonly SemaphoreSlim _ioLock = new(1, 1);
    private SerialPort? _port;

    public bool IsOpen => _port is { IsOpen: true };
    public int BaudRate { get; private set; } = DefaultBaud;
    public int ByteDelayMs { get; set; } = 1;
    public int WriteRetries { get; set; } = 15;
    public bool VerifyAfterWrite { get; set; } = true;

    public sealed record TelemetryFrame(byte[] Raw, ushort FrameCounter, bool ChecksumOk);

    public void Open(string portName, int baudRate = DefaultBaud)
    {
        if (baudRate != DefaultBaud && baudRate != FallbackBaud)
            throw new ArgumentOutOfRangeException(nameof(baudRate), "Supported baud rates: 14400 or 2400.");
        Close();
        BaudRate = baudRate;
        _port = new SerialPort(portName, baudRate, Parity.None, 8, StopBits.One)
        {
            ReadTimeout = 500,
            WriteTimeout = 500,
            DtrEnable = false,
            RtsEnable = false
        };
        _port.Open();
        _port.DiscardInBuffer();
    }

    public void Close()
    {
        try { _port?.Close(); } catch { }
        try { _port?.Dispose(); } catch { }
        _port = null;
    }

    public void Dispose() => Close();

    /// <summary>Send 0xA5 pulses during KL15 boot window to enter MODE_1.</summary>
    public async Task<bool> EnterMode1Async(int windowMs = 1500, CancellationToken ct = default)
    {
        EnsureOpen();
        var deadline = Environment.TickCount64 + Math.Max(200, windowMs);
        var pulse = new byte[] { 0xA5 };
        while (Environment.TickCount64 < deadline && !ct.IsCancellationRequested)
        {
            _port!.Write(pulse, 0, 1);
            await Task.Delay(15, ct).ConfigureAwait(false);
            if (_port.BytesToRead >= TelemetryFrameSize)
            {
                var f = TryReadTelemetryFrame();
                if (f is { ChecksumOk: true }) return true;
            }
        }
        return false;
    }

    /// <summary>Validate SUM8(frame[2..24]) == frame[25] for a 26-byte AA 55 frame.</summary>
    public static bool VerifySum8(ReadOnlySpan<byte> frame)
    {
        if (frame.Length != TelemetryFrameSize || frame[0] != 0xAA || frame[1] != 0x55)
            return false;
        byte sum = 0;
        for (int i = 2; i < 25; i++) sum = unchecked((byte)(sum + frame[i]));
        return sum == frame[25];
    }

    public TelemetryFrame? TryReadTelemetryFrame()
    {
        EnsureOpen();
        var port = _port!;
        while (port.BytesToRead >= 2)
        {
            int b0 = port.ReadByte();
            if (b0 != 0xAA) continue;
            int b1 = port.ReadByte();
            if (b1 != 0x55) continue;
            var raw = new byte[TelemetryFrameSize];
            raw[0] = 0xAA;
            raw[1] = 0x55;
            int got = 2;
            while (got < TelemetryFrameSize)
            {
                int n = port.Read(raw, got, TelemetryFrameSize - got);
                if (n <= 0) return null;
                got += n;
            }
            ushort cnt = (ushort)((raw[2] << 8) | raw[3]);
            return new TelemetryFrame(raw, cnt, VerifySum8(raw));
        }
        return null;
    }

    public byte[] ReadRam(ushort addr, int length)
    {
        EnsureOpen();
        if (addr < RamBase || addr + length - 1 > RamReadMax)
            throw new ArgumentOutOfRangeException(nameof(addr), $"Read range is 0x{RamBase:X4}..0x{RamReadMax:X4}.");
        if (length < 1 || length > 32)
            throw new ArgumentOutOfRangeException(nameof(length), "Length must be 1..32 bytes.");

        SendPaced(new byte[] { (byte)'R', (byte)(addr >> 8), (byte)(addr & 0xFF), (byte)length });
        var buf = new byte[length];
        int got = 0;
        while (got < length)
        {
            int n = _port!.Read(buf, got, length - got);
            if (n <= 0) throw new TimeoutException($"Timeout reading RAM 0x{addr:X4} ({length}B).");
            got += n;
        }
        return buf;
    }

    public void WriteRamByte(ushort addr, byte value)
    {
        EnsureOpen();
        GuardWritable(addr, 1);
        var cmd = new byte[] { (byte)'W', (byte)(addr >> 8), (byte)(addr & 0xFF), value };
        for (int attempt = 1; attempt <= Math.Max(1, WriteRetries); attempt++)
        {
            SendPaced(cmd);
            if (!VerifyAfterWrite) return;
            Thread.Sleep(5);
            var rb = ReadRam(addr, 1);
            if (rb[0] == value) return;
        }
        throw new InvalidOperationException($"Write verify failed at 0x{addr:X4} = 0x{value:X2} after {WriteRetries} retries.");
    }

    public void WriteRamBlock(ushort addr, ReadOnlySpan<byte> data)
    {
        EnsureOpen();
        if (data.Length < 1 || data.Length > 16)
            throw new ArgumentOutOfRangeException(nameof(data), "Block length must be 1..16 bytes.");
        GuardWritable(addr, data.Length);

        var cmd = new byte[4 + data.Length];
        cmd[0] = (byte)'B';
        cmd[1] = (byte)(addr >> 8);
        cmd[2] = (byte)(addr & 0xFF);
        cmd[3] = (byte)data.Length;
        data.CopyTo(cmd.AsSpan(4));

        for (int attempt = 1; attempt <= Math.Max(1, WriteRetries); attempt++)
        {
            SendPaced(cmd);
            if (!VerifyAfterWrite) return;
            Thread.Sleep(8);
            var rb = ReadRam(addr, data.Length);
            if (rb.AsSpan().SequenceEqual(data)) return;
        }
        throw new InvalidOperationException($"Block write verify failed at 0x{addr:X4} ({data.Length}B) after {WriteRetries} retries.");
    }

    public void SetMemoryBank(byte bank)
    {
        EnsureOpen();
        if (bank != 1 && bank != 2)
            throw new ArgumentOutOfRangeException(nameof(bank), "Bank must be 1 (RAM) or 2 (ROM).");
        SendPaced(new byte[] { (byte)'M', bank });
    }

    public byte[] BackupRam(IProgress<double>? progress = null, CancellationToken ct = default)
    {
        var image = new byte[RamBackupSize];
        for (int off = 0; off < RamBackupSize; off += 32)
        {
            ct.ThrowIfCancellationRequested();
            int len = Math.Min(32, RamBackupSize - off);
            var chunk = ReadRam((ushort)(RamBase + off), len);
            Array.Copy(chunk, 0, image, off, len);
            progress?.Report((double)(off + len) / RamBackupSize);
        }
        return image;
    }

    public void RestoreRam(ReadOnlySpan<byte> image, IProgress<double>? progress = null, CancellationToken ct = default)
    {
        if (image.Length != RamBackupSize)
            throw new ArgumentException($"RAM backup must be exactly {RamBackupSize} bytes (0x{RamBase:X4}..0x{RamWriteMax:X4}).", nameof(image));
        for (int off = 0; off < RamBackupSize; off += 16)
        {
            ct.ThrowIfCancellationRequested();
            int len = Math.Min(16, RamBackupSize - off);
            WriteRamBlock((ushort)(RamBase + off), image.Slice(off, len));
            progress?.Report((double)(off + len) / RamBackupSize);
        }
    }

    private static void GuardWritable(ushort addr, int length)
    {
        if (addr < RamBase || addr + length - 1 > RamWriteMax)
            throw new InvalidOperationException(
                $"LOCKED: write range 0x{addr:X4}..0x{addr + length - 1:X4} exceeds writable RAM 0x{RamBase:X4}..0x{RamWriteMax:X4}.");
    }

    private void SendPaced(byte[] bytes)
    {
        var port = _port!;
        for (int i = 0; i < bytes.Length; i++)
        {
            port.Write(bytes, i, 1);
            if (ByteDelayMs > 0 && i + 1 < bytes.Length)
                Thread.Sleep(ByteDelayMs);
        }
    }

    public async Task<byte[]> ReadRamAsync(ushort addr, int length, CancellationToken ct = default)
    {
        await _ioLock.WaitAsync(ct).ConfigureAwait(false);
        try { return await Task.Run(() => ReadRam(addr, length), ct).ConfigureAwait(false); }
        finally { _ioLock.Release(); }
    }

    public async Task WriteRamByteAsync(ushort addr, byte value, CancellationToken ct = default)
    {
        await _ioLock.WaitAsync(ct).ConfigureAwait(false);
        try { await Task.Run(() => WriteRamByte(addr, value), ct).ConfigureAwait(false); }
        finally { _ioLock.Release(); }
    }

    public async Task<byte[]> BackupRamAsync(IProgress<double>? progress = null, CancellationToken ct = default)
    {
        await _ioLock.WaitAsync(ct).ConfigureAwait(false);
        try { return await Task.Run(() => BackupRam(progress, ct), ct).ConfigureAwait(false); }
        finally { _ioLock.Release(); }
    }

    public async Task RestoreRamAsync(byte[] image, IProgress<double>? progress = null, CancellationToken ct = default)
    {
        await _ioLock.WaitAsync(ct).ConfigureAwait(false);
        try { await Task.Run(() => RestoreRam(image, progress, ct), ct).ConfigureAwait(false); }
        finally { _ioLock.Release(); }
    }

    private void EnsureOpen()
    {
        if (_port is not { IsOpen: true })
            throw new InvalidOperationException("BOOTWIN_ZERO_CAL serial port is not open.");
    }
}
