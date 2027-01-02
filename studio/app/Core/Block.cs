using System.Text.Json;
using System.Text.Json.Nodes;

namespace MotronicApp;

/// <summary>One ECU program the app can open: where its calibration lives, how it is recognised and which bytes prove that every table is where the catalogue says.</summary>
public sealed class Block
{
    /// <summary>Seed: the place of the first word of a CRC-16 (MS41); 0: a plain sum of the bytes.</summary>
    /// <param name="Kind">'+' a plain sum of the bytes, 'c' the CRC-16 of Siemens, 'w' a 32-bit sum of the words, low byte first; Bosch ME7: 'm' such a sum with its complement after it, 'z' a CRC-32. An ME7 file names the places of both itself: first and last address right before the number.</param>
    /// <param name="Init">What the counting starts from.</param> <param name="Parts">The places counted one after another, when there is more than one.</param> <param name="Rel">ME7: the processor's address of the first byte of the file.</param>
    public sealed record Sum(int A, int B, int At, bool Hi, int Seed = 0, char Kind = '+', uint Init = 0, (int A, int B)[]? Parts = null, uint Rel = 0) { public int Width => Kind == 'o' ? 8 : Kind is 'w' or 'm' or 'z' or 'q' ? 4 : 2; public int Span => Kind == 'm' ? 8 : Width; }
    public static readonly Block[] All = Load();
    public static readonly Block M7951 = All.First(b => b.Id == "7951");

