using System.Text.Json;

namespace MotronicApp;

/// <summary>
/// What AutoTune must know about a program: which tables carry the mixture and when each of them works, where the air meter curve and the common multiplier stand,
/// and how to read from a frame what the engine was doing. M3.1 has three tables; the 413 family keeps a second pair for VANOS; the V8 has three again.
/// Siemens MS40 is another world: one table gives the injection itself, a word for every speed and load, idle included; at full throttle a second one adds a share by speed.
/// Its air meter curve is in another processor, and its injector constant counts from the next ignition, so only the tables can be tuned.
/// Siemens MS41 gives the injection by a table too, adds a second table to it while the camshaft is turned early, and a share by speed at full throttle. Its air meter curve is in this file.
/// No number in it multiplies all fuel: the sum of the code (255A6 in 1429861) has none. Other injectors are therefore answered by both tables at once, every cell by the same factor.
/// </summary>
public sealed class TuneSet
{
    public const int Idle = 0, Part = 1, Full = 2;
    /// <param name="Size">Bytes of a cell.</param> <param name="Base">Fuel follows Base + cell: 0 where the cell multiplies or is the injection, 256 where it is what full throttle adds.</param>
    /// <param name="Vanos">Null: the engine has no VANOS or the table serves both. Otherwise the table works only in this state of the camshaft.</param>
    public sealed record Table(int Id, int Mode, bool? Vanos, string Name, int Addr, int Rows, int Cols, int Size = 1, int Base = 0) { /** <summary>MS41: the table this one is added to, cell by cell, 8000 = nothing.</summary> */ public Table? Over { get; init; } public int Cells => Rows * Cols; }
    /// <summary>One moment of the engine as the tables see it: speed / 40 and load / 0.05 ms, the numbers of the ECU itself; on Siemens speed / 32 and the upper byte of the load, with their fractions; on MS41 the words of its axes.</summary>
    /// <param name="Loop">The ECU follows its oxygen sensor now.</param>
    /// <param name="Trim">What the ECU multiplies its fuel by because of that sensor, 1 = nothing. NaN: not known.</param>
    public sealed record Point(bool Idle, bool Full, bool Loop, bool? Vanos, double Rpm, double Load, double Trim) { /** <summary>Motronic 1.3 and 1.7: the tables the program read just now, as the bench tells them (Frame.Uses).</summary> */ public string Uses { get; init; } = ""; }

    private static readonly Dictionary<string, TuneSet> Known = Block.All.Where(b => b.Tunes).ToDictionary(b => b.Id, b => new TuneSet(b));
    public static TuneSet For(Block b) => Known.TryGetValue(b.Id, out var s) ? s : throw new InvalidOperationException($"Автонастройка для {b.Title} ещё не сделана.");

    private readonly Dictionary<int, int> _slot = new(); // Motronic 1.3 and 1.7: the place of a table in the catalogue, the order the bench reports it in
    private readonly bool _m31, _ms, _m41, _m17, _old; private readonly double _mg; private readonly int _unit; // MS41: milligrams in one count of the load axis, counts of the meter curve in 1 kg/h
    private readonly int _base, _const;
    private readonly bool _late; private readonly Dictionary<int, int[]> _breaks = new(); private readonly (int Addr, int Volts) _dead;
    public Table[] Tables { get; }
    /// <summary>What can be corrected: the tables, the curve of the air meter, one number for the injectors.</summary>
    public string[] Goals => _ms || _m17 ? new[] { "tables" } : new[] { "tables", "maf", "injectors" };
    /// <summary>The least change of load that counts as another load, in the units of the block.</summary>
    public double Calm => _ms || _m41 ? 12 : _m17 ? 2 : .21;
    /// <summary>From the first of these tables to the end of the last one. What stands between them is never changed.</summary>
    public (int Addr, int Len) Range { get; }
    /// <summary>The air meter curve, 256 words, 4 to a kg/h.</summary>
    public (int Addr, int Len) Maf { get; }
    /// <summary>The number that multiplies all fuel and nothing else: load and spark stay as they were. A word at M3.1 (EA1C), a byte at M3.3.1. One stands for 1.000.</summary>
    public (int Addr, int Len) Fuel { get; }
    public int One { get; }
    /// <summary>MS41: one factor for the injectors is written into every cell of the two tables of injection times.</summary>
    public bool Whole => _m41;
    /// <summary>The strongest brake the automatic drive may need: a V8 at full throttle pulls harder than the six.</summary>
    public double Brake { get; }

