using System.Diagnostics;

namespace MotronicApp;

/// <summary>
/// The factory diagnostics (KW71) of 405, 403 and 400, and of 413, the M3 and the V8, on a real K-Line. No change in the ECU is needed. The tester wakes the ECU with address 10
/// at 5 baud, then every byte in both directions is answered by its complement, so the link waits by itself instead of being ticked byte by byte.
/// Reading uses RAM (01), ROM (03), ADC (08), faults (07), CO (21), acknowledge (09) and good-bye (06). The three workshop orders, erase faults (05),
/// actuator test (04) and CO until ignition off (22), pass only with a permit given for that one block; burning (0B, 23) does not exist here.
/// </summary>
public sealed class StockLink : ILiveLink
{
    /// <summary>9375 baud, 8E1 in the 7951: 11 bits to a byte.</summary>
    public const int LineBaud = 9600;
    /// <summary>The 80C196KB programs load 18 where the 7951 has 19: 9868 baud. Three percent from 9600 is too much for eleven bits in a row.</summary>
    public const int FrameBaud = 9868;
    public static int BaudOf(Block b) => Workshop.Fits(b) && !b.Siemens ? FrameBaud : LineBaud;
    private readonly Block _block; private readonly bool _frame, _m17;
    private readonly IWire _wire; private bool _rts = true;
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
    public int Baud => BaudOf(_block);
    public string Mark { get; private set; } = "";
    /// <summary>Bosch number, Bosch program, BMW number as the ECU itself tells them.</summary>
    public string[] Ident { get; private set; } = Array.Empty<string>();
    public int Lost { get; private set; }
    /// <summary>How the last session ended, for the report.</summary>
    public string Why { get; private set; } = "";
    public int Updates { get; private set; }
    public bool Refused => false;
    public bool SlowBytes => false;
    public bool Awake => _awake;
    /// <summary>Something was heard during the last wake-up, and it was the ECU.</summary>
    public bool Heard { get; private set; }
    /// <summary>Air meter input, 0..1023; -1 until it is read.</summary>
    public int Maf { get; private set; } = -1;

    public StockLink(IWire wire, Block block, Action<byte[]> approve, Func<bool> stop) { _block = block; _frame = Workshop.Fits(block); _m17 = block.M17 != null; _wire = wire; _approve = approve; _stop = stop; }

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
    /// <summary>One byte out. On the single wire it comes straight back; a stray byte or two before it is only noise.</summary>
    private void Put(byte b)
    {
        _wire.Send(new[] { b }); if (!_echo) return;
        for (int stray = 0; stray < 4; stray++) { int x = Get(.25); if (x == b) return; if (x < 0) break; }
        throw Gone("свой байт не вернулся");
    }

