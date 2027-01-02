namespace MotronicApp;

/// <summary>
/// The factory diagnostics of Siemens MS41 and MS41.3. DS2: 9600 baud, one question and one answer, no wake-up: 12, length, body, the sum of all bytes by XOR; an answer begins with A0,
/// a refusal with B0. Everything here was read in the code of the program and tried on the virtual ECU: 00 names, 04 faults, 05 erase, 06 memory, 0B readings, 0C outputs, 9F end.
/// Bench only: Session hands over a function that asks the emulated line. There is no path from here to a real ECU.
/// </summary>
public static class Workshop41
{
    /// <summary>The functions of the window this block has. The numbers are those of Workshop; from 41 on they are its own.</summary>
    public const int Last = 53;
    /// <summary>The outputs as the program calls them: the pins of the 88-pin plug, the same numbers as the fault codes.</summary>
    private static readonly Dictionary<int, byte> Pins = new()
    {
        [9] = 6, [10] = 5, [11] = 22, [12] = 24, [13] = 33, [14] = 23, [15] = 68, [16] = 53, [37] = 69, [38] = 74, [39] = 21, [45] = 35, [46] = 62, [47] = 50, [48] = 51, [49] = 20
    };
    // 45-49 stand only in the later program: secondary air, the two valves of the tank for the USA, the engine lamp
    public static bool Clicks(int id) => id is >= 9 and <= 14;
    /// <summary>Cells the later program (1406464, MS41.3) keeps elsewhere; the same list stands in ms41.inc (cell).</summary>
    private static readonly (int From, int To, int By)[] Moved = { (0xEC80, 0xED8F, 0x2C2), (0xED90, 0xEDC9, 0x334), (0xEDCA, 0xEF72, 0x3A6), (0xF082, 0xF0E0, 0x3DA), (0xF0E6, 0xF190, 0x5A4), (0xFACA, 0xFB56, 0x156) };
    public static int Cell(Block b, int a) { if (b.Id == "ms41_3") foreach (var (from, to, by) in Moved) if (a >= from && a <= to) return a + by; return a; }
    private const int Rpm = 0xFAE4, Load = 0xE8E4, Air = 0xDA34, Coolant = 0xF0F0, Intake = 0xF0EC, Spark = 0xE989, Speed = 0xDA63, Valve = 0xE904, Trim1 = 0xED5C, Trim2 = 0xED5E;

