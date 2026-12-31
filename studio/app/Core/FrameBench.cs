namespace MotronicApp;

/// <summary>
/// The owner's Full Online of MS40.0 and MS40.1 (ZCAL400-R1, ZCAL401-R1) on the BENCH: the same reading as FrameLink does for a car, and besides it edits of the maps
/// the Full Online keeps in RAM (Block.Proto.Chunks), command 03: address, up to 31 bytes, answered by 83 00. Every edit is compared with the RAM before and read back after.
/// The Full Online of the Bosch programs (404, 404 with EWS, 484, 413, 506) keeps no map in RAM by itself: it has a window of 1.1 to 1.4 KB and a RAM list of the table addresses.
/// The first edit of a table copies it there (04: to, from, length), turns its address in the list (05), and from then on writes go into the copy (03). Every such command makes the
/// program count its own sum over the window again. Read out of the owner's program; 07 02 prepares the list and turns it on.
/// Only VirtualEcu makes one of these, and it speaks to nothing but the emulated K-line: CarEcu never sees this class, so nothing written here reaches a real ECU.
/// </summary>
public sealed class FrameBench : ILiveLink
{
    private readonly FrameLink _l;
    private readonly Block _b;
    public FrameBench(Block b, int baud, Action<byte[]> send) { _b = b; _l = new FrameLink(b, baud, send); _window = Windowed(b); if (_window) { _free = b.Proto!.WinStart; Parts(); } }
    /// <summary>Its Full Online moves single tables into a window of RAM.</summary>
    public static bool Windowed(Block b) => b.Proto is { WinEnd: > 0 } && ZeroCal.Bauds(b).Length > 0;
    public int Baud => _l.Baud;
    public string Mark => _l.Mark;
    public int Lost => _l.Lost;
    public int Updates => _l.Updates;
    public bool Refused => _l.Refused;
    public bool SlowBytes => false;
    public void Enter(Func<(double, byte[])> wait)
    {
        _l.Enter(wait); if (!_window) return;
        if (_begun && Peek(_b.Proto!.Mode - 8, 2, wait) is [0x44 or 0x43, 0x5A]) { if (Peek(_b.Proto!.Mode, 1, wait)[0] == 0) Tell(wait, 7, 1); return; } // back after a break: the window kept its tables
        Tell(wait, 7, 2); _begun = true; _home.Clear(); _free = _b.Proto!.WinStart;
    }
    private bool _begun; private double _next;
    /// <summary>The Bosch programs hang up when the engine is started: the clock they time the silence by begins again. The bench then dials again, a car would have to do the same.</summary>
    public void Keep(double now, Func<(double, byte[])> wait)
    {
        if (!_window || now < _next || _l.Age(now) < 1.2) return;
        try { Enter(wait); } catch (IOException) { } _next = now + 1.5;
    }
    // ---- the window of the Bosch programs
    private readonly bool _window; private int _free;
    private sealed record Part(int From, int To, int[] Slots); // Slots: numbers in the RAM list; 200 and 202 stand for the constants and for the block with the air meter curve
    private readonly Dictionary<Part, int> _home = new();
    private readonly List<Part> _parts = new();
    private static int W(byte[] d, int a) => d[a] | d[a + 1] << 8;
    /// <summary>Everything the window can take from this program: each table with its axes, from its address in the list to the next one; the constants and the curve of the air meter as whole blocks.</summary>
    private void Parts()
    {
        var p = _b.Proto!; var list = Enumerable.Range(1, p.Last / 2).Select(i => (Slot: 2 * i, At: W(_b.Ref, _b.DirAt + 2 * i))).ToArray(); var at = list.Select(x => x.At).Distinct().OrderBy(x => x).ToArray();
        for (int i = 0; i < at.Length; i++) _parts.Add(new Part(at[i], i + 1 < at.Length ? at[i + 1] : _b.DirAt, list.Where(x => x.At == at[i]).Select(x => x.Slot).ToArray()));
        _parts.Add(new Part(_b.Meter - 2, at[0], new[] { 0x202 })); // the curve begins 2 bytes into its block
        _parts.Add(new Part(_b.Start, p.Consts, new[] { 0x200 }));
    }
    private void Tell(Func<(double, byte[])> wait, params int[] q)
    {
        byte[]? d = null; for (int k = 0; k < 6 && d == null; k++) d = _l.Ask(q.Select(x => (byte)x).ToArray(), 1, wait);
        if (d is not [0]) throw new IOException("ЭБУ не принял команду по K-Line.");
    }
    public static string Full => "Память блока для правок на ходу заполнена: в неё помещается около десятка карт. Остановите и запустите стенд: сделанные правки уже в файле, и место освободится.";
    /// <summary>The place in RAM of these bytes of the file. With "make" the table moves into the window first.</summary>
    private int Place(int addr, int len, bool make, Func<(double, byte[])> wait)
    {
        if (!_window) return Ram(_b, addr, len);
        var part = _parts.FirstOrDefault(x => addr >= x.From && addr + len <= x.To); if (part == null) return -1;
        if (_home.TryGetValue(part, out int at)) return at + addr - part.From;
        if (!make) return addr; // still read from the chip
        int n = part.To - part.From; at = part.Slots[0] >= 0x200 ? _free + 1 & ~1 : _free; if (at + n > _b.Proto!.WinEnd) throw new InvalidOperationException(Full);
        Tell(wait, 4, at, at >> 8, part.From, part.From >> 8, n, n >> 8); foreach (int s in part.Slots) Tell(wait, 5, s, s >> 8, at, at >> 8);
        _home[part] = at; _free = at + n; return at + addr - part.From;
    }
    public void Tick(double now, byte[] received) => _l.Tick(now, received);
    public string Snapshot(double now) => _l.Snapshot(now);
    public object View(double now) => _l.View(now);
    public byte[] ReadCal(Func<(double, byte[])> wait, Action<double> progress) => _l.ReadCal(wait, progress);

