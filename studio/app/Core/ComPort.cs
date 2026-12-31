using System.ComponentModel;
using System.Runtime.InteropServices;
using Microsoft.Win32;
using Microsoft.Win32.SafeHandles;

namespace MotronicApp;

/// <summary>Bytes to and from a USB K-Line adapter. 8N1 (8E1 for the factory diagnostics), no flow control, DTR and RTS on, as pyserial opens a port by default.</summary>
public interface IWire : IDisposable
{
    void Send(byte[] data);
    byte[] Take();
    /// <summary>As Take, but sleeps until a byte comes, at most this long.</summary>
    byte[] Wait(int ms);
    /// <summary>Holds the line low: the slow address that wakes the factory diagnostics is made of these. The cables called VAG-COM differ in the L line: in some it goes with the data,
    /// in some it has its own signal, RTS. With <paramref name="rts"/> RTS follows the data, asserted = low; without it RTS stays on, for adapters that take power from it.</summary>
    void Break(bool low, bool rts);
}

/// <summary>The adapter itself is gone. Not worth retrying, unlike a silent ECU.</summary>
public sealed class PortLostException(string text) : Exception(text);

public static class ComPort
{
    public sealed record Info(string Name, string Adapter);

    /// <summary>For tests: the only ports the program may see and open, "none" for no port at all. Without it, as for every user, all the ports of Windows.</summary>
    private static readonly string[]? Only = Environment.GetEnvironmentVariable("MOTRONIC_PORTS")?.Split(',', StringSplitOptions.RemoveEmptyEntries).Where(x => x != "none").ToArray();
    private static bool Allowed(string name) => Only == null || Only.Contains(name, StringComparer.OrdinalIgnoreCase);

    /// <summary>Ports known to Windows; FTDI and CH340 are recognised by their driver entries.</summary>
    public static Info[] List()
    {
        if (!OperatingSystem.IsWindows()) // development only: the bench test passes a pseudo-terminal here
            return (Only ?? Array.Empty<string>()).Select(x => new Info(x, "стенд")).ToArray();
        return Windows().Where(x => Allowed(x.Name)).ToArray();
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

    public static IWire Open(string name, int baud, bool even = false)
    {
        if (!Allowed(name)) throw new InvalidOperationException("Порт " + name + " не найден.");
        if (OperatingSystem.IsWindows()) return IsCom(name) ? new Win(name, baud, even) : throw new InvalidOperationException("Выберите COM-порт.");
        return List().Any(x => x.Name == name) ? new Pty(name) : throw new InvalidOperationException("Порт " + name + " не найден.");
    }

    private sealed class Win : IWire
    {
        private readonly SafeFileHandle _h;
        private readonly string _name;
        private readonly byte[] _buf = new byte[1024];
        private int _wait;
        public Win(string name, int baud, bool even)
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
                d.BaudRate = (uint)baud; d.Flags = 0x0001 | 0x0010 | 0x1000; d.ByteSize = 8; d.Parity = (byte)(even ? 2 : 0); d.StopBits = 0;
                Check(SetCommState(_h, ref d));
                Patience(0); Check(PurgeComm(_h, 0x000F));
            }
            catch { _h.Dispose(); throw; }
        }
        private void Check(bool ok) { if (!ok) throw new PortLostException($"Порт {_name}: {new Win32Exception(Marshal.GetLastWin32Error()).Message}. Возможно, адаптер вынули."); }
        public void Send(byte[] data) { Check(WriteFile(_h, data, data.Length, out int n, 0)); if (n != data.Length) throw new PortLostException($"Порт {_name} не принял данные."); }
        /// <summary>0: reads return at once with what is there. Otherwise with the first byte, or empty after this many milliseconds.</summary>
        private void Patience(int ms) { var t = new Timeouts { ReadInterval = uint.MaxValue, ReadMultiplier = ms > 0 ? uint.MaxValue : 0, ReadConstant = (uint)ms, WriteConstant = 2000 }; Check(SetCommTimeouts(_h, ref t)); _wait = ms; }
        public byte[] Take() => Wait(0);
        public byte[] Wait(int ms) { if (ms != _wait) Patience(ms); Check(ReadFile(_h, _buf, _buf.Length, out int n, 0)); return n == 0 ? Array.Empty<byte>() : _buf[..n]; }
        public void Break(bool low, bool rts) { Check(EscapeCommFunction(_h, low ? 8u : 9u)); Check(EscapeCommFunction(_h, low || !rts ? 3u : 4u)); } // SETBREAK, CLRBREAK; SETRTS, CLRRTS
        public void Dispose() => _h.Dispose();

