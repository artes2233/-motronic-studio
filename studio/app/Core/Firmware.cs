using System.Security.Cryptography;

namespace MotronicApp;

/// <summary>The opened image: calibration window, checksums, undo history. Not thread-safe; Session locks it.</summary>
public sealed class Firmware
{
    /// <summary>Calibration of 7951, for the parts of the app that know only this program: bench, AutoTune, car.</summary>
    public const int CalStart = 0x6A00, CalEnd = 0x799C; // end exclusive, checksum follows
    public static readonly byte[] Stock = Res.Bytes("block/7951.bin");

    public sealed record Edit(int Addr, byte[] Before, byte[] After);

    private byte[] _data = (byte[])Stock.Clone();
    // Generation changes even when a project is reopened with identical bytes and revision.
    internal long OpenGeneration { get; private set; }
    private byte[] _original = (byte[])Stock.Clone();
    private byte[]? _fileCatalog;
    internal byte[] Catalog => _fileCatalog ?? Block.Json;
    internal string? CatalogVariant => _fileCatalog == null ? null : Bms46Q28gCatalog.Variant;
    private readonly Stack<Edit[]> _undo = new(), _redo = new(); // one step may touch several tables
    private object? _merge;

    public Block Block { get; private set; } = Block.M7951;
    public string Name { get; private set; } = "Сток 7951";
    public int Revision { get; private set; }
    public bool CanUndo => _undo.Count > 0;
    public bool CanRedo => _redo.Count > 0;
    public bool CodeIsStock { get; private set; } = true;

    public byte[] Cal() => _data[Block.Start..Block.End];
    public byte[] OriginalCal() => _original[Block.Start..Block.End];
    public byte At(int addr) => _data[addr];
    /// <summary>What «compare with the sample» compares with. A block without a sample in the app has only its own file.</summary>
    public byte[] RefCal() => Block.HasRef ? Block.Ref[Block.Start..Block.End] : OriginalCal();

    public void CheckRange(int addr, int length)
    {
        if (length < 1 || length > 2048 || addr < Block.Start || addr + length > Block.End)
            throw new InvalidOperationException("Адрес вне области калибровок.");
    }

    public byte[] Read(int addr, int length) { CheckRange(addr, length); return _data[addr..(addr + length)]; }

    public Edit Prepare(int addr, byte[] expected, byte[] next)
    {
        if (Block.ReferenceOnly) throw new InvalidOperationException("Эта раскладка пока только для просмотра; назначение карт требует проверки.");
        CheckRange(addr, next.Length);
        if (!Block.CanEditRange(addr, next.Length)) throw new InvalidOperationException("Этот участок 402 доступен только для просмотра. Правка разрешена лишь для семи документированных таблиц.");
        if (expected.Length != next.Length || !_data.AsSpan(addr, expected.Length).SequenceEqual(expected))
            throw new InvalidOperationException("Карта уже изменилась. Обновите её и повторите правку.");
        return new Edit(addr, expected, next);
    }

    private static Edit Back(Edit e) => new(e.Addr, e.After, e.Before);
    public Edit[] PeekUndo() => _undo.TryPeek(out var e) ? e.Reverse().Select(Back).ToArray() : throw new InvalidOperationException("Отменять нечего.");
    public Edit[] PeekRedo() => _redo.TryPeek(out var e) ? e : throw new InvalidOperationException("Повторять нечего.");

