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
    public void Load(byte[] file, string name)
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

    public string Sha => Convert.ToHexString(SHA256.HashData(_data)).ToLowerInvariant();
}
