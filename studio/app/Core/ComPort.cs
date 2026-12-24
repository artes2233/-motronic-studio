using System.ComponentModel;
using System.Runtime.InteropServices;
using Microsoft.Win32;
using Microsoft.Win32.SafeHandles;

namespace MotronicApp;

/// <summary>Bytes to and from a USB K-Line adapter. 8N1, no flow control, DTR and RTS on, as pyserial opens a port by default.</summary>
public interface IWire : IDisposable { void Send(byte[] data); byte[] Take(); }

/// <summary>The adapter itself is gone. Not worth retrying, unlike a silent ECU.</summary>
public sealed class PortLostException(string text) : Exception(text);

public static class ComPort
{
    public sealed record Info(string Name, string Adapter);

    /// <summary>Ports known to Windows; FTDI and CH340 are recognised by their driver entries.</summary>
    public static Info[] List()
    {
        if (!OperatingSystem.IsWindows()) // development only: the bench test passes a pseudo-terminal here
            return (Environment.GetEnvironmentVariable("MOTRONIC_PORTS") ?? "").Split(',', StringSplitOptions.RemoveEmptyEntries).Select(x => new Info(x, "стенд")).ToArray();
        return Windows();
    }
    [System.Runtime.Versioning.SupportedOSPlatform("windows")]
    private static Info[] Windows()
    {
        var kinds = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        Walk(@"SYSTEM\CurrentControlSet\Enum\FTDIBUS", "", "FTDI", kinds);
        Walk(@"SYSTEM\CurrentControlSet\Enum\USB", "VID_1A86", "CH340", kinds);
        using var map = Registry.LocalMachine.OpenSubKey(@"HARDWARE\DEVICEMAP\SERIALCOMM");
        return (map?.GetValueNames() ?? Array.Empty<string>()).Select(n => map!.GetValue(n) as string ?? "").Where(IsCom).Distinct()
            .Select(p => new Info(p, kinds.GetValueOrDefault(p, ""))).OrderBy(p => p.Adapter == "").ThenBy(p => int.Parse(p.Name[3..])).ToArray();
    }
    private static bool IsCom(string p) => p.StartsWith("COM", StringComparison.OrdinalIgnoreCase) && int.TryParse(p[3..], out var n) && n is > 0 and < 1000;
    [System.Runtime.Versioning.SupportedOSPlatform("windows")]
    private static void Walk(string root, string only, string kind, Dictionary<string, string> found)
    {
        try
        {
            using var r = Registry.LocalMachine.OpenSubKey(root);
            foreach (var device in r?.GetSubKeyNames() ?? Array.Empty<string>())
            {
                if (!device.StartsWith(only, StringComparison.OrdinalIgnoreCase)) continue;
                using var d = r!.OpenSubKey(device);
                foreach (var instance in d?.GetSubKeyNames() ?? Array.Empty<string>())
                {
                    using var p = d!.OpenSubKey(instance + @"\Device Parameters");
                    if (p?.GetValue("PortName") is string name) found[name] = kind;
                }
            }
        }
        catch (Exception e) when (e is System.Security.SecurityException or UnauthorizedAccessException or IOException) { } // only a label
    }

    public static IWire Open(string name, int baud)
    {
        if (OperatingSystem.IsWindows()) return IsCom(name) ? new Win(name, baud) : throw new InvalidOperationException("Выберите COM-порт.");
        return List().Any(x => x.Name == name) ? new Pty(name) : throw new InvalidOperationException("Порт " + name + " не найден.");
    }

