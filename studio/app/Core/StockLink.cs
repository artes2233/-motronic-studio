using System.Diagnostics;

namespace MotronicApp;

/// <summary>
/// The factory diagnostics (KW71) of 405, 403 and 400 on a real K-Line. No change in the ECU is needed. The tester wakes the ECU with address 10
/// at 5 baud, then every byte in both directions is answered by its complement, so the link waits by itself instead of being ticked byte by byte.
/// Only questions exist here: RAM (01), ROM (03), ADC (08), acknowledge (09) and good-bye (06).
/// </summary>
public sealed class StockLink : ILiveLink
{
    /// <summary>9375 baud, 8E1 in the 7951: 11 bits to a byte.</summary>
    public const int LineBaud = 9600;
    private readonly IWire _wire;
    private readonly Action<byte[]> _approve; // sees every block before its first byte leaves
    private readonly Func<bool> _stop;
    private readonly Stopwatch _clock = Stopwatch.StartNew();
    private readonly Queue<byte> _rx = new();
    private readonly Dictionary<int, (byte B, double At)> _ram = new();
    private readonly Queue<double> _good = new();
    private bool _echo, _awake, _leaving;
    private byte _seq;
    private int _turn;
    private double _pointAt = double.NegativeInfinity;
    public int Baud => LineBaud;
    public string Mark { get; private set; } = "";
    /// <summary>Bosch number, Bosch program, BMW number as the ECU itself tells them.</summary>
    public string[] Ident { get; private set; } = Array.Empty<string>();
    public int Lost { get; private set; }
    public int Updates { get; private set; }
    public bool Refused => false;
    public bool SlowBytes => false;
    /// <summary>Something was heard during the last wake-up, and it was the ECU.</summary>
    public bool Heard { get; private set; }
    /// <summary>Air meter input, 0..1023; -1 until it is read.</summary>
    public int Maf { get; private set; } = -1;

    public StockLink(IWire wire, Action<byte[]> approve, Func<bool> stop) { _wire = wire; _approve = approve; _stop = stop; }

    private double Now => _clock.Elapsed.TotalSeconds;
    /// <summary>To the moment, within a millisecond: the 5 baud bits need it.</summary>
    private void Until(double t)
    {
        for (double left; (left = t - Now) > 0;) { if (!_leaving && _stop()) throw new OperationCanceledException(); if (left > .03) Thread.Sleep(10); else Thread.SpinWait(400); }
    }
    private int Get(double seconds)
    {
        double end = Now + seconds;
        while (_rx.Count == 0)
        {
            if (!_leaving && _stop()) throw new OperationCanceledException();
            int left = (int)Math.Ceiling((end - Now) * 1000); if (left <= 0) return -1;
            foreach (var b in _wire.Wait(Math.Min(left, 100))) _rx.Enqueue(b);
        }
        return _rx.Dequeue();
    }
    private static IOException Gone(string where) => new("Связь оборвалась: " + where + ".");
    private void Answer(byte b) { _wire.Send(new[] { b }); if (_echo && Get(.06) != b) throw Gone("свой байт не вернулся"); }

    private void Say(params byte[] body)
    {
        var f = new byte[body.Length + 3]; f[0] = (byte)(f.Length - 1); f[1] = ++_seq; body.CopyTo(f, 2); f[^1] = 3;
        _approve(f);
        for (int i = 0; i < f.Length; i++)
        {
            _wire.Send(new[] { f[i] });
            if (_echo && Get(.06) != f[i]) throw Gone("свой байт не вернулся");
            if (i < f.Length - 1 && Get(.3) != (byte)~f[i]) throw Gone("ЭБУ не подтвердил байт");
        }
    }
    private byte[] Hear()
    {
        int n = Get(.9); if (n is < 3 or > 63) throw Gone(n < 0 ? "ЭБУ не ответил" : "длина ответа " + n);
        var f = new byte[n + 1]; f[0] = (byte)n; Answer((byte)~n);
        for (int i = 1; i <= n; i++)
        {
            int b = Get(.3); if (b < 0) throw Gone("ответ не закончен");
            f[i] = (byte)b; if (i < n) Answer((byte)~b);
        }
        if (f[n] != 3) throw Gone("нет конца блока");
        _seq = f[1]; return f;
    }
    /// <summary>The data of the answer; null when the ECU declines.</summary>
    private byte[]? Ask(params byte[] body) { try { Say(body); var f = Hear(); return f[2] is 0x0A or 0x09 ? null : f[3..^1]; } catch (IOException) { _awake = false; Lost++; throw; } }
    private void Read(int addr, int n)
    {
        int a = addr >= 0x4000 ? addr - 0x3E00 : addr; // the ECU adds 3E00 to every address above 00FF
        if (Ask(1, (byte)n, (byte)(a >> 8), (byte)a) is not { } d || d.Length != n) throw Gone("ЭБУ не отдал ячейки ОЗУ");
        double t = Now; for (int i = 0; i < n; i++) _ram[addr + i] = (d[i], t);
    }