    private TuneSet(Block b)
    {
        _m17 = b.M17 != null; _old = _m17 && b.M17!.Kind.StartsWith("13", StringComparison.Ordinal); _m31 = b.Proto == null && !_m17; _ms = b.Siemens; _m41 = b.Ms41; _base = b.Start; bool v8 = b.Proto?.Tele == "404"; using var d = JsonDocument.Parse(b.Json);
        var maps = d.RootElement.GetProperty("maps").EnumerateArray().ToDictionary(m => m.GetProperty("id").GetInt32());
        Table T(int id, int mode, string name, bool? vanos = null) { var m = maps[id]; return new Table(id, mode, vanos, name, m.GetProperty("addr").GetInt32(), m.GetProperty("rows").GetInt32(), m.GetProperty("cols").GetInt32()); }
        Tables = _ms || _m41 || _m17 ? Array.Empty<Table>() : _m31 ? new[] { T(25, Idle, "Холостой ход"), T(27, Part, "Обычная езда"), T(26, Full, "Полный газ") }
            : v8 ? new[] { T(58, Idle, "Холостой ход"), T(62, Part, "Обычная езда"), T(60, Full, "Полный газ") }
            : new[] { T(92, Idle, "Холостой ход"), T(98, Part, "Езда", false), T(100, Part, "Езда, VANOS", true), T(94, Full, "Полный газ", false), T(96, Full, "Полный газ, VANOS", true) };
        if (_m17)
        {
            // Motronic 1.3 and 1.7 keep several sets of the same tables, and the coding of the car chooses one. Which one works is told by the bench: it reports the tables the program reads.
            // The cells multiply the injection, 128 = 1.000, like the tables of M3.1. The idle table at idle, a part load table by load, the full throttle curve by speed.
            var all = d.RootElement.GetProperty("maps").EnumerateArray().ToList(); var list = new List<Table>();
            for (int i = 0; i < all.Count; i++)
            {
                string title = all[i].GetProperty("title").GetString()!; int mode = title.StartsWith("Топливо: холостой ход", StringComparison.Ordinal) ? Idle : title.StartsWith("Топливо: обычная езда", StringComparison.Ordinal) ? Part : title.StartsWith("Топливо: полный газ", StringComparison.Ordinal) ? Full : -1;
                if (mode < 0 || all[i].GetProperty("bits").GetInt32() != 8) continue; int id = all[i].GetProperty("id").GetInt32(); int cut = title.IndexOf(" (", StringComparison.Ordinal);
                list.Add(T(id, mode, (cut > 0 ? title[..cut] : title)["Топливо: ".Length..])); _slot[id] = i;
                _breaks[id] = all[i].GetProperty("axes").EnumerateArray().Select(a => a.GetProperty("at").GetInt32()).ToArray();
            }
            Tables = list.ToArray(); int first = Tables.Min(t => t.Addr); Range = (first, Tables.Max(t => t.Addr + t.Cells) - first); Maf = (0, 0); Fuel = (0, 0); One = 128; Brake = 270; return;
        }
        if (_ms)
        {
            int Id(string title) => maps.Values.First(m => m.GetProperty("title").GetString() == title).GetProperty("id").GetInt32(); int[] At(int id) => maps[id].GetProperty("axes").EnumerateArray().Select(a => a.GetProperty("at").GetInt32()).ToArray();
            int main = Id("Топливо: время впрыска"), full = Id("Обогащение на полном газу"), dead = Id("Задержка форсунки от напряжения"), one = Id("Константа форсунок");
            Tables = new[] { T(main, Part, "Топливо") with { Size = 2 }, T(full, Full, "Полный газ") with { Base = 256 } }; _breaks = new() { [main] = At(main), [full] = At(full) }; _dead = (maps[dead].GetProperty("addr").GetInt32(), At(dead)[0]);
            int first = Tables.Min(t => t.Addr); Range = (first, Tables.Max(t => t.Addr + t.Cells * t.Size) - first); Fuel = (maps[one].GetProperty("addr").GetInt32(), 1); One = 0x80; Brake = 390; _late = b.Id == "ms40_1"; return;
        }
        if (_m41)
        {
            int[] At(int id) => maps[id].GetProperty("axes").EnumerateArray().Select(a => a.GetProperty("at").GetInt32()).ToArray(); double K(int id) => maps[id].GetProperty("axes").EnumerateArray().Last().GetProperty("k").GetDouble();
            const int main = 20000 + 0x9F8, early = 20000 + 0xBCC, full = 20000 + 0xD4E, dead = 20000 + 0x59C, meter = 20000 + 0x2B4A; var m = T(main, Part, "Топливо", false) with { Size = 2 };
            Tables = new[] { m, T(early, Part, "Добавка при VANOS", true) with { Size = 2, Over = m }, T(full, Full, "Полный газ") with { Base = 256 } }; foreach (var t in Tables) _breaks[t.Id] = At(t.Id); _dead = (maps[dead].GetProperty("addr").GetInt32(), At(dead)[0]);
            int first = Tables.Min(t => t.Addr); Range = (first, Tables.Max(t => t.Addr + t.Cells * t.Size) - first); Maf = (maps[meter].GetProperty("addr").GetInt32(), 512); _mg = K(main); _unit = (int)Math.Round(1 / maps[meter].GetProperty("scale").GetProperty("k").GetDouble()); One = 1; Brake = b.Id == "ms41_3" ? 520 : 390; return;
        }
        int from = Tables.Min(t => t.Addr); Range = (from, Tables.Max(t => t.Addr + t.Cells) - from); Maf = (b.Meter, 512);
        Fuel = _m31 ? (0x6A1C, 2) : (maps.Values.First(m => m.GetProperty("title").GetString() == "Топливо: общий множитель").GetProperty("addr").GetInt32(), 1); One = _m31 ? 0x8000 : 0x80;
        _const = _m31 ? 0x6A16 : maps[1001].GetProperty("addr").GetInt32(); Brake = v8 || b.Id == "413m3" ? 520 : 390;
    }

