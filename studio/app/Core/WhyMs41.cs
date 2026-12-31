using System.Globalization;
using System.Text.Json;

namespace MotronicApp;

/// <summary>«Расчёт ЭБУ» for Siemens MS41 and MS41.3: puts together the notes of tools/worker12/why41.inc. The bench tells what the program has in its registers where a step is ready, this class
/// knows from the code which table or correction the step is. Every row is the difference to the note before; what does not add up is shown as such and never filled in.
/// Tables are named by their addresses in BMW's 1429861; in MS41.3 the catalogue gives the same table the same number (20000 + that address).</summary>
public sealed class WhyMs41 : IWhy
{
    private const double Ms = .0053333333, Deg = .375, Zero = -23.625;
    private readonly HashSet<int> _known = new();
    private readonly Dictionary<int, (int Id, int Cells)> _at = new(); // by place in the calibration
    private readonly Dictionary<int, int[]> _cells = new();            // by number: the cells the program read last
    /// <summary>For the command WHY of the bench.</summary>
    public string Tables { get; }

    public WhyMs41(Block block)
    {
        int[] want = { 0x9F8, 0xBCC, 0xD4E, 0xB80, 0xB7A, 0x1B42, 0x1AE8, 0x1810, 0x17F4, 0x179C, 0x16EC, 0x17E8, 0x17DE, 0x22E6, 0x22DE, 0x1788, 0x177E, 0x1F20, 0x1B56, 0x1B1C, 0x1B88, 0x59C, 0xE26, 0xD62, 0x11C8, 0x1F30, 0x1BAA, 0x1BB0, 0x1F56,
            0x1F48, 0x1F42, 0x1BA4, 0xFFC, 0x1140, 0x107C, 0x1048, 0x1004, 0xFBA, 0x1184, 0x10FC, 0x128C, 0x1A16, 0xF1E, 0x18E4, 0x18DE, 0x18EC, 0x18D8, 0xF76, 0xF32 };
        using var d = JsonDocument.Parse(block.Json);
        foreach (var m in d.RootElement.GetProperty("maps").EnumerateArray())
        {
            int id = m.GetProperty("id").GetInt32(); _known.Add(id); if (Array.IndexOf(want, id - 20000) < 0) continue;
            _at[m.GetProperty("addr").GetInt32() - 0x14000] = (id, m.GetProperty("rows").GetInt32() * m.GetProperty("cols").GetInt32());
        }
        Tables = string.Concat(_at.Keys.Select(a => " " + a.ToString("x", CultureInfo.InvariantCulture)));
    }

    /// <summary>A table by its address in 1429861, with the cells that were read. The program of MS41.3 has one or two the catalogue does not hold: they keep a name of their own.</summary>
    private Why.Row Map(int bmw, params int[] with) => (_known.Contains(20000 + bmw) ? new Why.Row("map", 20000 + bmw, C: _cells.GetValueOrDefault(20000 + bmw)) : new(bmw == 0x1BB0 ? "startTemp" : "gap"))
        with { With = with.Where(a => _known.Contains(20000 + a)).Select(a => new Why.Row("map", 20000 + a, C: _cells.GetValueOrDefault(20000 + a))).ToArray() is { Length: > 0 } w ? w : null };
    private void Read(int[] v)
    {
        if (!_at.TryGetValue(v[0], out var m)) return; int at = v[1], cols = v[2]; bool column = (v[3] & 1) != 0, row = (v[3] & 2) != 0; // exactly on a line there is nothing to work out between two
        var c = cols == 0 ? row ? new[] { at } : new[] { at, at + 1 } : new[] { at, column ? -1 : at + 1, row ? -1 : at + cols, column || row ? -1 : at + cols + 1 }; _cells[m.Id] = c.Where(i => i >= 0 && i < m.Cells).ToArray();
    }

    private readonly List<Why.Row> _fuelRows = new(), _sparkRows = new();
    private int[] _f = Array.Empty<int>(); private double _t, _s; private bool _start; private int[] _mode = Array.Empty<int>();
    private Why.Sum? _spark, _fuel;

