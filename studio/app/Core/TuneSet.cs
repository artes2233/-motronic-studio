using System.Text.Json;

namespace MotronicApp;

/// <summary>
/// What AutoTune must know about a program: which tables carry the mixture and when each of them works, where the air meter curve and the common multiplier stand,
/// and how to read from a frame what the engine was doing. M3.1 has three tables; the 413 family keeps a second pair for VANOS; the V8 has three again.
/// </summary>
public sealed class TuneSet
{
    public const int Idle = 0, Part = 1, Full = 2;
    /// <param name="Vanos">Null: the engine has no VANOS or the table serves both. Otherwise the table works only in this state of the camshaft.</param>
    public sealed record Table(int Id, int Mode, bool? Vanos, string Name, int Addr, int Rows, int Cols) { public int Cells => Rows * Cols; }
    /// <summary>One moment of the engine as the tables see it: speed / 40 and load / 0.05 ms, the numbers of the ECU itself.</summary>
    /// <param name="Loop">The ECU follows its oxygen sensor now.</param>
    /// <param name="Trim">What the ECU multiplies its fuel by because of that sensor, 1 = nothing. NaN: not known.</param>
    public sealed record Point(bool Idle, bool Full, bool Loop, bool? Vanos, int Rpm, int Load, double Trim);

    private static readonly Dictionary<string, TuneSet> Known = Block.All.Where(b => b.Tunes).ToDictionary(b => b.Id, b => new TuneSet(b));
    public static TuneSet For(Block b) => Known.TryGetValue(b.Id, out var s) ? s : throw new InvalidOperationException($"Автонастройка для {b.Title} ещё не сделана.");

    private readonly bool _m31;
    private readonly int _base, _const;
    public Table[] Tables { get; }
    /// <summary>From the first of these tables to the end of the last one. What stands between them is never changed.</summary>
    public (int Addr, int Len) Range { get; }
    /// <summary>The air meter curve, 256 words, 4 to a kg/h.</summary>
    public (int Addr, int Len) Maf { get; }
    /// <summary>The number that multiplies all fuel and nothing else: load and spark stay as they were. A word at M3.1 (EA1C), a byte at M3.3.1. One stands for 1.000.</summary>
    public (int Addr, int Len) Fuel { get; }
    public int One { get; }
    /// <summary>The strongest brake the automatic drive may need: a V8 at full throttle pulls harder than the six.</summary>
    public double Brake { get; }

    private TuneSet(Block b)
    {
        _m31 = b.Proto == null; _base = b.Start; bool v8 = b.Proto?.Tele == "404"; using var d = JsonDocument.Parse(b.Json);
        var maps = d.RootElement.GetProperty("maps").EnumerateArray().ToDictionary(m => m.GetProperty("id").GetInt32());
        Table T(int id, int mode, string name, bool? vanos = null) { var m = maps[id]; return new Table(id, mode, vanos, name, m.GetProperty("addr").GetInt32(), m.GetProperty("rows").GetInt32(), m.GetProperty("cols").GetInt32()); }
        Tables = _m31 ? new[] { T(25, Idle, "Холостой ход"), T(27, Part, "Обычная езда"), T(26, Full, "Полный газ") }
            : v8 ? new[] { T(58, Idle, "Холостой ход"), T(62, Part, "Обычная езда"), T(60, Full, "Полный газ") }
            : new[] { T(92, Idle, "Холостой ход"), T(98, Part, "Езда", false), T(100, Part, "Езда, VANOS", true), T(94, Full, "Полный газ", false), T(96, Full, "Полный газ, VANOS", true) };
        int from = Tables.Min(t => t.Addr); Range = (from, Tables.Max(t => t.Addr + t.Cells) - from); Maf = (b.Meter, 512);
        Fuel = _m31 ? (0x6A1C, 2) : (maps.Values.First(m => m.GetProperty("title").GetString() == "Топливо: общий множитель").GetProperty("addr").GetInt32(), 1); One = _m31 ? 0x8000 : 0x80;
        _const = _m31 ? 0x6A16 : maps[1001].GetProperty("addr").GetInt32(); Brake = v8 || b.Id == "413m3" ? 520 : 390;
    }

