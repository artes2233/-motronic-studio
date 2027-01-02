namespace MotronicApp;

/// <summary>
/// The factory diagnostics of Siemens MS42 and MS43 on the table: the program runs on tools/worker12/ms43.inc with its ignition on and no engine, and answers DS2 as the workshop
/// tester asks it (9600 baud, 8E1, address 12). Tried there on 0110C6, 0110AD, 430037 and 430055: 00 names, 04 00 the number of stored faults, 04 n ten bytes for each from the
/// n-th on, 05 erase. The MS43 answers so only while its monitoring processor plays along (Monitor in ms43.inc); without it the program resets and gives up on it. What the bytes of a fault mean is not read in these programs yet, so they are shown as they come. There is no path from here to a real ECU.
/// </summary>
public static class Workshop43
{
    /// <summary>The functions of the window this block has, by the numbers of Workshop.</summary>
    public static readonly int[] Has = { 1, 2, 6, 7, 8 };
    public static string Run(int id, Func<byte[], byte[]?> ask)
    {
        string Hex(IEnumerable<byte> x) => Convert.ToHexString(x.ToArray()).ToLowerInvariant();
        const string None = "status=UNAVAILABLE reason=NO_ANSWER";
        byte[]? g;
        switch (id)
        {
            case 1 or 6: g = ask(new byte[] { 0 }); return (g is [0xA0, ..] ? "status=OK" : "status=UNAVAILABLE reason=NO_ANSWER") + (g == null ? "" : " raw=" + Hex(g));
            case 2: return "status=STATIC_INFO";
            case 7:
            {
                // MS43 keeps a slot for every fault it knows; an empty one is all FF behind its first byte
                string r = Workshop41.Stored(ask); int at = r.IndexOf("payload=", StringComparison.Ordinal); if (at < 0) return r; int end = r.IndexOf(' ', at); string all = r[(at + 8)..end];
                var kept = Enumerable.Range(0, all.Length / 20).Select(i => all.Substring(i * 20, 20)).Where(x => x[2..] != new string('f', 18));
                // all slots empty though the program counts them: how MS43 keeps its faults is not read, so this is no "no faults"
                if (!kept.Any() && all.Length > 0) return "status=UNAVAILABLE reason=UNKNOWN" + r[end..];
                return r[..(at + 8)] + string.Concat(kept) + r[end..];
            }
            case 8: g = ask(new byte[] { 5 }); return g == null ? None : "status=" + (g[0] == 0xA0 ? "OK" : "NAK_0x0A") + " raw=" + Hex(g);
            default: return "status=UNSUPPORTED";
        }
    }
}
