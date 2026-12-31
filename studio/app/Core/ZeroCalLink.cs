namespace MotronicApp;

/// <summary>
/// Full Online R3 to R7 client for 405, 403 and 400: one wire, one question at a time. It does not know what carries the bytes: the bench passes them to
/// the emulated K-line, a COM port can do the same later. Times are seconds of the ECU's own life.
/// Reads take any RAM address. Writes go only to the calibration copy, 0x5000 up to the map directory, and are always read back.
/// </summary>
public sealed class ZeroCalLink : ILiveLink
{
    public const int Window = 0x5000;
    private readonly int _end; // exclusive; table pointers follow and must never be written
    /// <summary>What the map tracker needs; ui/activity.js uses the same list. The first block carries the working point and flags.</summary>
    public static readonly (int Addr, int Len)[] Blocks = { (0xB6, 32), (0x9E, 17), (0x4006, 2), (0x448F, 13), (0x4640, 3), (0x465A, 2), (0x8C, 2), (0x44DE, 14), (0x4114, 6) };
    public const int MarkAddr = 0xFF9D;
    private readonly string _mark;
    /// <summary>What the image calls itself, "ZCAL-R7" for example. Empty until online.</summary>
    public string Mark { get; private set; } = "";
    private readonly Action<byte[]> _send;
    private readonly double _byteTime;
    private double _tail;
    /// <summary>R3 at 14400 needs 4 ms between bytes, later ones need none. Until the mark is read the slow way is used.</summary>
    public bool SlowBytes { get; private set; }
    private double _gap => SlowBytes ? .004 : 0;
    private readonly byte[][] _data = Blocks.Select(b => new byte[b.Len]).ToArray();
    private readonly double[] _at = Blocks.Select(_ => double.NegativeInfinity).ToArray();
    private readonly List<byte> _rx = new();
    private readonly Queue<double> _good = new();
    private int _ask = -1, _slow = 2, _airAt;
    /// <summary>The air flow. Two bytes, and it moves as fast as the pedal: asked after every third point, not once in nine turns as the slow ones.</summary>
    private static readonly int Air = Array.FindIndex(Blocks, b => b.Addr == 0x8C);
    private int _turn;
    private double _until, _quiet;
    private int? _watched;
    private int _block = 16;
    /// <summary>Poll the block with this address more often than the other slow ones.</summary>
    public void Watch(int addr) => _watched = Array.FindIndex(Blocks, b => b.Addr == addr);
    public int Baud { get; }
    public bool Online { get; private set; }
    public int Lost { get; private set; }
    public int Updates { get; private set; } // fresh working points
    public bool Refused { get; private set; } // something answered, but it is not the Full Online of this block

    public ZeroCalLink(Block block, int baud, Action<byte[]> send)
    {
        Baud = baud; _send = send; _byteTime = 10.0 / baud; _mark = block.Mark; _end = block.RamEnd;
        SlowBytes = baud == 14400;
    }

    private static byte[] Frame(params byte[] p) { byte x = 0; foreach (var b in p) x ^= b; return p.Append(x).ToArray(); }
    private static byte[] ReadFrame(int a, int n) => Frame((byte)'R', (byte)a, (byte)(a >> 8), (byte)n);
    private double Answer(int sent, int reply) => sent * (_byteTime + _gap) + reply * (_byteTime + .003) + .25;

    /// <summary>Reply: 5B, address, length, data, sum of everything after 5B.</summary>
    private static byte[]? Find(List<byte> r, int a, int n)
    {
        for (int i = 0; i + n + 5 <= r.Count; i++)
        {
            if (r[i] != 0x5B || r[i + 1] != (byte)a || r[i + 2] != (byte)(a >> 8) || r[i + 3] != n) continue;
            int sum = 0;
            for (int k = i + 1; k < i + 4 + n; k++) sum += r[k];
            if ((byte)sum == r[i + 4 + n]) return r.GetRange(i + 4, n).ToArray();
        }
        return null;
    }