    /// <summary>What the window needs before anything runs.</summary>
    public object View => Tables.Select(t => new { id = t.Id, name = t.Name, mode = t.Mode, vanos = t.Vanos });
    public int[][] Axes(byte[] cal, Table t) => _m17 ? _breaks[t.Id].Select((a, i) => Steps(cal, a, i == 0 ? t.Rows : t.Cols)).ToArray() : _m41 ? _breaks[t.Id].Select((a, i) => Enumerable.Range(0, i == 0 ? t.Rows : t.Cols).Select(n => Word(cal, a + 2 * n)).ToArray()).ToArray() : _ms ? _breaks[t.Id].Select((a, i) => cal.AsSpan(a - _base, i == 0 ? t.Rows : t.Cols).ToArray().Select(x => (int)x).ToArray()).ToArray() : Firmware.Axes(cal, t.Addr - _base, t.Cols > 1 ? new[] { t.Rows, t.Cols } : new[] { t.Rows });
    /// <summary>Motronic 1.3 and 1.7: an axis of steps. Counted back from the last byte, every point is 256 less the sum of the steps from it to the end, in the units of the cell the program compares (speed / 40, load).</summary>
    private int[] Steps(byte[] cal, int at, int n) { var v = new int[n]; int sum = 0; for (int i = n - 1; i >= 0; i--) { sum += cal[at - _base + i]; v[i] = 256 - sum & 255; } return v; }
    public int Word(byte[] cal, int addr) => cal[addr - _base] | cal[addr - _base + 1] << 8;
    public int Byte(byte[] cal, int addr) => cal[addr - _base];
    public int Cell(byte[] cal, Table t, int i) => t.Size == 2 ? Word(cal, t.Addr + 2 * i) : Byte(cal, t.Addr + i);
    /// <summary>The number of a cell in AutoTune, in the notes and in the window: where its table begins, counted from the first one, plus its place in the table. For tables of bytes that is the offset itself.</summary>
    public int Number(Table t, int i) => t.Addr - Range.Addr + i;
    /// <summary>The number of the cell this address belongs to, -1 when it is in none of the tables.</summary>
    public int Number(int addr) { foreach (var t in Tables) if (addr >= t.Addr && addr < t.Addr + t.Cells * t.Size) return Number(t, (addr - t.Addr) / t.Size); return -1; }
    public byte[] Bytes(byte[] cal, (int Addr, int Len) a) => cal.AsSpan(a.Addr - _base, a.Len).ToArray();
    public int Raw(byte[] cal) => Fuel.Len == 0 ? One : Fuel.Len == 2 ? Word(cal, Fuel.Addr) : Byte(cal, Fuel.Addr);
    public double Mult(byte[] cal) => _m41 ? 1 : Raw(cal) / (double)One;
    public byte[] Multiplier(double raw)
    {
        int v = (int)Math.Round(Math.Clamp(raw, .4 * One, Fuel.Len == 2 ? 65000 : 255)); // twice the injectors is a legitimate change, unlike a cell off by half
        return Fuel.Len == 2 ? new[] { (byte)v, (byte)(v >> 8) } : new[] { (byte)v };
    }

