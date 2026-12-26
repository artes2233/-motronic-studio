using System.Diagnostics;

namespace MotronicApp;

/// <summary>
/// The fast mode Bosch left in the factory programs of M3.1 and M3.3.1: no slow address, no L line, any engine speed. From power-on the ECU listens at
/// 187500 baud, 8E1; one question, 06 00 01 [slot|count] [address] 03, names cells of RAM, and then eight of them come every ten milliseconds by themselves.
/// READ ONLY. Only that question and the stop byte 00 exist here. The ECU answers every byte but the last with its complement, and the next one leaves only after
/// the right complement: a byte the ECU heard wrong can therefore never become another command, because the closing 03 is not sent any more.
/// The question takes any address, so the maps, the names of the program and the stored faults can be read as well, eight bytes at a time.
/// Everything here was learnt and tried on the virtual ECUs, which run the factory code. Whether a cable passes 187500 baud shows only on a car.
/// </summary>
public sealed class FastLink : ILiveLink
{
    public const int LineBaud = 187500;
    /// <summary>The programs whose own code was seen answering. 484 and 404 with EWS do not have this mode.</summary>
    public static bool Fits(Block b) => b.Id is "7951" or "403" or "400" or "413" or "413_609" or "413_177" or "413_0800" or "413m3" or "404";

    /// <summary>One question: the first slot, the address as the ECU takes it (2000 and up are numbers in its own list of cells), and the cells that then come.</summary>
    private sealed record Ask(int Slot, int Addr, params int[] Cells);
    // 4472 and 14CC: speed x4. 8C, 8A: air, 4 to a kg/h. Coolant, air temperature and battery take turns with the air flow and the throttle: eight places are all there is.
    private static readonly Ask[]
        Main31 = { new(2, 0xAE, 0xAE), new(3, 0xCB, 0xCB) }, Slow31 = { new(4, 0xD0, 0xD0), new(4, 0xD4, 0xD4, 0xD5) }, Back31 = { new(4, 0x8C, 0x8C, 0x8D) },
        Main33 = { new(0, 0x14CC, 0x14CC, 0x14CD), new(2, 0x2004, 0xAE, 0xD5), new(7, 0xB6, 0xB6) }, Slow33 = { new(4, 0x2006, 0xD8, 0xD3, 0xD7) }, BackV8 = { new(4, 0x8A, 0x8A, 0x8B), new(6, 0xCC, 0xCC) },
        // Without the camshaft state nobody could tell which of the two sets of maps works, so on the 413 family the air comes as one byte, in steps of 4 kg/h, and E2 takes the place saved.
        Back33 = { new(4, 0xCE, 0xCE), new(5, 0xE2, 0xE2), new(6, 0xCC, 0xCC) },
        // Following the knock control: the number of the cylinder in turn stands where the air flow was. The spark next to it is then the spark of that one cylinder.
        BackKnock = { new(4, 0x8E, 0x8E), new(5, 0xE2, 0xE2), new(6, 0xCC, 0xCC) };
    /// <summary>What the ECU sends before it is asked for anything: 7951 and its sisters have a list of their own, on M3.3.1 it is empty.</summary>
    private static readonly int[] List31 = { 0x4472, 0x4473, 0x8E, 0xD4, 0xD0, 0xCA, 0xD2, 0xB6 };
    /// <summary>How often the slow cells are fetched. It costs about half a second of the picture.</summary>
    private const double SlowEvery = 30;

    private readonly IWire _wire;
    private readonly Action<byte[]> _approve;
    private readonly Func<bool> _stop;
    private readonly bool _m31;
    private readonly Ask[] _back;
    private readonly Block _block;
    private readonly Stopwatch _clock = Stopwatch.StartNew();
    private readonly Queue<byte> _rx = new();
    private readonly Dictionary<int, byte> _ram = new();
    private readonly Queue<double> _good = new();
    private readonly int[] _cells = new int[8];
    private readonly byte[] _frame = new byte[8];
    private int _have, _word = -1, _odd;
    private bool _echo, _leaving, _known, _checked;
    private double _slowAt, _start, _at = double.NegativeInfinity; private long _count;
    public int Baud => LineBaud;
    public string Mark => string.Join(" ", Ident.Take(2));
    /// <summary>Bosch number, Bosch program, BMW number, as they stand in the chip.</summary>
    public string[] Ident { get; private set; } = Array.Empty<string>();
    public int Lost { get; private set; }
    public int Updates { get; private set; }
    public bool Refused { get; private set; }
    public bool SlowBytes => false;
    /// <summary>Something came back during the last try: at least the adapter hears its own bytes.</summary>
    public bool Heard { get; private set; }
    /// <summary>The moment of the last frame by the ECU's own ten milliseconds: over USB the frames arrive in bunches.</summary>
    public double Time => _at;