    // ---- the stream: "C 03 n" asks for n frames, AA 55, the cells, their sum. All that a recording needs comes in one frame: a hundred of them a second at 31250 baud, 52 at 14400 (32 on R3), 9 at 2400.
    /// <summary>Set for the car: frames in a row, and between two rows the cells that are not in a frame. The bench writes edits at any moment and keeps to single questions.</summary>
    public bool Stream { get; init; }
    /// <summary>One frame: when, the tracker blocks with its cells put in, speed x4, injection in 2 us, the code of the air meter 0-255, air in 1/4 kg/h or -1, how far the valve of the tank vent is open, percent.</summary>
    public readonly record struct Point(double T, string Track, int Word, int Ti, int Meter, int Air, double Vent);
    public Queue<Point> Points { get; } = new();
    /// <summary>The cells of the frame in their order. R4 has C8 where the spark should be, a cell that never changes, so there the spark is read between the rows.
    /// 44CC is not the measured air: the program works it out from the throttle for the case that the meter fails. R3 and R4 have the reading of the meter in 457C, R5 and R6 have no measured air at all, R7 has it in 8C.</summary>
    private static readonly int[]
        Cells4 = { 0x4472, 0x4473, 0x8C, 0x8D, 0x44CC, 0x44CD, 0x44D8, 0x44D9, 0x4802, 0xD2, 0xCB, 0xD4, 0xD0, 0xD5, 0xC8, 0xD9, 0x44EA, 0x44EB, 0x4006, 0xC2, 0x4801, 0x465B, 0x4640 },
        Cells5 = { 0x4472, 0x4473, 0x44DE, 0x44DF, 0x44CC, 0x44CD, 0x44D8, 0x44D9, 0x4802, 0xD2, 0xCB, 0xD4, 0xD0, 0xD5, 0xAE, 0xB6, 0x44EA, 0x44EB, 0x4006, 0xB7, 0x4801, 0x465B, 0x4640 };
    /// <summary>R6 and R7: seventeen cells that every frame has, then the number of a pair and the pair itself. The pairs go round, so nothing has to be asked for between the rows.</summary>
    private static readonly int[]
        Cells6 = { 0x4472, 0x4473, 0x44CC, 0x44CD, 0x44D8, 0x44D9, 0x4802, 0xD2, 0xCB, 0xAE, 0xB6, 0xB7, 0x44DE, 0x44DF, 0x4640, 0xC5, 0x4801 },
        Cells7 = Cells6.Select(a => a switch { 0x44CC => 0x8C, 0x44CD => 0x8D, _ => a }).ToArray(),
        Pairs6 = { 0xD4, 0xD0, 0x465A, 0x44EA, 0xBB, 0x4114, 0xBF, 0x9E, 0xA7, 0xAB, 0x4006, 0x448F, 0x4498, 0x449A, 0x4642, 0xC9, 0xCF, 0xD3 },
        Pairs7 = Pairs6.Concat(new[] { 0x4116, 0x4118, 0x46CF, 0x46D1, 0x410E, 0x410A }).ToArray();
    private bool Measured => Mark.EndsWith('7');
    private bool Round => Mark.EndsWith('6') || Measured;
    private int[] Pairs => Measured ? Pairs7 : Pairs6;
    /// <summary>Cells the tracker does not know, by address: the value and when it came.</summary>
    private readonly Dictionary<int, (byte V, double At)> _more = new();
    /// <summary>The slow pairs of a cell are worth showing until they had time to come round again.</summary>
    private double Keep => Math.Max(2.5, 1.7 * Pairs.Length * Pace);
    private bool Whole => Mark.EndsWith('5') || Round;
    private int Long => Round ? 23 : 26;
    private readonly double[][] _born = Blocks.Select(b => Enumerable.Repeat(double.NegativeInfinity, b.Len).ToArray()).ToArray(); // R6: the age of every single cell
    private int _left, _reads, _step; private bool _first, _full; private double _edited = double.NegativeInfinity, _frameAt = double.NegativeInfinity;
    /// <summary>From frame to frame: its bytes and what the ECU needs to put them together. Seen on the virtual ECU.</summary>
    private double Pace => Long * _byteTime + (Mark.EndsWith('3') ? Baud <= 2400 ? .009 : .0127 : .0012);
    /// <summary>The ECU does not listen while it sends, so an edit waits for the end of a row. On R6 a new row costs one frame, and all rows are short.</summary>
    private void Row(double now)
    {
        byte n = (byte)Math.Clamp(Math.Round((Round ? .25 : !Whole || now - _edited < 5 ? .2 : .8) / Pace), 2, 200); _left = n; _first = true; _reads = Round ? 0 : Whole ? 1 : 2;
        var f = Frame((byte)'C', 3, n); _rx.Clear(); _send(f); _until = now + Answer(f.Length, Long);
    }
    private void Frames(double now)
    {
        var got = new List<byte[]>();
        for (int i = 0; _left > 0;)
        {
            while (i + 1 < _rx.Count && (_rx[i] != 0xAA || _rx[i + 1] != 0x55)) i++;
            if (i + Long > _rx.Count) { _rx.RemoveRange(0, Math.Min(i, _rx.Count)); break; }
            int sum = 0; for (int k = i + 2; k < i + Long - 1; k++) sum += _rx[k];
            if ((byte)sum != _rx[i + Long - 1]) { i++; continue; }
            got.Add(_rx.GetRange(i + 2, Long - 3).ToArray()); _rx.RemoveRange(0, i + Long); i = 0; _left--;
        }
        // Over USB the frames come in bunches: their moments follow the pace of the ECU and only lean towards the clock of the computer.
        for (int k = 0; k < got.Count; k++)
        {
            double heard = now - (got.Count - 1 - k) * Pace, next = _frameAt + Pace; _frameAt = _first || Math.Abs(heard - next) > Pace + .04 ? Math.Max(heard, _frameAt + Pace / 2) : next + (heard - next) * .1;
            _first = false; Put(got[k], _frameAt);
        }
        if (got.Count > 0) _until = now + .25 + 3 * Pace;
        if (_left == 0) _quiet = now + Math.Max(_tail, .004);
        else if (now > _until) { Lost++; _left = 0; _quiet = now + .3; }
    }
    private void Put(byte[] d, double at)
    {
        var cells = Measured ? Cells7 : Round ? Cells6 : Whole ? Cells5 : Cells4; var pairs = Pairs; for (int i = 0; i < cells.Length; i++) Set(cells[i], d[i], at);
        if (Round && d[17] < pairs.Length) { Set(pairs[d[17]], d[18], at); Set(pairs[d[17]] + 1, d[19], at); }
        int word = d[0] | d[1] << 8, meter = Round ? d[6] : d[8], ti = Round ? 4 : 6, air = Measured || !Whole ? 2 : -1; Set(0xCD, (byte)Math.Min(255, word / 160), at); if (air > 0) _at[Air] = at; if (Round) _at[0] = at;
        else if (Whole) { foreach (int a in new[] { 0x9E, 0x44DE, 0x4640, 0x465A }) { int b = Array.FindIndex(Blocks, x => x.Addr == a); if (double.IsFinite(_at[b])) _at[b] = Math.Max(_at[b], at - 3); } }
        if (Round && !_full && !(_full = pairs.All(a => { int b = Array.FindIndex(Blocks, x => a >= x.Addr && a < x.Addr + x.Len); return b < 0 ? _more.ContainsKey(a) : double.IsFinite(_born[b][a - Blocks[b].Addr]); }))) return; // the first sixth of a second: the pairs have not all been round yet
        _good.Enqueue(at); Updates++; Points.Enqueue(new Point(at, Snapshot(at), word, d[ti] | d[ti + 1] << 8, meter, air > 0 ? d[air] | d[air + 1] << 8 : -1, _more.TryGetValue(0x46D1, out var vent) && at - vent.At < Keep ? vent.V / 2.55 : double.NaN));
    }
    private void Set(int addr, byte v, double at) { for (int i = 0; i < Blocks.Length; i++) if (addr >= Blocks[i].Addr && addr < Blocks[i].Addr + Blocks[i].Len) { _data[i][addr - Blocks[i].Addr] = v; _born[i][addr - Blocks[i].Addr] = at; return; } _more[addr] = (v, at); }