    /// <summary>The number the curve of the air meter must have given for this load and speed. Every source has these two. The constant is 43478 on the 2.5 litre M50 and turns air into load.</summary>
    public double Air(Point p, double rpm, byte[] cal) => _m41 ? p.Load * _mg * rpm * 1.8e-4 * _unit : p.Load * .05 * rpm * 4 / 87 * 43478 / Math.Max(1, Word(cal, _const));

    /// <summary>A register AE to ED of the 80C196KB programs from the track of a frame.</summary>
    private static int Reg(Frame f, int a) { int i = (a - 0xAE) * 2; return f.Track.Length >= i + 2 && f.Track[i] != '-' ? Convert.ToInt32(f.Track.Substring(i, 2), 16) : -1; }

    /// <summary>What the engine did at this frame, null while the frame does not tell it.</summary>
    public Point? See(Frame f, byte[] cal)
    {
        if (f.Seen != null) return f.Seen;
        if (_m17)
        {
            if (f.Cells.Length < 512 || cal.Length == 0) return null; int C(int a) => Convert.ToInt32(f.Cells.Substring(a * 2, 2), 16);
            int bits = C(0x28), speed = C(0x3B), fill = C(0x40); if (speed == 0) return null;
            // 1.7 works the throttle out itself, in cell 28: bit 5 closed, bit 4 floored. 1.3 reads its contacts from outside, so there the table the program reads tells it.
            bool idle = _old ? Used(f.Uses).Any(t => t.Mode == Idle) : (bits & 0x20) != 0, full = _old ? Used(f.Uses).Any(t => t.Mode == Full) : (bits & 0x10) != 0;
            // What the program adds by its oxygen sensor stands in its outer RAM and is not reported: with the sensor giving a signal that share is unknown, without one there is none.
            bool loop = f.Listens != false; return new Point(idle, full, loop, null, speed, fill, loop ? double.NaN : 1) { Uses = f.Uses };
        }
        if (_m31)
        {
            int b6 = f.Ram(0xB6), b7 = f.Ram(0xB7); if (b6 < 0) return null; bool full = (b6 & 1) != 0, loop = b7 >= 0 && (b7 & 0x40) != 0;
            // In the fast mode B7 comes in turns and may be missing. Then nobody knows whether the ECU follows its sensor, except at full throttle, where it never does.
            return new Point((b6 & 2) != 0, full, loop, null, f.Ram(0xCD), f.Ram(0xD2), loop ? Trim(f, cal) : b7 >= 0 || full ? 1 : double.NaN);
        }
        if (_ms)
        {
            int B(int i) => f.Track.Length >= i * 2 + 2 && f.Track[i * 2] != '-' ? Convert.ToInt32(f.Track.Substring(i * 2, 2), 16) : -1; int mode = B(_late ? 32 : 30); if (mode < 0 || B(0) < 0 || cal.Length == 0) return null;
            return Siemens(cal, (B(0) | B(1) << 8) / 32.0, (B(2) | B(3) << 8) / 256.0, f.NetUs, (mode & 4) != 0, (mode & 8) != 0, f.Listens == true, f.Cut);
        }
        if (_m41)
        {
            int W(int i) => f.Track.Length >= i * 2 + 4 && f.Track[i * 2] != '-' ? Convert.ToInt32(f.Track.Substring(i * 2, 2), 16) | Convert.ToInt32(f.Track.Substring(i * 2 + 2, 2), 16) << 8 : -1; int mode = W(Mode41), speed = W(Speed41); if (mode < 0 || speed < 0 || cal.Length == 0) return null;
            return Siemens41(cal, speed, f.LoadMs / _mg, f.NetUs, (mode & 0x400) != 0, (mode & 7) == 2, f.Listens == true, f.Vanos is { } on ? on == 1 : null, f.Cut);
        }
        int flags = Reg(f, 0xB6), rpm = Reg(f, 0xD0), load = Reg(f, 0xD5); if (flags < 0 || rpm < 0 || load < 0) return null;
        // the output chip multiplies the injection by itself, also when the loop is open and only what was learnt is left
        return new Point((flags & 2) != 0, (flags & 1) != 0, f.Listens == true, f.Vanos is { } v ? v == 1 : null, rpm, load, double.IsFinite(f.Corr) ? 1 + f.Corr / 100 : f.Listens == false ? 1 : double.NaN);
    }