    /// <summary>What the window needs before anything runs.</summary>
    public object View => Tables.Select(t => new { id = t.Id, name = t.Name, mode = t.Mode, vanos = t.Vanos });
    public int[][] Axes(byte[] cal, Table t) => Firmware.Axes(cal, t.Addr - _base, t.Cols > 1 ? new[] { t.Rows, t.Cols } : new[] { t.Rows });
    public int Word(byte[] cal, int addr) => cal[addr - _base] | cal[addr - _base + 1] << 8;
    public int Byte(byte[] cal, int addr) => cal[addr - _base];
    public byte[] Bytes(byte[] cal, (int Addr, int Len) a) => cal.AsSpan(a.Addr - _base, a.Len).ToArray();
    public int Raw(byte[] cal) => Fuel.Len == 2 ? Word(cal, Fuel.Addr) : Byte(cal, Fuel.Addr);
    public double Mult(byte[] cal) => Raw(cal) / (double)One;
    public byte[] Multiplier(double raw)
    {
        int v = (int)Math.Round(Math.Clamp(raw, .4 * One, Fuel.Len == 2 ? 65000 : 255)); // twice the injectors is a legitimate change, unlike a cell off by half
        return Fuel.Len == 2 ? new[] { (byte)v, (byte)(v >> 8) } : new[] { (byte)v };
    }

    /// <summary>The number the curve of the air meter must have given for this load and speed. Every source has these two. The constant is 43478 on the 2.5 litre M50 and turns air into load.</summary>
    public double Air(Point p, double rpm, byte[] cal) => p.Load * .05 * rpm * 4 / 87 * 43478 / Math.Max(1, Word(cal, _const));

    /// <summary>A register AE to ED of the 80C196KB programs from the track of a frame.</summary>
    private static int Reg(Frame f, int a) { int i = (a - 0xAE) * 2; return f.Track.Length >= i + 2 && f.Track[i] != '-' ? Convert.ToInt32(f.Track.Substring(i, 2), 16) : -1; }

    /// <summary>What the engine did at this frame, null while the frame does not tell it.</summary>
    public Point? See(Frame f, byte[] cal)
    {
        if (f.Seen != null) return f.Seen;
        if (_m31)
        {
            int b6 = f.Ram(0xB6), b7 = f.Ram(0xB7); if (b6 < 0) return null; bool loop = (b7 & 0x40) != 0;
            return new Point((b6 & 2) != 0, (b6 & 1) != 0, loop, null, f.Ram(0xCD), f.Ram(0xD2), loop ? Trim(f, cal) : 1);
        }
        int flags = Reg(f, 0xB6), rpm = Reg(f, 0xD0), load = Reg(f, 0xD5); if (flags < 0 || rpm < 0 || load < 0) return null;
        // the output chip multiplies the injection by itself, also when the loop is open and only what was learnt is left
        return new Point((flags & 2) != 0, (flags & 1) != 0, f.Listens == true, f.Vanos is { } v ? v == 1 : null, rpm, load, double.IsFinite(f.Corr) ? 1 + f.Corr / 100 : f.Listens == false ? 1 : double.NaN);
    }

    /// <summary>The table that works at this point. Null: nobody knows whether VANOS is on.</summary>
    public Table? At(Point p)
    {
        int mode = p.Idle ? Idle : p.Full ? Full : Part;
        foreach (var t in Tables) if (t.Mode == mode && (t.Vanos == null || t.Vanos == p.Vanos)) return t;
        return null;
    }

    /// <summary>M3.1: the quick, the slow and the learnt correction stand in three cells, and the common multiplier is among them.</summary>
    private double Trim(Frame f, byte[] cal)
    {
        int W(int a) { int l = f.Ram(a), h = f.Ram(a + 1); return l < 0 || h < 0 ? -1 : l | h << 8; }
        int reg = W(0x44DE), slow = W(0x44EA), learnt = W(0x4114);
        return reg < 0 || slow < 0 || learnt < 0 ? double.NaN : (reg + (slow - 32768) + (short)learnt) / 32768.0 / Mult(cal);
    }
    /// <summary>The correction by the oxygen sensor in percent, only while the ECU really listens to it. NaN otherwise.</summary>
    public static double LoopPercent(Block b, Frame f, byte[] cal)
    {
        if (double.IsFinite(f.Loop)) return f.Loop; if (b.Proto != null || !(f.Rpm > 0)) return double.NaN;
        return For(b).See(f with { Seen = null }, cal) is { Loop: true } p ? (p.Trim - 1) * 100 : double.NaN;
    }
    /// <summary>The two bytes of flags B6 and B7 for the recording, -1 while they are not known. In B6 bits 0 full throttle, 1 closed and 2 starting mean the same in all Bosch programs; bit 6 of B7, the loop is closed, only at M3.1.</summary>
    public static int Flags(Block b, Frame f)
    {
        if (b.Proto == null) return f.Ram(0xB6) is var lo && f.Ram(0xB7) is var hi && lo >= 0 && hi >= 0 ? lo | hi << 8 : -1;
        return b.Tunes && Reg(f, 0xB6) is >= 0 and var x && Reg(f, 0xB7) is >= 0 and var y ? x | y << 8 : -1;
    }
}
