namespace MotronicApp;

/// <summary>
/// Another air meter on MS40. Its curve lives in the second processor (87C51GB), out of reach of this file, so the program of the main processor gets a small addition:
/// where it takes the air word that comes from the other processor (592F in MS40.0, 5BC8 in MS40.1: LD 70,6A), a call corrects that word by a factor that depends on the air it stands for,
/// 17 points 64 kg/h apart, straight between them, 4096 = 1.00. Load, fuel and the air the ECU reports all come from that word, so they all follow.
/// Code and table go into empty bytes of the program (FF), outside the calibration and its sums. Measured on both benches: a sensor that reads 20 % low with the table at 1.25
/// gives the same speed, air and injection as the stock sensor. Not tried in a car: whether the real ECU checks its program bytes is not known.
/// </summary>
public static class Ms40Air
{
    private sealed record Site(int Call, int Code);
    private static Site? Of(Block b) => b.Id switch { "ms40_0" => new(0x592F, 0xBC00), "ms40_1" => new(0x5BC8, 0xC800), _ => null };
    public const int Points = 17;
    private const int Room = 0x80, TableBytes = Points * 2;
    private static readonly byte[] Taken = { 0xA0, 0x6A, 0x70 }; // LD 70,6A

    public static bool Fits(Block b) => Of(b) != null;
    private static int TableAt(Site s) => s.Code + Room;

    /// <summary>80C196: save the flags (no interrupt meanwhile) and five registers; air = 6A / 6C unless 6C is 0; the factor between two points; 6A = 6A x factor / 4096, at most FFFF; then what the program did there, LD 70,6A.</summary>
    private static byte[] Code(int table)
    {
        byte lo = (byte)table, hi = (byte)(table >> 8), lo2 = (byte)(table + 2), hi2 = (byte)((table + 2) >> 8);
        byte[] body = Convert.FromHexString("8C6C3089FF0F30D104A1FF0F30A03038A03830080730" + "61FEFF30").Concat(new byte[] { 0xA3, 0x31, lo, hi, 0x32, 0xA3, 0x31, lo2, hi2, 0x34 })
            .Concat(Convert.FromHexString("683234A0383061FF0030FE6C30340E0834643432A06A306C32300C0C30880032DF04A1FFFF30A0306A")).ToArray();
        return Convert.FromHexString("F2C830C832C834C836C838A06A3001328800 6C".Replace(" ", "")).Concat(new byte[] { 0xDF, (byte)body.Length }).Concat(body)
            .Concat(Convert.FromHexString("A06A70CC38CC36CC34CC32CC30F3F0")).ToArray();
    }
    private static byte[] Call(Site s) { int rel = s.Code - (s.Call + 3); return new byte[] { 0xEF, (byte)rel, (byte)(rel >> 8) }; }

    /// <summary>The factors in the file, or null when the addition is not there.</summary>
    public static double[]? Read(Firmware fw)
    {
        if (Of(fw.Block) is not { } s || !Raw(fw, s.Call, 3).SequenceEqual(Call(s))) return null;
        var code = Code(TableAt(s)); if (!Raw(fw, s.Code, code.Length).SequenceEqual(code)) return null;
        var t = Raw(fw, TableAt(s), TableBytes); return Enumerable.Range(0, Points).Select(i => (t[2 * i] | t[2 * i + 1] << 8) / 4096.0).ToArray();
    }
    public static object? View(Firmware fw) => !Fits(fw.Block) ? null : Read(fw) is { } k ? new { on = true, k } : new { on = false, free = Free(fw) };

    /// <summary>The edits that put the addition in with these factors, change its factors, or with null take it out. Nothing when nothing changes.</summary>
    public static Firmware.Edit[] Edits(Firmware fw, double[]? factors)
    {
        var s = Of(fw.Block) ?? throw new InvalidOperationException("Вставка для другого ДМРВ есть только у MS40.0 и MS40.1.");
        int table = TableAt(s); var code = Code(table); bool on = Read(fw) != null;
        var list = new List<Firmware.Edit>();
        void Put(int at, byte[] next) { var was = Raw(fw, at, next.Length); if (!was.SequenceEqual(next)) list.Add(new(at, was, next)); }
        if (factors == null)
        {
            if (!on) return Array.Empty<Firmware.Edit>();
            Put(s.Call, Taken); Put(s.Code, Enumerable.Repeat((byte)0xFF, Room + TableBytes).ToArray());
            return list.ToArray();
        }
        if (factors.Length != Points || factors.Any(k => !double.IsFinite(k) || k < .5 || k > 2)) throw new InvalidOperationException($"Нужно {Points} множителей, каждый от 0,50 до 2,00.");
        if (!on)
        {
            if (!Raw(fw, s.Call, 3).SequenceEqual(Taken)) throw new InvalidOperationException("В этом файле на месте вставки другой код: файл уже кем-то изменён. Вставка не встанет.");
            if (!Free(fw)) throw new InvalidOperationException("В этом файле занято место, куда встаёт вставка. Вставка не встанет.");
        }
        var t = new byte[TableBytes]; for (int i = 0; i < Points; i++) { int v = (int)Math.Round(factors[i] * 4096); t[2 * i] = (byte)v; t[2 * i + 1] = (byte)(v >> 8); }
        var block = Enumerable.Repeat((byte)0xFF, Room).ToArray(); code.CopyTo(block, 0);
        Put(s.Code, block.Concat(t).ToArray()); Put(s.Call, Call(s));
        return list.ToArray();
    }
    private static bool Free(Firmware fw) => Of(fw.Block) is { } s && Raw(fw, s.Code, Room + TableBytes).All(b => b == 0xFF);
    private static byte[] Raw(Firmware fw, int at, int n) => Enumerable.Range(at, n).Select(fw.At).ToArray();

    /// <summary>The places the addition may write, for the check of an edit outside the calibration.</summary>
    public static bool Covers(Block b, int addr, int length) => Of(b) is { } s && (addr == s.Call && length == 3 || addr >= s.Code && addr + length <= s.Code + Room + TableBytes);
}