    private Point Siemens(byte[] cal, double speed, double air, double us, bool full, bool idle, bool loop, bool cut)
    {
        double said = Between(cal, Tables[0], speed, air) * Mult(cal) * (full ? 1 + Between(cal, Tables[1], speed, 0) / 256 : 1);
        // Table x constant x full throttle is within 1 % of the injection of a warm engine, on the bench of both programs. What is left over is the correction by the oxygen sensor.
        return new Point(idle, full, loop, null, speed, air, us > 0 && said > 0 && !cut ? us / 4 / said : double.NaN);
    }
    private const int Mode41 = 79, Speed41 = 67; // where FD12 and FAE4 stand among the cells the bench of MS41 reports (ms41.inc, Watch)
    private Point Siemens41(byte[] cal, double speed, double load, double us, bool full, bool idle, bool loop, bool? early, bool cut)
    {
        // Main table, plus the second one while the camshaft is early, plus the share of full throttle: within 1 % of the injection of a warm engine on the bench of both programs. The rest is the oxygen sensor and what was learnt.
        double said = (Between(cal, Tables[0], speed, load) + (early == true ? Between(cal, Tables[1], speed, load) - 32768 : 0)) * (full ? 1 + Between(cal, Tables[2], speed, 0) / 256 : 1);
        return new Point(idle, full, loop, early, speed, load, us > 0 && said > 0 && !cut && early != null ? us / 5.3333333 / said : double.NaN);
    }
    /// <summary>Siemens: the same from a recording, which has the load in milligrams.</summary>
    public Point Work(byte[] cal, double rpm, double mg, double us, bool full, bool idle, bool loop, bool cut, bool? early = null) => _m41 ? Siemens41(cal, rpm, mg / _mg, us, full, idle, loop, early, cut) : Siemens(cal, rpm / 32, mg / (_late ? 2.71285 : 5.4257), us, full, idle, loop, cut);