    public Why.View? Feed(string notes, double t)
    {
        _spark = _fuel = null;
        foreach (var note in notes.Split(';', StringSplitOptions.RemoveEmptyEntries))
        {
            if (note[0] is not ('n' or 't')) continue; var v = note[1..].Split(',').Select(x => int.Parse(x, CultureInfo.InvariantCulture)).ToArray();
            if (note[0] == 't') Read(v); else if (v[0] < 50) Fuel(v, t); else Spark(v, t);
        }
        return _spark == null && _fuel == null ? null : new(t, _spark, _fuel);
    }

    // ---- injection, in counts of 5.33 us
    private void Add(Why.Row r, double by) { if (by != 0) _fuelRows.Add(r with { Ms = by * Ms }); _t += by; }
    private void Times(Why.Row r, double by) { if (Math.Abs(by - 1) > 1e-6) { _fuelRows.Add(r with { X = by }); _t *= by; } }
    /// <summary>The program has this now. A difference bigger than its rounding belongs to no step that is known.</summary>
    private void Must(int x, double by) { if (Math.Abs(x - _t) > by) _fuelRows.Add(new("gap", Ms: (x - _t) * Ms)); _t = x; }

    private void Fuel(int[] v, double t)
    {
        int c = v[0], x = v.Length > 1 ? v[1] : 0; static short S(int a) => unchecked((short)a); bool Bit(int word, int n) => (word >> n & 1) != 0;
        switch (c)
        {
            case 20: // the start: a time by temperature and speed, falling from turn to turn
                _fuelRows.Clear(); _start = true; _f = v; _t = x; _fuelRows.Add(Map(0x1B56) with { Ms = x * Ms });
                Times(Map(0x1B1C), v[2] / 256.0); Times(Map(0x1B88), v[3] / 256.0); if (v[4] > _t + 2) Add(Map(0xDE), v[4] - _t); else _t = v[4]; return;
            case 1:
                _fuelRows.Clear(); _start = false; _f = v; _t = x; _fuelRows.Add(Map(0x9F8) with { Ms = x * Ms }); Add(Map(0xBCC), S(v[2])); return;
        }
        if (_f.Length == 0) return;
        switch (c)
        {
            case 2: Must(x, 1); break;
            case 3: // the factor of the oxygen sensor with what was learnt, 1000 = one, less the lean share of the warm-up
                Times(new("lambda"), v[2] / 4096.0); if (v[2] > 0) Times(Map(0xB80, 0xB7A), (double)x / v[2]); break;
            case 4: Must(x, 2); break;
            case 5: Add(new("learntAdd"), x - _t); break;
            case 6: Enrich(v[2], v[3]); Must(x, 3); break;
            case 7: Add(new("again"), x - _t); break;
            case 8: if (x != _t) Add(x == _least(v) ? Map(0xDE) : Map(0xD8), x - _t); break;
            case 9:
            {
                bool cut = (v[4] & 0x3F) == 0x3F; Add(Map(0x59C), x); if (S(v[2]) != 0) Add(new("cyl"), S(v[2])); if (_start) _t = v[3] + S(v[2]); else Must(v[3] + S(v[2]), 2);
                _fuel = cut ? new(t, 0, new Why.Row[] { new("cut") }, true, _start) : new(t, _t * Ms, _fuelRows.ToArray(), false, _start); _f = Array.Empty<int>(); _fuelRows.Clear(); break;
            }
        }
        static int _least(int[] v) => v.Length > 2 ? v[2] : 0;

        // One number, 1000 = one, is put together of all enrichments and multiplies the time once; here each has the share it brings.
        void Enrich(int all, int cutout)
        {
            double k = 4096; void Part(Why.Row r, double by) { if (by != 0) Times(r, (k + by) / k); k += by; }
            int fd12 = _f[9], fd40 = _f[10], full = _f[3], after = _f[4], accel = _f[5], cat = _f[6], warm = _f[7], less = _f[8]; bool idle = Bit(_f[11], 1);
            if (cutout != 0) { if (all != 4096) Times(Map((cutout & 2) != 0 ? 0xDC : 0xDA), all / 4096.0); return; } // some cylinders are switched off: the limiter or the protection of the catalyst
            if (Bit(fd40, 6)) Part(Map(0x16EC, 0x179C, 0x17E8, 0x17DE), warm - 4096); else if (Bit(fd12, 4)) Part(Map(0x1810, 0x17F4), warm - 4096);
            if (Bit(fd40, 1)) Part(Map(0x1B42, 0x1AE8), after);
            if (!idle) { if (accel > full && accel > cat) Part(new("accel"), accel); else if (full > accel && full > cat) Part(Map(0xD4E), full); else Part(Map(0x22E6, 0x22DE), cat); }
            Part(Map(0x1788, 0x177E), -less); if (idle) Part(Map(0x1F20), all - k);
            if (Math.Abs(all - k) > 1) Part(new("gap"), all - k);
        }
    }