        [StructLayout(LayoutKind.Sequential)] private struct Dcb { public uint Length, BaudRate, Flags; public ushort Reserved, XonLim, XoffLim; public byte ByteSize, Parity, StopBits, XonChar, XoffChar, ErrorChar, EofChar, EvtChar; public ushort Reserved1; }
        [StructLayout(LayoutKind.Sequential)] private struct Timeouts { public uint ReadInterval, ReadMultiplier, ReadConstant, WriteMultiplier, WriteConstant; }
        [DllImport("kernel32", SetLastError = true, CharSet = CharSet.Unicode, ExactSpelling = true)] private static extern SafeFileHandle CreateFileW(string name, uint access, uint share, nint security, uint mode, uint flags, nint template);
        [DllImport("kernel32", SetLastError = true)] private static extern bool SetupComm(SafeFileHandle h, uint input, uint output);
        [DllImport("kernel32", SetLastError = true)] private static extern bool GetCommState(SafeFileHandle h, ref Dcb d);
        [DllImport("kernel32", SetLastError = true)] private static extern bool SetCommState(SafeFileHandle h, ref Dcb d);
        [DllImport("kernel32", SetLastError = true)] private static extern bool SetCommTimeouts(SafeFileHandle h, ref Timeouts t);
        [DllImport("kernel32", SetLastError = true)] private static extern bool EscapeCommFunction(SafeFileHandle h, uint what);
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
        public byte[] Wait(int ms) { var p = new Poll { Fd = _fd, Events = 1 }; if (ms > 0) poll(ref p, 1, ms); return Take(); }
        public void Break(bool low, bool rts) { if (Environment.GetEnvironmentVariable("MOTRONIC_BREAK") is { Length: > 0 } f && Environment.GetEnvironmentVariable("MOTRONIC_LINE") switch { "rts" => rts, "powered" => !rts, _ => true }) File.AppendAllText(f, low ? "0" : "1"); } // a pseudo-terminal has no line level: the bench gets it by the side
        public void Dispose() => close(_fd);
        [StructLayout(LayoutKind.Sequential)] private struct Poll { public int Fd; public short Events, Got; }
        [DllImport("libc")] private static extern int poll(ref Poll p, nuint n, int ms);
        [DllImport("libc")] private static extern int open(string path, int flags);
        [DllImport("libc")] private static extern nint read(int fd, byte[] b, nint n);
        [DllImport("libc")] private static extern nint write(int fd, byte[] b, nint n);
        [DllImport("libc")] private static extern int close(int fd);
    }
}

/// <summary>
/// The cable alone, no ECU: on the single wire of the K-Line the adapter hears every byte it sends. What comes back whole at 187500 baud went through the
/// whole electronics of the cable twice. It needs only 12 V and ground. The bytes 06 and 53 are left out: they begin a question and a command of the fast mode.
/// </summary>
public static class CableTest
{
    public sealed record Run(int Sent, int Back, int Wrong);
    public static object Check(string port)
    {
        double delay; Run slow, fast;
        using (var w = ComPort.Open(port, 9600, true)) { slow = Echo(w, 8); delay = slow.Back > 0 ? Delay(w) : 0; }
        using (var w = ComPort.Open(port, FastLink.LineBaud, true)) fast = Echo(w, 40);
        bool good = slow.Wrong == 0 && fast.Wrong == 0;
        string text = slow.Back + fast.Back == 0 ? "Кабель не слышит сам себя. Проверьте +12 В (в переходнике 14 → 16), массу (19 → 4 и 5) и переключатель кабеля: он должен стоять на 7. Редкие кабели сами убирают эхо: тогда просто попробуйте подключиться."
            : slow.Wrong > 0 ? $"Ошибки уже на 9600: {slow.Wrong} из {slow.Sent} байт. Проверяйте при выключенном зажигании. Если и так, виноваты контакт, масса или драйвер."
            : fast.Wrong > 0 ? $"На 9600 кабель работает, на 187500 ошибается: {fast.Wrong} из {fast.Sent} байт. Проверяйте при выключенном зажигании. Если и так, быстрый режим с этим кабелем вряд ли заработает: выбирайте «заводская», для неё нужна линия L."
            : $"Кабель успевает: на 187500 вернулись все {fast.Sent} байт. Быстрый режим можно пробовать.";
        // The latency timer of an FTDI cable lives in HKEY_LOCAL_MACHINE under FTDIBUS, so only an administrator changes it; the program does not touch it and says where it is (FTDI AN_107).
        if (slow.Back > 0 && delay > .009) text += $" Задержка адаптера {delay * 1000:0} мс. Её можно уменьшить в Windows 7, 10 и 11 одинаково, нужны права администратора: Диспетчер устройств, «Порты (COM и LPT)», этот порт, «Свойства», «Параметры порта», «Дополнительно», «Таймер задержки (мс)» или Latency Timer, поставьте 2 или 1 и выньте кабель на пару секунд. Карты прочитаются быстрее, а в быстром режиме короче станут паузы при смене набора: на стенде 0,13 с вместо 0,19.";
        return new { good, text, slow, fast, delay = Math.Round(delay * 1000, 1) };
    }
    private static Run Echo(IWire w, int blocks)
    {
        var r = new Random(1); int sent = 0, back = 0, wrong = 0; w.Take();
        for (int k = 0; k < blocks; k++)
        {
            var f = Enumerable.Range(0, 16).Select(_ => (byte)r.Next(256)).Select(b => b is 6 or 0x53 ? (byte)0xA5 : b).ToArray(); var got = new List<byte>();
            w.Send(f); sent += f.Length; var t = System.Diagnostics.Stopwatch.StartNew();
            while (got.Count < f.Length && t.ElapsedMilliseconds < 200) got.AddRange(w.Wait(50));
            if (got.Count != f.Length) { Thread.Sleep(60); got.AddRange(w.Take()); }
            back += got.Count; wrong += got.Count == f.Length ? f.Zip(got, (a, b) => a == b ? 0 : 1).Sum() : f.Length;
            if (k == 2 && back == 0) return new(sent, 0, sent);
        }
        return new(sent, back, wrong);
    }
    /// <summary>How long one byte takes to come back, less its own time on the wire.</summary>
    private static double Delay(IWire w)
    {
        var l = new List<double>();
        for (int i = 0; i < 9; i++) { var t = System.Diagnostics.Stopwatch.StartNew(); w.Send(new byte[] { 0xA5 }); if (w.Wait(200).Length > 0) l.Add(t.Elapsed.TotalSeconds - 11.0 / 9600); Thread.Sleep(3 + i * 2); }
        l.Sort(); return l.Count == 0 ? 0 : l[l.Count / 2];
    }
}
