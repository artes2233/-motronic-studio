using System.Globalization;
using System.Text.Json;

namespace MotronicApp;

/// <summary>«Расчёт ЭБУ» for Siemens MS40.0 and MS40.1: puts together the notes of the marks in tools/worker12/ms40.inc. A note carries the running value of the program at one place
/// of its code: the time of the injection in 4 us, the factor of the mixture (4096 is one) or the spark (0.375 degrees, more is earlier). A step is the difference to the note before.
/// Which table a step comes from was read in the code: the program loads a pointer to the table just before it. What does not add up is shown as such and never filled in.</summary>
public sealed class WhyMs40 : IWhy
{
    private const double Ms = .004, Deg = .375, Zero = -23.625;
    private sealed record Table(int Id, int Addr, int Size, int Width);
    private readonly List<Table> _maps = new();
    private readonly bool _late;
    // The tables of each program. The numbers differ between MS40.0 and MS40.1; the codes of the notes are the same where the step is the same.
    private readonly int _startFuel = 405, _afterStart = 404, _afterStartFade = 402, _idleFuel, _warm, _warmEarly, _startSpark = 409, _idleSpark;
    private readonly int[] _idleWith;

    public WhyMs40(Block block)
    {
        _late = block.Id == "ms40_1";
        using var d = JsonDocument.Parse(block.Json);
        foreach (var m in d.RootElement.GetProperty("maps").EnumerateArray())
        {
            int width = m.GetProperty("bits").GetInt32() / 8;
            _maps.Add(new(m.GetProperty("id").GetInt32(), m.GetProperty("addr").GetInt32(), m.GetProperty("rows").GetInt32() * m.GetProperty("cols").GetInt32() * width, width));
        }
        (_idleFuel, _warm, _warmEarly, _idleSpark) = _late ? (519, 317, 313, 521) : (520, 311, 308, 522);
        _idleWith = _late ? Array.Empty<int>() : new[] { 524, 523 }; // MS40.0 brings the correction by the speed of the idle into its idle spark; MS40.1 adds it as a step of its own
    }

    private Why.Row Cell(string kind, int addr)
    {
        foreach (var m in _maps) if (addr >= m.Addr && addr < m.Addr + m.Size) return new("map", m.Id, C: new[] { (addr - m.Addr) / m.Width });
        return new(kind);
    }
    private Why.Row Map(int id, int[]? with = null) => new("map", id, With: with?.Select(i => new Why.Row("map", i)).ToArray());
    /// <summary>The four cells of a table the program read, from its pointer and the row, column and width it found.</summary>
    private Why.Row Read(int[]? c, int fallback)
    {
        if (c == null) return new("map", fallback);
        var m = _maps.FirstOrDefault(x => x.Addr == c[1]);
        if (m == null) return new("map", fallback);
        int at = c[2] * c[4] + c[3], cells = m.Size / m.Width;
        return new("map", m.Id, C: new[] { at, at + 1, at + c[4], at + c[4] + 1 }.Where(x => x >= 0 && x < cells).Distinct().ToArray());
    }

    // ---- injection: the time in 4 us, then the factor of the mixture, 4096 = one
    private readonly List<Why.Row> _fuelRows = new();
    private int _t, _f, _tBefore, _tip, _trim, _trimAt, _prevF; private bool _start, _fuelOn; private int[]? _fuelCells;
    // ---- spark
    private readonly List<Why.Row> _sparkRows = new();
    private int _s, _prevS, _sparkFlags; private bool _sparkOn; private int[]? _sparkCells;
    private Why.Sum? _spark, _fuel;

    public Why.View? Feed(string notes, double t)
    {
        _spark = _fuel = null;
        foreach (var note in notes.Split(';', StringSplitOptions.RemoveEmptyEntries))
        {
            if (note[0] != 'n') continue;
            var v = note[1..].Split(',').Select(x => int.Parse(x, CultureInfo.InvariantCulture)).ToArray();
            if (v[0] < 50) Fuel(v, t); else if (v[0] < 90) Spark(v, t); else if (v[0] == 90) _fuelCells = v; else _sparkCells = v;
        }
        return _spark == null && _fuel == null ? null : new(t, _spark, _fuel);
    }

    private static bool Near(double a, double b, double by) => Math.Abs(a - b) <= by;
    private void Times(Why.Row r, int now) { if (now != _t) _fuelRows.Add(r with { X = _t > 0 ? (double)now / _t : null }); _t = now; }
    private void Adds(Why.Row r, int now) { if (now != _t) _fuelRows.Add(r with { Ms = (now - _t) * Ms }); _t = now; }
    private void Factor(Why.Row r, int now) { if (now != _f) _fuelRows.Add(r with { X = _f > 0 ? (double)now / _f : null }); _f = now; }