    /// <summary>Consecutive steps with the same merge key and range become one undo step (an AutoTune run).</summary>
    public void Commit(Edit[] e, object? merge = null)
    {
        if (Block.MapEditOnly)
        {
            // Preflight the whole transaction before changing any byte.
            var ordered=e.OrderBy(x=>x.Addr).ToArray();
            for(int i=0;i<ordered.Length;i++)
            {
                var x=ordered[i];
                if (!Block.CanEditRange(x.Addr,x.After.Length) || x.Before.Length!=x.After.Length || !_data.AsSpan(x.Addr,x.Before.Length).SequenceEqual(x.Before) || i>0 && (long)ordered[i-1].Addr+ordered[i-1].After.Length>x.Addr)
                    throw new InvalidOperationException("Недопустимая или устаревшая правка 402.");
            }
        }
        foreach (var x in e) Put(x);
        if (merge != null && ReferenceEquals(merge, _merge) && e.Length == 1 && _undo.TryPeek(out var top) && top.Length == 1 && top[0].Addr == e[0].Addr && top[0].After.Length == e[0].After.Length)
        { _undo.Pop(); _undo.Push(new[] { new Edit(e[0].Addr, top[0].Before, e[0].After) }); }
        else _undo.Push(e);
        _merge = merge; _redo.Clear();
    }
    public void CommitUndo() { var e = _undo.Pop(); foreach (var x in e.Reverse()) Put(Back(x)); _redo.Push(e); _merge = null; }
    public void CommitRedo() { var e = _redo.Pop(); foreach (var x in e) Put(x); _undo.Push(e); _merge = null; }
    private void Put(Edit e) { if (!Block.CanEditRange(e.Addr, e.After.Length)) throw new InvalidOperationException("Этот участок пока только для просмотра."); e.After.CopyTo(_data, e.Addr); Revision++; }

    public byte[] Original() => (byte[])_original.Clone();
    /// <param name="cal">Calibration of a saved project; null: as in the file.</param>
    public void Load(byte[] file, string name, byte[]? cal = null)
    {
        var (k, d) = Block.Detect(file); file = d;
        if (cal != null && cal.Length != k.End - k.Start && !(k.Moved.Length > 0 && cal.Length == k.PlainSize)) throw new InvalidOperationException("Проект не подходит к своей прошивке: размер карт другой.");
        if (k.ReferenceOnly && cal != null && !cal.AsSpan().SequenceEqual(file.AsSpan(k.Start, k.End-k.Start))) throw new InvalidOperationException("Справочный профиль принимает только исходную калибровку.");
        if (k.MapEditOnly && cal != null)
            for (int i=0;i<cal.Length;i++) if (cal[i]!=file[k.Start+i] && !k.CanEditRange(k.Start+i,1))
                throw new InvalidOperationException("Проект 402 изменил защищённую область.");
        Block = k;
        _data = (byte[])file.Clone(); cal?.CopyTo(_data, k.Start);
        OpenGeneration++;
        _original = (byte[])file.Clone();
        _fileCatalog = Bms46Q28gCatalog.TryApply(Block, _original);
        // These file-only layout descriptors have no independently verified program
        // image. Their shape match is not proof of stock executable code.
        CodeIsStock = Block.Id != "ms45_4570lg23_ref" && !(Block.FileOnly && M52OrBms(Block) && !Block.KnowsProgram)
            && Block.Factory(Block.Ms41 ? ZeroCal.Without(Block, file) : file);
        Name = name;
        _undo.Clear(); _redo.Clear(); _merge = null; Revision++;
    }