    private void Say(params byte[] body)
    {
        // On the single wire the ECU also hears itself. Should it take its own closing 03 for the first byte of our block, "three bytes follow",
        // it confirms with FC. Three bytes is an acknowledge, so that is what it gets; then the question goes out as usual.
        for (int i = 0; i < 3 && Get(.004) == 0xFC; i++) { Send(1, 9); if (body.Length == 1 && body[0] == 9) return; Hear(); }
        _wire.Take(); _rx.Clear();
        Send(0, body);
    }
    /// <param name="from">1 when the ECU already has the length byte.</param>
    private void Send(int from, params byte[] body)
    {
        var f = new byte[body.Length + 3]; f[0] = (byte)(f.Length - 1); f[1] = ++_seq; body.CopyTo(f, 2); f[^1] = 3;
        _approve(f);
        for (int i = from; i < f.Length; i++)
        {
            Put(f[i]);
            if (i < f.Length - 1 && Get(.3) != (byte)~f[i]) throw Gone("ЭБУ не подтвердил байт");
        }
    }
    private byte[] Hear()
    {
        int n = Get(.9); if (n is < 3 or > 63) throw Gone(n < 0 ? "ЭБУ не ответил" : "длина ответа " + n);
        var f = new byte[n + 1]; f[0] = (byte)n; Put((byte)~n);
        for (int i = 1, again = 0; i <= n; i++)
        {
            double asked = Now; int b = Get(.3); if (b < 0) throw Gone("ответ не закончен");
            // A confirmation that got lost: after a tenth of a second the ECU starts the same block again, from its length.
            if (b == n && Now - asked > .085 && again++ < 3) { Put((byte)~n); i = 0; continue; }
            f[i] = (byte)b; if (i < n) Put((byte)~b);
        }
        if (f[n] != 3) throw Gone("нет конца блока");
        _seq = f[1]; return f;
    }
    /// <summary>The data of the answer; null when the ECU declines.</summary>
    private byte[]? Ask(params byte[] body) { try { Say(body); var f = Hear(); return f[2] is 0x0A or 0x09 ? null : f[3..^1]; } catch (IOException e) { _awake = false; Lost++; Why = $"{e.Message} Вопрос {string.Join(" ", body.Select(x => x.ToString("X2")))}"; throw; } }
    private void Read(int addr, int n)
    {
        int a = addr >= 0x4000 && !_m17 ? addr - 0x3E00 : addr; // the 7951 adds 3E00 to every address above 00FF; the others have no RAM up there
        if (Ask(1, (byte)n, (byte)(a >> 8), (byte)a) is not { } d || d.Length != n) throw Gone("ЭБУ не отдал ячейки ОЗУ");
        double t = Now; for (int i = 0; i < n; i++) _ram[addr + i] = (d[i], t);
    }

    public void Enter(Func<(double, byte[])> wait)
    {
        _awake = false; Heard = false; _rx.Clear(); _echo = false;
        _wire.Break(false, _rts); Until(Now + .35); // a quiet line first
        double t = Now; int word = 0x10 << 1 | 1 << 9; // start bit, eight bits from the lowest, stop bit
        try { for (int i = 0; i < 9; i++) { _wire.Break((word >> i & 1) == 0, _rts); Until(t + .2 * (i + 1)); } } finally { _wire.Break(false, _rts); }
        // The adapter hears its own slow bits as rubbish, and the ECU may still be repeating the greeting of a failed try: all that goes.
        // The new greeting comes after the stop bit and starts with 55.
        Until(t + 1.85); _wire.Take(); _rx.Clear();
        int b; double end = Now + 2; do b = Get(end - Now); while (b >= 0 && b != 0x55);
        if (b < 0) { _rts = !_rts; throw new IOException("ЭБУ не проснулся."); } // the next try with the other way to the L line; the one that worked stays
        Heard = true; if (Get(.4) < 0 || (b = Get(.4)) < 0) throw Gone("приветствие не закончено");
        byte no = (byte)~b; Until(Now + .03); _wire.Send(new[] { no });
        int first = Get(1.2); if (first < 0) throw Gone("ЭБУ не назвал себя");
        _echo = first == no; if (!_echo) { var rest = _rx.ToArray(); _rx.Clear(); _rx.Enqueue((byte)first); foreach (var x in rest) _rx.Enqueue(x); }
        var id = new List<byte[]>();
        for (int i = 0; i < 10; i++)
        {
            var f = Hear(); if (f[2] == 9) break;
            id.Add(f[3..^1]); Say(9);
        }
        Ident = Workshop.Names(id); Mark = string.Join(" ", Ident.Take(2)); _awake = true; _pointAt = Now;
    }