    /// <summary>Where the Full Online keeps these bytes of the file in RAM, or -1 when the program reads them from the chip.</summary>
    public static int Ram(Block b, int addr, int len)
    {
        foreach (var (a, e, ram) in b.Proto?.Chunks ?? Array.Empty<(int, int, int)>()) if (addr >= a && addr + len <= e) return ram + addr - a;
        return -1;
    }
    private byte[] Peek(int ram, int len, Func<(double, byte[])> wait)
    {
        var o = new byte[len];
        for (int i = 0; i < len; i += 32)
        {
            int n = Math.Min(32, len - i); byte[]? d = null;
            for (int k = 0; k < 6 && d == null; k++) d = _l.Ask(new byte[] { 2, (byte)(ram + i), (byte)((ram + i) >> 8), (byte)n }, n, wait);
            (d ?? throw new IOException("ЭБУ не ответил на чтение по K-Line.")).CopyTo(o, i);
        }
        return o;
    }
    private void Poke(int ram, byte[] v, Func<(double, byte[])> wait)
    {
        for (int i = 0; i < v.Length; i += 31)
        {
            var q = new List<byte> { 3, (byte)(ram + i), (byte)((ram + i) >> 8) }; q.AddRange(v.Skip(i).Take(31)); byte[]? d = null;
            for (int k = 0; k < 6 && d == null; k++) d = _l.Ask(q.ToArray(), 1, wait);
            if (d is not [0]) throw new IOException("ЭБУ не принял запись по K-Line.");
        }
    }
    public static string NotInRam => "Эту таблицу Full Online читает из чипа, в ОЗУ её нет, и на ходу её не поправить. Остановите стенд или запустите его с заводской прошивкой.";
    /// <summary>File addresses, as the project has them.</summary>
    public byte[] Read(int addr, int len, Func<(double, byte[])> wait)
    {
        int r = Place(addr, len, false, wait); if (r < 0) throw new InvalidOperationException(NotInRam);
        _l.Finish(wait); return Peek(r, len, wait);
    }
    public void Write(int addr, byte[] expected, byte[] next, Func<(double, byte[])> wait)
    {
        _l.Finish(wait); int r = Place(addr, next.Length, true, wait); if (r < 0) throw new InvalidOperationException(NotInRam);
        // these cells hold the RAM addresses of the axes in the copy, not what the file has
        if (_b.Fixed.Any(f => addr < f.At + f.Len && f.At < addr + next.Length)) throw new InvalidOperationException("Это адрес оси в копии таблицы, на ходу его не меняют.");
        if (!Peek(r, next.Length, wait).AsSpan().SequenceEqual(expected)) throw new IOException("В ЭБУ другие значения, запись отменена.");
        try { Poke(r, next, wait); if (!Peek(r, next.Length, wait).AsSpan().SequenceEqual(next)) throw new IOException("ЭБУ не подтвердил запись: прочитано другое."); }
        catch (IOException) { try { Poke(r, expected, wait); } catch (IOException) { } throw; }
    }
}