    private void Fuel(int[] v, double t)
    {
        int c = v[0], x = v.Length > 1 ? v[1] : 0;
        if (c == 1)
        {
            _fuelRows.Clear(); _fuelOn = true; _start = (v[2] & 0x80) != 0; _t = x; _tip = _trim = 0; _f = 4096;
            _fuelRows.Add((_start ? new Why.Row("crank", _startFuel) : Read(_fuelCells, _late ? 202 : 203)) with { Ms = x * Ms });
            _prevF = c; return;
        }
        if (!_fuelOn) return;
        switch (c)
        {
            case 2: Times(new("learnt40"), x); break;
            case 3: Adds(new("learntAdd"), x); break;
            case 10:
            {
                // The oxygen sensor: its register around one half, plus a half. For a while after the start the register holds 0.2 more and the half is 0.3 (MS40.1: a number of
                // table 310); then the program takes the 0.2 out of the register and the half is a half again (73C9, MS40.1 79A5). The two rows together are the factor.
                int lam = (v[2] >> 4) + 0x800; _tBefore = _t; _f = 4096;
                Factor(new("lambda"), lam); Factor(_late ? Map(310) : new("lambdaStart"), x); break;
            }
            case 11 or 14: Factor(new("accel"), x); break;
            case 12: Factor(Map(_afterStart, new[] { _afterStartFade }), x); break;
            case 13: Factor(Map(_warm, new[] { _warmEarly }), x); break;
            case 15 or 16: Factor(new("gap"), x); break; // only marks the way the program took
            case 17: Factor(_prevF switch { 15 => new("decel"), 16 => Map(_idleFuel), _ => new("accel") }, x); break;
            case 18:
            {
                double should = Math.Min(65535, (long)_tBefore * _f >> 12);
                if (!Near(should, x, 1)) _fuelRows.Add(new("gap", X: should > 0 ? x / should : null));
                _t = x; break;
            }
            case 19: Adds(new("again"), x); break;
            case 20: Times(Cell("gap", v[2]), x); break;
            case 21: Adds(Cell("gap", v[2]), x); break;
            case 22: if (x != _t) Adds(new("gap"), x); _tip = _prevF == 21 ? v[2] : 0; break; // the extra pulse of a sudden step, given out apart
            case 23: _trimAt = x >= 0xA00 && x < 0xA11 ? (_late ? 0xCDC2 : 0xDDEC) + x - 0xA00 : x; break; // at reset the program copies 17 bytes of the file to 0A00: the trims of the cylinders are its 6th to 11th
            case 24: _trim = x; break;
            case 25: Times(new("gap"), x); break;
            case 26: Adds(Cell("min", v[2]), x); break;
            case 27:
            {
                if (x != _t) Adds(new("gap"), x);
                if (_trim != 0) _fuelRows.Add(Cell("cyl", _trimAt) with { Ms = _trim * Ms });
                if (_tip != 0 && !_start) _fuelRows.Add(new("tip", Ms: _tip * Ms));
                _fuel = new(t, (x + _trim + (_start ? 0 : _tip)) * Ms, _fuelRows.ToArray(), false, _start, v[2] % 6);
                _fuelOn = false; break;
            }
        }
        _prevF = c;
    }

    private void Step(Why.Row r, int now) { if (now != _s) _sparkRows.Add(r with { D = (now - _s) * Deg }); _s = now; }
    private void Spark(int[] v, double t)
    {
        int c = v[0], x = v[1];
        if (c == 50)
        {
            _sparkRows.Clear(); _sparkOn = true; _sparkFlags = v[2]; _s = x;
            bool start = (v[2] & 0x80) != 0, idle = (v[2] & 8) != 0;
            var b = start ? Map(_startSpark) : idle ? Map(_idleSpark, _idleWith) : Read(_sparkCells, 205);
            _sparkRows.Add(b with { D = Zero + x * Deg }); _prevS = c; return;
        }
        if (!_sparkOn) return;
        Why.Row None() => new("gap"); // a mark of the way: nothing is added there
        switch (c)
        {
            // MS40.0
            case 51: Step(Map(208), x); break;
            case 52: Step(Map(211), x); break;
            case 53: Step(None(), x); break;
            case 54: Step(_prevS == 52 ? Map(212) : Map(408), x); break; // at idle: what is left of the correction by the rise of the speed at the start
            case 55: Step(_prevS == 54 ? new("tipAngle") : None(), x); break;
            case 56: Step(Map(107), x); break;
            case 57: Step(Map(206), x); break;
            case 58 or 74: Step(new("held"), x); break;
            // MS40.1
            case 60: Step(Map(410), x); break;
            case 61: Step(Map(524), x); break;
            case 62: Step(Map(208), x); break;
            case 63: Step(Map(211, new[] { 212 }), x); break;
            case 64: Step(Map(523), x); break;
            case 65: Step(_prevS == 64 ? None() : Map(408), x); break;
            case 66 or 73: Step(None(), x); break;
            case 67: Step(_prevS == 60 ? None() : new("tipAngle"), x); break;
            case 68: Step(Map(110), x); break;
            case 69: Step(Map(206), x); break;
            case 72: Step(Cell("gap", v[2]), x); break;
            // both: the spark the program keeps, then the retard of this cylinder for knock
            case 70: Step(_prevS == 73 ? new("ask") : new("smooth"), x); break;
            case 71:
            {
                int late = unchecked((sbyte)(byte)x), now = Math.Clamp(_s + late, 0, 255);
                if (now != _s) _sparkRows.Add(new("knock", D: (now - _s) * Deg));
                _spark = new(t, Zero + now * Deg, _sparkRows.ToArray(), Start: (_sparkFlags & 0x80) != 0, Channel: v[2] % 6);
                _sparkOn = false; break;
            }
        }
        _prevS = c;
    }
}