    /// <summary>One working point: registers CA..D5, the air meter and the spark angle, and in turn the oxygen sensor or one of the slower blocks for the map tracker.</summary>
    public void Tick(double now, byte[] received)
    {
        if (!_awake) return; // the caller notices the silence and wakes the ECU again
        try
        {
            if (_block.Siemens)
            {
                // command 12 tells most of it at once, in this order; load, spark and the flags are asked for apart, the oxygen loop and the knock control in turn
                if (Ask(0x12) is not { Length: 17 } all) throw Gone("ЭБУ не отдал живые данные"); double t = Now; for (int i = 0; i < 17; i++) _ram[Live12[i]] = (all[i], t);
                Read(0x9E, 2); Read(Spark, 1); Read(0xB6, 4); if (++_turn % 3 == 0) Read(0x236, 1); else if (_turn % 3 == 1) Read(0xBA, 16); else if (_turn % 6 == 2) Read(_block.Id == "ms40_1" ? 0x301 : 0x2FB, 6);
                Done(); return;
            }
            if (_m17)
            {
                // Motronic 1.3 and 1.7 build the answer in cells the running engine uses too: more than 12 bytes at once come back damaged (Workshop17.Most).
                // Flags, speed and load, the spark and the injection every time; the sensors one channel a turn.
                Read(0x28, 1); Read(0x3B, 1); Read(0x40, 1); Read(0x50, 1); Read(0x5B, 2);
                int ch = Adc17[_turn++ % Adc17.Length]; if (Ask(8, (byte)ch) is { Length: >= 2 } v) _adc[ch] = (v[1], Now);
                Done(); return;
            }
            if (_frame)
            {
                // one byte takes the ECU ten milliseconds: throttle, exact speed, load, temperatures and supply every time, the flags, the air and the knock control in turn
                Read(0xCC, 13); Read(0x14CC, 2); Read(0xAE, 1); var (addr, n) = RestFrame[_turn++ % RestFrame.Length]; Read(addr, n); if (_turn % 3 == 0 && Ask(8, 0) is { Length: >= 2 } m) Maf = m[0] << 8 | m[1];
                Done(); return;
            }
            Read(0xCA, 12); if (Ask(8, 0) is { Length: >= 2 } a) Maf = a[0] << 8 | a[1]; Read(0xAE, 1);
// Every second point: while the ECU steers by its oxygen sensor, the correction it makes; at full throttle, when it does not, the sensor itself.
            if (++_turn % 2 != 0) { if (_ram.TryGetValue(0xB7, out var b7) && (b7.B & 0x40) != 0 && _ram.TryGetValue(0xCB, out var pedal) && pedal.B < 150) Read(0x44DE, 14); else Read(0x4640, 1); }
            else { var (addr, n) = Rest[_turn / 2 % Rest.Length]; Read(addr, n); }
        }
        catch (IOException) { return; }
        Done();
    }
    private void Done()
    {
        _pointAt = Now; _good.Enqueue(_pointAt); while (_good.Peek() < _pointAt - 5) _good.Dequeue(); Updates++;
    }
    private static readonly (int, int)[] Rest = { (0xB6, 20), (0x4114, 6), (0xB6, 20), (0x4640, 3), (0xB6, 20), (0x9E, 16), (0xB6, 20), (0x4006, 2), (0xB6, 20), (0x465A, 2), (0xB6, 20), (0x448F, 13), (0xB6, 20), (0x8C, 2), (0xB6, 20), (0x4640, 3), (0xB6, 20), (0x44DE, 14) }; // the flags most often

    private int Spark => _block.Id == "ms40_1" ? 0x2D9 : 0x2D3;
    private static readonly int[] Adc17 = { 3, 4, 1, 2, 5, 0 }; // coolant, throttle, supply, air, oxygen sensor or CO screw, air meter
    private readonly Dictionary<int, (byte B, double At)> _adc = new();
    private static readonly int[] Live12 = { 0x9A, 0x9B, 0x23E, 0x23D, 0x247, 0x296, 0x297, 0x21E, 0x21F, 0x240, 0x2A6, 0x26E, 0x23F, 0x243, 0x1EC, 0x26F, 0x270 };
    private static readonly (int, int)[] RestFrame = { (0xB6, 2), (0x8A, 2), (0xE2, 1), (0xB6, 2), (0x8A, 2), (0xB6, 24), (0xB6, 2), (0x8A, 2), (0xDC, 18) };