    /// <summary>Background polling. Call with every piece of time and the bytes the ECU sent in it.</summary>
    public void Tick(double now, byte[] received)
    {
        _rx.AddRange(received);
        while (_good.Count > 0 && _good.Peek() < now - 2) _good.Dequeue();
        if (_left > 0) { Frames(now); return; }
        if (_ask >= 0)
        {
            var (a, n) = Blocks[_ask];
            var d = Find(_rx, a, n);
            if (d != null) { _data[_ask] = d; _at[_ask] = now; if (_ask == 0 && !Stream) { _good.Enqueue(now); Updates++; } _ask = -1; _quiet = now + _tail; return; }
            else if (now > _until) { Lost++; _ask = -1; _quiet = now + .3; } // the ECU forgets an unfinished command after silence
            else return;
        }
        if (!Online || now < _quiet) return;
        // Working point and flags most of the time; the slowly changing rest in between. At first everything once.
        int missing = Stream && Round ? -1 : Array.FindIndex(_at, double.IsNegativeInfinity);
        if (missing >= 0) _ask = missing;
        else if (Stream)
        {
            if (_reads == 0) { Row(now); return; }
            // R4: the spark every time; then the flags, and every third time one of the slow blocks
            _reads--; if (_reads > 0) _ask = 1; else if (++_step % 3 != 0) _ask = 0; else { do _slow = _slow % (Blocks.Length - 1) + 1; while (_slow == Air || _slow == 1 && !Whole); _ask = _slow; }
        }
        else if (Updates >= _airAt + 3) { _airAt = Updates; _ask = Air; }
        else if (++_turn % 3 != 0) _ask = 0;
        else if (_turn % 9 != 0) _ask = _watched ?? 1; // spark angle, or the lambda correction while tuning
        else { _ask = _slow; do _slow = _slow % (Blocks.Length - 1) + 1; while (_slow == 1 || _slow == Air); }
        var f = ReadFrame(Blocks[_ask].Addr, Blocks[_ask].Len);
        _rx.Clear(); _send(f); _until = now + Answer(f.Length, Blocks[_ask].Len + 5);
    }