    public FastLink(IWire wire, Block block, Action<byte[]> approve, Func<bool> stop, bool knock = false)
    {
        _wire = wire; _block = block; _m31 = block.Proto == null; _approve = approve; _stop = stop; _own = knock && block.Proto?.Knock is { } k ? new double[k.Cylinders] : null; _seen = new double[8];
        _back = _m31 ? Back31 : _own != null ? BackKnock : block.Proto!.Tele == "404" ? BackV8 : Back33;
    }
    private readonly double[]? _own; private readonly double[] _seen, _late = new double[8];
    /// <summary>How much later each cylinder fires than the earliest of its neighbours, those that fired within the last eighth of a second. All of them held back equally cannot be told this way, and which number a cylinder has is not known here either.</summary>
    public double[]? Behind() => _own == null || _word < 160 * 5 || Enumerable.Range(0, _own.Length).Any(i => _at - _seen[i] > 1) ? null : _late.Take(_own.Length).ToArray();
    private void Spark(int turn, double deg)
    {
        (_own![turn], _seen[turn]) = (deg, _at); double first = deg; for (int i = 0; i < _own.Length; i++) if (_at - _seen[i] < .125) first = Math.Max(first, _own[i]);
        _late[turn] = first - deg is var d && d >= 1.5 ? d : 0; // below two steps it may be the map itself: the engine moves on between two sparks
    }
    private double Now => _clock.Elapsed.TotalSeconds;
    private static IOException Gone(string why) => new("Быстрый режим: " + why + ".");
    private int Get(double seconds)
    {
        double end = Now + seconds;
        while (_rx.Count == 0)
        {
            if (!_leaving && _stop()) throw new OperationCanceledException();
            int left = (int)Math.Ceiling((end - Now) * 1000); if (left <= 0) return -1;
            foreach (var b in _wire.Wait(Math.Min(left, 100))) _rx.Enqueue(b);
        }
        Heard = true; return _rx.Dequeue();
    }
    private void Quiet(double seconds) { for (double end = Now + seconds; Now < end;) Get(end - Now); _rx.Clear(); _have = 0; }

    /// <summary>One question. While frames are running the first complement stands behind them; about one question in twenty collides with a frame and gets no answer.</summary>
    private void Say(Ask q)
    {
        var f = new byte[] { 6, 0, 1, (byte)(q.Slot << 4 | q.Cells.Length), (byte)(q.Addr >> 8), (byte)q.Addr, 3 }; _approve(f);
        bool first = !_known; if (first) _echo = false;
        for (int i = 0; i < f.Length; i++)
        {
            _wire.Send(new[] { f[i] }); byte yes = (byte)~f[i]; double end = Now + .13; // a question lost under a frame: the frames just go on
            for (int was = -1, b = -1, n = i == 0 ? _have : 0; i < f.Length - 1; was = b)
            {
                if (Now > end || (b = Get(end - Now)) < 0) throw Gone(Heard ? "ЭБУ не подтвердил байт" : "тишина"); // the ECU itself gives up after 50 ms
                n++;
                if (first && i == 0 && was == f[0] && b == yes) _echo = true; // the adapter hears what it says
                if (b != yes || _rx.Count > 0) { if (i > 0 && n > 2) throw Gone("ЭБУ ответил не то"); continue; }
                if (_echo ? was == f[i] : i > 0 || n % 8 == 1) break;
            }
        }
        if (_echo) for (int k = 0; Get(.06) is var b && b != 3; k++) if (b < 0 || k > 2) throw Gone("свой байт не вернулся");
        _known = true;
        for (int i = 0; i < q.Cells.Length; i++) _cells[q.Slot + i] = q.Cells[i];
        _have = 0; _start = double.NaN;
    }
    /// <summary>A question, and two frames after it: the ECU starts them anew within a twentieth of a second and must not be interrupted before that.</summary>
    private void Set(Ask q) { Say(q); for (int i = 0; i < 2; i++) if (!Next()) throw Gone("после вопроса кадры не пошли"); }