    private sealed class Win : IWire
    {
        private readonly SafeFileHandle _h;
        private readonly string _name;
        private readonly byte[] _buf = new byte[1024];
        public Win(string name, int baud)
        {
            _name = name;
            _h = CreateFileW(@"\\.\" + name, 0xC0000000, 0, 0, 3, 0, 0);
            if (_h.IsInvalid)
            {
                int e = Marshal.GetLastWin32Error();
                throw new IOException(e switch { 2 => $"Порта {name} нет. Проверьте, что адаптер вставлен.", 5 => $"Порт {name} занят другой программой. Закройте её и повторите.", _ => $"Порт {name} не открылся: {new Win32Exception(e).Message}" });
            }
            try
            {
                var d = new Dcb { Length = (uint)Marshal.SizeOf<Dcb>() };
                Check(SetupComm(_h, 4096, 4096)); Check(GetCommState(_h, ref d));
                // fBinary | DTR_CONTROL_ENABLE | RTS_CONTROL_ENABLE; everything else (handshakes, parity check, null stripping) off
                d.BaudRate = (uint)baud; d.Flags = 0x0001 | 0x0010 | 0x1000; d.ByteSize = 8; d.Parity = 0; d.StopBits = 0;
                Check(SetCommState(_h, ref d));
                var t = new Timeouts { ReadInterval = uint.MaxValue, WriteConstant = 2000 }; // reads return at once with what is there
                Check(SetCommTimeouts(_h, ref t)); Check(PurgeComm(_h, 0x000F));
            }
            catch { _h.Dispose(); throw; }
        }
        private void Check(bool ok) { if (!ok) throw new PortLostException($"Порт {_name}: {new Win32Exception(Marshal.GetLastWin32Error()).Message}. Возможно, адаптер вынули."); }
        public void Send(byte[] data) { Check(WriteFile(_h, data, data.Length, out int n, 0)); if (n != data.Length) throw new PortLostException($"Порт {_name} не принял данные."); }
        public byte[] Take() { Check(ReadFile(_h, _buf, _buf.Length, out int n, 0)); return n == 0 ? Array.Empty<byte>() : _buf[..n]; }
        public void Dispose() => _h.Dispose();

        [StructLayout(LayoutKind.Sequential)] private struct Dcb { public uint Length, BaudRate, Flags; public ushort Reserved, XonLim, XoffLim; public byte ByteSize, Parity, StopBits, XonChar, XoffChar, ErrorChar, EofChar, EvtChar; public ushort Reserved1; }
        [StructLayout(LayoutKind.Sequential)] private struct Timeouts { public uint ReadInterval, ReadMultiplier, ReadConstant, WriteMultiplier, WriteConstant; }
        [DllImport("kernel32", SetLastError = true, CharSet = CharSet.Unicode, ExactSpelling = true)] private static extern SafeFileHandle CreateFileW(string name, uint access, uint share, nint security, uint mode, uint flags, nint template);
        [DllImport("kernel32", SetLastError = true)] private static extern bool SetupComm(SafeFileHandle h, uint input, uint output);
        [DllImport("kernel32", SetLastError = true)] private static extern bool GetCommState(SafeFileHandle h, ref Dcb d);
        [DllImport("kernel32", SetLastError = true)] private static extern bool SetCommState(SafeFileHandle h, ref Dcb d);
        [DllImport("kernel32", SetLastError = true)] private static extern bool SetCommTimeouts(SafeFileHandle h, ref Timeouts t);
        [DllImport("kernel32", SetLastError = true)] private static extern bool PurgeComm(SafeFileHandle h, uint flags);
        [DllImport("kernel32", SetLastError = true)] private static extern bool WriteFile(SafeFileHandle h, byte[] b, int n, out int done, nint overlapped);
        [DllImport("kernel32", SetLastError = true)] private static extern bool ReadFile(SafeFileHandle h, byte[] b, int n, out int done, nint overlapped);
    }

    private sealed class Pty : IWire // Linux development: the virtual ECU behind a pseudo-terminal
    {
        private readonly int _fd; private readonly byte[] _buf = new byte[1024];
        public Pty(string name) { _fd = open(name, 0x902); if (_fd < 0) throw new IOException("Порт " + name + " не открылся."); while (Take().Length > 0) { } } // O_RDWR | O_NOCTTY | O_NONBLOCK
        public void Send(byte[] data) { if (write(_fd, data, data.Length) != data.Length) throw new PortLostException("Порт не принял данные."); }
        public byte[] Take() { nint n = read(_fd, _buf, _buf.Length); return n > 0 ? _buf[..(int)n] : Array.Empty<byte>(); }
        public void Dispose() => close(_fd);
        [DllImport("libc")] private static extern int open(string path, int flags);
        [DllImport("libc")] private static extern nint read(int fd, byte[] b, nint n);
        [DllImport("libc")] private static extern nint write(int fd, byte[] b, nint n);
        [DllImport("libc")] private static extern int close(int fd);
    }
}
