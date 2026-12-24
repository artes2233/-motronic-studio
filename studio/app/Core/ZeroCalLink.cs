namespace MotronicApp;

/// <summary>
/// Zero Cal R3 client: one wire, one question at a time. It does not know what carries the bytes: the bench passes them to
/// the emulated K-line, a COM port can do the same later. Times are seconds of the ECU's own life.
/// Reads take any RAM address. Writes go only to the calibration copy 0x5000..0x5ECD and are always read back.
/// </summary>
public sealed class ZeroCalLink
{
    public const int Window = 0x5000, WindowEnd = 0x5ECE; // end exclusive; table pointers follow and must never be written
    /// <summary>What the map tracker needs; ui/activity.js uses the same list. The first block carries the working point and flags.</summary>
    public static readonly (int Addr, int Len)[] Blocks = { (0xB6, 32), (0x9E, 17), (0x4006, 2), (0x448F, 13), (0x4640, 3), (0x465A, 2), (0x8C, 2), (0x44DE, 14), (0x4114, 2) };
    public static readonly (int Addr, string Text) Mark = (0xFF9D, "ZCAL-R3");
    private readonly Action<byte[]> _send;
    private readonly double _byteTime, _gap;
    private readonly byte[][] _data = Blocks.Select(b => new byte[b.Len]).ToArray();
    private readonly double[] _at = Blocks.Select(_ => double.NegativeInfinity).ToArray();
    private readonly List<byte> _rx = new();
    private readonly Queue<double> _good = new();
    private int _ask = -1, _slow = 2;
    private int _turn;
    private double _until, _quiet;
    private int? _watched;
    /// <summary>Poll the block with this address more often than the other slow ones.</summary>
    public void Watch(int addr) => _watched = Array.FindIndex(Blocks, b => b.Addr == addr);
    public int Baud { get; }
    public bool Online { get; private set; }
    public int Lost { get; private set; }
    public int Updates { get; private set; } // fresh working points
    public bool Refused { get; private set; } // something answered, but it is not Zero Cal R3

    public ZeroCalLink(int baud, Action<byte[]> send)
    {
        Baud = baud; _send = send; _byteTime = 10.0 / baud;
        _gap = baud <= 2400 ? 0 : .004; // at 14400 the ECU needs a pause between bytes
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

    /// <summary>Background polling. Call with every piece of time and the bytes the ECU sent in it.</summary>
    public void Tick(double now, byte[] received)
    {
        _rx.AddRange(received);
        if (_ask >= 0)
        {
            var (a, n) = Blocks[_ask];
            var d = Find(_rx, a, n);
            if (d != null) { _data[_ask] = d; _at[_ask] = now; if (_ask == 0) { _good.Enqueue(now); Updates++; } _ask = -1; }
            else if (now > _until) { Lost++; _ask = -1; _quiet = now + .3; } // the ECU forgets an unfinished command after silence
            else return;
        }
        while (_good.Count > 0 && _good.Peek() < now - 2) _good.Dequeue();
        if (!Online || now < _quiet) return;
        // Working point and flags most of the time; the slowly changing rest in between. At first everything once.
        int missing = Array.FindIndex(_at, double.IsNegativeInfinity);
        if (missing >= 0) _ask = missing;
        else if (++_turn % 3 != 0) _ask = 0;
        else if (_turn % 9 != 0) _ask = _watched ?? 1; // spark angle, or the lambda correction while tuning
        else { _ask = _slow; _slow = _slow % (Blocks.Length - 1) + 1; if (_slow == 1) _slow = 2; }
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
            if (double.IsNaN(end)) end = now + Answer(frame.Length, len + 5);
            if (len > 0 && Find(_rx, addr, len) is { } d) return d;
            if (now > end) return null;
        }
    }

    private void Finish(Func<(double, byte[])> wait) // let the poll in progress end: while the ECU talks it does not listen
    {
        for (int i = 0; _ask >= 0 && i < 100; i++) { var (now, got) = wait(); bool on = Online; Online = false; Tick(now, got); Online = on; }
    }

    public byte[] Read(int addr, int len, Func<(double, byte[])> wait)
    {
        Finish(wait);
        for (int i = 0; i < 6; i++)
        {
            if (i > 0) { Lost++; for (int k = 0; k < 8; k++) wait(); }
            if (Exchange(ReadFrame(addr, len), addr, len, wait) is { } d) return d;
        }
        throw new IOException("ЭБУ не ответил на чтение по K-Line.");
    }

    public void Enter(Func<(double, byte[])> wait)
    {
        Online = false; _ask = -1; Refused = false; _rx.Clear();
        Array.Fill(_at, double.NegativeInfinity);
        for (int i = 0; i < 40; i++)
        {
            _send(new byte[] { 0xA5 }); wait(); wait();
            if (i % 10 != 9) continue;
            for (int k = 0; k < 8; k++) wait();
            if (Exchange(ReadFrame(Window, 4), Window, 4, wait) != null)
            {
                // The table window alone could belong to another build: write nothing unless the image names itself.
                byte[]? m = null;
                for (int k = 0; k < 4 && m == null; k++) m = Exchange(ReadFrame(Mark.Addr, Mark.Text.Length), Mark.Addr, Mark.Text.Length, wait);
                if (System.Text.Encoding.ASCII.GetString(m ?? Array.Empty<byte>()) != Mark.Text && (Refused = true)) throw new IOException("В ЭБУ не Zero Cal R3: отметки версии нет. Запись заблокирована.");
                Online = true; return;
            }
        }
        throw new IOException("Zero Cal не ответила: онлайн не включился.");
    }

    /// <summary>Compare, write in blocks of 16, read back. On failure the bytes already written are put back.</summary>
    public void Write(int addr, byte[] expected, byte[] next, Func<(double, byte[])> wait)
    {
        if (addr < Window || addr + next.Length > WindowEnd) throw new IOException("Адрес вне окна карт Zero Cal.");
        Finish(wait);
        var changed = Enumerable.Range(0, (next.Length + 15) / 16).Select(i => (At: i * 16, Len: Math.Min(16, next.Length - i * 16)))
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
            Exchange(f, 0, 0, wait);
            if (Exchange(ReadFrame(addr, data.Length), addr, data.Length, wait) is { } d && d.AsSpan().SequenceEqual(data)) return;
        }
        throw new IOException("ЭБУ не подтвердил запись по K-Line.");
    }

    /// <summary>All tracker blocks in one string; unknown or stale bytes are "--".</summary>
    public string Snapshot(double now) => string.Concat(Blocks.Select((b, i) =>
        now - _at[i] < (i == 0 ? 1.2 : i == _watched ? 2.5 : 15) ? Convert.ToHexString(_data[i]) : new string('-', b.Len * 2)));
    public object View(double now) => new { baud = Baud, rate = Math.Round(_good.Count / 2.0, 1), age = double.IsFinite(_at[0]) ? Math.Round(now - _at[0], 2) : (double?)null, lost = Lost };
}