    /// <summary>The next frame. False when nothing came for a third of a second.</summary>
    public bool Next()
    {
        while (_have < 8) { int b = Get(.35); if (b < 0) return false; _frame[_have++] = (byte)b; }
        _have = 0;
        int at = Array.IndexOf(_cells, _m31 ? 0x4472 : 0x14CC);
        if (_cells[7] >= 0 && at >= 0)
        {
            // A lost byte would shift every value by one place. The speed cannot jump by four hundred between two frames, and never stands above ten thousand.
            int w = _frame[at] | _frame[at + 1] << 8;
            if (w > 40000 || _word >= 0 && Math.Abs(w - _word) > 1600) { if (++_odd > 2) throw Gone("кадры сбились"); return true; }
            _odd = 0; _word = w; _ram[_m31 ? 0xCD : 0xD0] = (byte)Math.Min(255, w / 160);
        }
        for (int i = 0; i < 8; i++) if (_cells[i] >= 0) _ram[_cells[i]] = _frame[i];
        if (Array.IndexOf(_cells, 0xCE) is >= 0 and var air && !_m31) (_ram[0x8A], _ram[0x8B]) = ((byte)(_frame[air] << 4), (byte)(_frame[air] >> 4));
        double now = Now;
        if (double.IsNaN(_start)) { _start = now; _count = 0; }
        double t = _start + ++_count * .01; if (now < t) { _start -= t - now; t = now; } else if (now - t > .1) { _start += now - t - .1; t = now - .1; }
        _at = Math.Max(t, _at + .001); Updates++;
        if (_own != null && _ram.TryGetValue(0x8E, out var turn) && turn < _own.Length && _ram.TryGetValue(0xAE, out var spark)) Spark(turn, -.75 * spark); _good.Enqueue(now); while (_good.Peek() < now - 2) _good.Dequeue();
        return true;
    }

    /// <summary>Starts the frames from any state of the ECU, in about a second and a half. The first time it also looks whose program answers.</summary>
    public void Enter(Func<(double, byte[])>? wait = null)
    {
        Heard = _known = false; _ram.Clear();
        Halt(); Quiet(.35); // frames of an earlier session, or half a question
        if (!_checked)
        {
            int zero = _m31 ? 0x8000 : 0; var plain = Block.All.First(b => b.Id == _block.Id);
            var name = Many(_m31 ? 0xFDF6 : (plain.Record > 0 ? plain.Record : 0xFE14) + 0x31, 27);
            string Part(int at, int n) => new(name.Skip(at).Take(n).Reverse().Select(b => b is > 32 and < 127 ? (char)b : '?').ToArray());
            Ident = new[] { Part(0, 10), Part(10, 10), Part(20, 7) };
            // The list of table addresses is the same in every chip of one program, whatever was tuned in it, and different in the others.
            if (!Many(zero + plain.DirAt, 8).SequenceEqual(plain.Ref.Skip(plain.DirAt).Take(8))) { Refused = true; throw new IOException($"В ЭБУ другая программа: блок {Ident[0]}, программа {Ident[1]}. Откройте её файл или создайте для неё проект."); }
            _checked = true;
        }
        Live();
    }
    private void Live()
    {
        _word = -1; _odd = 0; if (!_m31) Array.Fill(_cells, -1);
        if (_m31) { Halt(); Quiet(.35); List31.CopyTo(_cells, 0); } // the stop byte brings its own list back
        foreach (var q in (_m31 ? Main31 : Main33).Concat(_m31 ? Slow31 : Slow33).Concat(_back)) Set(q);
        _slowAt = Now + SlowEvery;
    }
    /// <summary>Eight bytes from anywhere, taken when two frames agree.</summary>
    private byte[] Eight(int addr)
    {
        Say(new Ask(0, addr, -1, -1, -1, -1, -1, -1, -1, -1)); byte[]? was = null;
        for (int i = 0; i < 12; i++) { if (!Next()) throw Gone("после вопроса кадры не пошли"); if (was != null && was.SequenceEqual(_frame)) return was; was = _frame.ToArray(); }
        return was!;
    }
    private byte[] Many(int addr, int n, Action<double>? progress = null)
    {
        var o = new List<byte>();
        for (int bad = 0; o.Count < n;)
            try { o.AddRange(Eight(addr + o.Count)); bad = 0; progress?.Invoke(Math.Min(1, o.Count / (double)n)); }
            catch (IOException) when (_known && ++bad < 6) { Lost++; Halt(); Quiet(.35); }
        return o.Take(n).ToArray();
    }
    /// <summary>Memory of the ECU: registers and RAM as they are, the program and the maps of the chip from 8000. The live picture stops meanwhile.</summary>
    public byte[] Peek(int addr, int n, Action<double>? progress = null) { var d = Many(addr, n, progress); Live(); return d; }
    public byte[] ReadCal(Action<double> progress) => Peek((_m31 ? 0x8000 : 0) + _block.Start, _block.End - _block.Start, progress);
    /// <summary>The fault memory of 405, 403 and 400: six bytes to a record from 4012, a zero code ends it. The workshop tester gets the first five of each, and so does the caller.</summary>
    public byte[] Faults()
    {
        var o = new List<byte>();
        for (int at = 0; at < 24; at += 4) { var d = Many(0x4012 + at * 6, 24); for (int i = 0; i < 24; i += 6) { if (d[i] == 0) { Live(); return o.ToArray(); } o.AddRange(d.Skip(i).Take(5)); } }
        Live(); return o.ToArray();
    }
    private void Halt() { _approve(new byte[] { 0 }); _wire.Send(new byte[] { 0 }); }

