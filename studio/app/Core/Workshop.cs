namespace MotronicApp;

/// <summary>
/// The factory diagnostics of the 80C196KB programs: 413 and its relatives, the M3, the V8 blocks. The same KW71 as in 405, with other numbers: RAM is asked for by its own address,
/// the output codes are pins of the 88-pin plug, and the working cells stand elsewhere. Everything was read in the code of the programs and tried on their virtual ECUs.
/// One set of functions with the numbers of the DME31 file, so one page serves all. 35 and 36 are ours: the injectors of cylinders 7 and 8.
/// </summary>
public static class Workshop
{
    /// <summary>What differs between the programs: the cell that remembers the outputs of the chip at 0421, the road speed (0: not known).</summary>
    private sealed record Cells(int Outputs, int Speed);
    private static readonly Dictionary<string, Cells> Known = new()
    {
        ["413"] = new(0x1886, 0x187B), ["413_609"] = new(0x1885, 0x187A), ["413_177"] = new(0x1885, 0x187A), ["413_0800"] = new(0x1886, 0x187B), ["413m3"] = new(0x1886, 0x187B),
        ["404"] = new(0x18AA, 0), ["404ews"] = new(0x18EF, 0), ["484"] = new(0x18EF, 0)
    };
    public static bool Fits(Block b) => Known.ContainsKey(b.Id) || b.Siemens;
    /// <summary>The last function number of a block. 37-40 are ours too, for Siemens: fuel pump, compressor clutch, VANOS, air flow.</summary>
    public static int Last(Block b) => b.Ms41 ? Workshop41.Last : b.M17 != null ? Workshop17.Last : b.Siemens ? 40 : Fits(b) ? 36 : 34;
    /// <summary>Functions that move something in the car.</summary>
    public static bool Moves(int id) => id is >= 9 and <= 17 or >= 35 and <= 39;
    /// <summary>The command byte that carries an output test.</summary>
    public static byte Mover(Block b) => (byte)(b.Siemens ? 0x25 : 4);
    public static bool V8(Block b) => b.Proto?.Tele == "404";
    /// <summary>Codes of command 04 by cylinder. They are pins of the plug, so they are the fault codes too. The order in the program is the firing order, 1-5-3-6-2-4 and 1-5-4-8-6-3-7-2.</summary>
    private static readonly byte[] Six = { 3, 5, 4, 33, 31, 32 }, Eight = { 3, 35, 33, 4, 31, 5, 7, 32 };
    private static byte Output(Block b, int id) => id switch
    {
        15 => 0x24, 16 => 0x1D, 17 => (byte)(V8(b) ? 0x25 : 0x26),
        _ => (id >= 35 ? id - 29 : id - 9) is var k && k < (V8(b) ? 8 : 6) ? (V8(b) ? Eight : Six)[k] : throw new InvalidOperationException("Такого цилиндра у мотора нет.")
    };
    /// <summary>The stored faults: blocks FC, each asked for with 09, until the ECU answers 09 itself. Five bytes a fault, one or several to a block; an empty memory
    /// answers with a single zero. Anything else is not an empty memory, and the answer says so: "no faults" may only come from a list that was read to its end.</summary>
    public static string Stored(Func<byte[], byte[]> ask)
    {
        string Hex(IEnumerable<byte> x) => Convert.ToHexString(x.ToArray()).ToLowerInvariant();
        var g = ask(new byte[] { 7 }); var all = new List<byte>();
        if (g[2] == 0x0A) return "status=NAK_0x0A raw=" + Hex(g);
        for (int i = 0; i < 40 && g[2] == 0xFC; i++)
        {
            var d = g[3..^1]; bool none = d.Length == 0 || d.Length == 1 && d[0] == 0;
            if (!none && d.Length % 5 != 0) return "status=UNAVAILABLE reason=UNKNOWN_RECORD raw=" + Hex(g);
            if (!none) all.AddRange(d); g = ask(new byte[] { 9 });
        }
        return g[2] == 9 ? "status=READ payload=" + Hex(all) + " raw=" + Hex(g) : "status=UNAVAILABLE reason=INCOMPLETE raw=" + Hex(g);
    }
    /// <summary>Functions that click an injector.</summary>
    public static bool Clicks(int id) => id is >= 9 and <= 14 or 35 or 36;