    /// <summary>Ask and wait. "wait" lets the ECU live for a moment and returns (its time, bytes it sent).</summary>
    private byte[]? Exchange(byte[] frame, int addr, int len, Func<(double, byte[])> wait)
    {
        _rx.Clear(); _send(frame);
        double end = double.NaN;
        while (true)
        {
            var (now, got) = wait();
            _rx.AddRange(got);
            if (double.IsNaN(end)) end = now + (len == 0 && Mark[^1] > '3' ? frame.Length * _byteTime + .03 : Answer(frame.Length, len + 5)); // a write has no reply; R4 and R5 take it at once, R3 in its own time
            if (len > 0 && Find(_rx, addr, len) is { } d) return d;
            if (now > end) return null;
        }
    }

    public byte[] ReadCal(Func<(double, byte[])> wait, Action<double> progress)
    {
        var w = new byte[_end - Window];
        for (int i = 0; i < w.Length; i += 32) { progress(i / (double)w.Length); int n = Math.Min(32, w.Length - i); Read(Window + i, n, wait).CopyTo(w, i); }
        return w;
    }

    private void Finish(Func<(double, byte[])> wait) // let the poll in progress end: while the ECU talks it does not listen
    {
        // An edit is on its way: whatever is being sent ends first, and for a while the rows stay short, so that the next edit waits less.
        for (int i = 0; (_ask >= 0 || _left > 0) && i < 1000; i++) { var (now, got) = wait(); _edited = now; bool on = Online; Online = false; Tick(now, got); Online = on; }
    }

    public byte[] Read(int addr, int len, Func<(double, byte[])> wait)
    {
        Finish(wait);
        for (int i = 0; i < 6; i++)
        {
            if (i > 0) { Lost++; for (int k = 0; k < 8; k++) wait(); }
            if (Exchange(ReadFrame(addr, len), addr, len, wait) is { } d) { if (Baud <= 2400 && Mark.Length > 0 && Mark[^1] > '3') wait(); return d; } // the next question must not meet the end of this answer
        }
        throw new IOException("ЭБУ не ответил на чтение по K-Line.");
    }

