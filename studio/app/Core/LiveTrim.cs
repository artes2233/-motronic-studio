namespace MotronicApp;

/// <summary>
/// The factory program of the 405, 403 and 400 can be corrected while the engine runs: in its fast mode it takes ten numbers, the spark of all cylinders, the fuel, the end of the injection,
/// the idle speed and the spark of each cylinder, and adds them to what its tables say. A lock in the calibration, bit 7 of 6AF8, keeps it off in every stock file.
/// BENCH ONLY. This class knows nothing but the virtual ECU: there is no way from it to a serial port, and FastLink, the reader for the car, has no such command.
/// The lock is opened in the memory of the virtual ECU alone, the file of the project keeps its byte.
/// </summary>
public sealed class LiveTrim
{
    public const int Lock = 0x6AF8, Count = 10;
    /// <summary>As the ECU keeps them from 4303 on: spark of all (30 is nothing), fuel (128 is one), end of injection (128), idle speed (128), then the spark of six cylinders, signed, later is more.</summary>
    public static readonly byte[] Neutral = { 30, 128, 128, 128, 0, 0, 0, 0, 0, 0 };
    public static bool Fits(Block b) => b.Id is "7951" or "403" or "400";

    private readonly VirtualEcu _ecu; private readonly byte _was;
    private bool _open;
    public byte[] Values { get; private set; } = (byte[])Neutral.Clone();

    public LiveTrim(VirtualEcu ecu)
    {
        _ecu = ecu; _was = ecu.Read(Lock, 1)[0];
        if ((_was & 0x80) == 0) ecu.Write(Lock, new[] { _was }, new[] { (byte)(_was | 0x80) });
        try { Send(0); Live(400_000, 5000); Set(Neutral); } catch { Off(); throw; }
    }
    /// <summary>All ten at once, so the engine never runs on half of a change.</summary>
    public void Set(byte[] v)
    {
        if (v.Length != Count) throw new ArgumentException("Поправок должно быть десять.");
        var q = new List<byte> { (byte)(Count + 6), 0, 2, 0x53, Count, 0, 1 }; q.AddRange(v); q.Add(3); q[0] = (byte)(q.Count - 1);
        // The corrections hold only while the fast mode runs: a question starts it, any eight cells will do.
        for (int k = 0; k < 8; k++)
        {
            if (!_open) _open = Say(new byte[] { 6, 0, 1, 8, 0x43, 0x03, 3 });
            if (_open && Say(q.ToArray())) { Values = (byte[])v.Clone(); return; }
            Send(0); Live(400_000, 5000); _open = false;
        }
        throw new IOException("Виртуальный ЭБУ не принял поправку. Запустите двигатель заново.");
    }
    /// <summary>The stop byte: the ECU itself puts every number back. Then the lock is closed again.</summary>
    public void Off()
    {
        Send(0); Live(100_000, 5000); _open = false; Values = (byte[])Neutral.Clone();
        byte now = _ecu.Read(Lock, 1)[0]; if (now != _was) _ecu.Write(Lock, new[] { now }, new[] { _was });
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
