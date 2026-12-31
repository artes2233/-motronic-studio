using System.Text;
using System.Text.Json;

namespace MotronicApp;

/// <summary>
/// The owner's Full Online as patches: every changed place with its old and new bytes. A patch goes in only when all old bytes match,
/// so the project keeps its own calibration, numbers and VIN, and a program that was changed at those places is refused.
/// </summary>
public static class ZeroCal
{
    public sealed record Kit(string Block, string Rev, int Baud, string Mark, (int At, byte[] Old, byte[] New)[] Patch)
    {
        private bool Is(byte[] d, bool patched) => Patch.All(p => d.AsSpan(p.At, p.Old.Length).SequenceEqual(patched ? p.New : p.Old));
        public bool Fits(byte[] d) => Is(d, false);
        public bool Inside(byte[] d) => Is(d, true);
        public byte[] Put(byte[] d, bool patched) { var o = (byte[])d.Clone(); foreach (var p in Patch) (patched ? p.New : p.Old).CopyTo(o, p.At); return o; }
    }
    public static readonly Kit[] Kits = Load();
    private static Kit[] Load()
    {
        using var d = JsonDocument.Parse(Res.Bytes("zerocal.json"));
        return d.RootElement.EnumerateArray().Select(k => new Kit(k.GetProperty("block").GetString()!, k.GetProperty("rev").GetString()!, k.GetProperty("baud").GetInt32(), k.GetProperty("mark").GetString()!,
            k.GetProperty("patch").EnumerateArray().Select(p => (p[0].GetInt32(), Convert.FromHexString(p[1].GetString()!), Convert.FromHexString(p[2].GetString()!))).ToArray())).ToArray();
    }
    public static int[] Bauds(Block b) => Kits.Where(k => k.Block == b.Id).Select(k => k.Baud).Distinct().OrderBy(x => x).ToArray();
    /// <summary>The kit already inside this image, if it is one we know.</summary>
    public static Kit? Inside(Block b, byte[] d) => Kits.FirstOrDefault(k => k.Block == b.Id && k.Inside(d));
    /// <summary>"R3" or the like when some Full Online is there, also one that cannot be taken out again.</summary>
    public static string Mark(byte[] d)
    {
        string t = Encoding.Latin1.GetString(d); var m = System.Text.RegularExpressions.Regex.Match(t, @"ZCAL-R\d|Z40[03]-R\d|ZCAL4\d\d\w?-\w\d?|FOMS413?-S\d");
        return m.Success ? m.Value : "";
    }
    public static byte[] Without(Block b, byte[] d) => Inside(b, d) is { } k ? k.Put(d, false) : d;
    public static byte[] With(Block b, byte[] d, int baud)
    {
        d = Without(b, d);
        if (Mark(d) != "") throw new InvalidOperationException("В этом файле уже стоит другая версия Full Online. Откройте исходную прошивку без неё.");
        var all = Kits.Where(k => k.Block == b.Id && k.Baud == baud).ToArray();
        if (all.Length == 0) throw new InvalidOperationException($"Для {b.Title} нет Full Online на скорость {baud}.");
        return (all.FirstOrDefault(k => k.Fits(d)) ?? throw new InvalidOperationException("Код в этой прошивке изменён в местах, куда встаёт Full Online. Такой файл собрать нельзя.")).Put(d, true);
    }
}
