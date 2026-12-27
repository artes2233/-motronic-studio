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
    public static bool Fits(Block b) => Known.ContainsKey(b.Id);
    public static bool V8(Block b) => b.Proto?.Tele == "404";
    /// <summary>Codes of command 04 by cylinder. They are pins of the plug, so they are the fault codes too. The order in the program is the firing order, 1-5-3-6-2-4 and 1-5-4-8-6-3-7-2.</summary>
    private static readonly byte[] Six = { 3, 5, 4, 33, 31, 32 }, Eight = { 3, 35, 33, 4, 31, 5, 7, 32 };
    private static byte Output(Block b, int id) => id switch
    {
        15 => 0x24, 16 => 0x1D, 17 => (byte)(V8(b) ? 0x25 : 0x26),
        _ => (id >= 35 ? id - 29 : id - 9) is var k && k < (V8(b) ? 8 : 6) ? (V8(b) ? Eight : Six)[k] : throw new InvalidOperationException("Такого цилиндра у мотора нет.")
    };
    /// <summary>Functions that click an injector.</summary>
    public static bool Clicks(int id) => id is >= 9 and <= 14 or 35 or 36;

    /// <param name="ask">Sends the body of one block and returns the whole answer: length, number, title, data, 03.</param>
    public static string Run(Block b, int id, int a, int n, Func<byte[], byte[]> ask)
    {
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
            case 7:
                g = ask(new byte[] { 7 }); var all = new List<byte>();
                for (int i = 0; i < 30 && g[2] == 0xFC; i++) { if (g.Length == 9) all.AddRange(g[3..^1]); g = ask(new byte[] { 9 }); } // one block a fault; an empty memory answers with a single zero
                return g[2] == 9 ? "status=READ payload=" + Hex(all) + Raw(g) : "status=UNAVAILABLE reason=INCOMPLETE" + Raw(g);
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
    /// <summary>The names the ECU gives itself. Most programs keep them written backwards, 404 EWS and 484 forwards.</summary>
    public static string[] Names(IEnumerable<byte[]> blocks)
    {
        var s = blocks.Select(b => new string(b.Where(x => x is > 32 and < 127).Select(x => (char)x).ToArray())).Where(x => x != "").ToArray();
        return s.Length > 0 && s[0].StartsWith("0261", StringComparison.Ordinal) ? s : s.Select(x => new string(x.Reverse().ToArray())).ToArray();
    }
}