    // The learned correction comes round once in 18 slow turns: 25 s with a quick adapter, 45 s with one that waits 16 ms. It changes over minutes.
    public string Snapshot(double now) => _m17 ? Row(0, 256) + "|" + string.Concat(Enumerable.Range(0, 6).Select(c => _adc.TryGetValue(c, out var v) && Now - v.At < 5 ? v.B.ToString("X2") : "--")) : _block.Siemens ? Row(0x9A, 2) + Row(0x9E, 2) + Row(0x296, 2) + Row(0x21E, 2) + Row(Spark - 1, 2) + Row(0x23C, 2) + Row(0x23E, 2) + Row(0x240, 2) + Row(0x242, 2) + Row(0x2A6, 2) + Row(0x8A, 2) // in the order of FrameLink
        + "0000" + Row(0xB0, 32) + Row(_block.Id == "ms40_1" ? 0x301 : 0x2FB, 8) + Row(0x236, 1) : _frame ? Row(0xAE, 64) + Row(0x14CC, 2) + Row(0x8A, 2) : string.Concat(ZeroCalLink.Blocks.Select(b => string.Concat(Enumerable.Range(b.Addr, b.Len).Select(a =>
        _ram.TryGetValue(a, out var v) && Now - v.At < (a is >= 0xCA and <= 0xD5 or 0xAE ? 2 : a is >= 0x4114 and <= 0x4119 ? 150 : 30) ? v.B.ToString("X2") : "--"))));
    private string Row(int from, int n) => string.Concat(Enumerable.Range(from, n).Select(a => _ram.TryGetValue(a, out var v) && Now - v.At < (a is >= 0xCC and <= 0xD8 or 0xAE or 0x14CC or 0x14CD ? 3 : 20) ? v.B.ToString("X2") : "--"));
    public object View(double now) => new { baud = Baud, mark = Mark, rate = Math.Round(_good.Count / 5.0, 1), age = double.IsFinite(_pointAt) ? Math.Round(Now - _pointAt, 2) : (double?)null, lost = Lost };