    /// <param name="ask">Sends the body of one block and returns the whole answer: length, number, title, data, 03.</param>
    public static string Run(Block b, int id, int a, int n, Func<byte[], byte[]> ask)
    {
        if (b.Siemens) return RunSiemens(b, id, a, n, ask);
        var at = Known[b.Id];
        string Hex(IEnumerable<byte> x) => Convert.ToHexString(x.ToArray()).ToLowerInvariant();
        string Raw(byte[] f) => " raw=" + Hex(f);
        string Num(double x) => x.ToString("0.###", System.Globalization.CultureInfo.InvariantCulture);
        byte[] Ram(int addr, int len) => ask(new byte[] { 1, (byte)len, (byte)(addr >> 8), (byte)addr });
        string Told(byte[] f, Func<byte[], double> scaled) => f[2] is 0x0A || f.Length < 5 ? "status=NAK_0x0A" + Raw(f) : "status=READ scaled=" + Num(scaled(f)) + Raw(f);
        string Order(byte[] f) => "status=" + (f[2] switch { 9 => "ACK", 0x0A => "NAK_0x0A", _ => "REPLY" }) + Raw(f);
        string Cell(int addr, double k, double z = 0) => Told(Ram(addr, 1), f => f[3] * k + z);
        double Adc(byte[] f) => f[3] << 8 | f[4];
        string Volt(int channel, double k, double z = 0) => Told(ask(new byte[] { 8, (byte)channel }), f => Adc(f) * k + z);
        byte[] g;
        switch (id)
        {
            case 1 or 6: return "status=OK";
            case 2: return "status=STATIC_INFO";
            case 3 or 4: g = ask(new[] { (byte)(id == 3 ? 1 : 3), (byte)n, (byte)(a >> 8), (byte)a }); return $"status={(g[2] == 0x0A ? "NAK_0x0A" : "READ")} addr=0x{a:x4} data={Hex(g[3..^1])}" + Raw(g);
            case 5: g = ask(new byte[] { 8, (byte)a }); return g.Length > 5 ? $"status=READ ch={a} raw10={Adc(g)}" + Raw(g) : "status=NAK_0x0A" + Raw(g);
            case 7: return Stored(ask);
            case 8: g = ask(new byte[] { 5 }); return "status=" + (g[2] == 0x0A ? "NAK_0x0A" : "OK") + Raw(g);
            case >= 9 and <= 17 or 35 or 36: return Order(ask(new byte[] { 4, Output(b, id) }));
            // the numbers of the inputs are places in the program's own list at 40D7: air meter, throttle, supply, coolant, oxygen sensor
            case 18: return Volt(0, 5.0 / 1023);
            case 19: return Volt(1, 5.0 / 1023);
            case 25: return Volt(2, .017025);
            case 21: return Volt(4, .00125);
            case 20: return Cell(0xAE, -.75, V8(b) ? 54 : 78);
            case 22: return Cell(0xD0, 40);
            case 23: return Cell(0xD7, .75, -48);
            case 24: return Cell(0xD3, .75, -48);
            case 34: return Cell(0xD5, .05);
            case 26: return at.Speed > 0 ? Cell(at.Speed, 1.156) : throw new InvalidOperationException("Где этот ЭБУ хранит скорость машины, пока не найдено.");
            case 27:
                int v = Ram(0xB6, 1)[3], w = Ram(0x9C, 1)[3], x = Ram(0xBC, 1)[3], y = Ram(at.Outputs, 1)[3]; int B(int q, int m) => (q & m) != 0 ? 1 : 0;
                return $"status=READ S_LL={B(v, 2)} S_VL={B(v, 1)} S_KO={B(x, 0x40)} S_FS={B(w, 0x10)} S_ZWE={B(w, 8)} S_TEV={B(y, 1)}" + (b.Proto?.Tele == "413" ? $" S_VANOS={1 - B(y, 8)}" : "");
            case 30: g = ask(new byte[] { 0x21, 1 }); return "status=" + (g[2] == 0x0A ? "NAK_0x0A" : "REPLY") + Raw(g);
            case 31: return Order(ask(new byte[] { 0x22, 1, 0, (byte)a }));
            default: throw new InvalidOperationException("Для этого блока такой функции нет.");
        }
    }
    /// <summary>
    /// MS40.0 and MS40.1 speak the same KW71 with the same commands for memory, faults and the converter; the outputs have a command of their own, 25: pin of the plug, then two numbers.
    /// It answers F5, pin, result: 0 done, 1 not fitted, 2 not now. Codes, cells and conditions were read in both programs and tried on the bench.
    /// </summary>
    private static string RunSiemens(Block b, int id, int a, int n, Func<byte[], byte[]> ask)
    {
        bool late = b.Id == "ms40_1";
        string Hex(IEnumerable<byte> x) => Convert.ToHexString(x.ToArray()).ToLowerInvariant();
        string Raw(byte[] f) => " raw=" + Hex(f);
        string Num(double x) => x.ToString("0.###", System.Globalization.CultureInfo.InvariantCulture);
        byte[] Ram(int addr, int len) => ask(new byte[] { 1, (byte)len, (byte)(addr >> 8), (byte)addr });
        string Told(byte[] f, Func<byte[], double> scaled) => f[2] is 0x0A || f.Length < 5 ? "status=NAK_0x0A" + Raw(f) : "status=READ scaled=" + Num(scaled(f)) + Raw(f);
        string Cell(int addr, double k, double z = 0) => Told(Ram(addr, 1), f => f[3] * k + z);
        string Word(int addr, double k) => Told(Ram(addr, 2), f => (f[3] | f[4] << 8) * k);
        int Adc(byte[] f) => (f[3] << 8 | f[4]) >> 6;
        string Move(byte pin, int x, int y)
        {
            var f = ask(new byte[] { 0x25, pin, (byte)x, (byte)y }); if (f[2] == 0xF5 && f.Length > 5 && f[4] == 1) throw new InvalidOperationException("В этой прошивке такого выхода нет или он выключен комплектацией.");
            return "status=" + (f[2] == 0xF5 && f.Length > 5 && f[4] == 0 ? "ACK" : "NAK_0x0A") + Raw(f);
        }
        byte[] g;
        switch (id)
        {
            case 1 or 6: return "status=OK";
            case 2: return "status=STATIC_INFO";
            case 3 or 4: g = ask(new[] { (byte)(id == 3 ? 1 : 3), (byte)n, (byte)(a >> 8), (byte)a }); return $"status={(g[2] == 0x0A ? "NAK_0x0A" : "READ")} addr=0x{a:x4} data={Hex(g[3..^1])}" + Raw(g);
            case 5: g = ask(new byte[] { 8, (byte)a }); return g[2] == 0xFB && g.Length > 5 ? $"status=READ ch={a} raw10={Adc(g)}" + Raw(g) : "status=NAK_0x0A" + Raw(g);
            case 7: return Stored(ask);
            case 8: g = ask(new byte[] { 5 }); return "status=" + (g[2] == 0x0A ? "NAK_0x0A" : "OK") + Raw(g);
            case >= 9 and <= 14: return Move(SixSiemens[id - 9], 1, 1); // the smallest numbers it takes; how long the pulse lasts is known to another processor of the box
            case 15: return Move(51, 0x80, 0); // the duty of the valve, 0x80 = half
            case 16: return Move(27, 0x80, 0); // open and closed for equal times
            case 37: return Move(52, 1, 1); // on all the time
            case 38: return Move(24, 5, 10); // on for five of ten
            case 39: return late ? Move(25, 0, 0) : throw new InvalidOperationException("У этого мотора нет VANOS.");
            case 19: return Told(ask(new byte[] { 8, 0 }), f => Adc(f) * 5.0 / 1023);
            case 21: return Told(ask(new byte[] { 8, 3 }), f => Adc(f) * 5.0 / 1023);
            case 20: return Cell(late ? 0x2D9 : 0x2D3, .375, -23.625);
            case 22: return Word(0x9A, 1);
            case 23: return Told(Ram(0x23E, 1), f => CarEcu.Ntc(f[3]));
            case 24: return Told(Ram(0x23D, 1), f => CarEcu.Ntc(f[3]));
            case 25: return Cell(0x23F, .1);
            case 26: return Cell(0x243, 1);
            case 34: return Word(0x9E, (late ? 2.71285 : 5.4257) / 256);
            case 40: return Word(0x296, .25);
            case 27:
                int v = Ram(late ? 0xB8 : 0xB6, 1)[3]; int B(int q, int m) => (q & m) != 0 ? 1 : 0; string more = "";
                if (late) { int w = Ram(0xB1, 1)[3], x = Ram(0xC9, 1)[3]; more = $" S_AC={B(w, 4)} S_FS={B(w, 0x10)} S_VANOS={B(x, 4)}"; }
                return $"status=READ S_LL={B(v, 8)} S_VL={B(v, 4)}" + more;
            default: throw new InvalidOperationException("Для этого блока такой функции нет.");
        }
    }
    /// <summary>Injectors by cylinder as command 25 names them: pins 23, 50, 22, 6, 33, 5, the same numbers as in the list of faults.</summary>
    private static readonly byte[] SixSiemens = { 23, 50, 22, 6, 33, 5 };

    /// <summary>The names the ECU gives itself. Most programs keep them written backwards, 404 EWS, 484 and Siemens forwards.</summary>
    public static string[] Names(IEnumerable<byte[]> blocks)
    {
        var s = blocks.Select(b => new string(b.Where(x => x is > 32 and < 127).Select(x => (char)x).ToArray())).Where(x => x != "").ToArray();
        return s.Length > 0 && (s[0].StartsWith("0261", StringComparison.Ordinal) || s.Any(x => x.EndsWith("MS40", StringComparison.Ordinal))) ? s : s.Select(x => new string(x.Reverse().ToArray())).ToArray();
    }
}
