namespace MotronicApp;

/// <summary>
/// The owner's Full Online of MS40.0 and MS40.1 (ZCAL400-R1, ZCAL401-R1) on the BENCH: the same reading as FrameLink does for a car, and besides it edits of the maps
/// the Full Online keeps in RAM (Block.Proto.Chunks), command 03: address, up to 31 bytes, answered by 83 00. Every edit is compared with the RAM before and read back after.
/// Only VirtualEcu makes one of these, and it speaks to nothing but the emulated K-line: CarEcu never sees this class, so nothing written here reaches a real ECU.
/// </summary>
public sealed class FrameBench : ILiveLink
{
    private readonly FrameLink _l;
    private readonly Block _b;
    public FrameBench(Block b, int baud, Action<byte[]> send) { _b = b; _l = new FrameLink(b, baud, send); }
    public int Baud => _l.Baud;
    public string Mark => _l.Mark;
    public int Lost => _l.Lost;
    public int Updates => _l.Updates;
    public bool Refused => _l.Refused;
    public bool SlowBytes => false;
    public void Enter(Func<(double, byte[])> wait) => _l.Enter(wait);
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
        int r = Ram(_b, addr, len); if (r < 0) throw new InvalidOperationException(NotInRam);
        _l.Finish(wait); return Peek(r, len, wait);
    }
    public void Write(int addr, byte[] expected, byte[] next, Func<(double, byte[])> wait)
    {
        int r = Ram(_b, addr, next.Length); if (r < 0) throw new InvalidOperationException(NotInRam);
        // these cells hold the RAM addresses of the axes in the copy, not what the file has
        if (_b.Fixed.Any(f => addr < f.At + f.Len && f.At < addr + next.Length)) throw new InvalidOperationException("Это адрес оси в копии таблицы, на ходу его не меняют.");
        _l.Finish(wait);
        if (!Peek(r, next.Length, wait).AsSpan().SequenceEqual(expected)) throw new IOException("В ЭБУ другие значения, запись отменена.");
        try { Poke(r, next, wait); if (!Peek(r, next.Length, wait).AsSpan().SequenceEqual(next)) throw new IOException("ЭБУ не подтвердил запись: прочитано другое."); }
        catch (IOException) { try { Poke(r, expected, wait); } catch (IOException) { } throw; }
    }
}