    /// <param name="ask">Sends the body of one question and returns the body of the answer, its first byte included; null when the ECU does not answer.</param>
    public static string Run(Block b, int id, int a, int n, Func<byte[], byte[]?> ask)
    {
        string Hex(IEnumerable<byte> x) => Convert.ToHexString(x.ToArray()).ToLowerInvariant();
        string Num(double x) => x.ToString("0.###", System.Globalization.CultureInfo.InvariantCulture);
        const string None = "status=UNAVAILABLE reason=NO_ANSWER";
        string Raw(byte[] r) => " raw=" + Hex(r);
        string Told(byte[]? r, int least, Func<byte[], double> scaled) => r == null ? None : r[0] != 0xA0 || r.Length < least + 1 ? "status=NAK_0x0A" + Raw(r) : "status=READ scaled=" + Num(scaled(r)) + Raw(r);
        byte[]? Peek(int at, int len) => ask(new byte[] { 6, 0, (byte)(at >> 16), (byte)(at >> 8), (byte)at, (byte)len });
        string Byte(int cell, double k, double z = 0) => Told(Peek(Cell(b, cell), 1), 1, r => r[1] * k + z);
        string Word(int cell, double k, double z = 0) => Told(Peek(Cell(b, cell), 2), 2, r => (r[1] | r[2] << 8) * k + z);
        // Inputs of the converter by the number the program gives them: 0 air temperature, 1 and 2 oxygen sensors, 3 coolant, 4 throttle, 6 air meter, 7 supply. Eight bits each, the coolant ten.
        byte[]? Input(int c) => ask(new byte[] { 0x0B, 2, 0, 0, 0, (byte)c });
        string Volt(int c, double k = 5.0 / 256) => Told(Input(c), 2, r => (r[1] << 8 | r[2]) * k);
        string Move(byte pin)
        {
            // Any other question ends the test, so the state is asked for before: 2 = the engine runs. The numbers are the length of a pulse and its period, for the relays and valves
            // the share of the period and the period itself, about 40 ms a step.
            bool runs = Peek(Cell(b, 0xE9ED), 1) is { Length: 2 } s && s[1] == 2;
            var r = ask(Clicks(id) ? new byte[] { 0x0C, pin, 10, 250 } : new byte[] { 0x0C, pin, 0x80, 25 }); if (r == null) return None;
            // 0 = begun, 3 and 2 = the numbers do not fit, 4 = not now; but with the engine stopped the program says 4 also to 20, 35, 50, 51 and 62 and moves them all the same.
            bool begun = r.Length > 2 && r[0] == 0xA0 && (r[2] == 0 || r[2] == 4 && !runs && (pin is 20 or 35 or 50 or 51 or 62));
            if (Clicks(id) && begun) ask(new byte[] { 0x9F }); // one click: left alone the program repeats it, and every one leaves petrol in the cylinder. With the engine running it would switch the cylinder off
            return "status=" + (begun ? "ACK" : "NAK_0x0A") + Raw(r);
        }
        byte[]? g;
        switch (id)
        {
            case 1 or 6: g = ask(new byte[] { 0 }); return (g is [0xA0, ..] ? "status=OK" : "status=UNAVAILABLE reason=NO_ANSWER") + (g == null ? "" : Raw(g));
            case 2: return "status=STATIC_INFO";
            case 3 or 4: g = Peek(a, n); return g == null ? None : $"status={(g[0] == 0xA0 ? "READ" : "NAK_0x0A")} addr=0x{a:x5} data={Hex(g[1..])}" + Raw(g);
            case 5: g = Input(a); return g is { Length: > 2 } && g[0] == 0xA0 ? $"status=READ ch={a} raw10={g[1] << 8 | g[2]}" + Raw(g) : g == null ? None : "status=NAK_0x0A" + Raw(g);
            case 7: return Stored(ask);
            case 8: g = ask(new byte[] { 5 }); return g == null ? None : "status=" + (g[0] == 0xA0 ? "OK" : "NAK_0x0A") + Raw(g);
            case 18: return Volt(6);
            case 19: return Volt(4);
            case 21: return Volt(1);
            case 41: return Volt(2);
            case 25: return Volt(7, .1019);
            case 20: return Byte(Spark, .375, -23.625);
            case 22: return Word(Rpm, 1);
            case 23: return Byte(Coolant, .747, -48);
            case 24: return Byte(Intake, .747, -48);
            case 26: return Byte(Speed, 1);
            case 34: return Word(Load, .0212);
            case 40: return Word(Air, .25);
            case 42: return Word(Trim1, 1 / 327.68, -100);
            case 43: return Word(Trim2, 1 / 327.68, -100);
            case 44: return Word(Valve, 1 / 655.36);
            case 27:
                g = ask(new byte[] { 0x0B, 4 }); if (g == null) return None; if (g[0] != 0xA0 || g.Length < 4) return "status=NAK_0x0A" + Raw(g);
                int B(int i, int m) => (g[i] & m) != 0 ? 1 : 0; int mode = g[1] & 3;
                return $"status=READ S_LL={(mode == 1 ? 1 : 0)} S_VL={(mode == 3 ? 1 : 0)} S_AC={B(1, 0x40)} S_KO={B(1, 0x80)} S_ASC={B(1, 4)} S_MSR={B(1, 8)} S_GS={B(1, 0x10)} S_FS={B(2, 4)} S_PUC={B(2, 0x20)} S_REG1={B(2, 0x40)} S_REG2={B(2, 0x80)} S_EKP={B(3, 1)} S_VANOS={B(3, 4)}" + Raw(g);
            case 33: g = ask(new byte[] { 0x9F }); return g is [0xA0, ..] ? "status=OK" : None;
            default: return Pins.TryGetValue(id, out byte pin) && (id < 45 || b.Id == "ms41_3") ? Move(pin) : throw new InvalidOperationException("Для этого блока такой функции нет.");
        }
    }
    /// <summary>
    /// The faults one by one: 04 00 tells how many, 04 n gives them from the n-th on, ten bytes each: code, state, how often, how many warm-ups until it is forgotten, four values of the
    /// moment it was stored, the hours of the engine. State: bits 0-3 what is wrong, 20 stored, 40 present, 80 it went away.
    /// </summary>
    internal static string Stored(Func<byte[], byte[]?> ask)
    {
        string Hex(IEnumerable<byte> x) => Convert.ToHexString(x.ToArray()).ToLowerInvariant();
        var g = ask(new byte[] { 4, 0 }); if (g == null) return "status=UNAVAILABLE reason=NO_ANSWER"; if (g[0] != 0xA0 || g.Length < 2) return "status=NAK_0x0A raw=" + Hex(g);
        int count = g[1]; var all = new List<byte>();
        for (int at = 0; at < count;)
        {
            var r = ask(new byte[] { 4, (byte)(at + 1) }); int got = r is [0xA0, ..] && r.Length >= 12 && (r.Length - 2) % 10 == 0 ? (r.Length - 2) / 10 : 0;
            if (got == 0) return "status=UNAVAILABLE reason=INCOMPLETE" + (r == null ? "" : " raw=" + Hex(r));
            all.AddRange(r!.Skip(2)); at += got; count = Math.Max(count, r![1]);
        }
        return "status=READ payload=" + Hex(all) + " raw=" + Hex(g);
    }
    /// <summary>The answer to 00: figures and letters in a row: BMW's part number, the numbers of the hardware, the coding, the diagnosis and the bus, the date, the supplier and the program.</summary>
    public static string[] Names(string hex)
    {
        var s = new string(Convert.FromHexString(hex).Skip(1).Select(x => x is > 31 and < 127 ? (char)x : ' ').ToArray()).Trim();
        return new[] { s.Length >= 7 ? s[..7] : s, s.Length > 7 ? s[7..].Trim() : "" };
    }
}