    /// <summary>The same project with the owner's Full Online inside.</summary>
    public byte[] ExportZeroCal(int baud) => (Block.ReferenceOnly || Block.MapEditOnly) ? throw new InvalidOperationException("Этот профиль не поддерживает Zero Cal.") : Block.Fix(ZeroCal.With(Block, Ms40Air.Moved(Block, _data), baud)); // an MS40 addition for another air meter of the first version moves out of the way
    /// <summary>The same project without Full Online, if it is one the app can take out.</summary>
    public byte[] ExportFactory() => Block.ReferenceOnly ? Original() : Block.MapEditOnly ? Export() : Block.Fix((byte[])ZeroCal.Without(Block, _data).Clone());
    /// <summary>Displacement by the injector constant of the opened file: the 2.0 programs carry 46176 or 46296, the 2.5 ones 43478.</summary>
    public (double Litres, double Injectors) Engine()
    {
        if (Block.Ms41) return (Litres41(Block, OriginalCal()), 1);
        if (Block.Id.StartsWith("m11_6c_", StringComparison.Ordinal) || Block.Id.StartsWith("m1x_arc_", StringComparison.Ordinal)) return (0, 0); // exact archive reference; physical engine parameters unqualified
        if (Block.Id is "ms41_1429373_0659" or "ms41_1429373_0659_cal24") return (0, 0); // unknown engine displacement and injectors, reference-only
        if (Block.Id == "m17_277b") return (1.8, 1);
        if (Block.Id == "m17_660") return (M173Image.Inspect(_original) is {ExactArchive:true} m173
            ? m173.Hardware=="0261203660"?1.6:1.8 : 0, 1); // nominal archive application, never 2.5 fallback

        if (Block.Id.StartsWith("402_", StringComparison.Ordinal)) return (Block.Engine == "M50B20" ? 2.0 : 2.5, 1);
        if (Block.Id.StartsWith("m13_6c_", StringComparison.Ordinal)) return (Block.Engine switch { "M20B20" => 2.0, "M20B25" => 2.5, "M30B30" => 3.0, "M30B35" => 3.5, _ => throw new InvalidOperationException("Unknown M1.3 engine") }, 1);
        if (Block.M17 is { } m) return (m.Of(_original).EndsWith("b16", StringComparison.Ordinal) ? 1.6 : 1.8, 1);
        if (!Block.Full) return (Block.Id switch { "413m3" or "404ews" or "484" => 3.0, "404" => 4.0, "ms40_0" or "ms40_1" => 2.0, _ => 2.5 }, 1);
        int k = _original[0x6A16] | _original[0x6A17] << 8;
        return k is > 45500 and < 47000 ? (2.0, 43478.0 / k) : (2.5, 1);
    }

    /// <summary>
    /// MS41 is one program for the M52 of 2.0, 2.5 and 2.8 litres. The fuel map gives the flow of the injectors, load / 14.7 / time: 131 g/min for the 2.0 and the 2.5, 170 for the 2.8.
    /// The air meter of the 2.0 ends at 518 kg/h, the other at 725. The bench decides in the same way (tools/worker12/ms41.inc).
    /// </summary>
    private static double Litres41(Block b, byte[] c)
    {
        double W(int a) => c[a] | c[a + 1] << 8; double sum = 0; int n = 0; var fuel = b.Table(20000 + 0x9F8); var meter = b.Table(20000 + 0x2B4A);
        for (int y = 6; y < 13; y++) for (int x = 5; x < 11; x++) if (W(fuel.At + 2 * (fuel.Cols * y + x)) * .0053333 is > 1 and var ms) { sum += W(fuel.Axis + 2 * x) * fuel.AxisK / 14.7 / ms * 60; n++; }
        return n > 0 && sum / n > 150 ? 2.8 : W(meter.At + 510) * meter.K < 620 ? 2.0 : 2.5;
    }

    /// <summary>Image for the chip: calibration checksums recalculated.</summary>
    public byte[] Export() => Block.ReferenceOnly ? Original() : Block.Fix((byte[])_data.Clone());

    /// <summary>Breakpoints stored in front of a table: input register, count, steps. A point is 256 minus the steps from it to the end.</summary>
    /// <param name="at">Where the table begins in the calibration, counted from its first byte.</param>
    public static int[][] Axes(byte[] cal, int at, params int[] counts)
    {
        at -= counts.Sum(n => n + 2);
        return counts.Select(n =>
        {
            at += 2;
            var x = new int[n];
            for (int i = n - 1, sum = 0; i >= 0; i--) { sum += cal[at + i]; x[i] = (256 - sum) & 255; }
            at += n;
            return x;
        }).ToArray();
    }
    private static bool M52OrBms(Block b) => b.Id.StartsWith("m52_", StringComparison.Ordinal)
        || b.Id.StartsWith("m521_", StringComparison.Ordinal) || b.Id.StartsWith("bms46_", StringComparison.Ordinal) || b.Id == "bms43";

