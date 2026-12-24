using System.Security.Cryptography;

namespace MotronicApp;

/// <summary>A 32 KB 7951 image: calibration window, checksums, undo history. Not thread-safe; Session locks it.</summary>
public sealed class Firmware
{
    public const int Size = 32768, CalStart = 0x6A00, CalEnd = 0x799C; // end exclusive, checksum follows
    public static readonly byte[] Stock = Res.Bytes("7951.bin");

    public sealed record Edit(int Addr, byte[] Before, byte[] After);

    private byte[] _data = (byte[])Stock.Clone();
    private byte[] _original = (byte[])Stock.Clone();
    private readonly Stack<Edit[]> _undo = new(), _redo = new(); // one step may touch several tables
    private object? _merge;

    public string Name { get; private set; } = "Сток 7951";
    public int Revision { get; private set; }
    public bool CanUndo => _undo.Count > 0;
    public bool CanRedo => _redo.Count > 0;
    public bool CodeIsStock { get; private set; } = true;

    public byte[] Cal() => _data[CalStart..CalEnd];
    public byte[] OriginalCal() => _original[CalStart..CalEnd];
    public static byte[] StockCal() => Stock[CalStart..CalEnd];

    public static void CheckRange(int addr, int length)
    {
        if (length < 1 || length > 512 || addr < CalStart || addr + length > CalEnd)
            throw new InvalidOperationException("Адрес вне области калибровок.");
    }

    public byte[] Read(int addr, int length) { CheckRange(addr, length); return _data[addr..(addr + length)]; }

    public Edit Prepare(int addr, byte[] expected, byte[] next)
    {
        CheckRange(addr, next.Length);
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
        foreach (var x in e) Put(x);
        if (merge != null && ReferenceEquals(merge, _merge) && e.Length == 1 && _undo.TryPeek(out var top) && top.Length == 1 && top[0].Addr == e[0].Addr && top[0].After.Length == e[0].After.Length)
        { _undo.Pop(); _undo.Push(new[] { new Edit(e[0].Addr, top[0].Before, e[0].After) }); }
        else _undo.Push(e);
        _merge = merge; _redo.Clear();
    }
    public void CommitUndo() { var e = _undo.Pop(); foreach (var x in e.Reverse()) Put(Back(x)); _redo.Push(e); _merge = null; }
    public void CommitRedo() { var e = _redo.Pop(); foreach (var x in e) Put(x); _undo.Push(e); _merge = null; }
    private void Put(Edit e) { e.After.CopyTo(_data, e.Addr); Revision++; }

    /// <summary>Accept only a 7951-family image whose map directory is byte-identical to stock.</summary>
    public static byte[] Check(byte[] file)
    {
        if (file.Length == 2 * Size)
        {
            var lo = file[..Size]; var hi = file[Size..];
            // 27C512: the ECU sees one half. Both halves equal, or the unused half is blank.
            if (lo.AsSpan().SequenceEqual(hi) || hi.All(b => b == 0xFF)) file = lo;
            else if (lo.All(b => b == 0xFF)) file = hi;
            else throw new InvalidOperationException("В файле 64 КБ две разные прошивки. Откройте нужную половину отдельным файлом 32 КБ.");
        }
        if (file.Length != Size) throw new InvalidOperationException("Нужен файл прошивки 32 КБ (или 64 КБ для 27C512).");
        if (!file.AsSpan(0x78B8, 0x7980 - 0x78B8).SequenceEqual(Stock.AsSpan(0x78B8, 0x7980 - 0x78B8)))
            throw new InvalidOperationException("Это не прошивка 7951: расположение карт другое. Такой файл открывать здесь опасно.");
        CheckHeaders(file);
        return file;
    }

    public void Load(byte[] file, string name)
    {
        file = Check(file);
        _data = (byte[])file.Clone();
        _original = (byte[])file.Clone();
        CodeIsStock = file.AsSpan(0, CalStart).SequenceEqual(Stock.AsSpan(0, CalStart));
        Name = name;
        _undo.Clear(); _redo.Clear(); _merge = null; Revision++;
    }

    /// <summary>Zero Cal R3 for the bench: the owner's image with this project's calibration inside.</summary>
    public byte[] ExportZeroCal(int baud)
    {
        if (!CodeIsStock) throw new InvalidOperationException("В этой прошивке изменён код. С Zero Cal можно запускать только проекты на стоковом коде 7951.");
        var o = Res.Bytes(baud == 14400 ? "zc14400.bin" : "zc2400.bin");
        Export().AsSpan(CalStart, CalEnd + 2 - CalStart).CopyTo(o.AsSpan(CalStart));
        return o;
    }

