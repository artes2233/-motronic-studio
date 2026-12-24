using System.Text.Json;

namespace MotronicApp;

/// <summary>One ECU program the app can open: where its calibration lives, how it is recognised and which bytes prove that every table is where the catalogue says.</summary>
public sealed class Block
{
    public sealed record Sum(int A, int B, int At, bool Hi);
    public static readonly Block[] All = Load();
    public static readonly Block M7951 = All.First(b => b.Id == "7951");

    public string Id { get; private init; } = "";
    public string Title { get; private init; } = "";
    public string Engine { get; private init; } = "";
    public string Code { get; private init; } = "";
    public string RefTitle { get; private init; } = "";
    /// <summary>False when the reference image has Zero Cal inside, so its program is not the factory one.</summary>
    public bool RefCode { get; private init; }
    public int Size { get; private init; }
    public int Start { get; private init; }
    public int End { get; private init; } // exclusive
    public Sum[] Sums { get; private init; } = Array.Empty<Sum>();
    public byte[] Ref { get; private init; } = Array.Empty<byte>();
    public byte[] Json { get; private init; } = Array.Empty<byte>(); // the whole entry for the window
    private (int At, byte[] Bytes)[] _sign = Array.Empty<(int, byte[])>();
    private (int At, int Len)[] _same = Array.Empty<(int, int)>();
    private (string Name, int At, int Len)[] _axes = Array.Empty<(string, int, int)>(); // step-coded axes
    /// <summary>The virtual ECU, AutoTune, live tracking and the car connection exist for these programs.</summary>
    public bool Bench => Id == "7951";

    private static Block[] Load()
    {
        using var d = JsonDocument.Parse(Res.Bytes("blocks.json"));
        return d.RootElement.EnumerateArray().Select(b =>
        {
            int I(JsonElement e, string k) => e.GetProperty(k).GetInt32();
            string S(string k) => b.GetProperty(k).GetString()!;
            var x = new Block
            {
                Id = S("id"), Title = S("title"), Engine = S("engine"), Code = S("code"), RefTitle = S("ref"), RefCode = b.GetProperty("refCode").GetBoolean(), Size = I(b, "size"), Start = I(b, "start"), End = I(b, "end"),
                Sums = b.GetProperty("sums").EnumerateArray().Select(s => new Sum(I(s, "a"), I(s, "b"), I(s, "at"), s.GetProperty("hi").GetBoolean())).ToArray(),
                Ref = Res.Bytes("block/" + S("id") + ".bin"), Json = System.Text.Encoding.UTF8.GetBytes(b.GetRawText()),
                _sign = b.GetProperty("sign").EnumerateArray().Select(s => (I(s, "at"), Convert.FromHexString(s.GetProperty("hex").GetString()!))).ToArray(),
                _same = b.GetProperty("same").EnumerateArray().Select(s => (s[0].GetInt32(), s[1].GetInt32())).ToArray(),
                _axes = b.GetProperty("maps").EnumerateArray().SelectMany(m => m.GetProperty("axes").EnumerateArray().Where(a => a.TryGetProperty("at", out _) && !a.TryGetProperty("enc", out _))
                    .Select(a => (m.GetProperty("title").GetString()!, I(a, "at"), a.GetProperty("raw").GetArrayLength()))).ToArray()
            };
            return x;
        }).ToArray();
    }

    private bool Known(byte[] f) => f.Length == Size && _sign.All(s => f.AsSpan(s.At, s.Bytes.Length).SequenceEqual(s.Bytes));

    /// <summary>Recognise the program and refuse a file whose tables are not where the catalogue expects them.</summary>
    public static (Block Block, byte[] File) Detect(byte[] file)
    {
        var b = All.FirstOrDefault(x => x.Known(file));
        if (b == null && file.Length == 65536)
        {
            var lo = file[..32768]; var hi = file[32768..];
            // 27C512 with a 32 KB program: the ECU sees one half. Both halves equal, or the unused half is blank.
            bool same = lo.AsSpan().SequenceEqual(hi);
            var half = same || hi.All(v => v == 0xFF) ? lo : lo.All(v => v == 0xFF) ? hi : null;
            if (half == null && All.Any(x => x.Known(lo) || x.Known(hi)))
                throw new InvalidOperationException("В файле 64 КБ две разные прошивки. Откройте нужную половину отдельным файлом 32 КБ.");
            if (half != null) { file = half; b = All.FirstOrDefault(x => x.Known(half)); }
        }
        if (file.Length is not (32768 or 65536)) throw new InvalidOperationException("Нужен файл прошивки 32 или 64 КБ.");
        if (b == null) throw new InvalidOperationException("Эту прошивку программа пока не знает. Поддерживаются Bosch 400, 403, 404, 405, 413, 484, 506 и Siemens MS40.0, MS40.1.");
        b.Check(file);
        return (b, file);
    }

    private void Check(byte[] f)
    {
        foreach (var (at, n) in _same)
            if (!f.AsSpan(at, n).SequenceEqual(Ref.AsSpan(at, n)))
                throw new InvalidOperationException($"Похоже на {Title}, но карты лежат по другим адресам или другого размера. Программа показала бы их неверно, поэтому файл не открыт.");
        foreach (var (name, at, n) in _axes)
        {
            int sum = 0;
            for (int i = 0; i < n; i++) { if (i > 0 && f[at + i - 1] == 0) sum = 999; sum += f[at + i]; }
            if (sum > 256) throw new InvalidOperationException($"В таблице «{name}» испорчена ось: точки идут не по порядку. Файл не открыт.");
        }
    }

    public static int Total(byte[] d, Sum s) { int v = 0; for (int i = s.A; i < s.B; i++) v += d[i]; return v & 0xFFFF; }
    public static int Stored(byte[] d, Sum s) => s.Hi ? d[s.At] << 8 | d[s.At + 1] : d[s.At] | d[s.At + 1] << 8;
    public byte[] Fix(byte[] d)
    {
        foreach (var s in Sums) { int v = Total(d, s); d[s.At] = (byte)(s.Hi ? v >> 8 : v); d[s.At + 1] = (byte)(s.Hi ? v : v >> 8); }
        return d;
    }
}
