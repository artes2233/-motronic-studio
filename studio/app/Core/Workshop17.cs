namespace MotronicApp;

/// <summary>
/// The factory diagnostics of Motronic 1.3 and 1.7. The same KW71 and the same commands as in M3.1; the output codes, the cells and the two output chips stand elsewhere.
/// Everything was read in the code of the nine programs that have a bench and tried on it, nothing on a car. Injectors hang on two outputs, so 9 and 10 each click a pair of them,
/// and they go on clicking until the session ends. 50 is ours: the kickdown valve of the automatic gearbox, 1.3 only.
/// </summary>
public static class Workshop17
{
    public const int Last = 50;
    /// <summary>The longest piece of memory to ask for. These programs build the answer in cells that the running engine uses too: from the 14th byte on the two spoil each other,
    /// the answer comes damaged and the session breaks off, in all nine programs. 12 is safe with the engine running.</summary>
    public const int Most = 12;
    /// <summary>1.3 has contacts at the throttle, 1.7 a potentiometer; c: channel 5 is the CO screw, there is no oxygen sensor.</summary>
    private static bool Old(Block b) => b.M17!.Kind.StartsWith("13", StringComparison.Ordinal);
    private static byte Output(Block b, int id) => (Old(b), id) switch
    {
        (true, 9) => 16, (true, 10) => 17, (true, 15) => 5, (true, 16) => 4, (true, 17) => 23, (true, 50) => 33,
        (false, 9) => 3, (false, 10) => 32, (false, 15) => 36, (false, 16) => 29, (false, 17) => 37, (false, 38) => 48,
        _ => throw new InvalidOperationException("Такого выхода у этого блока нет.")
    };
    /// <param name="a">RAM as the ECU wants it: 0000-00FF inside, 0200-05FF the outer chip. ROM: 2000-7FFF as in the file, 8000-9FFF is the start of the file.</param>
    public static string Run(Block b, int id, int a, int n, Func<byte[], byte[]> ask)
    {
        string Hex(IEnumerable<byte> x) => Convert.ToHexString(x.ToArray()).ToLowerInvariant();
        string Raw(byte[] f) => " raw=" + Hex(f);
        string Num(double x) => x.ToString("0.###", System.Globalization.CultureInfo.InvariantCulture);
        byte[] Ram(int addr, int len) => ask(new byte[] { 1, (byte)len, (byte)(addr >> 8), (byte)addr });
        string Order(byte[] f) => "status=" + (f[2] switch { 9 => "ACK", 0x0A => "NAK_0x0A", _ => "REPLY" }) + Raw(f);
        string Told(byte[] f, int at, Func<int, double> scaled) => f[2] == 0x0A || f.Length < at + 2 ? "status=NAK_0x0A" + Raw(f) : "status=READ scaled=" + Num(scaled(f[at])) + Raw(f);
        string Cell(int addr, Func<int, double> scaled) => Told(Ram(addr, 1), 3, scaled);
        string Input(int channel, Func<int, double> scaled) => Told(ask(new byte[] { 8, (byte)channel }), 4, scaled); // eight bits, in the second byte
        byte[] g;
        switch (id)
        {
            case 1 or 6: return "status=OK";
            case 2: return "status=STATIC_INFO";
            case 3 or 4: g = ask(new[] { (byte)(id == 3 ? 1 : 3), (byte)n, (byte)(a >> 8), (byte)a }); return $"status={(g[2] == 0x0A ? "NAK_0x0A" : "READ")} addr=0x{a:x4} data={Hex(g[3..^1])}" + Raw(g);
            case 5: g = ask(new byte[] { 8, (byte)a }); return g[2] == 0xFB && g.Length > 5 ? $"status=READ ch={a} raw8={g[4]}" + Raw(g) : "status=NAK_0x0A" + Raw(g);
            case 7: return Workshop.Stored(ask);
            case 8: g = ask(new byte[] { 5 }); return "status=" + (g[2] == 0x0A ? "NAK_0x0A" : "OK") + Raw(g);
            case 9 or 10 or 15 or 16 or 17 or 38 or 50: return Order(ask(new byte[] { 4, Output(b, id) }));
            // the converter answers with the ignition on too, while the cells of the sensors stay empty until the engine turns
            case 18: return Input(0, x => x * 5 / 255.0);
            case 25: return Input(1, x => (x + 10) / 15.0);
            case 24: return Input(2, CarEcu.Ntc);
            case 23: return Input(3, CarEcu.Ntc);
            case 19 when !Old(b): return Input(4, x => x * 5 / 255.0);
            case 21 when !b.M17!.Kind.Contains('c'): return Input(5, x => x / 210.0);
            case 20: return Cell(0x50, x => 106.5 - .75 * x);
            case 22: return Cell(0x3B, x => x * 40);
            case 34: return Cell(0x40, x => x);
            case 27:
                // A040 and A041, asked for as A240: contacts of the throttle (1.3), the gearbox asking for a later spark. 1.7 works the throttle out itself, in cell 28.
                g = Ram(0xA240, 2); if (g[2] == 0x0A || g.Length < 6) return "status=NAK_0x0A" + Raw(g);
                int v = g[3], w = g[4]; bool ac = (v & 0x80) != 0 != b.M17!.Kind.Contains('h'); int B(bool x) => x ? 1 : 0; string throttle;
                if (Old(b)) throttle = $" S_LL={B((v & 2) == 0)} S_VL={B((v & 1) == 0)}";
                else { var c = Ram(0x28, 1); throttle = (Ram(0x3B, 1)[3] > 0 ? $" S_LL={B((c[3] & 0x20) != 0)}" : "") + $" S_VL={B((c[3] & 0x10) != 0)}"; }
                return "status=READ" + throttle + $" S_AC={B(ac)} S_ZWE={B((w & 2) == 0)}" + Raw(g);
            default: throw new InvalidOperationException("Для этого блока такой функции нет.");
        }
    }
}