    /// <summary>Coolant, air temperature and battery once in a while, but not with the pedal down: then every hundredth counts.</summary>
    public void Refresh()
    {
        if (Now < _slowAt || _ram.TryGetValue(_m31 ? 0xCB : 0xCC, out var pedal) && pedal > 60) return;
        foreach (var q in _m31 ? Slow31 : Slow33) Set(q);
        foreach (var q in _back) Set(q);
        _slowAt = Now + SlowEvery;
    }
    public void Fail() => Lost++;
    /// <summary>The frames stop, and the ECU is as it was.</summary>
    public void Bye() { _leaving = true; try { Halt(); } catch (Exception e) when (e is PortLostException or IOException or InvalidOperationException) { } }

    public void Tick(double now, byte[] received) => throw new NotSupportedException();
    public byte[] ReadCal(Func<(double, byte[])> wait, Action<double> progress) => throw new NotSupportedException();
    private string Row(int from, int n) => string.Concat(Enumerable.Range(from, n).Select(a => _ram.TryGetValue(a, out var b) ? b.ToString("X2") : "--"));
    /// <summary>In the layout of the tracker, as from Zero Cal: ZeroCalLink.Blocks, or registers AE..ED, exact speed and air flow.</summary>
    public string Snapshot(double now) => _m31 ? string.Concat(ZeroCalLink.Blocks.Select(b => Row(b.Addr, b.Len))) : Row(0xAE, 64) + Row(0x14CC, 2) + Row(0x8A, 2);
    /// <summary>The program knows no cell for the fuel cut here, but closed throttle well above idle means it, or that it comes in a moment.</summary>
    public Frame Read(Block block)
    {
        string s = Snapshot(0); var f = _m31 ? CarEcu.Decode(s, _at) : CarEcu.DecodeFrame(block.Proto!.Tele, s, _at);
        int air = _ram.TryGetValue(_m31 ? 0x8C : 0x8A, out var l) && _ram.TryGetValue(_m31 ? 0x8D : 0x8B, out var h) ? l | h << 8 : -1; bool on = _word >= 160;
        return f with { Rpm = on ? _word / 4.0 : 0, EcuRpm = on ? _word / 4 : 0, AirGs = on && air >= 0 ? air / 14.4 : double.NaN, Knock = Behind(), Cut = _word > 1600 * 4 && _ram.TryGetValue(0xB6, out var g) && (g & 2) != 0 };
    }
    public object View(double now) => new { baud = Baud, mark = Mark, rate = Math.Round(_good.Count / 2.0, 1), age = double.IsFinite(_at) ? Math.Round(Math.Max(0, Now - _at), 2) : (double?)null, lost = Lost };
}
