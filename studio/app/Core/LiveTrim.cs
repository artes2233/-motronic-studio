namespace MotronicApp;

/// <summary>
/// The factory programs of Bosch can be corrected while the engine runs: in their fast mode they take ten numbers, twelve on a V8, the spark of all cylinders, the fuel, the end of the injection,
/// the idle speed and the spark of each cylinder, and add them to what their tables say. A lock in the calibration, bit 7 of one byte, keeps it off in every stock file.
/// This class is the bench: it knows nothing but the virtual ECU, there is no way from it to a serial port. On the car the same numbers go through FastLink.Correct, behind the permit of CarEcu.Arm and within CarLimits.
/// The lock is opened in the memory of the virtual ECU alone, the file of the project keeps its byte.
/// </summary>
public sealed class LiveTrim
{
    /// <summary>Where the lock is, where the ECU keeps the numbers, which spark is nothing (the ECU takes it from its calibration), and how many cylinders have one of their own.</summary>
    private sealed record Place(int Lock, int Cells, byte Spark, int Cylinders);
    private static Place? Of(Block b) => b.Id switch
    {
        "7951" or "403" or "400" => new(0x6AF8, 0x4303, 30, 6),
        "413" or "413_0800" or "413m3" => new(0xD00B, 0x13C4, 60, 6),
        "413_609" or "413_177" => new(0xE00B, 0x13C4, 60, 6),
        "404" => new(0xC009, 0x13C4, 30, 8),
        "404ews" or "484" => new(0xDC09, 0x13C4, 30, 8),
        _ => null
    };
    /// <summary>The only file of the late 413 there is carries a Zero Cal at 2400 baud and slowed this line down with it (409C). At that speed there is no gap between the frames to speak into.</summary>
    public static bool Fits(Firmware f) => Of(f.Block) != null && (f.Block.Id != "413_0800" || f.At(0x409C) == 0);
    public static int Lock(Block b) => Of(b)?.Lock ?? -1;
    /// <summary>In the order of the ECU: spark of all, fuel (128 is one), end of injection (128), idle speed (128), then the spark of the cylinders, signed, later is more.</summary>
    public static byte[] Neutral(Block b) => Of(b) is { } p ? new byte[] { p.Spark, 128, 128, 128 }.Concat(new byte[p.Cylinders]).ToArray() : Array.Empty<byte>();

    /// <summary>The car takes less than the bench: spark of all from 15 degrees later to 3 earlier, fuel from -5 to +25 %, idle speed 200 rpm either way, the end of the injection untouched, one cylinder only later, 6 degrees.
    /// A number that stays in the ECU because the computer died must not harm the engine.</summary>
    public static readonly (int Low, int High)[] CarLimits = new[] { (30 - 20, 30 + 4), (128 - 6, 128 + 32), (128, 128), (128 - 20, 128 + 20) }.Concat(Enumerable.Repeat((0, 8), 6)).ToArray();
    public static bool Safe(ReadOnlySpan<byte> v) { if (v.Length != 10) return false; for (int i = 0; i < 10; i++) if (v[i] < CarLimits[i].Low || v[i] > CarLimits[i].High) return false; return true; }

    private readonly VirtualEcu _ecu; private readonly Place _at; private readonly byte[] _zero; private readonly byte _was;
    private bool _open;
    public byte[] Values { get; private set; }

    public LiveTrim(VirtualEcu ecu, Block b)
    {
        _ecu = ecu; _at = Of(b)!; _zero = Neutral(b); Values = (byte[])_zero.Clone(); _was = ecu.Read(_at.Lock, 1)[0];
        if ((_was & 0x80) == 0) ecu.Write(_at.Lock, new[] { _was }, new[] { (byte)(_was | 0x80) });
        try { if (b.Id is "484" or "404ews") Free(); Send(0); Live(400_000, 5000); Set(_zero); } catch { Off(); throw; }
    }
    /// <summary>These two look at the lock when the ignition comes on, and while it is closed they keep the line for another language. A slow address and its end give the line back, the engine runs on.</summary>
    private void Free()
    {
        byte Line() => Convert.FromHexString(_ecu.Command("PEEK ca 1").Split(' ')[^1])[0];
        if ((Line() & 4) == 0) return;
        _ecu.Command("KW71_OPEN 10"); for (int i = 0; i < 50 && (Line() & 5) != 0; i++) Live(100_000, 20_000);
        if ((Line() & 5) != 0) throw new IOException("Виртуальный ЭБУ не освободил линию. Запустите двигатель заново.");
    }
    /// <summary>All at once, so the engine never runs on half of a change.</summary>
    public void Set(byte[] v)
    {
        if (v.Length != _zero.Length) throw new ArgumentException($"Поправок должно быть {_zero.Length}.");
        var q = new List<byte> { 0, 0, 2, 0x53, (byte)v.Length, 0, 1 }; q.AddRange(v); q.Add(3); q[0] = (byte)(q.Count - 1);
        // The corrections hold only while the fast mode runs: a question starts it, any eight cells will do.
        for (int k = 0; k < 8; k++)
        {
            if (!_open) _open = Say(new byte[] { 6, 0, 1, 8, (byte)(_at.Cells >> 8), (byte)_at.Cells, 3 });
            if (_open && Say(q.ToArray())) { Values = (byte[])v.Clone(); return; }
            Send(0); Live(400_000, 5000); _open = false;
        }
        throw new IOException("Виртуальный ЭБУ не принял поправку. Запустите двигатель заново.");
    }
    /// <summary>The numbers go back to nothing, then the stop byte: with it the ECU of the 405 clears them by itself, the later ones only stop looking at them. Then the lock is closed again.</summary>
    public void Off()
    {
        try { if (_open && !Values.SequenceEqual(_zero)) Set(_zero); } catch (IOException) { }
        Send(0); Live(100_000, 5000); _open = false; Values = (byte[])_zero.Clone();
        byte now = _ecu.Read(_at.Lock, 1)[0]; if (now != _was) _ecu.Write(_at.Lock, new[] { now }, new[] { _was });
    }

    private void Send(byte b) { string r = _ecu.Command($"KSEND {b:x2} 704 0"); if (r != "KSENT") throw new IOException(r); }
    private byte[] Live(int us, int step)
    {
        var got = new List<byte>();
        for (int t = 0; t < us; t += step) got.AddRange(VirtualEcu.Sent(_ecu.Command("RUN_US " + step)));
        return got.ToArray();
    }
    /// <summary>After a command the cells come anew within a twentieth of a second. Spoken to before that, the ECU falls silent until the next stop byte.</summary>
    private bool Again() { for (int got = 0, t = 0; t < 150; t++) if ((got += Live(1000, 500).Length) > 8) return true; return false; }
    /// <summary>One command, byte by byte: the ECU answers each but the last with its complement. Eight cells come every ten milliseconds meanwhile, so the start is put right behind them.</summary>
    private bool Say(byte[] q)
    {
        for (int i = 0; i < 60 && Live(500, 500).Length > 0; i++) { }
        Live(2500, 500);
        for (int i = 0; i < q.Length; i++)
        {
            Send(q[i]); if (i == q.Length - 1) return Again();
            bool yes = false; for (int k = 0; k < 160 && !yes; k++) { var g = Live(250, 250); yes = g.Length > 0 && g[^1] == (byte)~q[i]; }
            if (!yes) return false; Live(500, 250);
        }
        return true;
    }
}
