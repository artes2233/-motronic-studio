namespace MotronicApp;

/// <summary>What the car connection needs from a Full Online protocol. All waiting is done by the caller, times are seconds.</summary>
public interface ILiveLink
{
    int Baud { get; }
    string Mark { get; }
    int Lost { get; }
    int Updates { get; }
    bool Refused { get; }
    bool SlowBytes { get; }
    void Enter(Func<(double, byte[])> wait);
    void Tick(double now, byte[] received);
    string Snapshot(double now);
    object View(double now);
    /// <summary>The calibration the engine really runs on, tables in RAM included. Reads only.</summary>
    byte[] ReadCal(Func<(double, byte[])> wait, Action<double> progress);
}

/// <summary>
/// Full Online of 413, 404, 484, 506 and MS40: "3C N data SUM XOR", answered by "C3 N data SUM XOR". Only the questions
/// ID (01), READ (02) and telemetry (06) exist here; there is no way to ask for a write.
/// </summary>
public sealed class FrameLink : ILiveLink
{
    /// <summary>
    /// The live picture: registers AE..CD and CE..ED, exact speed, air flow; MS40 has telemetry and its flags B0..CF. ui/activity.js uses the same list.
    /// Telemetry (06) is not used on the Bosch programs: in the owner's first 18750 and 31250 images of 413 its list sits at an odd address and the answer is rubbish.
    /// </summary>
    private readonly byte[][] _ask;
    private readonly int[] _len, _order;
    private readonly byte[][] _data;
    private readonly double[] _at;
    private readonly Block _block;
    private readonly Action<byte[]> _send;
    private readonly List<byte> _rx = new();
    private readonly Queue<double> _good = new();
    private readonly double _byteTime;
    private int _now = -1, _turn;
    private double _until, _quiet;
    private bool _online;
    public int Baud { get; }
    public string Mark { get; private set; } = "";
    public int Lost { get; private set; }
    public int Updates { get; private set; }
    public bool Refused { get; private set; }
    public bool SlowBytes => false;

    public FrameLink(Block block, int baud, Action<byte[]> send)
    {
        _block = block; Baud = baud; _send = send; _byteTime = 10.0 / baud;
        bool ms = block.Proto!.Tele == "ms40";
        static byte[] Read(int addr, int n) => new byte[] { 2, (byte)addr, (byte)(addr >> 8), (byte)n };
        // The last ones: how far each cylinder is held back because of knock. The row of the memory follows the zone, see Tick.
        var k = block.Proto.Knock!;
        _ask = ms ? new[] { new byte[] { 6 }, Read(0xB0, 32), Read(k.Zone, 8) } : new[] { Read(0xAE, 32), Read(0xCE, 32), Read(0x14CC, 2), Read(0x8A, 2), Read(k.Zone, 4), Read(k.Jump, 16), Read(KnockCells.Memory, 8) };
        _len = ms ? new[] { 24, 32, 8 } : new[] { 32, 32, 2, 2, 4, 16, 8 }; _order = ms ? new[] { 0, 0, 1, 0, 0, 2 } : new[] { 0, 1, 2, 0, 5, 4, 0, 1, 2, 0, 6, 3 };
        // Siemens: bit 2 of 236 says that the mixture follows the oxygen sensor. Found on the bench of both programs: on at idle and part load, off at full throttle, with the sensor unplugged and in the MS40.1 file that has it switched off.
        if (ms) { _ask = _ask.Append(Read(0x236, 1)).ToArray(); _len = _len.Append(1).ToArray(); _order = new[] { 0, 0, 1, 0, 0, 2, 0, 3 }; }
        // The 413 family: 155E the correction by the oxygen sensor as the output chip gets it, bit 3 of 1283 the loop is closed. Without them a recording says only half of the fuel. Known for these programs only.
        if (block.Proto.Tele == "413") { _ask = _ask.Append(Read(0x155E, 2)).Append(Read(0x1283, 1)).ToArray(); _len = _len.Append(2).Append(1).ToArray(); _order = new[] { 0, 1, 2, 0, 5, 7, 4, 0, 1, 2, 0, 6, 8, 3 }; }
        // The V8: the correction of each bank as the output chip gets it, two words, and bit 3 of 1282 the loop is closed. 1572 and 1574 in the 404; the programs with EWS (404 EWS, 484) keep them at 16FC and 16FE,
        // found on the owner's virtual ECU: what is written into the packets to the output chip stands there, and 1572 stays empty. The loop bit is the same in all three.
        else if (block.Proto.Tele == "404") { _ask = _ask.Append(Read(V8Corr(block), 4)).Append(Read(0x1282, 1)).ToArray(); _len = _len.Append(4).Append(1).ToArray(); _order = new[] { 0, 1, 2, 0, 5, 7, 4, 0, 1, 2, 0, 6, 8, 3 }; }
        _data = _len.Select(n => new byte[n]).ToArray(); _at = _len.Select(_ => double.NegativeInfinity).ToArray();
    }