    public void Enter(Func<(double, byte[])> wait)
    {
        Online = false; _ask = -1; _left = _reads = 0; Points.Clear(); Refused = false; _rx.Clear();
        Array.Fill(_at, double.NegativeInfinity); foreach (var b in _born) Array.Fill(b, double.NegativeInfinity); _full = false; _more.Clear();
        for (int i = 0; i < 40; i++)
        {
            _send(new byte[] { 0xA5 }); wait(); wait(); if (i % 3 == 2) wait(); // an even pause could keep hitting the moment the ECU looks away
            if (i % 10 != 9) continue;
            for (int k = 0; k < 8; k++) wait();
            if (Exchange(ReadFrame(Window, 4), Window, 4, wait) != null)
            {
                // The table window alone could belong to another build: write nothing unless the image names itself.
                byte[]? m = null;
                for (int k = 0; k < 4 && m == null; k++) m = Exchange(ReadFrame(MarkAddr, 7), MarkAddr, 7, wait);
                Mark = new string((m ?? Array.Empty<byte>()).Select(b => b is > 32 and < 127 ? (char)b : '?').ToArray());
                if (Mark != _mark + "3" && Mark != _mark + "4" && Mark != _mark + "5" && Mark != _mark + "6" && Mark != _mark + "7" && (Refused = true)) throw new IOException(m == null ? "ЭБУ отвечает, но отметку версии не отдаёт." : $"В ЭБУ не та прошивка: отметка «{Mark}», а для открытого проекта нужна {_mark}3, 4, 5, 6 или 7. Откройте прошивку этого блока.");
                if (Mark[^1] > '3') { SlowBytes = false; _block = 32; _tail = Baud <= 2400 ? .01 : .004; } // right after an answer R4 still takes what it hears for its own echo
                Online = true; return;
            }
        }
        throw new IOException("Full Online не ответила: онлайн не включился.");
    }

    /// <summary>Compare, write in blocks, read back. On failure the bytes already written are put back.</summary>
    public void Write(int addr, byte[] expected, byte[] next, Func<(double, byte[])> wait)
    {
        if (addr < Window || addr + next.Length > _end) throw new IOException("Адрес вне окна карт Full Online.");
        Finish(wait);
        var changed = Enumerable.Range(0, (next.Length + _block - 1) / _block).Select(i => (At: i * _block, Len: Math.Min(_block, next.Length - i * _block)))
            .Where(c => !expected.AsSpan(c.At, c.Len).SequenceEqual(next.AsSpan(c.At, c.Len))).ToArray();
        foreach (var c in changed)
            if (!Read(addr + c.At, c.Len, wait).AsSpan().SequenceEqual(expected.AsSpan(c.At, c.Len))) throw new IOException("В ЭБУ другие значения, запись отменена.");
        int done = 0;
        try { foreach (var c in changed) { Put(addr + c.At, next.AsSpan(c.At, c.Len).ToArray(), wait); done++; } }
        catch { foreach (var c in changed.Take(done + 1)) try { Put(addr + c.At, expected.AsSpan(c.At, c.Len).ToArray(), wait); } catch (IOException) { } throw; }
    }

    private void Put(int addr, byte[] data, Func<(double, byte[])> wait)
    {
        var f = Frame(new[] { (byte)'B', (byte)addr, (byte)(addr >> 8), (byte)data.Length }.Concat(data).ToArray());
        for (int i = 0; i < 6; i++)
        {
            if (i > 0) { Lost++; for (int k = 0; k < 8; k++) wait(); }
            // R6 and R7 answer a write with what then stands in its memory; the earlier ones have to be asked
            if (Round) { if (Exchange(f, addr, data.Length, wait) is { } now && now.AsSpan().SequenceEqual(data)) return; continue; }
            Exchange(f, 0, 0, wait);
            if (Exchange(ReadFrame(addr, data.Length), addr, data.Length, wait) is { } d && d.AsSpan().SequenceEqual(data)) return;
        }
        throw new IOException("ЭБУ не подтвердил запись по K-Line.");
    }

    /// <summary>All tracker blocks in one string; unknown or stale bytes are "--".</summary>
    public string Snapshot(double now) => Stream && Round ? string.Concat(_data.SelectMany((d, i) => d.Select((v, k) => now - _born[i][k] < Keep ? v.ToString("X2") : "--"))) : string.Concat(Blocks.Select((b, i) => now - _at[i] < Fresh(i) ? Convert.ToHexString(_data[i]) : new string('-', b.Len * 2)));
    /// <summary>How long a block is worth showing, s. In the stream the first one is mostly filled by the frames; the spark of R4 comes between the rows and grows old quickly.</summary>
    private double Fresh(int i) => i == 0 ? Stream ? 4 : 1.2 : Stream && i == 1 && !Whole ? .6 : i == _watched ? 2.5 : i == Air ? 3 : 15;
    public object View(double now) => new { baud = Baud, mark = Mark, rate = Math.Round(_good.Count / 2.0, 1), age = double.IsFinite(_at[0]) ? Math.Round(now - _at[0], 2) : (double?)null, lost = Lost };
}
