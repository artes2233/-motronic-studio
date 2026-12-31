using System.Globalization;
using System.IO.Compression;
using System.Security.Cryptography;
using System.Text;
namespace MotronicApp;

/// <summary>
/// The whole memory of a 405, 403 or 400 read through the fast mode of its own program, eight bytes to a question. Only questions leave the program.
/// What was read stays when the line breaks, and the reading goes on from there. The registers 00-17 and the bus at 6000 are left out: there a reading takes events away from the ECU.
/// </summary>
public sealed class Dump
{
    public sealed record Area(string Id, string Title, string File, int From, int Length);
    /// <summary>The maps and the working memory first: two and a half minutes, and mostly all one needs. The program itself is the same from car to car.</summary>
    private static Area[] Areas(Block b) => new Area[]
    {
        new("cal", "Карты", $"karty_{0x8000 + b.Start:X4}_{0x8000 + b.End - 1:X4}.bin", 0x8000 + b.Start, b.End - b.Start),
        new("ram", "ОЗУ процессора", "registry_0018_00FF.bin", 0x0018, 0xE8), new("ram", "ОЗУ блока", "ozu_4000_4FFF.bin", 0x4000, 0x1000), new("ram", "ОЗУ блока, проба", "ozu_proba_5400_55FF.bin", 0x5400, 0x200),
        new("mask", "ПЗУ процессора", "maska_2000_3FFF.bin", 0x2000, 0x2000), new("chip", "Чип", "chip_8000_FFFF.bin", 0x8000, 0x8000)
    };
    public static bool Fits(Block b) => b.Full;
    public sealed class Piece { public Area Area = null!; public byte[] Data = Array.Empty<byte>(); public int Done; public bool Whole => Done >= Data.Length; public bool Wanted; }

    private readonly object _gate = new(); private readonly Block _block; private readonly Piece[] _all; private double _spent; private int _read;
    public DateTime At { get; } = DateTime.Now;
    public volatile bool Running;
    public Dump(Block block) { _block = block; _all = Areas(block).Select(a => new Piece { Area = a, Data = Enumerable.Repeat((byte)0xFF, a.Length).ToArray() }).ToArray(); }

    /// <summary>Starts or goes on. What was finished is read anew when it is asked for again.</summary>
    public void Start(string[] parts)
    {
        if (parts.Length == 0 || parts.Any(p => _all.All(a => a.Area.Id != p))) throw new InvalidOperationException("Выберите, что считать.");
        lock (_gate)
        {
            foreach (var p in _all) p.Wanted = parts.Contains(p.Area.Id);
            if (_all.All(p => !p.Wanted || p.Whole)) foreach (var p in _all) if (p.Wanted) p.Done = 0;
        }
        Running = true;
    }
    /// <summary>The next eight bytes: where they are. Null when everything asked for is here.</summary>
    public (Piece Piece, int Addr)? Next() { lock (_gate) { var p = _all.FirstOrDefault(x => x.Wanted && !x.Whole); if (p == null) { Running = false; return null; } return (p, p.Area.From + p.Done); } }
    public void Put(Piece p, byte[] eight, double seconds) { lock (_gate) { Array.Copy(eight, 0, p.Data, p.Done, Math.Min(8, p.Data.Length - p.Done)); p.Done = Math.Min(p.Data.Length, p.Done + 8); if (seconds < 2) { _spent += seconds; _read++; } } }
    private Piece Of(string file) => _all.First(p => p.Area.File.StartsWith(file, StringComparison.Ordinal));
    /// <summary>The maps of the car: from the whole chip, or read on their own.</summary>
    public byte[]? Maps { get { lock (_gate) return Of("karty") is { Whole: true } k ? (byte[])k.Data.Clone() : Of("chip") is { Whole: true } p ? p.Data[_block.Start.._block.End] : null; } }
    /// <summary>A file to open as a project: the chip, or the factory program with the maps of the car.</summary>
    public byte[]? File { get { lock (_gate) { if (Of("chip") is { Whole: true } p) return (byte[])p.Data.Clone(); if (Maps is not { } m) return null; var f = (byte[])_block.Ref.Clone(); m.CopyTo(f, _block.Start); return f; } } }
    public bool Any { get { lock (_gate) return _all.Any(p => p.Done > 0); } }