    /// <summary>The table that works at this point. Null: nobody knows whether VANOS is on.</summary>
    public Table? At(Point p)
    {
        int mode = p.Idle ? Idle : p.Full ? Full : Part;
        if (_m17) { var used = Used(p.Uses).Where(t => t.Mode == mode).ToArray(); return used.Length == 1 ? used[0] : null; } // two at once: the program is between them, or moved just now
        if ((_ms || _m41) && mode == Idle) mode = Part;
        foreach (var t in Tables) if (t.Mode == mode && (t.Vanos == null || t.Vanos == p.Vanos)) return t;
        return null;
    }

    /// <summary>Motronic 1.3 and 1.7: the fuel tables among those the bench says the program read, one bit each, four to a hex digit, the first table the highest bit.</summary>
    private IEnumerable<Table> Used(string uses) => Tables.Where(t => _slot.TryGetValue(t.Id, out int i) && i / 4 < uses.Length && (Convert.ToInt32(uses[i / 4].ToString(), 16) >> (3 - i % 4) & 1) != 0);
    /// <summary>Whether the working table of a moment is told by the bench (Motronic 1.3 and 1.7), so that a recording without it cannot be tuned.</summary>
    public bool ByBench => _m17;
    private static (int I, double F) Pos(ReadOnlySpan<byte> a, double x) { if (x <= a[0]) return (0, 0); for (int i = 1; i < a.Length; i++) if (x <= a[i]) return (i - 1, (x - a[i - 1]) / Math.Max(1, a[i] - a[i - 1])); return (Math.Max(0, a.Length - 2), 1); }
    /// <summary>Siemens: the number the program takes from a table between four cells.</summary>
    private double Between(byte[] cal, Table t, double rpm, double load)
    {
        if (_m41) { var a = Axes(cal, t); return Between(cal, _base, t, a[0], a.Length > 1 ? a[1] : None, rpm, load); }
        var (r, fr) = Pos(cal.AsSpan(_breaks[t.Id][0] - _base, t.Rows), rpm); var (c, fc) = t.Cols > 1 ? Pos(cal.AsSpan(_breaks[t.Id][1] - _base, t.Cols), load) : (0, 0); double s = 0;
        for (int a = 0; a < 2; a++) for (int b = 0; b < 2; b++) if ((a == 0 ? 1 - fr : fr) * (b == 0 ? 1 - fc : fc) is > 0 and var w) s += w * Cell(cal, t, (r + a) * t.Cols + c + b);
        return s;
    }
    /// <summary>The same from a piece of the calibration that begins at the address <paramref name="from"/>, between breakpoints already read.</summary>
    public double Between(byte[] piece, int from, Table t, int[] rows, int[] cols, double rpm, double load)
    {
        static (int I, double F) P(int[] a, double x) { if (a.Length < 2 || x <= a[0]) return (0, 0); for (int i = 1; i < a.Length; i++) if (x <= a[i]) return (i - 1, (x - a[i - 1]) / Math.Max(1, a[i] - a[i - 1])); return (a.Length - 2, 1); }
        var (r, fr) = P(rows, rpm); var (c, fc) = P(cols, load); double s = 0;
        for (int a = 0; a < 2; a++) for (int b = 0; b < 2; b++) if ((a == 0 ? 1 - fr : fr) * (b == 0 ? 1 - fc : fc) is > 0 and var w) { int at = t.Addr - from + t.Size * ((r + a) * t.Cols + c + b); s += w * (t.Size > 1 ? piece[at] | piece[at + 1] << 8 : piece[at]); }
        return s;
    }
    private static readonly int[] None = { 0 };
    /// <summary>Siemens over the wire: the injection it reports has the opening time of the injector in it, by its own table of the supply voltage in steps of 32 us.</summary>
    public double Net(byte[] cal, double us, double volt)
    {
        if (!(_ms || _m41) || !(us > 0) || !double.IsFinite(volt)) return double.NaN; var (i, k) = Pos(cal.AsSpan(_dead.Volts - _base, 8), _m41 ? volt / .10196 : volt * 10); int A(int n) => Byte(cal, _dead.Addr + n);
        return Math.Max(0, us - (_m41 ? 42.66667 : 32) * (A(i) + (A(i + 1) - A(i)) * k));
    }