    /// <summary>Embedded identification only, not the physical ECU label. Verified on three
    /// independent M44 fullread files. Do not infer these offsets on the M62/5.2.1 layouts.</summary>
    private static (string Hw, string Sw, string Bmw, string Program) M44FileIdentity(Block k, byte[] d)
    {
        const string unknown = "Идентификатор калибровки в файле не подтверждён";
        string prefix = k.Id switch { "m52_23" => "011186002300", "m52_34" => "011166003400", "m52_40" => "011166004000", _ => "" };
        if (d.Length != 131072 || prefix.Length == 0) return ("", "", "", unknown);
        string Field(int at, int n) => System.Text.Encoding.ASCII.GetString(d, at, n);
        bool Repeated(int at, int n, int count, string value) =>
            Enumerable.Range(0, count).All(i => Field(at + i*n, n) == value);
        bool Digits(string x) => x.All(c => c >= '0' && c <= '9');

        // The hardware field is also the existing catalogue's recognition signature.
        // The title of a layout is not a claim about the particular physical ECU.
        string hw = Field(0xBFF0, 10) == "0261203667" ? "0261203667" : "";
        string cal = Field(0x8004, 16);
        bool valid = hw.Length != 0 && cal.StartsWith(prefix, StringComparison.Ordinal)
            && cal.All(c => (c >= '0' && c <= '9') || (c >= 'A' && c <= 'F'))
            && Repeated(0x8004, 16, 3, cal) && Repeated(0x401C, 12, 3, prefix)
            && Field(0x401B, 1) == "@";
        if (!valid) return (hw, "", "", unknown);

        string bmw = Field(0x4040, 7);
        if (!Digits(bmw) || bmw[0] != '1' || !Repeated(0x4040, 7, 6, bmw)) bmw = "";
        // Do not infer software from an arbitrary ten-digit string; these are the only
        // complete calibration-ID / software-field pairs verified on our exact inputs.
        string expectedSw = cal switch
        {
            "011186002300814D" => "1037357037",
            "0111660034008134" => "1267356972",
            "0111660040008106" => "1037356261",
            _ => ""
        };
        string sw = expectedSw.Length != 0 && Field(0x4758, 10) == expectedSw ? expectedSw : "";
        return (hw, sw, bmw, cal);
    }

