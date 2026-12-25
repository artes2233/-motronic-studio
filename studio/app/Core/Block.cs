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
    public (int Id, int Addr)[] Maps { get; private init; } = Array.Empty<(int, int)>();
    /// <summary>Zero Cal of the 80C196KB programs: frames 3C/C3, a RAM copy of the table pointers and a window for tables. Null for the 32 KB programs.</summary>
    public sealed record FrameProto(string Tele, int Ptr, int Last, int WinStart, int WinEnd, int Mode, (int A, int B, int Ram)[] Chunks);
    public FrameProto? Proto { get; private init; }
    /// <summary>Read-only connection to a real ECU. The factory image of 0800 is missing, its Zero Cal files are the owner's.</summary>
    public string[] Marks => Proto == null ? new[] { Mark + "4", Mark + "3" } : Id == "413_0800" ? new[] { "ZCAL413-S1" } : ZeroCal.Kits.Where(k => k.Block == Id).Select(k => k.Mark).Distinct().ToArray();
    /// <summary>The factory diagnostics of this block can be read on a car: the protocol was checked on its own code.</summary>
    public bool StockCar => Proto == null && Id is "7951" or "403" or "400";
    public int[] CarBauds => Proto == null ? new[] { 2400, 14400, 31250 } : Id == "413_0800" ? new[] { 2400, 10400, 18750, 31250 } : ZeroCal.Bauds(this);
    /// <summary>Directory of tables in the image: the word at DirAt + number is the address of the table.</summary>
    public int DirAt { get; private init; }
    public IEnumerable<(int At, int Len)> Fixed => _same;
    private (int At, byte[] Bytes)[] _sign = Array.Empty<(int, byte[])>();
    private (int At, int Len)[] _same = Array.Empty<(int, int)>();
    private (string Name, int At, int Len)[] _axes = Array.Empty<(string, int, int)>(); // step-coded axes
    /// <summary>The virtual ECU with an engine exists for these programs.</summary>
    public bool Bench => Full || Proto != null;
    /// <summary>And for these also AutoTune, the workshop functions and Zero Cal on the bench.</summary>
    public bool Full => Id is "7951" or "400" or "403";
    /// <summary>Siemens: three processors, loads in milligrams of air a stroke.</summary>
    public bool Siemens => Proto is { Tele: "ms40" };
    /// <summary>The air meter curve: 256 words, 4 to a kg/h on every Bosch block. Siemens keeps none in this file: another processor of the box hands the flow over ready-made. 0 = none.</summary>
    public int Meter => Siemens ? 0 : Maps.First(m => m.Id == (Proto == null ? 100 : 1000)).Addr;
    /// <summary>End of the writable calibration copy in RAM, exclusive: the map directory follows. 0x5000 is the start on all three.</summary>
    public int RamEnd => _sign[0].At - 0x1A00;
    public string Mark => Id == "7951" ? "ZCAL-R" : $"Z{Id}-R";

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
                Maps = b.GetProperty("maps").EnumerateArray().Select(m => (I(m, "id"), I(m, "addr"))).ToArray(),
                _sign = b.GetProperty("sign").EnumerateArray().Select(s => (I(s, "at"), Convert.FromHexString(s.GetProperty("hex").GetString()!))).ToArray(),
                _same = b.GetProperty("same").EnumerateArray().Select(s => (s[0].GetInt32(), s[1].GetInt32())).ToArray(),
                Proto = Pr(b.GetProperty("proto")), DirAt = I(b, "dir"),
                _axes = b.GetProperty("maps").EnumerateArray().SelectMany(m => m.GetProperty("axes").EnumerateArray().Where(a => a.TryGetProperty("at", out _) && !a.TryGetProperty("enc", out _))
                    .Select(a => (m.GetProperty("title").GetString()!, I(a, "at"), a.GetProperty("raw").GetArrayLength()))).ToArray()
            };
            return x;
        }).ToArray();
    }

    private static FrameProto? Pr(JsonElement p)
    {
        if (p.GetProperty("kind").GetString() != "frame") return null;
        int V(string k) => p.TryGetProperty(k, out var v) ? v.GetInt32() : 0;
        var c = p.TryGetProperty("chunks", out var e) ? e.EnumerateArray().Select(x => (x[0].GetInt32(), x[1].GetInt32(), x[2].GetInt32())).ToArray() : Array.Empty<(int, int, int)>();
        return new FrameProto(p.GetProperty("tele").GetString()!, V("ptr"), V("last"), V("start"), V("end"), V("mode"), c);
    }

    /// <summary>The halves differ only between the stored checksum and the end of its page: nothing there is a table or a constant.</summary>
    private static bool Leftovers(Block k, byte[] lo, byte[] hi)
    {
        int from = k.Sums.Max(s => Math.Max(s.B, s.At + 2)), to = 0x79A0;
        for (int i = 0; i < lo.Length; i++) if (lo[i] != hi[i] && (i < from || i >= to)) return false;
        return true;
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
            // Leftovers past the last byte any checksum covers (a tuner's stray bytes there) are not a second firmware.
            bool same = lo.AsSpan().SequenceEqual(hi) || All.FirstOrDefault(x => x.Known(lo) && x.Known(hi)) is { Sums.Length: > 0 } k && Leftovers(k, lo, hi);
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