    /// <summary>Where a V8 program keeps the correction by its two oxygen sensors.</summary>
    internal static int V8Corr(Block b) => b.Id is "404ews" or "484" ? 0x16FC : 0x1572;

    private static byte[] Frame(byte[] p)
    {
        int sum = p.Length, xor = p.Length;
        foreach (var b in p) { sum += b; xor ^= b; }
        return new byte[] { 0x3C, (byte)p.Length }.Concat(p).Append((byte)sum).Append((byte)xor).ToArray();
    }
    /// <summary>The answer to command c with n bytes after the command code; status answers and other lengths do not match.</summary>
    private static byte[]? Find(List<byte> r, int c, int n)
    {
        for (int i = 0; i + n + 5 <= r.Count; i++)
        {
            if (r[i] != 0xC3 || r[i + 1] != n + 1 || r[i + 2] != (c | 0x80)) continue;
            int sum = n + 1, xor = n + 1;
            for (int k = i + 2; k < i + 3 + n; k++) { sum += r[k]; xor ^= r[k]; }
            if (r[i + 3 + n] == (byte)sum && r[i + 4 + n] == (byte)xor) return r.GetRange(i + 3, n).ToArray();
        }
        return null;
    }
    private double Answer(int sent, int reply, double think = .3) => (sent + reply) * _byteTime + think;

    public void Tick(double now, byte[] received)
    {
        _rx.AddRange(received);
        if (_now >= 0)
        {
            if (Find(_rx, _ask[_now][0], _len[_now]) is { } d)
            {
                _data[_now] = d; _at[_now] = now; if (_now == 0) { _good.Enqueue(now); Updates++; }
                if (_now == 4) { int row = KnockCells.Memory + Math.Min(d[0], (byte)0xA0); (_ask[6][1], _ask[6][2]) = ((byte)row, (byte)(row >> 8)); }
                _now = -1; _quiet = now + .003; return;
            }
            if (now <= _until) return;
            Lost++; _now = -1; _quiet = now + .4; // the ECU drops an unfinished command after silence
        }
        while (_good.Count > 0 && _good.Peek() < now - 2) _good.Dequeue();
        if (!_online || now < _quiet) return;
        int missing = Array.FindIndex(_at, double.IsNegativeInfinity);
        _now = missing >= 0 ? missing : _order[_turn++ % _order.Length];
        var f = Frame(_ask[_now]); _rx.Clear(); _send(f); _until = now + Answer(f.Length, _len[_now] + 5);
    }

    /// <summary>Seconds since the last good answer to the main question.</summary>
    internal double Age(double now) => now - _at[0];
    private byte[]? Exchange(byte[] p, int n, Func<(double, byte[])> wait, double think = .3)
    {
        var f = Frame(p); _rx.Clear(); _send(f);
        for (double end = double.NaN; ;)
        {
            var (now, got) = wait(); _rx.AddRange(got);
            if (double.IsNaN(end)) end = now + Answer(f.Length, n + 5, think);
            if (Find(_rx, p[0], n) is { } d) return d;
            if (now > end) return null;
        }
    }
    /// <summary>For the bench: one question with its answer, n bytes after the command code; null when none came.</summary>
    internal byte[]? Ask(byte[] p, int n, Func<(double, byte[])> wait) => Exchange(p, n, wait);
    /// <summary>The question of the poll on its way gets its answer or its time first: while the ECU talks it does not listen.</summary>
    internal void Finish(Func<(double, byte[])> wait)
    {
        bool on = _online; _online = false;
        try { for (int i = 0; _now >= 0 && i < 1000; i++) { var (now, got) = wait(); Tick(now, got); } } finally { _online = on; }
    }
    private byte[] Read(int addr, int n, Func<(double, byte[])> wait)
    {
        for (int i = 0; i < 6; i++)
        {
            if (i > 0) { Lost++; double t = double.NaN; while (true) { var (now, _) = wait(); if (double.IsNaN(t)) t = now; if (now - t > .4) break; } }
            if (Exchange(new[] { (byte)2, (byte)addr, (byte)(addr >> 8), (byte)n }, n, wait) is { } d) return d;
        }
        throw new IOException("ЭБУ не ответил на чтение по K-Line.");
    }
    private byte[] Read(int from, int to, Func<(double, byte[])> wait, Action<int> done)
    {
        var o = new byte[to - from];
        for (int i = 0; i < o.Length; i += 32) { int n = Math.Min(32, o.Length - i); Read(from + i, n, wait).CopyTo(o, i); done(n); }
        return o;
    }