    /// <summary>Image for the chip: calibration checksum recalculated (sum of bytes, big-endian at 0x799C).</summary>
    public byte[] Export()
    {
        var o = (byte[])_data.Clone();
        int sum = 0;
        for (int i = CalStart; i < CalEnd; i++) sum += o[i];
        o[CalEnd] = (byte)(sum >> 8); o[CalEnd + 1] = (byte)sum;
        return o;
    }

    /// <summary>Breakpoints stored in front of a table: input register, count, steps. A point is 256 minus the steps from it to the end.</summary>
    public static int[][] Axes(byte[] cal, int addr, params int[] counts)
    {
        int at = addr - CalStart - counts.Sum(n => n + 2);
        return counts.Select(n =>
        {
            at += 2;
            var x = new int[n];
            for (int i = n - 1, sum = 0; i >= 0; i--) { sum += cal[at + i]; x[i] = (256 - sum) & 255; }
            at += n;
            return x;
        }).ToArray();
    }
    // Where every table must have the same input registers and sizes as the stock one; the breakpoints themselves may differ.
    private static readonly (int Id, int Addr, int[] Counts)[] Headers = LoadHeaders();
    private static (int, int, int[])[] LoadHeaders()
    {
        using var d = System.Text.Json.JsonDocument.Parse(Res.Bytes("maps.json"));
        return d.RootElement.EnumerateArray().Where(m => m.GetProperty("id").GetInt32() is >= 1 and <= 99 && !m.TryGetProperty("const", out var c))
            .Select(m => (m.GetProperty("id").GetInt32(), m.GetProperty("addr").GetInt32(), m.GetProperty("axes").EnumerateArray().Select(a => a.GetProperty("raw").GetArrayLength()).ToArray())).ToArray();
    }
    private static void CheckHeaders(byte[] d)
    {
        foreach (var (id, addr, counts) in Headers)
        {
            int at = addr - counts.Sum(n => n + 2);
            foreach (int n in counts)
            {
                if (d[at] != Stock[at] || d[at + 1] != n) throw new InvalidOperationException($"В таблице №{id} другой размер или другая ось. Программа показала бы её неверно, поэтому файл не открыт.");
                int sum = 0; for (int i = 0; i < n; i++) { if (i > 0 && d[at + 2 + i - 1] == 0) sum = 999; sum += d[at + 2 + i]; }
                if (sum > 256) throw new InvalidOperationException($"В таблице №{id} испорчена ось: точки идут не по порядку. Файл не открыт.");
                at += n + 2;
            }
        }
    }

    public object Passport() => Passport(_data);
    /// <summary>Identification fields the way DME Analyzer reads them; layout of the 0261200405 family.</summary>
    public static object Passport(byte[] d)
    {
        string Back(int a, int n) => new(d[a..(a + n)].Reverse().Select(b => b is > 32 and < 127 ? (char)b : '?').ToArray());
        string Num(int a) { int v = d[a] << 16 | d[a + 1] << 8 | d[a + 2]; return v is >= 1_000_000 and <= 1_999_999 ? v.ToString() : ""; }
        // 17 characters, 6 bits each, after two leading zero bits
        var bits = string.Concat(d[0x7EBA..0x7EC7].Select(b => Convert.ToString(b, 2).PadLeft(8, '0')))[2..];
        string vin = string.Concat(Enumerable.Range(0, 17).Select(i => Convert.ToInt32(bits.Substring(i * 6, 6), 2)).Select(v => v < 36 ? "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"[v] : '?'));
        int co = 0x7EB9; while (co > 0x7E88 && d[co] == 0xFF) co--; // the firmware also takes the last programmed cell
        int sum = 0; for (int i = CalStart; i < CalEnd; i++) sum += d[i];
        int stored = d[CalEnd] << 8 | d[CalEnd + 1];
        return new
        {
            hw = Back(0x7DF6, 10), sw = Back(0x7E00, 10), bmw = Back(0x7E0A, 7), zb = Num(0x7ED5), typ = Num(0x7ED1), swNr = Num(0x7ECB),
            vin = vin.Contains('?') ? "" : vin, co = d[co] == 0xFF ? (int?)null : d[co] - 128, dealer = d[0x7DE2] << 8 | d[0x7DE3],
            am = d.AsSpan(0x7996, 5).IndexOfAnyExcept((byte)0xFF) < 0 ? "" : Convert.ToHexString(d, 0x7996, 5) + (char)d[0x799B],
            sumStored = stored.ToString("X4"), sumReal = (sum & 0xFFFF).ToString("X4"),
            code = Enumerable.Range(0, CalStart).Count(i => d[i] != Stock[i]) + Enumerable.Range(CalEnd + 2, Size - CalEnd - 2).Count(i => d[i] != Stock[i] && (i < 0x7DD6 || i >= 0x7EE0))
        };
    }

    public string Sha => Convert.ToHexString(SHA256.HashData(_data)).ToLowerInvariant();
}