    public object View()
    {
        lock (_gate)
        {
            var want = _all.Where(p => p.Wanted).ToArray(); int left = want.Sum(p => p.Data.Length - p.Done) / 8, total = Math.Max(1, want.Sum(p => p.Data.Length)); double each = _read > 20 ? _spent / _read : .14;
            return new { running = Running, now = Running ? want.FirstOrDefault(p => !p.Whole)?.Area.Title : null, progress = Math.Round(1 - left * 8.0 / total, 3), left = Math.Round(left * each), any = _all.Any(p => p.Done > 0), chip = Of("chip").Whole, maps = Of("karty").Whole || Of("chip").Whole, say = Say() };
        }
    }
    private static int Differ(byte[] a, byte[] b, int from, int to) { int n = 0; for (int i = from; i < to; i++) if (a[i] != b[i]) n++; return n; }
    /// <summary>What the readings say, a line to each. The number of the car stands in the chip and is not repeated here.</summary>
    private string[] Say()
    {
        var o = new List<string>(); var chip = Of("chip"); var cal = Of("karty"); var mask = Of("maska"); var ram = Of("ozu_4"); var c = CultureInfo.InvariantCulture;
        if (chip.Whole)
        {
            int maps = Differ(chip.Data, _block.Ref, _block.Start, _block.End), code = Differ(chip.Data, _block.Ref, 0, _block.Start); string mark = Encoding.ASCII.GetString(chip.Data, 0x7F9D, 7);
            o.Add($"Чип: {(maps + code == 0 ? "программа и карты заводские, байт в байт" : $"от заводского отличается: в программе {code} байт, в картах {maps}")}{(mark.StartsWith("ZCAL-R", StringComparison.Ordinal) ? ", внутри Full Online " + mark[5..] : "")}.");
        }
        else if (cal.Whole)
        {
            int n = Differ(cal.Data, _block.Ref[_block.Start.._block.End], 0, cal.Data.Length); o.Add(n == 0 ? "Карты: заводские, байт в байт." : $"Карты: от заводских отличаются на {n} байт.");
        }
        if (mask.Whole)
        {
            int n = Differ(mask.Data, Res.Bytes("mask.bin"), 0, mask.Data.Length);
            o.Add(n == 0 ? "ПЗУ процессора: такое же, как на стенде." : $"ПЗУ процессора: отличается от образца стенда на {n} байт. Сохраните дамп, это важная находка.");
        }
        if (ram.Whole)
        {
            // A smaller chip answers at several addresses. Working cells change between two readings, so a few may differ; empty memory tells nothing.
            var far = Of("ozu_proba"); static bool Same(ReadOnlySpan<byte> a, ReadOnlySpan<byte> b) { int n = 0; for (int i = 0; i < a.Length; i++) if (a[i] == b[i]) n++; return n > a.Length * .85; }
            var busy = ram.Data.AsSpan(0x400, 0x200); int full = 0; foreach (byte x in busy) if (x is not (0 or 0xFF)) full++; bool told = far.Whole && full > 100, small = told && (Same(busy, ram.Data.AsSpan(0xC00, 0x200)) || Same(busy, far.Data)); // 4400 is where the 7951 keeps most of its working cells
            o.Add(!told ? "Размер ОЗУ по этому чтению не понять." : small ? "ОЗУ блока меньше 8 КБ: по адресу 5400 отвечают те же ячейки, что и по 4400. Full Online в такой блок ставить нельзя." : "ОЗУ блока: по адресу 5400 свои ячейки, места для Full Online хватает.");
            byte[] b = ram.Data; int W(int a) => b[a] | b[a + 1] << 8; int I(int a) => (short)W(a);
            // What lives while the battery is connected, 4000-430F, read out of the program and seen moving on the bench: docs/verification/RAM_7951_RU.md. Three marks say that it is whole.
            if (W(0) != 0xCCCC || W(0x19C) != 0xCCCC || W(0x300) != 0xCCCC) o.Add("Долгая память ЭБУ обнулена или не прочиталась: выученного в ней нет.");
            else
            {
                byte[] m = Maps ?? _block.Ref[_block.Start.._block.End]; int M(int a) => m[a - _block.Start];
                int learnt = I(0x114), past = I(0x116), each = I(0x118); string Ms(double rpm) => ((past * 1000 / rpm + each) * 1023 / 65536 / 500).ToString("+0.00;-0.00;0.00", c); // CCA3
                o.Add($"ЭБУ запомнил по лямбде: {(learnt / 327.68).ToString("+0.0;-0.0;0.0", c)} % ко всему топливу и время к каждому впрыску, {Ms(700)} мс при 700 об/мин и {Ms(2500)} мс при 2500. Плюс у времени бывает, когда часть воздуха идёт мимо ДМРВ.");
                // 410E: the whole correction at idle. The time above moves until both are equal (CC58-CC9E), only on a warm engine and only while the tank valve rests.
                double open = (I(0x10E) - learnt) / 327.68; if (Math.Abs(open) >= 4) o.Add($"Обучение на холостом не закончено: лямбда {(open < 0 ? "убавляет" : "добавляет")} там ещё {Math.Abs(open).ToString("0.0", c)} %, и время к впрыску пока старое. По нему одному подсос не искать. ЭБУ учится, когда мотор теплее {M(0x6AD2) * .75 - 48:0} °C, и только в паузах вентиляции бака. Дайте прогретому мотору минут 15 холостого хода и прочитайте память ещё раз.");
                double air = (b[0x10B] - 128) * .5, less = M(0x6AAF) / 2 * -.5, more = M(0x6AAE) / 2 * .5; // 9F3C, 9FDF: a step is half a kilogram an hour
                o.Add($"Закрытый дроссель: {(b[0x107] * 5 / 256.0).ToString("0.00", c)} В. Воздух на холостом против карт: {air.ToString("+0.0;-0.0;0.0", c)} кг/ч, ЭБУ может сдвинуть от {less.ToString("0.0", c)} до {more.ToString("+0.0", c)}.");
                int coil = Enumerable.Range(0, 6).Max(i => b[0x1AA + i]), bad = W(0x1B2); var own = new List<string> { coil == 0 ? "искра по цилиндрам без пропусков" : $"искра: у одного из цилиндров счётчик пропусков {coil}, форсунку ЭБУ отключит на {M(0x6BF6)}" };
                // 41B2: a cleared bit is an output that did not answer, one byte for a break and one for a short, in the order of the faults 3, 31, 4, 32, 5, 33 (A985-AA48)
                var inj = new[] { 1, 5, 3, 6, 2, 4 }.Where((_, i) => ((bad & bad >> 8) >> i & 1) == 0).ToArray(); own.Add(inj.Length == 0 ? "выходы форсунок без замечаний" : "выходы форсунок: замечание, цилиндры " + string.Join(", ", inj)); if (b[0x30F] + b[0x310] > 0) own.Add($"прожиг нити ДМРВ удался {b[0x30F]} раз, сорвался {b[0x310]}");
                if (W(0x1B4) + W(0x1B6) > 0) { var r = _block.Ref; own.Add(W(0x1B4) == (r[0x7FFA] | r[0x7FFB] << 8) && W(0x1B6) == (r[0x7FFC] | r[0x7FFD] << 8) ? "сумма программы заводская" : "сумма программы не заводская"); }
                o.Add("Проверки самого ЭБУ: " + string.Join("; ", own) + ".");
            }
            int faults = 0; while (faults < 24 && ram.Data[0x12 + faults * 6] != 0) faults++; o.Add(faults == 0 ? "Память ошибок пустая." : $"В памяти ошибок записей: {faults}, коды {string.Join(", ", Enumerable.Range(0, faults).Select(i => ram.Data[0x12 + i * 6].ToString("X2")))}. Что они значат, скажет «Прочитать ошибки».");
            for (int i = 0; i < faults; i++) if (ram.Data[0x12 + i * 6] == 0xC8 && ram.Data[0x14 + i * 6] == 0xEA) { o.Add("Код C8 здесь: не сходится контрольная сумма карт. На работу мотора не влияет. Файл, сохранённый этой программой, её исправит."); break; }
        }
        return o.ToArray();
    }
    /// <summary>Everything read so far as one archive, with a page of text.</summary>
    public byte[] Zip(string ident)
    {
        lock (_gate)
        {
            using var m = new MemoryStream();
            using (var z = new ZipArchive(m, ZipArchiveMode.Create, true))
            {
                void Add(string name, byte[] data) { using var s = z.CreateEntry(name, CompressionLevel.Optimal).Open(); s.Write(data); }
                var t = new StringBuilder(); void L(string x) => t.Append(x).Append("\r\n");
                L($"Память блока, Motronic Studio, {At:yyyy-MM-dd HH:mm}"); L("Прочитано из машины быстрым режимом заводской программы, в блок ничего не записано."); L("ЭБУ назвал себя: " + ident); L("");
                foreach (var p in _all.Where(p => p.Done > 0))
                {
                    var d = p.Data[..p.Done]; Add(p.Whole ? p.Area.File : "NEPOLNYJ_" + p.Area.File, d);
                    L($"{p.Area.Title}: {p.Area.File}, адреса {p.Area.From:X4}–{p.Area.From + p.Done - 1:X4}, {(p.Whole ? "полностью" : $"прочитано {p.Done} из {p.Data.Length} байт")}, SHA-256 {Convert.ToHexString(SHA256.HashData(d)).ToLowerInvariant()}");
                }
                L(""); foreach (var s in Say()) L(s);
                L(""); L("ОЗУ прочитано по восемь байт за несколько минут, это не один момент времени."); L("Не читались: 0000–0017 (порты процессора) и 6000–60FF (шина): чтение там мешает работе ЭБУ."); L("В чипе записан номер машины. Не выкладывайте его без нужды.");
                Add("otchet.txt", Encoding.UTF8.GetBytes("\uFEFF" + t));
            }
            return m.ToArray();
        }
    }
}