    public string Id { get; private init; } = "";
    public string Title { get; private init; } = "";
    public string Engine { get; private init; } = "";
    public string Code { get; private init; } = "";
    public string RefTitle { get; private init; } = "";
    /// <summary>False when the reference image has Full Online inside, so its program is not the factory one.</summary>
    public bool RefCode { get; private init; }
    public int Size { get; private init; }
    public int Start { get; private init; }
    public int End { get; private init; } // exclusive
    public Sum[] Sums { get; private init; } = Array.Empty<Sum>();
    public byte[] Ref { get; private init; } = Array.Empty<byte>();
    public byte[] Json { get; private init; } = Array.Empty<byte>(); // the whole entry for the window
    public (int Id, int Addr)[] Maps { get; private init; } = Array.Empty<(int, int)>();
    /// <summary>Full Online of the 80C196KB programs: frames 3C/C3, a RAM copy of the table pointers and a window for tables. Null for the 32 KB programs.</summary>
    public sealed record FrameProto(string Tele, int Ptr, int Last, int WinStart, int WinEnd, int Mode, (int A, int B, int Ram)[] Chunks) { public KnockCells? Knock { get; init; } public int Consts /* the end of the constants that the window can take, exclusive */ { get; init; } }
    public FrameProto? Proto { get; private init; }
    /// <summary>Files only: maps, edits, comparison, checksums. No bench, no diagnostics, no way to a real ECU.</summary>
    public bool FileOnly { get; private init; }
    /// <summary>Exact reference image only. No editing or bench claim.</summary>
    public bool ReferenceOnly { get; private init; }
    /// <summary>A verified calibration image, not an executable ECU program.</summary>
    public bool CalibrationOnly { get; private init; }
    private string _referenceSha = "";
    public bool MatchesCalibrationReference(byte[] f) => CalibrationOnly && f.Length == Size && _referenceSha.Split(' ', StringSplitOptions.RemoveEmptyEntries).Contains(Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(f)).ToLowerInvariant());
    /// <summary>Only checked table values may change; all other bytes form an immutable file fingerprint.</summary>
    public bool MapEditOnly { get; private init; }
    public (int At, int Len)[] EditRanges { get; private init; } = Array.Empty<(int, int)>();
    public bool CanEditRange(int addr, int length) => !ReferenceOnly && (!MapEditOnly || length > 0 && EditRanges.Any(r => addr >= r.At && (long)addr + length <= (long)r.At + r.Len));
    /// <summary>What the window goes by: the frame protocol, "file", or the 32 KB programs of M3.1.</summary>
    public string Family => Proto?.Tele ?? (FileOnly ? "file" : "m31");
    /// <summary>Motronic 1.3 and 1.7: what the bench has to know of the block (tools/worker12/m17.inc). By: another engine by the Bosch number of the file. Null: no bench.</summary>
    public sealed record M17Bench(string Engine, string Kind, int Meter, int Dead, (string Number, string Engine)[] By)
    {
        /// <summary>The number stands in the file written backwards.</summary>
        public string Of(byte[] file) => By.FirstOrDefault(x => System.Text.Encoding.Latin1.GetString(file).Contains(string.Concat(x.Number.Reverse()), StringComparison.Ordinal)).Engine ?? Engine;
    }
    public M17Bench? M17 { get; private init; }
    private bool _mass;
    /// <summary>Every table in the order of the catalogue: address and length in bytes.</summary>
    public (int At, int Len)[] Areas { get; private init; } = Array.Empty<(int, int)>();
    /// <summary>Read-only connection to a real ECU. The factory image of 0800 is missing, its Full Online files are the owner's.</summary>
    public string[] Marks => FileOnly ? Array.Empty<string>() : Proto == null ? new[] { Mark + "7", Mark + "6", Mark + "5", Mark + "4", Mark + "3" } : Id == "413_0800" ? new[] { "ZCAL413-S1" } : ZeroCal.Kits.Where(k => k.Block == Id).Select(k => k.Mark).Distinct().ToArray();
    /// <summary>The factory diagnostics of this block can be read on a car: the protocol was checked on its own code.</summary>
    public bool StockCar => Proto == null && Id is "7951" or "403" or "400" || Workshop.Fits(this);
    public int[] CarBauds => FileOnly || Ms41 ? Array.Empty<int>() : Proto == null ? new[] { 2400, 14400, 31250 } : Id == "413_0800" ? new[] { 2400, 10400, 18750, 31250 } : ZeroCal.Bauds(this); // MS41: its live maps are for the bench, there is no link to a car yet
    /// <summary>What the window offers for a real ECU: 0 the factory diagnostics, 187500 the fast mode of the factory program, the rest Full Online.</summary>
    public int[] CarWays => (StockCar ? new[] { 0 } : Array.Empty<int>()).Concat(FastLink.Fits(this) ? new[] { FastLink.LineBaud } : Array.Empty<int>()).Concat(CarBauds).ToArray();
    /// <summary>Directory of tables in the image: the word at DirAt + number is the address of the table.</summary>
    public int DirAt { get; private init; }
    public IEnumerable<(int At, int Len)> Fixed => _same;
    /// <summary>Where the five words stand that name the parts of the calibration; 0: this program has no such record or it was never studied.</summary>
    public int Record { get; private init; }
    /// <summary>Tables a dealer's update of BMW moved into the spare part of the chip; the ECU works from there. Empty on a plain chip.</summary>
    public int[] Moved { get; private init; } = Array.Empty<int>();
    /// <summary>Length of the calibration before that update: projects made before the app knew about updates have this one.</summary>
    public int PlainSize { get; private init; }
    private (int At, byte[] Bytes)[] _sign = Array.Empty<(int, byte[])>(), _shape = Array.Empty<(int, byte[])>(); // shape: lengths and addresses inside the calibration, for a block without a reference image
    private (int At, int Len)[] _program = Array.Empty<(int, int)>(); private string _programSha = "";
    /// <summary>The factory program byte for byte, told by its fingerprint: MS41 has no reference image here.</summary>
    /// <summary>The factory program of this block was at hand, so a file can be compared with it.</summary>
    public bool KnowsProgram => HasRef || _program.Length > 0;
    public bool Factory(byte[] f) => !CalibrationOnly && (_program.Length == 0 && !HasRef || (_program.Length == 0 ? f.AsSpan(0, Start).SequenceEqual(Ref.AsSpan(0, Start)) : Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(_program.SelectMany(p => f.Skip(p.At).Take(p.Len)).ToArray())).ToLowerInvariant() is var sha && _programSha.Split(' ').Contains(sha)));
    public bool HasRef => Ref.Length > 0;
    private (int At, int Len)[] _same = Array.Empty<(int, int)>();
    private (string Name, int At, int Len)[] _axes = Array.Empty<(string, int, int)>(); // step-coded axes
    /// <summary>The virtual ECU with an engine exists for these programs.</summary>
    public bool Bench => Full || Proto != null || M17 != null;
    /// <summary>And for these also AutoTune, the workshop functions and Full Online on the bench.</summary>
    public bool Full => Id is "7951" or "400" or "403";
    /// <summary>AutoTune works for these: every program with a bench, except Motronic 1.3 and 1.7. What can be tuned there is told by TuneSet.</summary>
    public bool Tunes => Full || Proto != null;
    /// <summary>The factory diagnostics of the program are understood: faults, readings, output tests.</summary>
    public bool Diag => Full || Ms41 || Workshop.Fits(this);
    /// <summary>Siemens: three processors, loads in milligrams of air a stroke.</summary>
    public bool Siemens => Proto is { Tele: "ms40" };
    /// <summary>Siemens MS41: one program of 256 KB, loads in milligrams of air a stroke, no protocol for a car here yet.</summary>
    public bool Ms41 => Proto is { Tele: "ms41" };
    /// <summary>A table of the catalogue by its number: where it begins in the calibration, how many columns, its scale and where the points of its last axis begin.</summary>
    public (int At, int Cols, double K, int Axis, double AxisK) Table(int id)
    {
        using var d = JsonDocument.Parse(Json); var m = d.RootElement.GetProperty("maps").EnumerateArray().First(x => x.GetProperty("id").GetInt32() == id); var a = m.GetProperty("axes").EnumerateArray().Last();
        return (m.GetProperty("addr").GetInt32() - Start, m.GetProperty("cols").GetInt32(), m.GetProperty("scale").GetProperty("k").GetDouble(), a.TryGetProperty("at", out var at) ? at.GetInt32() - Start : 0, a.TryGetProperty("k", out var k) ? k.GetDouble() : 1);
    }
    /// <summary>The calibration alone, as the tools for this ECU pass it: MS41 24 KB in the order in which the box sees it (14000-17FFF of the full file, then 10000-11FFF), MS42 32 KB, MS43 64 KB.</summary>
    public (int At, int Len)[] Part { get; private init; } = Array.Empty<(int, int)>();
    private (int At, byte[] Bytes) _partSign = (0, Array.Empty<byte>());
    public byte[] PartOf(byte[] full) => Part.SelectMany(p => full[p.At..(p.At + p.Len)]).ToArray();
    /// <summary>Exact standalone calibration references take priority over cached full images.</summary>
    public static bool IsStandaloneCalibration(byte[] f) => All.Any(x => x.CalibrationOnly && x.Known(f));
    public static byte[] ResolveCalibrationInput(byte[] f, Func<Block, byte[]?> full) => Parted(f) == null || IsStandaloneCalibration(f) ? f : Join(f, full);
    /// <summary>The block whose calibration alone this is, or null: a whole program or something else.</summary>
    public static Block? Parted(byte[] f) => All.Where(b => b.Part.Length > 0 && b.Part.Sum(p => p.Len) == f.Length && f.AsSpan(b._partSign.At, b._partSign.Bytes.Length).SequenceEqual(b._partSign.Bytes)).OrderByDescending(b => b._partSign.Bytes.Length).FirstOrDefault();
    /// <summary>The program is not in such a file, so it comes out of a full file of the same program that was opened before. The result has to pass every check a full file has.</summary>
    /// <param name="full">The remembered full file of a block, or null.</param>
    public static byte[] Join(byte[] part, Func<Block, byte[]?> full)
    {
        var k = Parted(part)!; int kb = part.Length / 1024, at = 0;
        if (full(k) is not { } f) throw new InvalidOperationException($"В этом файле только настройки {k.Title} ({kb} КБ), самой программы блока в нём нет. Один раз откройте полный файл {k.Title} на {k.Size / 1024} КБ, после этого файлы по {kb} КБ будут открываться сразу.");
        f = (byte[])f.Clone(); foreach (var p in k.Part) { part.AsSpan(at, p.Len).CopyTo(f.AsSpan(p.At)); at += p.Len; }
        return f;
    }
    /// <summary>Loads are a mass of air, the time of injection comes in microseconds.</summary>
    public bool Mass => Siemens || Ms41 || _mass;
    /// <summary>The air meter curve: 256 words, 4 to a kg/h on every Bosch block. Siemens keeps none in this file: another processor of the box hands the flow over ready-made. 0 = none.</summary>
    public int Meter => Mass || FileOnly ? 0 : Maps.First(m => m.Id == (Proto == null ? 100 : 1000)).Addr;
    /// <summary>End of the writable calibration copy in RAM, exclusive: the map directory follows. 0x5000 is the start on all three.</summary>
    public int RamEnd => _sign[0].At - 0x1A00;
    public string Mark => Id == "7951" ? "ZCAL-R" : $"Z{Id}-R";

    private static Block[] Load()
    {
        using var d = JsonDocument.Parse(Res.Bytes("blocks.json"));
        using var extra = JsonDocument.Parse(Res.Bytes("m17_277b_block.json"));
        using var m402 = JsonDocument.Parse(Res.Bytes("m31_402_blocks.json"));
        using var m13six = JsonDocument.Parse(Res.Bytes("m13_6c_profiles.json"));
        using var m1xarc = JsonDocument.Parse(Res.Bytes("m1x_archive_profiles.json"));
        using var m11six = JsonDocument.Parse(Res.Bytes("m11_6c_profiles.json"));
        using var m41ref = JsonDocument.Parse(Res.Bytes("ms41_0659_reference.json"));
        using var lg23ref = JsonDocument.Parse(Res.Bytes("ms45_lg23_reference.json"));
        var templates = d.RootElement.EnumerateArray().ToArray();
        var early277 = Early277(templates.Single(x => x.GetProperty("id").GetString() == "m17_276"));
        var part430064 = Standalone430064(templates.Single(x => x.GetProperty("id").GetString() == "ms43_430064"));
        var m44Cal16 = new[]
        {
            StandaloneM44(templates.Single(x => x.GetProperty("id").GetString() == "m52_34"),
                "08773f8b02de440e06a3cb911855eb1faa1350176bc847f40ca81119bec2bfb2"),
            StandaloneM44(templates.Single(x => x.GetProperty("id").GetString() == "m52_40"),
                "54dd5a1da947a9850155beadc05b864024f8ec84ef5eb63afa572766bef2a82b")
        };
        return templates.Select(x=>x.GetProperty("id").GetString()=="m17_276" ? Narrow276Label(x) : x).Append(early277).Append(part430064).Concat(m44Cal16).Concat(extra.RootElement.EnumerateArray()).Concat(m402.RootElement.EnumerateArray()).Concat(m13six.RootElement.EnumerateArray()).Concat(m41ref.RootElement.EnumerateArray()).Concat(lg23ref.RootElement.EnumerateArray()).Concat(m11six.RootElement.EnumerateArray()).Concat(m1xarc.RootElement.EnumerateArray()).SelectMany(Windows).Select(b =>
        {
            int I(JsonElement e, string k) => e.GetProperty(k).GetInt32();
            string S(string k) => b.GetProperty(k).GetString()!;
            var x = new Block
            {
                Id = S("id"), Title = S("title"), Engine = S("engine"), Code = S("code"), RefTitle = S("ref"), RefCode = b.GetProperty("refCode").GetBoolean(), Size = I(b, "size"), Start = I(b, "start"), End = I(b, "end"),
                Sums = b.GetProperty("sums").EnumerateArray().Select(s => new Sum(I(s, "a"), I(s, "b"), I(s, "at"), s.GetProperty("hi").GetBoolean(), s.TryGetProperty("seed", out var z) ? z.GetInt32() : 0, s.TryGetProperty("kind", out var q) ? q.GetString()![0] : '+', s.TryGetProperty("init", out var w) ? w.GetUInt32() : 0, s.TryGetProperty("parts", out var ps) ? ps.EnumerateArray().Select(p => (p[0].GetInt32(), p[1].GetInt32())).ToArray() : null, s.TryGetProperty("rel", out var rel) ? rel.GetUInt32() : 0)).ToArray(),
                Ref = Res.Has("block/" + S("id") + ".bin") ? Res.Bytes("block/" + S("id") + ".bin") : Array.Empty<byte>(), Json = System.Text.Encoding.UTF8.GetBytes(b.GetRawText()),
                Maps = b.GetProperty("maps").EnumerateArray().Select(m => (I(m, "id"), I(m, "addr"))).ToArray(),
                _shape = b.TryGetProperty("shape", out var shape) ? shape.EnumerateArray().Select(s => (I(s, "at"), Convert.FromHexString(s.GetProperty("hex").GetString()!))).ToArray() : Array.Empty<(int, byte[])>(),
                _program = b.TryGetProperty("program", out var pr) ? pr.GetProperty("parts").EnumerateArray().Select(p => (p[0].GetInt32(), p[1].GetInt32())).ToArray() : Array.Empty<(int, int)>(), _programSha = b.TryGetProperty("program", out pr) ? pr.GetProperty("sha").GetString()! : "",
                Areas = b.GetProperty("maps").EnumerateArray().Select(m => (I(m, "addr"), I(m, "rows") * I(m, "cols") * I(m, "bits") / 8)).ToArray(),
                _sign = b.GetProperty("sign").EnumerateArray().Select(s => (I(s, "at"), Convert.FromHexString(s.GetProperty("hex").GetString()!))).ToArray(),
                _same = b.GetProperty("same").EnumerateArray().Select(s => (s[0].GetInt32(), s[1].GetInt32())).ToArray(),
                Proto = Pr(b.GetProperty("proto")), FileOnly = b.GetProperty("proto").GetProperty("kind").GetString() == "file", ReferenceOnly = b.TryGetProperty("referenceOnly", out var ro) && ro.GetBoolean(), CalibrationOnly = b.TryGetProperty("calibrationOnly", out var co) && co.GetBoolean(), _referenceSha = b.TryGetProperty("referenceSha", out var rs) ? rs.GetString()! : "", MapEditOnly = b.TryGetProperty("mapEditOnly", out var me) && me.GetBoolean(),
                EditRanges = b.TryGetProperty("editRanges", out var er) ? er.EnumerateArray().Select(p => (p[0].GetInt32(), p[1].GetInt32())).ToArray() : Array.Empty<(int, int)>(), _mass = b.GetProperty("proto").TryGetProperty("mass", out _),
                M17 = b.TryGetProperty("bench17", out var b17) ? new M17Bench(b17.GetProperty("engine").GetString()!, b17.GetProperty("kind").GetString()!, I(b17, "meter"), I(b17, "dead"), b17.TryGetProperty("by", out var by) ? by.EnumerateObject().Select(p => (p.Name, p.Value.GetString()!)).ToArray() : Array.Empty<(string, string)>()) : null,
                Part = b.TryGetProperty("part", out var part) ? part.GetProperty("at").EnumerateArray().Select(p => (p[0].GetInt32(), p[1].GetInt32())).ToArray() : Array.Empty<(int, int)>(), _partSign = b.TryGetProperty("part", out part) ? (part.GetProperty("sign").GetInt32(), Convert.FromHexString(part.GetProperty("hex").GetString()!)) : (0, Array.Empty<byte>()), DirAt = I(b, "dir"), Record = I(b, "desc"), PlainSize = I(b, "end") - I(b, "start"),
                _axes = b.GetProperty("maps").EnumerateArray().SelectMany(m => m.GetProperty("axes").EnumerateArray().Where(a => a.TryGetProperty("at", out _) && !a.TryGetProperty("enc", out _))
                    .Select(a => (m.GetProperty("title").GetString()!, I(a, "at"), a.GetProperty("raw").GetArrayLength()))).ToArray()
            };
            return x;
        }).ToArray();
    }

    /// <summary>A part of the chip that tools pass alone (the 32 KB page of the settings of BMS46, begun at 8000 or 8010) is a block of its own, made from the full one: same tables, places counted from the beginning of the page.</summary>
    private static IEnumerable<JsonElement> Windows(JsonElement b)
    {
        yield return b; if (!b.TryGetProperty("windows", out var w)) yield break;
        foreach (var p in w.EnumerateArray())
        {
            int at = p[0].GetInt32(), len = p[1].GetInt32(); var o = JsonNode.Parse(b.GetRawText())!.AsObject();
            JsonArray In(string list, Func<JsonNode, (int A, int B)> span, string[] places) => new(o[list]!.AsArray().Where(x => span(x!) is var (a, z) && a >= at && z <= at + len).Select(x => { var y = JsonNode.Parse(x!.ToJsonString())!; foreach (var n in places) y[n] = (int)y[n]! - at; return y; }).ToArray());
            o["id"] = $"{b.GetProperty("id").GetString()}_{at:X4}"; o["title"] = b.GetProperty("title").GetString() + ", только настройки"; o["size"] = len; o["base"] = at; o["start"] = (int)o["start"]! - at; o["end"] = (int)o["end"]! - at; o.Remove("windows"); o.Remove("program");
            o["sign"] = In("sign", x => ((int)x["at"]!, (int)x["at"]!), new[] { "at" }); o["shape"] = In("shape", x => ((int)x["at"]!, (int)x["at"]!), new[] { "at" });
            var sums = In("sums", x => ((int)x["a"]!, (int)x["at"]! + 2), new[] { "a", "b", "at" }); foreach (var s in sums) foreach (var q in s!["parts"]!.AsArray()) { q![0] = (int)q[0]! - at; q[1] = (int)q[1]! - at; } foreach (var s in sums) if (s!["rel"] is { } first) s["rel"] = (uint)first + (uint)at; o["sums"] = sums;
            var maps = In("maps", x => ((int)x["addr"]!, (int)x["addr"]!), new[] { "addr" }); foreach (var m in maps) foreach (var a in m!["axes"]!.AsArray()) if (a!["at"] is { } v) a["at"] = (int)v - at; o["maps"] = maps;
            yield return JsonDocument.Parse(o.ToJsonString()).RootElement;
        }
    }

    private static FrameProto? Pr(JsonElement p)
    {
        if (p.GetProperty("kind").GetString() != "frame") return null;
        int V(string k) => p.TryGetProperty(k, out var v) ? v.GetInt32() : 0;
        var c = p.TryGetProperty("chunks", out var e) ? e.EnumerateArray().Select(x => (x[0].GetInt32(), x[1].GetInt32(), x[2].GetInt32())).ToArray() : Array.Empty<(int, int, int)>();
        return new FrameProto(p.GetProperty("tele").GetString()!, V("ptr"), V("last"), V("start"), V("end"), V("mode"), c) { Consts = V("consts"), Knock = p.TryGetProperty("knock", out var k) ? new KnockCells(k[0].GetInt32(), k[1].GetInt32(), k[2].GetInt32()) : null };
    }

    /// <summary>The halves differ only between the stored checksum and the end of its page: nothing there is a table or a constant.</summary>
    private static bool Leftovers(Block k, byte[] lo, byte[] hi)
    {
        int from = k.Sums.Max(s => Math.Max(s.B, s.At + 2)), to = 0x79A0;
        for (int i = 0; i < lo.Length; i++) if (lo[i] != hi[i] && (i < from || i >= to)) return false;
        return true;
    }

    private static JsonElement Narrow276Label(JsonElement prototype)
    {
        var o = JsonNode.Parse(prototype.GetRawText())!.AsObject();
        o["title"] = "Motronic 1.7.2, 0 261 203 276";
        o["code"] = "1267357914 и 7981";
        return JsonDocument.Parse(o.ToJsonString()).RootElement;
    }

    // Public archive candidate 277/SW7982: all 226 layout signatures match the
    // 276/277 catalogue. Only the exact named 32 KiB image is accepted; the
    // source is not independently OEM-certified. Its exact early M1.7.2
    // behavioral engine profile is qualified separately, not a late 277 identity.
    private static JsonElement Early277(JsonElement prototype)
    {
        var o = JsonNode.Parse(prototype.GetRawText())!.AsObject();
        o["id"] = "m17_277_7982";
        o["title"] = "Motronic 1.7.2, 0 261 203 277, 7982 (стенд, только чтение)";
        o["engine"] = "M43 B18";
        o["code"] = "1267357982";
        o["ref"] = "Архивный 7982, точный SHA, происхождение OEM не подтверждено";
        o["refCode"] = false;
        o["referenceOnly"] = true;
        o["program"] = JsonNode.Parse("{\"sha\":\"d13b0e7bcdae56a0f5c18e19eb80624a32958d0dd4d1de5ad80ea5acd634efd3\",\"parts\":[[0,32768]]}");
        o["proto"] = JsonNode.Parse("{\"kind\":\"file\",\"name\":\"Bosch Motronic 1.7.2\"}");
        // Retain the known early-family behavioral worker; use the B18 model
        // explicitly and keep the whole-image ReferenceOnly/Factory SHA gate.
        var bench = o["bench17"]!.AsObject();
        bench["engine"] = "m43b18";
        bench.Remove("by");
        int dead = (int)bench["dead"]!;
        o["cells"] = new JsonObject();
        o["same"] = new JsonArray(); // exact full-image SHA and 226 explicit shape checks; no embedded reference required
        // The cal-window shape is known, but physical units for this image
        // have not been independently measured. Expose only ordinary engine maps.
        var groups = new HashSet<string>(StringComparer.Ordinal) { "Зажигание", "Холостой ход", "Топливо", "Датчики детонации", "Датчики и нагрузка", "Разгон", "Сброс газа", "Лямбда-зонд" };
        var maps = new JsonArray();
        foreach(var m in o["maps"]!.AsArray())
        {
            if(!groups.Contains((string)m!["group"]!) && (int)m["addr"]! != dead) continue;
            var copy = JsonNode.Parse(m.ToJsonString())!.AsObject();
            copy["scale"] = null;
            foreach(var axis in copy["axes"]!.AsArray()) { axis!["k"]=1; axis["b"]=0; axis["dec"]=0; axis["t"]="RAW"; }
            copy["proof"] = "none";
            copy["note"] = "Точное совпадение расположения; шкала независимо не подтверждена. Только просмотр RAW.";
            maps.Add(copy);
        }
        o["maps"] = maps;
        return JsonDocument.Parse(o.ToJsonString()).RootElement;
    }

    // Exact archive calibration windows of MS43 SW430064: all 594 structural records and both
    // calibration sums agree. No full 512 KiB ECU program for this SW was qualified.
    // Keep the same maps, translate offsets into the 64 KiB file and never infer program bytes.
    private static JsonElement Standalone430064(JsonElement prototype)
    {
        const int at = 0x70000;
        var o = JsonNode.Parse(prototype.GetRawText())!.AsObject();
        o["id"] = "ms43_430064_cal64";
        o["title"] = "Siemens MS43, 430064 — только калибровки 64 КБ (чтение)";
        o["size"] = 65536;
        o["base"] = at;
        o["start"] = (int)o["start"]! - at;
        o["end"] = (int)o["end"]! - at;
        o["referenceOnly"] = true;
        o["calibrationOnly"] = true;
        o["referenceSha"] = "fe0c55e36d3bea3547df84a6c6346384ffa532aa70abfb5be0daf15fdacf5541 1809b75c5d580e0397b66c383c7a63900e76c4ee0f05586af2ff8a7f5a3fc6fd 415a26a18cd7e18bb7fdaff4176681aa982aab3bf5e57ef75bc3badbebc70102";
        o["ref"] = "Точный архивный файл калибровок; заводское происхождение не доказано";
        o["caution"] = "64 КБ калибровок, не полная прошивка 512 КБ. Проверены лишь две суммы настроек; исполняемого кода нет, запись и стенд недоступны.";
        o.Remove("part"); o.Remove("program");
        void Rel(JsonNode n, string key) => n[key] = (int)n[key]! - at;
        foreach (var k in new[] { "sign", "shape" }) foreach (var n in o[k]!.AsArray()) Rel(n!, "at");
        foreach (var sum in o["sums"]!.AsArray())
        {
            foreach (var k in new[] { "a", "b", "at" }) Rel(sum!, k);
            foreach (var part in sum!["parts"]!.AsArray()) { part![0] = (int)part[0]! - at; part[1] = (int)part[1]! - at; }
        }
        foreach (var map in o["maps"]!.AsArray())
        {
            Rel(map!, "addr");
            foreach (var axis in map!["axes"]!.AsArray()) if (axis!["at"] != null) Rel(axis, "at");
        }
        return JsonDocument.Parse(o.ToJsonString()).RootElement;
    }

    // Actual published standalone 16 KiB M44 calibration reads, each byte-identical
    // to the calibration window of its independent fullread. Never join/cache full
    // code, or accept another file by mere signature. See BMS_M44_CAL16_RU.md.
    private static JsonElement StandaloneM44(JsonElement prototype, string sha)
    {
        const int at=0x8000, size=0x4000;
        var o=JsonNode.Parse(prototype.GetRawText())!.AsObject();
        string id=(string)o["id"]!;
        if ((int)o["start"]! != at || (int)o["end"]! != at+size)
            throw new InvalidOperationException("M44 calibration window changed.");
        o["id"]=id+"_cal16";o["title"]=(string)o["title"]!+" — калибровки 16 КБ (чтение)";
        o["size"]=size;o["base"]=at;o["start"]=0;o["end"]=size;
        o["referenceOnly"]=true;o["calibrationOnly"]=true;o["referenceSha"]=sha;
        o["ref"]="Точное публичное чтение калибровок; заводское происхождение не доказано";
        o["caution"]="16 КБ калибровок, не полная прошивка 128 КБ. Обе суммы настроек проверены; исполняемого кода нет, запись и стенд недоступны.";
        o.Remove("part");o.Remove("program");o.Remove("windows");
        void Rel(JsonNode n,string key,int width)
        {
            int local=(int)n[key]!-at;
            if(local<0||width<0||(long)local+width>size)throw new InvalidOperationException("M44 descriptor outside calibration window.");
            n[key]=local;
        }
        foreach(var k in new[]{"sign","shape"})
            foreach(var n in o[k]!.AsArray()) Rel(n!,"at",((string)n!["hex"]!).Length/2);
        foreach(var sum in o["sums"]!.AsArray())
        {
            Rel(sum!,"a",0);Rel(sum!,"b",0);Rel(sum!,"at",2);
        }
        foreach(var m in o["maps"]!.AsArray())
        {
            Rel(m!,"addr",(int)m!["rows"]!*(int)m["cols"]!*(int)m["bits"]!/8);
            foreach(var a in m["axes"]!.AsArray())
                if(a!["at"]!=null) Rel(a,"at",a["raw"]!.AsArray().Count);
        }
        return JsonDocument.Parse(o.ToJsonString()).RootElement;
    }

    // Header data, not proof of originality or of runtime capability.
    internal static (string Hw, string Sw, string Bmw)? M17Header(byte[] f)
    {
        if(f.Length is not (32768 or 65536)) return null;
        // The three archive M1.7.3 images carry the same reversed identity
        // fields at FF02, independently of the earlier 32 KiB M1.7.2 layout.
        int at=f.Length==65536?0xFF02:0x1F02;
        string Read(int a,int n) => new(f.AsSpan(a,n).ToArray().Reverse().Select(b => (char)b).ToArray());
        string hw=Read(at,10), sw=Read(at+10,10), bmw=Read(at+20,7);
        bool knownHw=f.Length==65536?hw is "0261203660" or "0261203661":hw is "0261203276" or "0261203277";
        if(!knownHw || !sw.StartsWith("126735",StringComparison.Ordinal)
            || !sw.All(c=>c>='0' && c<='9')) return null;
        return (hw,sw,bmw.All(c=>c>='0' && c<='9')?bmw:"");
    }

    private bool Known(byte[] f) => f.Length == Size && _sign.All(s => f.AsSpan(s.At, s.Bytes.Length).SequenceEqual(s.Bytes)) && (!(ReferenceOnly || MapEditOnly) || (CalibrationOnly ? MatchesCalibrationReference(f) : KnowsProgram && Factory(f)));

    // A legacy signature may also match a different HW/SW (for example
    // 174/5575). Exact archive reference identities must be resolved before
    // the more general layouts and must never fall through on a bad SHA.
    // Scope this gate to the new archive profiles; all previous detection
    // ordering and the BMS46 window check remain unchanged.
    private static Block? Recognize(byte[] file)
    {
        if (file.Length == 65536 && file.AsSpan(0x42, 10).SequenceEqual("430064.DAT"u8))
        {
            var calibration = All.Single(x => x.Id == "ms43_430064_cal64");
            if (!calibration.Known(file)) throw new InvalidOperationException("430064: точный архивный файл калибровок не подтверждён. Откройте в RAW или предоставьте полный файл 512 КБ.");
            return calibration;
        }
        // Exact early 277 has its own read-only behavioral profile; never use generic 276 identity.
        // Even a modified file with a known 277 header may not escape through
        // the broader m17_276 signature. RAW inspection remains available.
        if(M17Header(file) is {} m17 && m17.Hw == "0261203277")
        {
            string? id = m17.Sw switch { "1267357982" => "m17_277_7982", "1267358592" => "m17_277b", _ => null };
            var exact277 = id == null ? null : All.SingleOrDefault(x => x.Id == id && x.ReferenceOnly && x.Known(file));
            if(exact277 == null) throw new InvalidOperationException($"277 / {m17.Sw}: точный справочный образ не подтверждён. Откройте в RAW; стенд недоступен.");
            return exact277;
        }

        var candidates = All.Where(x => x.Id.StartsWith("m1x_arc_", StringComparison.Ordinal) && file.Length == x.Size &&
            x._sign.Any(s => s.At == 0x1F02 && s.Bytes.Length >= 20 &&
                file.AsSpan(s.At, 20).SequenceEqual(s.Bytes.AsSpan(0, 20)))).ToArray();
        if (candidates.Length == 0) return All.FirstOrDefault(x => x.Known(file));
        var exact = candidates.Where(x => x.ReferenceOnly && x.Known(file)).ToArray();
        if (exact.Length != 1)
            throw new InvalidOperationException("Архивный идентификатор известен, но точное побайтовое совпадение не установлено. Файл не открыт.");
        return exact[0];
    }

    /// <summary>Recognise the program and refuse a file whose tables are not where the catalogue expects them.</summary>
    public static (Block Block, byte[] File) Detect(byte[] file)
    {
        var b = Recognize(file);
        if (b == null && file.Length == 65536)
        {
            var lo = file[..32768]; var hi = file[32768..];
            // 27C512 with a 32 KB program: the ECU sees one half. Both halves equal, or the unused half is blank.
            // Leftovers past the last byte any checksum covers (a tuner's stray bytes there) are not a second firmware.
            bool same = lo.AsSpan().SequenceEqual(hi) || All.FirstOrDefault(x => x.Known(lo) && x.Known(hi)) is { Sums.Length: > 0 } k && Leftovers(k, lo, hi);
            var half = same || hi.All(v => v == 0xFF) ? lo : lo.All(v => v == 0xFF) ? hi : null;
            if (half == null && All.Any(x => x.Known(lo) || x.Known(hi)))
                throw new InvalidOperationException("В файле 64 КБ две разные прошивки. Откройте нужную половину отдельным файлом 32 КБ.");
            if (half != null) { file = half; b = Recognize(half); }
        }
        if (b == null && file.Length % 2 == 0)
        {
            var turned = new byte[file.Length]; for (int i = 0; i < file.Length; i++) turned[i] = file[i ^ 1];
            if (All.FirstOrDefault(x => x.Known(turned)) is { } t) throw new InvalidOperationException($"Это {t.Title}, но в файле переставлены соседние байты: так сохраняют некоторые программаторы. Включите в программаторе перестановку байтов (byte swap) и сохраните файл заново.");
        }
        if (b == null && !All.Any(x => x.Size == file.Length)) throw new InvalidOperationException("Нужен файл прошивки 32, 64, 128, 256 или 512 КБ, для Siemens MS45 1 МБ. Настройки отдельно: точные M44 16 КБ, MS41 24 КБ, MS42 32 КБ, MS43 и ME7.2 64 КБ, MS45 116 КБ.");
        if (b == null) throw new InvalidOperationException($"Эту прошивку программа пока не знает.{Named(file)} Из блоков на {(file.Length == 1048576 ? "1 МБ" : file.Length / 1024 + " КБ")} поддерживаются: {string.Join("; ", All.Where(x => x.Size == file.Length).Select(x => x.Title).Distinct())}. В других программах карты лежат по другим адресам.");
        // BMS46 may repeat the calibration identifier: a real 0x8010
        // Galletto window can match both the 0x8000 and 0x8010 signatures.
        // Only resolve that specific ambiguity by every declared shape and
        // the native calibration sum. Never fall back to a different family,
        // invent a relocated layout, or accept ambiguous/bad-sum windows.
        if (file.Length == 32768 && b.Id.StartsWith("bms46_", StringComparison.Ordinal))
        {
            var windows = All.Where(x => x.Size == file.Length && x.Id.StartsWith("bms46_", StringComparison.Ordinal) && x.Known(file)).ToArray();
            if (windows.Length > 1)
            {
                var confirmed = windows.Where(x => x._shape.Length > 0 && x._shape.All(s => s.At >= 0 && (long)s.At + s.Bytes.Length <= file.Length && file.AsSpan(s.At, s.Bytes.Length).SequenceEqual(s.Bytes))
                    && x.Sums.Length > 0 && x.Sums.All(sum => Total(file, sum) == Stored(file, sum))).ToArray();
                if (confirmed.Length != 1) throw new InvalidOperationException("Похоже на BMS46, но окно 8000/8010 неоднозначно или не прошло проверку формы и контрольной суммы; файл не открыт.");
                b = confirmed[0];
            }
        }
        b = b.Current(file); b.Check(file);
        return (b, file);
    }

    /// <summary>The number an MS42 or MS43 carries at the beginning of its calibration.</summary>
    private static string? Program4x(byte[] f) => new[] { 0x70042, 0x48042 }.Select(a => System.Text.Encoding.Latin1.GetString(f, a, 10)).FirstOrDefault(t => System.Text.RegularExpressions.Regex.IsMatch(t, @"^[0-9A-Z]{6}\.DAT$"))?[..6];

    /// <summary>What the file says about itself: the number of an MS42 or MS43 program, or Bosch part and program numbers.</summary>
    private static string Named(byte[] f)
    {
        if (f.Length == 524288 && Program4x(f) is { } p) return $" В файле программа {p}.";
        var t = System.Text.Encoding.Latin1.GetString(f);
        var hw = System.Text.RegularExpressions.Regex.Match(t, @"(?<!\d)0261[02]\d{5}(?!\d)"); var sw = System.Text.RegularExpressions.Regex.Match(t, @"(?<!\d)(1267|1037)\d{6}(?!\d)");
        return hw.Success || sw.Success ? $" В файле стоит номер {string.Join(", программа ", new[] { hw, sw }.Where(m => m.Success).Select(m => m.Value))}." : "";
    }

    private static readonly Dictionary<string, Block> Updated = new();
    /// <summary>
    /// A dealer could add an update of BMW to the chip through the diagnostic plug: new constants, new copies of some tables, a new list of tables and a new record of these places,
    /// all written into blank bytes. The program looks for the lowest record that has a blank line of 16 bytes under it, and works only from what it names. The old tables stay in the
    /// file, but nobody reads them. Here the block gets the addresses the ECU really uses.
    /// </summary>
    private Block Current(byte[] f)
    {
        if (Record == 0) return this;
        int at = Record; for (int i = 0; i < 9 && f.Skip(at - 16).Take(16).Any(b => b != 0xFF); i++) at -= 16;
        if (at == Record) return this;
        int[] Words(byte[] d, int a) => Enumerable.Range(0, 5).Select(i => d[a + 2 * i] << 8 | d[a + 2 * i + 1]).ToArray();
        int L(byte[] d, int a) => d[a] | d[a + 1] << 8;
        int[] was = Words(f, Record), now = Words(f, at); string key = Id + string.Join(",", now) + Convert.ToHexString(f, now[3], Math.Min(400, f.Length - now[3]));
        lock (Updated)
        {
            if (Updated.TryGetValue(key, out var known)) return known;
            int count = Enumerable.Range(1, 200).TakeWhile(i => L(Ref, DirAt + 2 * i) is var x && x > was[2] && x < DirAt).Count();
            if (was[0] != Start || was[3] != DirAt || now[4] <= was[4] || now[4] > at || now[3] <= was[4] || now[3] + 2 * count > now[4] || now[0] < Start || now[1] < Start || now[2] < Start)
                throw new InvalidOperationException("В чипе есть запись заводского обновления, но она испорчена: непонятно, с какими картами работает ЭБУ. Файл не открыт.");
            var t = Enumerable.Range(1, count).Select(i => (Old: L(Ref, DirAt + 2 * i), New: L(f, now[3] + 2 * i))).OrderBy(x => x.Old).ToArray();
            if (t.Any(x => x.New < Start || x.New >= now[4])) throw new InvalidOperationException("В записи заводского обновления неверный адрес таблицы. Файл не открыт.");
            // constants, the block after them, the air meter curve and every table move as a whole
            int To(int a) => a >= t[0].Old ? a - t.Last(x => x.Old <= a).Old + t.Last(x => x.Old <= a).New : a >= was[2] ? a - was[2] + now[2] : a >= was[1] ? a - was[1] + now[1] : a - was[0] + now[0];
            var r = (byte[])Ref.Clone();
            for (int a = Start; a < DirAt; a++) r[To(a)] = Ref[a];
            f.AsSpan(now[3], now[4] - 2 - now[3]).CopyTo(r.AsSpan(now[3])); f.AsSpan(at, Record - at).CopyTo(r.AsSpan(at));
            var sums = Sums.Append(new Sum(Start, now[4] - 2, now[4] - 2, Sums[0].Hi)).ToArray();
            var j = JsonNode.Parse(Json)!.AsObject();
            foreach (var m in j["maps"]!.AsArray())
            {
                foreach (var a in m!["axes"]!.AsArray()) if (a!["at"] is { } p) a["at"] = To((int)p);
                m["addr"] = To((int)m["addr"]!);
            }
            var maps = j["maps"]!.AsArray().Select(m => ((int)m!["id"]!, (int)m["addr"]!)).ToArray();
            var moved = maps.Zip(Maps).Where(x => x.First.Item1 < 1000 && x.First.Item2 != x.Second.Addr).Select(x => x.First.Item1).ToArray();
            j["end"] = now[4] - 2; j["dir"] = now[3]; j["moved"] = JsonSerializer.SerializeToNode(moved); j["sums"] = JsonSerializer.SerializeToNode(sums.Select(s => new { a = s.A, b = s.B, at = s.At, hi = s.Hi }));
            return Updated[key] = new Block
            {
                Id = Id, Title = Title, Engine = Engine, Code = Code, RefTitle = RefTitle, RefCode = RefCode, Size = Size, Start = Start, End = now[4] - 2, Sums = sums, Ref = r, Proto = Proto, DirAt = now[3], Record = Record,
                Moved = moved, PlainSize = PlainSize, Maps = maps, Json = System.Text.Encoding.UTF8.GetBytes(j.ToJsonString()), _sign = _sign,
                _same = _same.Where(s => s.At != DirAt).Select(s => (To(s.At), s.Len)).ToArray(), _axes = _axes.Select(a => (a.Name, To(a.At), a.Len)).ToArray()
            };
        }
    }

    /// <summary>The calibration of another file laid out as in <paramref name="to"/>: one of the two chips may carry an update, the tables are the same.</summary>
    public byte[] As(Block to, byte[] f)
    {
        if (this == to) return f[Start..End];
        using var d = JsonDocument.Parse(Json); using var e = JsonDocument.Parse(to.Json); var o = (byte[])to.Ref.Clone();
        foreach (var (a, b) in d.RootElement.GetProperty("maps").EnumerateArray().Zip(e.RootElement.GetProperty("maps").EnumerateArray()))
        {
            int I(JsonElement x, string k) => x.GetProperty(k).GetInt32();
            Array.Copy(f, I(a, "addr"), o, I(b, "addr"), I(a, "rows") * I(a, "cols") * I(a, "bits") / 8);
            foreach (var (p, q) in a.GetProperty("axes").EnumerateArray().Zip(b.GetProperty("axes").EnumerateArray()))
                if (p.TryGetProperty("at", out var from)) Array.Copy(f, from.GetInt32() - 2, o, q.GetProperty("at").GetInt32() - 2, p.GetProperty("raw").GetArrayLength() + 2);
        }
        return o[to.Start..to.End];
    }

    private void Check(byte[] f)
    {
        // Existing standalone MS43/M44 have exactly two sums; the independently
        // verified MS41/0659 segmented read contains the complete 15-record calibration chain.
        if (CalibrationOnly && (Sums.Length != (Id == "ms41_1429373_0659_cal24" ? 15 : 2) || Sums.Any(s => Total(f,s) != Stored(f,s)))) throw new InvalidOperationException("Контрольные суммы отдельного файла калибровок не совпадают.");
        if (MapEditOnly && Sums.Any(s => Total(f,s) != Stored(f,s))) throw new InvalidOperationException("Контрольная сумма 402 не совпадает. Неизвестная или повреждённая прошивка.");
        foreach (var (at, bytes) in _shape)
            if (!f.AsSpan(at, bytes.Length).SequenceEqual(bytes)) throw new InvalidOperationException($"Похоже на {Title}, но карты лежат по другим адресам или другого размера. Программа показала бы их неверно, поэтому файл не открыт.");
        foreach (var (at, n) in _same)
            if (!f.AsSpan(at, n).SequenceEqual(Ref.AsSpan(at, n)))
                throw new InvalidOperationException($"Похоже на {Title}, но карты лежат по другим адресам или другого размера. Программа показала бы их неверно, поэтому файл не открыт.");
        // the complement keeps a sum true that lies inside the bytes it counts
        if (Sums.Any(s => s.Kind is 'm' or 'z' && Own(f, s) == null || s.Kind == 'm' && BitConverter.ToUInt32(f, s.At) != ~BitConverter.ToUInt32(f, s.At + 4)))
            throw new InvalidOperationException($"Похоже на {Title}, но записи контрольных сумм в файле испорчены, и пересчитать их нельзя. Файл не открыт.");
        foreach (var (name, at, n) in _axes)
        {
            int sum = 0;
            for (int i = 0; i < n; i++) { if (i > 0 && f[at + i - 1] == 0) sum = 999; sum += f[at + i]; }
            if (sum > 256) throw new InvalidOperationException($"В таблице «{name}» испорчена ось: точки идут не по порядку. Файл не открыт.");
        }
    }

    private static readonly uint[] Crc = Enumerable.Range(0, 256).Select(i => { uint v = (uint)i; for (int k = 0; k < 8; k++) v = (v & 1) != 0 ? v >> 1 ^ 0xA001 : v >> 1; return v; }).ToArray();
    // CRC-16/XMODEM (poly 0x1021, init 0, not reflected, MSB first): the Bosch M5.2 (87C196KN) EPROM CRCs.
    private static readonly uint[] CrcX = Enumerable.Range(0, 256).Select(i => { uint v = (uint)i << 8; for (int k = 0; k < 8; k++) v = (v & 0x8000) != 0 ? v << 1 ^ 0x1021 : v << 1; return v & 0xFFFF; }).ToArray();
    // Siemens MS45, the high byte first: CRC-32/MPEG-2 over the settings, and a 64-bit sum of 32-bit words over the part that guards the throttle.
    private static readonly uint[] CrcQ = Enumerable.Range(0, 256).Select(i => { uint v = (uint)i << 24; for (int k = 0; k < 8; k++) v = (v & 0x80000000) != 0 ? v << 1 ^ 0x04C11DB7 : v << 1; return v; }).ToArray();
    private static readonly uint[] Crc32 = Enumerable.Range(0, 256).Select(i => { uint v = (uint)i; for (int k = 0; k < 8; k++) v = (v & 1) != 0 ? v >> 1 ^ 0xEDB88320 : v >> 1; return v; }).ToArray();
    /// <summary>The places an ME7 file counts, by its own record in front of the number; null when the record makes no sense.</summary>
    private static (int A, int B)? Own(byte[] d, Sum s)
    {
        long a = BitConverter.ToUInt32(d, s.At - 8) - (long)s.Rel, b = BitConverter.ToUInt32(d, s.At - 4) - (long)s.Rel + 1;
        return a >= 0 && b > a && b <= d.Length && (b - a) % 2 == 0 ? ((int)a, (int)b) : null;
    }
    public static ulong Total(byte[] d, Sum s)
    {
        if (s.Kind == 'o') { ulong t = 0x0123456789ABCDEF; for (int i = s.A; i < s.B; i += 4) t += (uint)(d[i] << 24 | d[i + 1] << 16 | d[i + 2] << 8 | d[i + 3]); return t; }
        if (s.Kind == 'q') { uint q = uint.MaxValue; for (int i = s.A; i < s.B; i++) q = q << 8 ^ CrcQ[q >> 24 ^ d[i]]; return q; }
        if (s.Kind is 'm' or 'z')
        {
            if (Own(d, s) is not { } own) return (uint)~Stored(d, s); uint n = s.Kind == 'z' ? uint.MaxValue : 0;
            if (s.Kind == 'z') for (int i = own.A; i < own.B; i++) n = n >> 8 ^ Crc32[(n ^ d[i]) & 255]; else for (int i = own.A; i < own.B; i += 2) n += (uint)(d[i] | d[i + 1] << 8);
            return s.Kind == 'z' ? ~n : n;
        }
        uint v = s.Seed > 0 ? (uint)(d[s.Seed] << 8 | d[s.Seed + 1]) : s.Init; bool crc = s.Seed > 0 || s.Kind == 'c';
        foreach (var (a, b) in s.Parts ?? new[] { (s.A, s.B) })
            if (s.Kind == 'x') for (int i = a; i < b; i++) v = (v << 8 ^ CrcX[(v >> 8 ^ d[i]) & 255]) & 0xFFFF;
            else if (crc) for (int i = a; i < b; i++) v = v >> 8 ^ Crc[(v ^ d[i]) & 255];
            else if (s.Kind == 'w') for (int i = a; i < b; i += 2) v += (uint)(d[i] | d[i + 1] << 8);
            else for (int i = a; i < b; i++) v += d[i];
        return s.Kind == 'w' ? v : v & 0xFFFF;
    }
    public static ulong Stored(byte[] d, Sum s) { ulong v = 0; for (int i = 0; i < s.Width; i++) v |= (ulong)d[s.At + (s.Hi ? s.Width - 1 - i : i)] << 8 * i; return v; }
    /// <summary>In the order of the list: a sum that lies inside another one comes first.</summary>
    public byte[] Fix(byte[] d)
    {
        foreach (var s in Sums) { ulong v = Total(d, s); for (int i = 0; i < s.Width; i++) d[s.At + (s.Hi ? s.Width - 1 - i : i)] = (byte)(v >> 8 * i); if (s.Kind == 'm') for (int i = 0; i < 4; i++) d[s.At + 4 + i] = (byte)~d[s.At + i]; }
        return d;
    }
}