    /// <summary>The maps of the chip, 24 bytes at a time: about a minute and a half. Live data wait meanwhile.</summary>
    public byte[] ReadCal(Func<(double, byte[])> wait, Action<double> progress) => throw new NotSupportedException();
    public byte[] ReadCal(Block block, Action<double> progress)
    {
        var w = new byte[block.End - block.Start];
        for (int at = 0; at < w.Length;)
        {
            int n = Math.Min(_m17 ? Workshop17.Most : 24, w.Length - at), a = (_frame || _m17 ? 0 : 0x8000) + block.Start + at; // 1.3 and 1.7 ask for ROM as it stands in the file
            if (Ask(3, (byte)n, (byte)(a >> 8), (byte)a) is not { } d || d.Length != n) throw Gone("ЭБУ не отдал карты");
            d.CopyTo(w, at); at += n; progress((double)at / w.Length);
        }
        return w;
    }
    /// <summary>One of the 34 DIS functions, answered in the words the bench uses, so one page serves both.</summary>
    public string Job(int id, int a, int n)
    {
        string Hex(IEnumerable<byte> b) => Convert.ToHexString(b.ToArray()).ToLowerInvariant();
        string Raw(byte[] f) => " raw=" + Hex(f);
        string Num(double x) => x.ToString("0.###", System.Globalization.CultureInfo.InvariantCulture);
        byte[] Talk(params byte[] body) { try { Say(body); return Hear(); } catch (IOException e) { _awake = false; Lost++; Why = e.Message + " Функция " + id; throw; } }
        if (_frame) return Workshop.Run(_block, id, a, n, body => Talk(body));
        if (_m17) return Workshop17.Run(_block, id, a, n, body => Talk(body));
        byte[] Ram(int addr, int len) => Talk(1, (byte)len, (byte)(addr >> 8), (byte)addr);
        string Told(byte[] f, double scaled) => f[2] is 0x0A ? "status=NAK_0x0A" + Raw(f) : "status=READ scaled=" + Num(scaled) + Raw(f);
        int Adc(byte[] f) => f.Length > 5 ? f[3] << 8 | f[4] : -1;
        string Order(byte[] f) => "status=" + (f[2] switch { 9 => "ACK", 0x0A => "NAK_0x0A", _ => "REPLY" }) + Raw(f);
        byte[] g;
        switch (id)
        {
            case 1 or 6: return "status=OK";
            case 2: return "status=STATIC_INFO";
            case 3 or 4: g = Talk((byte)(id == 3 ? 1 : 3), (byte)n, (byte)(a >> 8), (byte)a); return $"status={(g[2] == 0x0A ? "NAK_0x0A" : "READ")} addr=0x{a:x4} data={Hex(g[3..^1])}" + Raw(g);
            case 5: g = Talk(8, (byte)a); return g.Length > 5 ? $"status=READ ch={a} raw10={Adc(g)}" + Raw(g) : "status=UNAVAILABLE";
            case 7: return Workshop.Stored(body => Talk(body));
            case 8: g = Talk(5); return "status=" + (g[2] == 0x0A ? "NAK_0x0A" : "OK") + Raw(g);
            case >= 9 and <= 17: return Order(Talk(4, Actuators[id - 9]));
            case 18: g = Talk(8, 0); return Told(g, Adc(g) * .003175 + 1.899);
            case 19: g = Talk(8, 2); return Told(g, Adc(g) * .005);
            case 21: g = Talk(8, 6); return Told(g, Adc(g) * .00125);
            case 25: g = Talk(8, 3); return Told(g, Adc(g) * .017025);
            case 20: g = Ram(0xAE, 2); return Told(g, 78 - .75 * g[3]);
            case 22: g = Ram(0xCD, 2); return Told(g, g[3] * 40);
            case 23: g = Ram(0xD4, 2); return Told(g, g[3] * .75 - 48);
            case 24: g = Ram(0xD0, 2); return Told(g, g[3] * .75 - 48);
            case 34: g = Ram(0xD2, 2); return Told(g, g[3] * .05);
            case 26: g = Ram(0x0842, 2); return Told(g, g[3] * 1.156);
            case 27:
                int v = Ram(0xB6, 1)[3], w = Ram(0x9E, 1)[3], x = Ram(0x08CF, 1)[3]; int B(int q, int m) => (q & m) != 0 ? 1 : 0;
                return $"status=READ S_LL={B(v, 2)} S_VL={B(v, 1)} S_KO={B(w, 0x80)} S_AC={B(w, 0x40)} S_FS={B(w, 0x10)} S_ZWE={B(w, 8)} S_TEV={B(x, 2)}";
            case 30: g = Talk(0x21, 1); return "status=" + (g[2] == 0x0A ? "NAK_0x0A" : "REPLY") + Raw(g);
            case 31: return Order(Talk(0x22, 1, 0, (byte)a));
            default: throw new InvalidOperationException("На машине эта функция закрыта.");
        }
    }
    /// <summary>Codes of jobs 09..17: the ECU's own table at 80B5..80BF.</summary>
    private static readonly byte[] Actuators = { 0x03, 0x05, 0x04, 0x21, 0x1F, 0x20, 0x24, 0x1D, 0x25 };

    /// <summary>Nothing to ask: the ECU goes on with what it was told to do.</summary>
    public void Idle() { try { Ask(9); } catch (IOException) { } }
    /// <summary>Hang up politely, so the ECU can be woken again at once.</summary>
    public void Bye() { if (_awake) try { _awake = false; _leaving = true; Say(6); Hear(); } catch (Exception e) when (e is IOException or PortLostException or OperationCanceledException) { } finally { _leaving = false; } }
}
