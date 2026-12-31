using System.Diagnostics;

namespace MotronicApp;

/// <summary>
/// The fast mode Bosch left in the factory programs of M3.1 and M3.3.1: no slow address, no L line, any engine speed. From power-on the ECU listens at
/// 187500 baud, 8E1; one question, 06 00 01 [slot|count] [address] 03, names cells of RAM, and then eight of them come every ten milliseconds by themselves.
/// Three things exist here and no more: that question, the stop byte 00, and the ten live corrections of 405, 403 and 400 (Correct), which the caller approves only behind the owner's permit. The ECU answers every byte but the last with its complement, and the next one leaves only after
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
    /// <summary>
    /// Two places of the eight take turns: while the engine runs evenly the ECU is asked for another pair of cells several times a second, and nearly everything the program knows comes
    /// round in a few seconds. A question stops the frames for a tenth of a second, so when the speed, the pedal or the load move, the turn waits and the first pair stays.
    /// </summary>
    /// <param name="Every">How often it is wanted, s.</param> <param name="Keep">How long the value is worth showing, s.</param>
    /// <param name="Here">It belongs to the working point it was read at and is dropped when the engine leaves that point.</param>
    private sealed record Turn(int Addr, double Every, double Keep, bool Here = true);
    private static readonly Turn[]
        // 44D8 the injection, 2 us; 46 the last reading of the air meter, already turned into air by its table; 44DE, 44EA, 4114 the correction by the oxygen sensor: quick, slow, learnt; 4116, 4118 what it had learnt to add to every injection; 46D1 how far the valve of the tank vent is open; 4640 the sensor itself; 465A the idle valve; 463F the throttle and 463C the two temperature sensors as the converter gave them; D0 air, D4 coolant and battery; the rest are the flags that choose the maps.
        Turns31 = { new(0x44D8, 1.2, 6), new(0x46, 1.5, 6), new(0x8C, 1.5, .5), new(0xB7, 1.5, 10), new(0x44DE, 1.2, 7), new(0x44EA, 2.5, 20, false), new(0x4116, 15, 90, false), new(0x4118, 60, 200, false), new(0x4114, 8, 90, false), new(0x4640, 1.5, 7), new(0xC5, 2.5, 12), new(0xBB, 4, 25), new(0xBF, 4, 25), new(0x465A, 2.5, 12),
            new(0x9E, 5, 25), new(0xA7, 5, 25), new(0xAB, 5, 25), new(0x4006, 5, 25), new(0x448F, 5, 25), new(0x4498, 5, 25), new(0x449A, 5, 25), new(0x4642, 5, 25), new(0x463F, 6, 25), new(0x463C, 20, 120, false), new(0xD4, 10, 120, false), new(0xD0, 30, 120, false), new(0x46D1, 4, 15, false) },
        // E2 the camshaft: it stays while the engine moves. 155E the whole correction by the sensor as the output chip gets it, 1283.3 the loop is closed, 12A8 the sensor itself, 84 the pulse of the idle valve, 187C the converter's code of the air meter (187B in 609 and 177), 1454 of the throttle, 1450 of the two temperature sensors.
        Turns33 = { new(0xE2, 1, 10), new(0x1568, .8, 3), new(0x187C, 1.5, 3), new(0x8A, 1.5, .5), new(0x155E, 1, 5), new(0x1283, 1.5, 8), new(0x12A8, 1.2, 4), new(0xB7, 1.5, 8), new(0xC7, 1.5, 8), new(0x84, 2.5, 8), new(0x1454, 6, 15), new(0x1450, 20, 120, false), new(0xD7, 10, 120, false), new(0xD3, 30, 120, false) },
        // The two banks of the V8 have a correction each.
        TurnsV8 = { new(0x157A, .8, 3), new(0x189F, 1.5, 3), new(0x8A, 1.5, .5), new(0x1572, 1.2, 5), new(0x1574, 1.2, 5), new(0x1282, 1.5, 8), new(0xB7, 1.5, 8), new(0xC7, 1.5, 8), new(0xE2, 1.5, 8), new(0x84, 2.5, 8), new(0x1454, 6, 15), new(0x1450, 20, 120, false), new(0xD7, 10, 120, false), new(0xD3, 30, 120, false) };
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
    private int _have, _word = -1, _odd, _other; private double _wordAt;
    private bool _echo, _leaving, _known, _checked;
    private double _slowAt, _start, _at = double.NegativeInfinity; private long _count;
    /// <summary>Taking turns: when each pair was read last, which one is on the line and since when, what a change costs, and the last half second of the engine.</summary>
    private readonly Turn[]? _turns; private readonly double[] _read = Array.Empty<double>(); private readonly int _home, _maf; private int _now; private bool _ran; private double _since, _cost = .12, _flow;
    private readonly Dictionary<int, (double At, int Word, int Load, int Flags)> _when = new(); private readonly Queue<(double T, int Word, int Load, int Pedal)> _way = new();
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

    public FastLink(IWire wire, Block block, Action<byte[]> approve, Func<bool> stop, bool knock = false, string? hold = null, double final = Gears.Final)
    {
        _final = final; _wire = wire; _block = block; _m31 = block.Proto == null; _approve = approve; _stop = stop; _own = knock && block.Proto?.Knock is { } k ? new double[k.Cylinders] : null; _seen = new double[8];
        if (hold != "off" && _own == null)
        {
            bool v8 = block.Proto?.Tele == "404"; _maf = _m31 ? 0x46 : v8 ? 0x189F : block.Id is "413_609" or "413_177" ? 0x187B : 0x187C;
            _turns = (_m31 ? Turns31 : v8 ? TurnsV8 : Turns33).Select(q => q.Addr == 0x187C ? q with { Addr = _maf } : q).ToArray(); _read = new double[_turns.Length];
            _home = hold == "maf" ? Array.FindIndex(_turns, q => q.Addr == _maf) : hold == "ti" ? Array.FindIndex(_turns, q => q.Addr is 0x44D8 or 0x157A or 0x1568) : 0;
        }
        _back = _turns != null ? _m31 ? Array.Empty<Ask>() : new Ask[] { new(6, 0xCC, 0xCC) } : _m31 ? Back31 : _own != null ? BackKnock : block.Proto!.Tele == "404" ? BackV8 : Back33;
    }
    private readonly double _final;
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
        Say(new byte[] { 6, 0, 1, (byte)(q.Slot << 4 | q.Cells.Length), (byte)(q.Addr >> 8), (byte)q.Addr, 3 });
        for (int i = 0; i < q.Cells.Length; i++) _cells[q.Slot + i] = q.Cells[i];
    }
    private void Say(byte[] f)
    {
        _approve(f);
        bool first = !_known; if (first) _echo = false;
        // A few milliseconds behind a frame: the first byte must not meet the next one. And between its complement and the next byte the ECU needs a moment to listen again.
        if (!double.IsNaN(_start) && _count > 0) { double at = (Now - _start) % .01; Hold(at < .003 ? .003 - at : at > .006 ? .013 - at : 0); }
        for (int i = 0; i < f.Length; i++)
        {
            if (i > 0) Hold(.001); _wire.Send(new[] { f[i] }); byte yes = (byte)~f[i]; double end = Now + .13; // a question lost under a frame: the frames just go on
            for (int was = -1, b = -1, n = i == 0 ? _have : 0; i < f.Length - 1; was = b)
            {
                if (Now > end || (b = Get(end - Now)) < 0) { _have = i == 0 && !_echo ? n % 8 : 0; throw Gone(Heard ? "ЭБУ не подтвердил байт" : "тишина"); } // the ECU itself gives up after 50 ms
                n++;
                if (first && i == 0 && was == f[0] && b == yes) _echo = true; // the adapter hears what it says
                if (b != yes || _rx.Count > 0) { if (i > 0 && n > 2) throw Gone("ЭБУ ответил не то"); continue; }
                if (_echo ? was == f[i] : i > 0 || n % 8 == 1) break;
            }
        }
        if (_echo) for (int k = 0; Get(.06) is var b && b != 3; k++) if (b < 0 || k > 2) throw Gone("свой байт не вернулся");
        _known = true; _have = 0; _start = double.NaN;
    }
    private void Hold(double seconds) { for (double end = Now + seconds; Now < end;) Thread.SpinWait(50); }
    /// <summary>
    /// A question, and two frames after it: the ECU starts them anew within a twentieth of a second and must not be interrupted before that.
    /// Silence behind a whole question is another matter than a question that broke off: about once in four hundred the ECU refuses with a block of its own, 04 three times, and then goes back to the list
    /// it had at power-on. Asking again would bring frames whose cells are not the ones expected, so the caller has to begin from the stop byte.
    /// </summary>
    private void Set(Ask q)
    {
        Sure(() => Say(q)); for (int i = 0; i < 2; i++) if (!Next()) throw Gone("после вопроса кадры не пошли");
    }
    /// <summary>The ECU forgets a question that broke off, and the next one is a new one.</summary>
    private void Sure(Action say)
    {
        for (int left = 2; ; left--) try { say(); return; } catch (IOException) when (_known && left > 0) { Lost++; _rx.Clear(); }
    }

    // ---- live corrections: ten numbers the factory program of 405, 403 and 400 adds to its tables, 4303-430C, if bit 7 of 6AF8 in its maps is set. The same as LiveTrim on the bench.
    // The ECU keeps them until the stop byte or the ignition: a computer that hangs leaves them where they are (seen on the virtual ECU, two minutes). So the limits are such that a forgotten number does no harm,
    // see LiveTrim.Safe, and every way back to the live picture begins with the stop byte, that is from nothing.
    private static readonly byte[] None31 = { 30, 128, 128, 128, 0, 0, 0, 0, 0, 0 };
    /// <summary>What stands in the ECU by its own word.</summary>
    public byte[] Trims { get; private set; } = None31;
    /// <summary>Whether the maps in the chip let the ECU look at the corrections at all.</summary>
    public bool Unlocked { get; private set; }
    private volatile byte[]? _wish;
    public void Want(byte[] v) => _wish = (byte[])v.Clone();
    /// <summary>Sends what was wished last and reads it back. Called between two frames.</summary>
    public void Correct()
    {
        if (_wish is not { } v || v.SequenceEqual(Trims)) return;
        var f = new byte[18]; (f[0], f[2], f[3], f[4], f[6], f[17]) = (17, 2, 0x53, 10, 1, 3); v.CopyTo(f, 7); var was = Trims;
        Sure(() => Say(f)); for (int i = 0; i < 2; i++) if (!Next()) throw Gone("после поправки кадры не пошли");
        for (int i = 0; i < 10; i += 2)
        {
            if (was[i] == v[i] && was[i + 1] == v[i + 1]) continue; int at = 0x4303 + i; Set(new Ask(4, at, at, at + 1));
            if (_ram[at] != v[i] || _ram[at + 1] != v[i + 1]) throw Gone("ЭБУ запомнил другую поправку, всё снято"); // the caller starts anew, and that begins with the stop byte
        }
        Trims = v; if (_turns != null) Go(_home); else Live31Back();
    }
    /// <summary>Without the turns the two places had the temperatures and the air.</summary>
    private void Live31Back() { foreach (var q in Slow31.Concat(_back)) Set(q); }

    /// <summary>The next frame. False when nothing came for a third of a second.</summary>
    public bool Next()
    {
        while (_have < 8) { int b = Get(.35); if (b < 0) return false; _frame[_have++] = (byte)b; }
        _have = 0;
        int at = Array.IndexOf(_cells, _m31 ? 0x4472 : 0x14CC);
        if (_cells[7] >= 0 && at >= 0)
        {
            // A lost byte would shift every value by one place. The speed cannot jump by four hundred between two frames, nor rise faster than eight thousand a second while a question silenced them, and never stands above ten thousand.
            int w = _frame[at] | _frame[at + 1] << 8;
            if (w > 40000 || _word >= 0 && Math.Abs(w - _word) > 1600 + 32000 * Math.Min(.5, Now - _wordAt)) { if (++_odd > 2) throw Gone("кадры сбились"); return true; }
            // In the ECU's own list the number of the cylinder, 0 to 5, stands where the spark is expected. No spark of a running engine is 74 degrees early.
            if (_m31 && _cells[2] == 0xAE && w > 2000 && _frame[2] < 6) { if (++_other > 2) throw Gone("ЭБУ вернулся к своему списку ячеек"); return true; }
            _other = 0; _odd = 0; _word = w; _wordAt = Now; _ram[_m31 ? 0xCD : 0xD0] = (byte)Math.Min(255, w / 160);
        }
        for (int i = 0; i < 8; i++) if (_cells[i] >= 0) _ram[_cells[i]] = _frame[i];
        if (_turns != null) Follow();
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
            if (_m31) Unlocked = (Many(0x8000 + LiveTrim.Lock(_block), 1)[0] & 0x80) != 0;
            _checked = true;
        }
        Live();
    }
    private int Load => _ram.TryGetValue(_m31 ? 0xD2 : 0xD5, out var l) ? l : 0;
    private int Pedal => _ram.TryGetValue(_m31 ? 0xCB : 0xCC, out var p) ? p : 0;
    private int Mode => _ram.TryGetValue(0xB6, out var m) ? m & 7 : 0;
    /// <summary>Every frame: where the engine is, and the air. The load of the ECU is the air of one stroke, so between two readings of the air the load and the speed give it; the ratio is learnt while both are there.</summary>
    private void Follow()
    {
        double t = Now; int air = _m31 ? 0x8C : 0x8A, load = Load;
        if (_word < 160) _ran = false;
        else if (!_ran)
        {
            // The engine has just begun to turn. What was read while it stood, zeros mostly, says nothing any more; only the temperatures stay.
            _ran = true; _flow = 0; for (int i = 0; i < _turns!.Length; i++) { _read[i] = t - 60; if (_turns[i].Addr is not (0xD4 or 0xD0 or 0xD7 or 0xD3 or 0x463C or 0x1450)) { _when.Remove(_turns[i].Addr); _when.Remove(_turns[i].Addr + 1); } }
        }
        for (int i = 0; i < 8; i++) if (_cells[i] >= 0) _when[_cells[i]] = (t, _word, load, Mode);
        _way.Enqueue((t, _word, load, Pedal)); while (_way.Peek().T < t - .6) _way.Dequeue();
        if (_cells.Contains(-1) || _word < 160 || load < 5 || _m31 && (Mode & 4) != 0) return; // while it starts, the load is a number of the tables, not the air
        double stroke = (load + .5) * _word;
        if (_cells.Contains(air)) { double k = (_ram[air] | _ram[air + 1] << 8) / stroke; _flow = _flow == 0 ? k : _flow + (k - _flow) * .1; }
        else if (_flow > 0) { int a = (int)Math.Min(65535, _flow * stroke); (_ram[air], _ram[air + 1]) = ((byte)a, (byte)(a >> 8)); _when[air] = _when[air + 1] = (t, _word, load, Mode); }
    }
    private void Go(int i) { double t = _read[_now] = Now; var q = _turns![i]; Set(new Ask(4, q.Addr, q.Addr, q.Addr + 1)); (_now, _since) = (i, Now); _read[i] = _since; _cost += (Math.Min(.4, _since - t) - _cost) * .2; }
    /// <summary>The pair that is wanted most: the longest overdue, and those the engine has left behind before the others.</summary>
    /// <remarks>On an even run the cells asked for every second and a half or more often stay as they are: the injection, the air, the oxygen sensor and its correction,
    /// what AutoTune, the lambda and the analyses of the injectors and the air meter live on. The rest is asked for only as often as it takes to stay true, a third of the time it is worth
    /// showing. On the virtual 405 behind an adapter of 16 ms a minute of driving gave 67 rows a second instead of 47, and frames came 67 % of the time instead of 47 %.</remarks>
    private int Wanted(bool even = false) { int best = 0; double top = -1, t = Now; for (int i = 0; i < _read.Length; i++) if ((t - _read[i]) / Every(_turns![i], even) * (Fresh(_turns[i].Addr) ? 1 : 3) is var d && d > top) (best, top) = (i, d); return best; }
    private double Every(Turn q, bool even) => q.Addr == 0x4642 && Rolling ? 1.5 : even && q.Every > 1.5 ? Math.Max(q.Every, q.Keep / 3.5) : q.Every;
    /// <summary>How long a pair stays on the line while the engine runs evenly before the next question: every question stops the frames for 0.11–0.19 s.</summary>
    private const double EvenStay = .25;
    /// <summary>0 the engine runs evenly, 1 it moves slowly, 2 it moves: judged by the last third of a second. With the pedal far down even a slow climb is a pull.</summary>
    private int Pace()
    {
        if (_way.Count < 2) return 0; var b = _way.Last(); var a = _way.First(); foreach (var x in _way) if (x.T <= b.T - .3) a = x; else break;
        double s = Math.Max(1, (b.T - a.T) / .3), w = Math.Abs(b.Word - a.Word) / 4 / s, l = Math.Abs(b.Load - a.Load) / s, p = Math.Abs(b.Pedal - a.Pedal);
        return w < 25 && l <= 3 && p <= 2 ? 0 : w > 120 || l > 12 || p > 8 || b.Pedal > 100 ? 2 : 1;
    }
    /// <summary>When the engine starts to move, a quarter of a second of frames comes before the way back: two silences in a row would hide the beginning of a pull.</summary>
    private void Rotate()
    {
        double stood = Now - _since; int pace = Pace();
        if (pace == 2) { if (_now != _home) { if (stood > .25) Go(_home); } else if (stood > 5 && Pedal <= 60) Go(Wanted()); return; }
        // At idle nothing moves, and the first moment of a press of the pedal must not fall into a silence: longer looks, fewer questions. The first recording from a car lost it in every second press.
        bool rest = pace == 0 && _m31 && (Mode & 2) != 0 && _read.All(x => x > 0);
        if (stood >= (rest ? .3 : pace == 0 ? EvenStay : Math.Max(.4, 3 * _cost)) && Wanted(pace == 0) is var i && i != _now) Go(i);
    }
    /// <summary>A cell that is still true: young enough, and read where the engine is now.</summary>
    private bool Fresh(int cell)
    {
        if (_turns == null || Array.IndexOf(_cells, cell) >= 0) return true; int at = Array.FindIndex(_turns, q => cell == q.Addr || cell == q.Addr + 1); if (at < 0) return true;
        var t = _turns[at]; if (!_when.TryGetValue(cell, out var w) || Now - w.At > t.Keep) return false;
        return !t.Here || Mode == w.Flags && Math.Abs(Load - w.Load) <= 3 + w.Load / 8 && Math.Abs(_word - w.Word) <= 400 + w.Word / 10;
    }
    /// <summary>The road speed last read was not nothing: then it is asked for every second and a half, which is enough to tell every gear, except in a hard pull, where nothing is asked.</summary>
    private bool Rolling => _ram.TryGetValue(0x4642, out var v) && v > 2;
    private int Cell(int a) => _ram.TryGetValue(a, out var b) && Fresh(a) ? b : -1;
    private int Pair(int a) => Cell(a) is >= 0 and var l && Cell(a + 1) is >= 0 and var h ? l | h << 8 : -1;
    private void Live()
    {
        Trims = None31; _wish = null; _word = -1; _odd = _other = 0; if (!_m31) Array.Fill(_cells, -1);
        if (_m31) { Halt(); Quiet(.35); List31.CopyTo(_cells, 0); } // the stop byte brings its own list back
        foreach (var q in (_m31 ? Main31 : Main33).Concat(_m31 ? Slow31 : Slow33).Concat(_back)) Set(q);
        _slowAt = Now + SlowEvery;
        if (_turns == null) return;
        _when.Clear(); _way.Clear(); _flow = 0; Array.Fill(_read, Now - 60); int air = Array.FindIndex(_turns, q => q.Addr == (_m31 ? 0x8C : 0x8A));
        for (int i = 0; i < _turns.Length; i++) if (!_turns[i].Here && _ram.TryGetValue(_turns[i].Addr, out _)) { _read[i] = Now; _when[_turns[i].Addr] = _when[_turns[i].Addr + 1] = (Now, _word, 0, 0); }
        _now = air; Go(air);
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
            catch (IOException) when (_known && ++bad < 6) { Lost++; if (bad > 2) { Halt(); Quiet(.35); } else _rx.Clear(); }
        return o.Take(n).ToArray();
    }
    /// <summary>Memory of the ECU: registers and RAM as they are, the program and the maps of the chip from 8000. The live picture stops meanwhile.</summary>
    public byte[] Peek(int addr, int n, Action<double>? progress = null) { var d = Many(addr, n, progress); Live(); return d; }
    /// <summary>Eight bytes for the dump. A lost byte is asked for again; after several the line is started anew by the caller.</summary>
    public byte[] Piece(int addr) => Many(addr, 8);
    /// <summary>Back to the live picture.</summary>
    public void Resume() => Live();
    public byte[] ReadCal(Action<double> progress) => Peek((_m31 ? 0x8000 : 0) + _block.Start, _block.End - _block.Start, progress);
    /// <summary>The fault memory of 405, 403 and 400: six bytes to a record from 4012, a zero code ends it. The workshop tester gets the first five of each, and so does the caller.</summary>
    public byte[] Faults()
    {
        var o = new List<byte>();
        if (!_m31) // 413, the M3, the V8: from 1038 to the word at 11DC, six bytes to a record as well
        {
            var end = Many(0x11DC, 2); int stop = Math.Clamp(end[0] | end[1] << 8, 0x1038, 0x11DC), len = (stop - 0x1038) / 6 * 6;
            if (len > 0) { var d = Many(0x1038, len); for (int i = 0; i < len; i += 6) if ((d[i + 1] & 0x20) != 0) o.AddRange(d.Skip(i).Take(5)); } // the workshop command shows only those with this bit
            Live(); return o.ToArray();
        }
        for (int at = 0; at < 24; at += 4) { var d = Many(0x4012 + at * 6, 24); for (int i = 0; i < 24; i += 6) { if (d[i] == 0) { Live(); return o.ToArray(); } o.AddRange(d.Skip(i).Take(5)); } }
        Live(); return o.ToArray();
    }
    private void Halt() { _approve(new byte[] { 0 }); _wire.Send(new byte[] { 0 }); }

    /// <summary>Coolant, air temperature and battery once in a while, but not with the pedal down: then every hundredth counts.</summary>
    public void Refresh()
    {
        if (_turns != null) { Rotate(); return; }
        if (Now < _slowAt || _ram.TryGetValue(_m31 ? 0xCB : 0xCC, out var pedal) && pedal > 60) return;
        foreach (var q in _m31 ? Slow31 : Slow33) Set(q);
        foreach (var q in _back) Set(q);
        _slowAt = Now + SlowEvery;
    }
    public void Fail() => Lost++;
    /// <summary>The frames stop, and the ECU is as it was.</summary>
    public void Bye()
    {
        _leaving = true;
        if (!Trims.SequenceEqual(None31)) try { _wish = None31; Correct(); Quiet(.05); Halt(); Quiet(.1); } catch (Exception e) when (e is PortLostException or IOException or InvalidOperationException) { }
        try { Halt(); } catch (Exception e) when (e is PortLostException or IOException or InvalidOperationException) { }
    }

    public void Tick(double now, byte[] received) => throw new NotSupportedException();
    public byte[] ReadCal(Func<(double, byte[])> wait, Action<double> progress) => throw new NotSupportedException();
    private string Row(int from, int n) => string.Concat(Enumerable.Range(from, n).Select(a => Cell(a) is >= 0 and var b ? b.ToString("X2") : "--"));
    /// <summary>In the layout of the tracker, as from Full Online: ZeroCalLink.Blocks, or registers AE..ED, exact speed and air flow.</summary>
    public string Snapshot(double now) => _m31 ? string.Concat(ZeroCalLink.Blocks.Select(b => Row(b.Addr, b.Len))) : Row(0xAE, 64) + Row(0x14CC, 2) + Row(0x8A, 2);
    /// <summary>The program knows no cell for the fuel cut here, but closed throttle well above idle means it, or that it comes in a moment.</summary>
    public Frame Read(Block block)
    {
        string s = Snapshot(0); var f = _m31 ? CarEcu.Decode(s, _at) : CarEcu.DecodeFrame(block.Proto!.Tele, s, _at);
        int air = Pair(_m31 ? 0x8C : 0x8A); bool on = _word >= 160;
        if (_turns != null && on)
        {
            bool v8 = block.Proto?.Tele == "404"; int ti = Pair(_m31 ? 0x44D8 : v8 ? 0x157A : 0x1568); int Code(int a) => Cell(a) is >= 0 and var c ? c * 4 : -1;
            f = f with { FuelWord = Math.Max(0, ti), AirNow = _m31 ? Pair(_maf) : -1, Adc = new[] { _m31 ? -1 : Code(_maf), Code(_m31 ? 0x463F : 0x1454), Code(_m31 ? 0x4640 : v8 ? -1 : 0x12A8), Code(_m31 ? 0x463C : 0x1450), Code(_m31 ? 0x463D : 0x1451) } };
            if (_m31) f = f with { Vent = Cell(0x46D1) is >= 0 and var vent ? vent / 2.55 : double.NaN };
            if (!_m31)
            {
                int state = Cell(v8 ? 0x1282 : 0x1283), one = Pair(v8 ? 0x1572 : 0x155E), two = v8 ? Pair(0x1574) : one, valve = Pair(0x84); bool? listens = state < 0 ? null : (state & 8) != 0;
                double corr = one >= 0 && two >= 0 ? ((one + two) / 2.0 - 0x8000) / 655.36 : double.NaN;
                f = f with { Listens = listens, Corr = corr, Loop = listens == true ? corr : double.NaN, LambdaVolt = !v8 && Cell(0x12A8) is >= 0 and var volt ? volt * .005 : double.NaN, IdleValve = valve > 0 ? Math.Clamp(valve * .018 - 12, 0, 100) : double.NaN };
            }
        }
        if (_m31 && on && Cell(0x4642) is > 0 and var road && _when.TryGetValue(0x4642, out var seen)) f = f with { Gear = Gears.Of(seen.Word / 4.0, road * 1.156, _final) };
        return f with { Rpm = on ? _word / 4.0 : 0, EcuRpm = on ? _word / 4 : 0, AirGs = on && air >= 0 ? air / 14.4 : double.NaN, Knock = Behind(), Cut = _word > 1600 * 4 && _ram.TryGetValue(0xB6, out var g) && (g & 2) != 0 };
    }
    public object View(double now) => new { baud = Baud, mark = Mark, rate = Math.Round(_good.Count / 2.0, 1), age = double.IsFinite(_at) ? Math.Round(Math.Max(0, Now - _at), 2) : (double?)null, lost = Lost };
}