    /// <summary>The bit of the coding that picks the usual set of spark tables. MS41.3 has no other.</summary>
    private bool Usual(int word) => (word >> 15 & 1) != 0 || !_known.Contains(20000 + 0xD62);
    // ---- spark, in steps of 0.375 degrees; from the wanted one on with a fraction
    private void Step(Why.Row r, double now) { if (Math.Abs(now - _s) > .001) _sparkRows.Add(r with { D = (now - _s) * Deg }); _s = now; }
    private void Spark(int[] v, double t)
    {
        int c = v[0], x = v[1]; bool Bit(int word, int n) => (word >> n & 1) != 0;
        if (c == 50)
        {
            _sparkRows.Clear(); _mode = v; int mode = v[2] & 7, early = mode is 1 or 2 ? 128 : v[3]; bool usual = Usual(v[7]);
            _s = x - (early - 128); _sparkRows.Add(Map(mode == 1 ? 0x1BAA : mode == 2 ? 0x1F30 : usual ? 0xE26 : 0xD62) with { D = Zero + _s * Deg }); Step(Map(0x11C8), x); return;
        }
        if (_mode.Length == 0) return; bool std = Usual(_mode[7]);
        switch (c)
        {
            case 51: Step(Map(0x27C), x); break;
            case 52: Step(Map(0x1BB0), x); break;
            case 53: Step(Map(0x1F56), x); break;
            case 54: Step(Map(0x1F48, 0x1F42), x); break;
            case 55: Step(Map(0x1BA4), x); break;
            case 56: Step(Map(0xFFC, 0x1140), x); break;
            case 57 or 66: Step(Map(0xFFC, 0x27A), x); break; // the third way of heating the catalyst takes a fixed share of the same table
            case 58: Step(Map(std ? 0x107C : 0x1048), x); break;
            case 59: Step(Map(std ? 0x1004 : 0xFBA, _cells.ContainsKey(20000 + 0x10FC) && !_cells.ContainsKey(20000 + 0x1184) ? 0x10FC : 0x1184), x); break;
            case 60: Step(Map(0x128C), x); break;
            case 61: Step(Map(0x1A16), x); break;
            case 62: Step(Map(0xF1E), x); break;
            case 63: Step(Map(!Bit(_mode[5], 2) ? 0x18EC : Bit(_mode[6], 12) ? 0x18DE : 0x18E4), x); break;
            case 64: Step(Map(0x18D8), x); break;
            case 65: Step(Map(0xF76, 0xF32), x); break;
            case 70: { double now = x >= 0 ? x : x & 0xFF; Step(new(now is 0 or 255 ? "limit" : "gap"), now); break; }
            case 71: Step(new("smooth"), x / 256.0); break;
            case 72:
            {
                Step(new("ask"), x / 256.0); bool start = (_mode[2] & 7) == 1; Step(new(start ? "fresh" : "knockAll"), _s - v.Skip(2).Average()); // every cylinder is held back by itself; the mean is the spark the window shows
                _spark = new(t, Zero + _s * Deg, _sparkRows.ToArray(), Start: start); _mode = Array.Empty<int>(); break;
            }
        }
    }
}