    public object Passport() => Passport(Block, _data);
    /// <summary>Identification fields; the 32 KB layout is read the way DME Analyzer does.</summary>
    public static object Passport(Block k, byte[] d)
    {
        string Text(int a, int n) => new(d[a..(a + n)].Reverse().Select(b => b is > 32 and < 127 ? (char)b : '?').ToArray());
        string Num(int a) { int v = d[a] << 16 | d[a + 1] << 8 | d[a + 2]; return v is >= 1_000_000 and <= 1_999_999 ? v.ToString() : ""; }
        // 17 characters, 6 bits each, after two leading zero bits
        string Vin(int a)
        {
            var bits = string.Concat(d[a..(a + 13)].Select(b => Convert.ToString(b, 2).PadLeft(8, '0')))[2..];
            string v = string.Concat(Enumerable.Range(0, 17).Select(i => Convert.ToInt32(bits.Substring(i * 6, 6), 2)).Select(x => x < 36 ? "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"[x] : '?'));
            return v.Contains('?') || v.Distinct().Count() < 3 ? "" : v;
        }
        bool m31 = k.Family == "m31";
        string hw = "", sw = "", bmw = "", vin = "", program = k.Code;
        var lateM173=k.Id=="m17_660"?M173Image.Inspect(d):null;
        if (m31) { hw = Text(0x7DF6, 10); sw = Text(0x7E00, 10); bmw = Text(0x7E0A, 7); vin = Vin(0x7EBA); }
        else if ((k.Id is "m17_276" or "m17_277b" or "m17_277_7982") && Block.M17Header(d) is {} m17) { hw=m17.Hw; sw=m17.Sw; bmw=m17.Bmw; }
        else if(lateM173 is {} late) { hw=late.Hardware; sw=late.Software; bmw=late.Bmw; program=sw; }
        else if (k.Id.StartsWith("402_", StringComparison.Ordinal)) { hw = Text(0x7E16, 10); sw = Text(0x7E20, 10); bmw = Text(0x7E2A, 7); }
        else if (k.Id.StartsWith("m13_6c_", StringComparison.Ordinal) || k.Id.StartsWith("m11_6c_", StringComparison.Ordinal) || k.Id.StartsWith("m1x_arc_", StringComparison.Ordinal)) { hw = Text(0x1F02, 10); sw = Text(0x1F0C, 10); bmw = Text(0x1F16, 7); }
        else if (k.Id == "ms41_1429373_0659") { bmw = System.Text.Encoding.ASCII.GetString(d,0x6025,7); sw = System.Text.Encoding.ASCII.GetString(d,0x1400C,4); }
        else if (k.Id == "ms41_1429373_0659_cal24" && k.MatchesCalibrationReference(d)) { sw = System.Text.Encoding.ASCII.GetString(d,0xC,4); program = sw + " / ID59 (только калибровки)"; }
        else if (k.Id.StartsWith("me72_", StringComparison.Ordinal))
        {
            // Layout titles name a representative hardware variant, not necessarily this file.
            // The 64 KB calibration window does not contain the full image identification fields.
            if (k.Code.StartsWith("0 261 ", StringComparison.Ordinal) && k.Code.IndexOf(", ", StringComparison.Ordinal) is var comma && comma >= 0) program = k.Code[(comma + 2)..];
            if (d.Length == 524288)
            {
                string Identity(int at, string prefix) { var v = System.Text.Encoding.ASCII.GetString(d, at, 10); return v.StartsWith(prefix, StringComparison.Ordinal) && v.All(c => c >= '0' && c <= '9') ? v : ""; }
                hw = Identity(0xFCD8, "0261"); sw = Identity(0x830E, "1037");
            }
        }
        else if (k.Id is "m52_34_cal16" or "m52_40_cal16")
        {
            // Only fields actually present in this independently verified 16 KiB read.
            // SW/BMW fullread fields live at 0x4758/0x4040 and are unavailable here.
            program="Идентификатор калибровки в файле не подтверждён";
            if(k.MatchesCalibrationReference(d))
            {
                string cal=System.Text.Encoding.ASCII.GetString(d,4,16);
                string expected=k.Id=="m52_34_cal16"?"0111660034008134":"0111660040008106";
                if(cal==expected && Enumerable.Range(0,3).All(i=>System.Text.Encoding.ASCII.GetString(d,4+i*16,16)==cal)
                    && System.Text.Encoding.ASCII.GetString(d,0x3FF0,10)=="0261203667")
                { hw="0261203667";program=cal; }
            }
        }
        else if (k.Id is "m52_23" or "m52_34" or "m52_40")
        {
            (hw, sw, bmw, program) = M44FileIdentity(k, d);
        }
        else if (k.Id.StartsWith("bms46_", StringComparison.Ordinal) || k.Id == "bms43")
        {
            // Exact data version, at its verified offset in the selected window.
            // Do not infer the physical HW or call a calibration window a full image.
            int at = k.Id == "bms43" ? 0x2000 : k.Id.EndsWith("_8010", StringComparison.Ordinal) ? 0 : k.Id.EndsWith("_8000", StringComparison.Ordinal) ? 0x10 : 0x8010;
            if (d.Length >= at + 16)
            {
                string ident = System.Text.Encoding.ASCII.GetString(d, at, 16);
                if (System.Text.RegularExpressions.Regex.IsMatch(ident, @"^(01119700(F000|EF00|D100)|01118300BE00)[A-Z0-9]{4}$")) program = ident;
            }
        }
        else if (!k.Mass && !k.FileOnly)
        {
            // 0261xxxxxx 1267xxxxxx and the BMW number in a row, written forwards or backwards
            string tail = new(d[0xFD00..].Select(b => b is >= 32 and < 127 ? (char)b : '~').ToArray()), back = new(tail.Reverse().ToArray());
            var m = System.Text.RegularExpressions.Regex.Match(tail, @"(0261\d{6})(1267\d{6})(\d{7})");
            if (!m.Success)
            {
                // backwards every field is reversed on its own: hardware, software, BMW number
                m = System.Text.RegularExpressions.Regex.Match(tail, @"(\d{6}1620)(\d{6}7621)(\d{7})");
                if (m.Success) (hw, sw, bmw) = (Flip(m.Groups[1].Value), Flip(m.Groups[2].Value), Flip(m.Groups[3].Value));
            }
            else (hw, sw, bmw) = (m.Groups[1].Value, m.Groups[2].Value, m.Groups[3].Value);
            if (k.Id is "413" or "413m3" or "413_609" or "413_177") vin = Vin(0xFEBE);
        }
        int co = 0x7EB9; if (m31) while (co > 0x7E88 && d[co] == 0xFF) co--; // the firmware also takes the last programmed cell
        var bad = k.Sums.Where(s => Block.Total(d, s) != Block.Stored(d, s)).ToArray(); var one = bad.FirstOrDefault() ?? k.Sums.FirstOrDefault();
        return new
        {
            block = k.Title, engine = lateM173?.EngineHint ?? k.Engine, program, hw, sw, bmw, vin, full = m31, m173 = lateM173,
            // The catalogue identifies an image for a DME family, not a physical bank.
            // The V12 topology does not imply that both independent modules or EML are present.
            v12 = k.Id is "m17_352" or "m171_069" ? new
            {
                imageRole = "SINGLE_DME_IMAGE", bankAssociation = "UNKNOWN",
                banks = new[] { new[] { 1, 2, 3, 4, 5, 6 }, new[] { 7, 8, 9, 10, 11, 12 } },
                eml = "SEPARATE_MODULE_UNAVAILABLE", nativeEngine = "NOT_RUN",
                provenance = "DOCUMENTED_ENGINE_TOPOLOGY_ONLY"
            } : null,
            zb = m31 ? Num(0x7ED5) : "", typ = m31 ? Num(0x7ED1) : "", swNr = m31 ? Num(0x7ECB) : "",
            co = !m31 || d[co] == 0xFF ? (int?)null : d[co] - 128, dealer = m31 ? d[0x7DE2] << 8 | d[0x7DE3] : 0,
            am = k.Id != "7951" || d.Skip(0x7996).Take(5).All(x => x == 0xFF) ? "" : Convert.ToHexString(d, 0x7996, 5) + (char)d[0x799B],
            update = k.Moved.Length, sums = k.Sums.Length, sumsBad = bad.Length, sumStored = one is null ? "" : Block.Stored(d, one).ToString("X" + 2 * one.Width), sumReal = one is null ? "" : Block.Total(d, one).ToString("X" + 2 * one.Width),
            file = k.FileOnly, calibrationOnly = k.CalibrationOnly, imageBytes = d.Length, part = k.Part.Sum(p => p.Len) / 1024, zc = k.FileOnly ? "" : ZeroCal.Mark(d), zcBaud = ZeroCal.Inside(k, d)?.Baud ?? 0, zcBauds = ZeroCal.Bauds(k),
            checksumEvidence = k.Id == "ms45_4570lg23_ref" ? "PARTIAL_CHECKSUM_EVIDENCE" : null,
            referenceExact = k.Id == "ms45_4570lg23_ref" && k.Factory(d),
            codeKnown = k.Id != "ms45_4570lg23_ref" && k.KnowsProgram, code = k.Id == "ms45_4570lg23_ref" ? null : k.RefCode ? Changed(k, ZeroCal.Without(k, d)) : !k.HasRef && k.KnowsProgram && k.Factory(k.Ms41 ? ZeroCal.Without(k, d) : d) ? 0 : (int?)null // Full Online itself is named above, not counted as a foreign change
        };
    }
    private static string Flip(string s) => new(s.Reverse().ToArray());
    /// <summary>Bytes of the program itself that differ from the reference image. What follows the calibration is numbers, VIN and adaptation cells.</summary>
    private static int Changed(Block k, byte[] d) => Enumerable.Range(0, k.Start).Count(i => d[i] != k.Ref[i] && !k.Sums.Any(s => i >= s.A && i < s.At + 2));

    public string Sha => Convert.ToHexString(SHA256.HashData(_data)).ToLowerInvariant();
}