    /// <summary>M3.1: the time the ECU learnt to add to every injection, counts of 2 us with a sign. NaN: not read. CCA3 makes it of two numbers: 4116 stands for air that came past the meter
    /// and counts the less the faster the engine turns, 4118 is the same at any speed.</summary>
    private static double Plus(Frame f)
    {
        double S(int a) { int l = f.Ram(a), h = f.Ram(a + 1); return l < 0 || h < 0 ? double.NaN : (short)(l | h << 8); }
        return f.Rpm > 300 ? Math.Clamp(S(0x4116) * 1000 / f.Rpm + S(0x4118), -32767, 32767) * 1023 / 65536 : double.NaN;
    }
    /// <summary>The same in milliseconds, only for M3.1.</summary>
    public static double PlusMs(Block b, Frame f) => b.Full ? Plus(f) / 500 : double.NaN;
    /// <summary>M3.1: the quick, the slow and the learnt correction stand in three cells, and the common multiplier is among them.</summary>
    private double Trim(Frame f, byte[] cal)
    {
        int W(int a) { int l = f.Ram(a), h = f.Ram(a + 1); return l < 0 || h < 0 ? -1 : l | h << 8; }
        int reg = W(0x44DE), slow = W(0x44EA), learnt = W(0x4114);
        if (reg < 0 || slow < 0 || learnt < 0) return double.NaN; double k = (reg + (slow - 32768) + (short)learnt) / 32768.0 / Mult(cal);
        // Besides the share the ECU keeps a time it adds to every injection (411A, E49F). On the first car it was +0.38 ms, a tenth of the injection at idle,
        // and hid behind a correction of -12 %. What the map lacks is both together. A line that cannot read the cell gives the share alone.
        double plus = Plus(f), all = f.FuelWord > 0 && !f.Cut ? f.FuelWord : f.LoadMs * 1000; if (double.IsFinite(plus) && all > 0) k *= Math.Clamp(all / Math.Max(1, all - plus), .5, 2);
        return k is > .4 and < 1.6 ? k : double.NaN; // the ECU itself goes no further than a third; more is a cell not filled yet
    }
    /// <summary>The correction by the oxygen sensor in percent, only while the ECU really listens to it. NaN otherwise.</summary>
    public static double LoopPercent(Block b, Frame f, byte[] cal)
    {
        if (double.IsFinite(f.Loop)) return f.Loop; if (!b.Tunes || b.Proto != null && !b.Siemens && !b.Ms41 || !(f.Rpm > 0)) return double.NaN;
        return For(b).See(f with { Seen = null }, cal) is { Loop: true } p ? (p.Trim - 1) * 100 : double.NaN;
    }
    /// <summary>The two bytes of flags B6 and B7 for the recording, -1 while they are not known. In B6 bits 0 full throttle, 1 closed and 2 starting mean the same in all Bosch programs; bit 6 of B7, the loop is closed, only at M3.1.</summary>
    public static int Flags(Block b, Frame f)
    {
        if (b.Full) return f.Ram(0xB6) is var lo && f.Ram(0xB7) is var hi && lo >= 0 && hi >= 0 ? lo | hi << 8 : -1;
        return b.Tunes && !b.Siemens && !b.Ms41 && Reg(f, 0xB6) is >= 0 and var x && Reg(f, 0xB7) is >= 0 and var y ? x | y << 8 : -1;
    }
    /// <summary>Siemens keeps its modes in other places, so its recordings have a column of their own: 1 full throttle, 2 closed, 4 starting, 8 the ECU follows its sensor. -1: not known.</summary>
    public static int Mode(Block b, Frame f, byte[] cal) => (b.Siemens || b.Ms41) && f.Listens != null && For(b).See(f, cal) is { } p ? (p.Full ? 1 : 0) | (p.Idle ? 2 : 0) | (f.Start ? 4 : 0) | (p.Loop ? 8 : 0) : -1;
}