    public void Enter(Func<(double, byte[])> wait)
    {
        _online = false; _now = -1; Refused = false; _rx.Clear(); Array.Fill(_at, double.NegativeInfinity);
        for (int i = 0; i < 12; i++)
        {
            _send(new byte[] { 0xA5 }); wait(); wait();
            // The name is ten characters on every program of this family.
            // With EWS the first bytes only wake the line up, and it hangs up again after 0.3 s without a good question: ask twice, the first time without much patience.
            if ((Exchange(new byte[] { 1 }, 10, wait, .06) ?? Exchange(new byte[] { 1 }, 10, wait)) is not { } id) { for (int k = 0; k < 4 + i % 3; k++) wait(); continue; }
            Mark = new string(id.Select(b => b is > 32 and < 127 ? (char)b : '?').ToArray());
            if (!_block.Marks.Contains(Mark)) { Refused = true; throw new IOException($"В ЭБУ не та прошивка: отметка «{Mark}», а для открытого проекта нужна {string.Join(" или ", _block.Marks)}. Откройте прошивку этого блока."); }
            _online = true; return;
        }
        throw new IOException("Full Online не ответила: онлайн не включился.");
    }

    public byte[] ReadCal(Func<(double, byte[])> wait, Action<double> progress)
    {
        var p = _block.Proto!; int all = _block.End - _block.Start + (p.Chunks.Length > 0 ? p.Chunks.Sum(c => c.B - c.A) : p.Last), done = 0;
        void Step(int n) { done += n; progress(Math.Min(1, done / (double)all)); }
        var cal = Read(_block.Start, _block.End, wait, Step);
        if ((p.Mode > 0 ? Read(p.Mode, 1, wait)[0] : Exchange(new byte[] { 6 }, 24, wait) is { } t ? t[22] : 0) == 0) return cal; // the engine runs on the chip
        if (p.Chunks.Length > 0)
        {
            foreach (var (a, b, ram) in p.Chunks) Read(ram, ram + b - a, wait, Step).CopyTo(cal, a - _block.Start);
            // the RAM copy holds the RAM addresses of its axes
            foreach (var (at, n) in _block.Fixed) for (int i = at; i < at + n; i++) if (i >= _block.Start && i < _block.End) cal[i - _block.Start] = _block.Ref[i];
            return cal;
        }
        int W(byte[] d, int i) => d[i] | d[i + 1] << 8;
        var ptr = Read(p.Ptr + 2, p.Ptr + p.Last + 2, wait, Step); // numbers start at 2
        var rom = Enumerable.Range(1, p.Last / 2).Select(i => W(_block.Ref, _block.DirAt + 2 * i)).ToArray();
        for (int i = 0; i < rom.Length; i++)
        {
            int at = W(ptr, 2 * i); if (at < p.WinStart || at >= p.WinEnd) continue;
            int next = rom.Where(x => x > rom[i]).DefaultIfEmpty(_block.DirAt).Min(), n = Math.Min(next - rom[i], p.WinEnd - at);
            Read(at, at + n, wait, _ => { }).CopyTo(cal, rom[i] - _block.Start);
        }
        return cal;
    }

    public string Snapshot(double now) => string.Concat(_len.Select((n, i) => now - _at[i] < 2.5 ? Convert.ToHexString(_data[i]) : new string('-', n * 2)));
    public object View(double now) => new { baud = Baud, mark = Mark, rate = Math.Round(_good.Count / 2.0, 1), age = double.IsFinite(_at[0]) ? Math.Round(now - _at[0], 2) : (double?)null, lost = Lost };
}