    public void Enter(Func<(double, byte[])> wait)
    {
        _awake = false; Heard = false; _rx.Clear(); _echo = false;
        _wire.Break(false); Until(Now + .35); // a quiet line first
        double t = Now; int word = 0x10 << 1 | 1 << 9; // start bit, eight bits from the lowest, stop bit
        try { for (int i = 0; i < 9; i++) { _wire.Break((word >> i & 1) == 0); Until(t + .2 * (i + 1)); } } finally { _wire.Break(false); }
        // The adapter hears its own slow bits as rubbish, and the ECU may still be repeating the greeting of a failed try: all that goes.
        // The new greeting comes after the stop bit and starts with 55.
        Until(t + 1.85); _wire.Take(); _rx.Clear();
        int b; double end = Now + 2; do b = Get(end - Now); while (b >= 0 && b != 0x55);
        if (b < 0) throw new IOException("ЭБУ не проснулся.");
        Heard = true; if (Get(.4) < 0 || (b = Get(.4)) < 0) throw Gone("приветствие не закончено");
        byte no = (byte)~b; Until(Now + .03); _wire.Send(new[] { no });
        int first = Get(1.2); if (first < 0) throw Gone("ЭБУ не назвал себя");
        _echo = first == no; if (!_echo) { var rest = _rx.ToArray(); _rx.Clear(); _rx.Enqueue((byte)first); foreach (var x in rest) _rx.Enqueue(x); }
        var id = new List<string>();
        for (int i = 0; i < 10; i++)
        {
            var f = Hear(); if (f[2] == 9) break;
            string s = Text(f[3..^1]); if (s != "") id.Add(s); Say(9);
        }
        Ident = id.ToArray(); Mark = string.Join(" ", id.Take(2)); _awake = true; _pointAt = Now;
    }
    /// <summary>ASCII written backwards.</summary>
    public static string Text(byte[] b) => new(b.Reverse().Where(x => x is > 32 and < 127).Select(x => (char)x).ToArray());

    /// <summary>One working point: registers CA..D5, the air meter and the spark angle, and in turn one of the slower blocks for the map tracker.</summary>
    public void Tick(double now, byte[] received)
    {
        if (!_awake) return; // the caller notices the silence and wakes the ECU again
        try
        {
            Read(0xCA, 12); if (Ask(8, 0) is { Length: >= 2 } a) Maf = a[0] << 8 | a[1]; Read(0xAE, 1);
            if (++_turn % 4 == 0) { var (addr, n) = Rest[_turn / 4 % Rest.Length]; Read(addr, n); }
        }
        catch (IOException) { return; }
        _pointAt = Now; _good.Enqueue(_pointAt); while (_good.Peek() < _pointAt - 5) _good.Dequeue(); Updates++;
    }
    private static readonly (int, int)[] Rest = { (0xB6, 20), (0x9E, 16), (0x4006, 2), (0xB6, 20), (0x465A, 2), (0x4640, 3), (0xB6, 20), (0x44DE, 14), (0x448F, 13), (0x8C, 2), (0x4114, 2) };

    public string Snapshot(double now) => string.Concat(ZeroCalLink.Blocks.Select(b => string.Concat(Enumerable.Range(b.Addr, b.Len).Select(a =>
        _ram.TryGetValue(a, out var v) && Now - v.At < (a is >= 0xCA and <= 0xD5 or 0xAE ? 2 : 30) ? v.B.ToString("X2") : "--"))));
    public object View(double now) => new { baud = Baud, mark = Mark, rate = Math.Round(_good.Count / 5.0, 1), age = double.IsFinite(_pointAt) ? Math.Round(Now - _pointAt, 2) : (double?)null, lost = Lost };

    /// <summary>The maps of the chip, 24 bytes at a time: about a minute and a half. Live data wait meanwhile.</summary>
    public byte[] ReadCal(Func<(double, byte[])> wait, Action<double> progress) => throw new NotSupportedException();
    public byte[] ReadCal(Block block, Action<double> progress)
    {
        var w = new byte[block.End - block.Start];
        for (int at = 0; at < w.Length;)
        {
            int n = Math.Min(24, w.Length - at), a = 0x8000 + block.Start + at;
            if (Ask(3, (byte)n, (byte)(a >> 8), (byte)a) is not { } d || d.Length != n) throw Gone("ЭБУ не отдал карты");
            d.CopyTo(w, at); at += n; progress((double)at / w.Length);
        }
        return w;
    }
    /// <summary>Hang up politely, so the ECU can be woken again at once.</summary>
    public void Bye() { if (_awake) try { _awake = false; _leaving = true; Say(6); } catch (Exception e) when (e is IOException or PortLostException or OperationCanceledException) { } }
}
