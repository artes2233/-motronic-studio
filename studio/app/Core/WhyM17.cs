using System.Globalization;
using System.Text.Json;

namespace MotronicApp;

/// <summary>«Расчёт ЭБУ» for Motronic 1.3 and 1.7: puts together the notes of tools/worker12/why17.inc. A note carries the running value after a step, a step is the difference to the note
/// before, so the rows always add up to what the program gave out; what is not understood is shown as such and never filled in. The routine of the mask names every table by the place its
/// axes begin, the catalogue knows the same table by its number.</summary>
public sealed class WhyM17 : IWhy
{
    private const double Ms = .002; // a count of the injection is two microseconds
    private static double Deg(double raw) => 106.5 - .75 * raw;
    private readonly Dictionary<int, int> _heads = new();                                   // place of the axes -> number
    private readonly Dictionary<int, (int Addr, int Size, string Title)> _maps = new();
    private readonly Dictionary<int, (int Value, int[] Cells, double T)> _read = new();      // by number: what the program read last, and when
    private readonly int[] _meter; private readonly int _dead;
    private double _t; private (int Id, int Value)[] _values = Array.Empty<(int, int)>(); // the tables of this note as the program read them, 0 for one the catalogue does not hold

    public WhyM17(Block block)
    {
        using var d = JsonDocument.Parse(block.Json);
        var meter = new List<int>();
        foreach (var m in d.RootElement.GetProperty("maps").EnumerateArray())
        {
            int id = m.GetProperty("id").GetInt32(), addr = m.GetProperty("addr").GetInt32(), head = addr; var axes = m.GetProperty("axes").EnumerateArray().ToArray();
            foreach (var a in axes) head -= 2 + a.GetProperty("raw").GetArrayLength();
            if (axes.Length > 0) _heads.TryAdd(head, id);
            _maps[id] = (addr, m.GetProperty("rows").GetInt32() * m.GetProperty("cols").GetInt32() * m.GetProperty("bits").GetInt32() / 8, m.GetProperty("title").GetString() ?? "");
            if (block.M17 is { } b && (addr == b.Meter || addr == b.Meter + 8 || addr == b.Meter + 16)) meter.Add(id);
            if (block.M17 is { } k && addr == k.Dead) _dead = id;
        }
        _meter = meter.ToArray();
    }

    private static int[] Numbers(string s) => s.Split(',', StringSplitOptions.RemoveEmptyEntries).Select(x => int.Parse(x, CultureInfo.InvariantCulture)).ToArray();
    private Why.Row Map(int id, string kind = "map") => new(kind, id, C: _read.TryGetValue(id, out var r) ? r.Cells : null);
    /// <summary>Tables of a kind, by the beginning of their title, that the program read in the last second.</summary>
    private int[] Recent(Func<string, bool> title) => _read.Where(r => _t - r.Value.T < 1 && title(_maps[r.Key].Title)).Select(r => r.Key).ToArray();
    private Why.Row With(Why.Row r, IEnumerable<int> also) => also.Select(id => Map(id)).ToArray() is { Length: > 0 } w ? r with { With = w } : r;
    /// <summary>A step of its own kind, with the tables it takes its number from.</summary>
    private Why.Row Kind(string kind, int[] ids) => ids.Length == 0 ? new(kind) : With(Map(ids[0], kind), ids.Skip(1));

    public Why.View? Feed(string notes, double t)
    {
        _spark = _fuel = null; _t = t;
        foreach (var note in notes.Split(';', StringSplitOptions.RemoveEmptyEntries))
        {
            var parts = note[1..].Split('|'); var v = Numbers(parts[0]); var read = parts.Skip(1).Select(Numbers).Select(p => (Id: _heads.GetValueOrDefault(p[0]), Value: p.Length > 1 ? p[1] : -1)).ToArray();
            _values = read; Step(note[0], v, read.Select(r => r.Id).ToArray(), t);
        }
        return _spark == null && _fuel == null ? null : new(t, _spark, _fuel);
    }

    // ---- the product of the tables: a mantissa of 16 bits and an exponent, 65536 is one
    private readonly List<Why.Row> _chain = new();
    private double _chainOut = -1;
    private Why.Row[]? _product; // the last one that was finished: the product the mixture word used
    private (int In, int Factor, int B08, int B09, int B0A) _mix;
    private double _b, _productIs = -1;
    private (int Word, Why.Row[] Rows)? _k;
    // ---- the injection
    private readonly List<Why.Row> _steps = new();
    private double _made; private bool _on;
    // ---- the spark
    private readonly List<Why.Row> _aim = new(); private int _sum, _from = -1; private bool _aiming;
    private readonly List<int> _sums = new(); // the running value after each row
    private void Aim(int from) { _aim.Clear(); _sums.Clear(); _sum = _from = from; _aiming = true; _aim.Add(new("base17", D: Deg(from))); _sums.Add(from); }
    /// <summary>The sum is not where the last table left it. Back at a value it had before: the program set aside what came after, and so do the rows. Otherwise a step not understood.</summary>
    private void Jump(int to, int[] tables)
    {
        int back = _sums.LastIndexOf(to);
        if (back >= 0) { _aim.RemoveRange(back + 1, _aim.Count - back - 1); _sums.RemoveRange(back + 1, _sums.Count - back - 1); }
        else { _aim.Add(With(new Why.Row("gap", D: -.75 * (to - _sum)), tables.Where(i => i > 0))); _sums.Add(to); }
        _sum = to;
    } private (int Raw, Why.Row[] Rows)? _target;
    private Why.Sum? _spark, _fuel;

    /// <summary>The table of a factor of the product: the one of those read for it whose value gives the factor, as a share of 128 or as one plus that.</summary>
    private Why.Row Factor(int[] tables, double x)
    {
        foreach (var (id, value) in _values.Reverse()) if (Math.Abs(value / 128.0 - x) < .006 || Math.Abs((value + 128) / 128.0 - x) < .006)
            return id == 0 ? new("unlisted", X: x) : With(Map(id) with { X = x }, _values.Where(o => o.Id != id && o.Id > 0 && o.Value == 0).Select(o => o.Id)); // a table read as zero beside it: its share, it made the addition nothing
        return new(Math.Abs(x * 128 - Math.Round(x * 128)) < .02 ? "const17" : "gap", X: x); // a whole number of 128ths that no table gave: a number of the calibration or of the memory
    }

    private void Step(char tag, int[] v, int[] tables, double t)
    {
        switch (tag)
        {
            case 't': if (_heads.TryGetValue(v[0], out int id)) { var m = _maps[id]; _read[id] = (v[1], v.Skip(2).Select(a => a - m.Addr).Where(a => a >= 0 && a < m.Size).Distinct().OrderBy(a => a).ToArray(), t); } break;
            case 'u': if (_heads.TryGetValue(v[0], out int again) && _read.TryGetValue(again, out var was)) _read[again] = was with { T = t }; break;

            case 'm':
            {
                double @in = v[0] * Math.Pow(2, v[1]), @out = v[2] * Math.Pow(2, v[3]);
                if (_chain.Count == 0 || Math.Abs(@in - _chainOut) > .5)
                {
                    _chain.Clear(); double start = @in / 65536;
                    var first = _values.Reverse().Where(r => Math.Abs(r.Value / 128.0 - start) < .006).Select(r => (int?)r.Id).FirstOrDefault();
                    // it begins with the correction by the air temperature; read long before, it is found among all the tables read of late
                    // times a factor of the calibration that the coding of the box picks, 128 is one
                    var air = Recent(x => x.StartsWith("Топливо: поправка на температуру воздуха", StringComparison.Ordinal)).ToArray(); double coding = 1;
                    if (first is null) foreach (var i in air) { double by = start / (_read[i].Value / 128.0) * 128; if (_read[i].Value > 0 && Math.Abs(by - Math.Round(by)) < .02 && by is > 64 and < 256) { first = i; coding = Math.Round(by) / 128; break; } }
                    _chain.Add(first is int s ? (s > 0 ? Map(s) : new Why.Row("unlisted")) with { X = start / coding }
                        : With(new Why.Row("gap", X: start), Recent(x => x.StartsWith("Топливо: поправка на температуру воздуха", StringComparison.Ordinal) || x.StartsWith("Прогрев", StringComparison.Ordinal) || x.StartsWith("После пуска", StringComparison.Ordinal) || x.StartsWith("Горячий пуск", StringComparison.Ordinal)))); // worked out before, of the tables it may come from
                    if (coding != 1) _chain.Add(new("variant17", X: coding));
                }
                if (@in > 0) _chain.Add(Factor(tables, @out / @in)); _chainOut = @out; break;
            }
            case 'w': _mix = (v[0], v[1], v[2], v[3], v[4]); break;
            case 'v':
            {
                _b = v[0] * Math.Pow(2, v[1]) / 65536;
                // the program works the product out less often than the word: the same product again keeps its steps
                if (_chain.Count > 0 && Math.Abs(_chainOut / 65536 - _b) < 1e-9) { _product = _chain.ToArray(); _productIs = _b; }
                else if (_productIs != _b) _product = new[] { new Why.Row("gap", X: _b) };
                _chain.Clear(); _chainOut = -1; break;
            }
            case 'W':
            {
                // the word: (08 + 0A - the one of the calibration) with 09, times the learnt factor, times the product; 65536 is one, the exponent goes to 59
                var rows = new List<Why.Row>(); double all = _mix.In / 32768.0, own = (_mix.In - (_mix.B0A - 128) * 256) / 32768.0;
                rows.Add(new("lambda", X: own)); if (own > 0) rows.Add(new("learnt17", X: all / own)); rows.Add(new("learnt40", X: _mix.Factor / 128.0));
                rows.AddRange(_product ?? new[] { new Why.Row("gap", X: _b) });
                double should = all * _mix.Factor / 128.0 * _b, word = v[0] * Math.Pow(2, v[1]) / 65536;
                if (Math.Abs(should - word) > word * .002 + 3e-5) rows.Add(new("gap", X: should > 0 ? word / should : null)); // held at its top, or a step not understood
                _k = (v[0], rows.ToArray()); break;
            }

            case 'b':
                _steps.Clear(); _on = true; _made = v[0];
                _steps.Add(With(new Why.Row("base", Ms: v[0] * Ms), _meter.Concat(Recent(x => x.StartsWith("Сглаживание нагрузки", StringComparison.Ordinal) || x.StartsWith("Предел нагрузки", StringComparison.Ordinal)))));
                _kOf = v[1]; break;
            case 'x':
                if (!_on) break;
                if (_k is { } k && k.Word == _kOf) { _steps.AddRange(k.Rows); double should = _made * k.Rows.Where(r => r.X is not null).Aggregate(1.0, (p, r) => p * r.X!.Value); if (Math.Abs(should - v[0]) > 1.5) _steps.Add(new("gap", X: should > 0 ? v[0] / should : null)); }
                else _steps.Add(new("gap", X: _made > 0 ? v[0] / _made : null));
                _made = v[0]; break;
            case 'a': if (_on && v[0] != _made) { _steps.Add(Kind("accel", Recent(x => x.StartsWith("Разгон:", StringComparison.Ordinal))) with { X = _made > 0 ? v[0] / _made : null }); _made = v[0]; } break;
            case 'l': if (_on && v[0] != _made) { _steps.Add(new("lambdaAdd", Ms: (v[0] - _made) * Ms)); _made = v[0]; } break;
            case 'o': if (_on && v[0] != _made) { var co = Recent(x => x.Contains("регулировка CO", StringComparison.Ordinal)); _steps.Add((co.Length > 0 ? With(Map(co[0]), co.Skip(1)) : new Why.Row("co")) with { Ms = (v[0] - _made) * Ms }); _made = v[0]; } break;
            case 'n': if (_on && v[0] != _made) { _steps.Add(new(v[0] > _made ? "min" : "gap", Ms: (v[0] - _made) * Ms)); _made = v[0]; } break;
            case 'g':
            {
                if (!_on) break;
                if (v[0] != _made) _steps.Add(new(Math.Abs(v[0] - 2 * _made) <= 1 ? "double" : "gap", X: _made > 0 ? v[0] / _made : null));
                _steps.Add((_dead > 0 ? Map(_dead) : new Why.Row("gap")) with { Ms = (5 * v[1] + 1) * Ms });
                _fuel = new(v[3] / 1000.0, (v[0] + 5 * v[1] + 1) * Ms, _steps.ToArray(), false, v[2] != 0); _steps.Clear(); _on = false; break;
            }
            case 'z': _fuel = new(t, 0, new[] { new Why.Row("cut") }, true); _steps.Clear(); _on = false; break;

            case 'Z': Aim(v[0]); break;
            case 'T':
            {
                // the late programs begin the sum without the place Z: a table added to the number it begins from, after a finished spark or where a sum breaks off, is a new one
                if (!_aiming || v[1] != _sum && v[1] == _from) Aim(v[1]);
                if (v[1] != _sum) Jump(v[1], tables);
                int now = Math.Clamp(v[1] - (v[0] - v[2]), 0, 255);
                // the table is the last one read that gave this very number; a number that changes nothing and comes from no table needs no row
                int at = Array.FindLastIndex(_values, r => r.Value == v[0]);
                if (at >= 0 || now != v[1]) { _aim.Add((at < 0 ? new Why.Row("gap") : _values[at].Id > 0 ? Map(_values[at].Id) : new Why.Row("unlisted")) with { D = -.75 * (now - v[1]) }); _sums.Add(now); }
                _sum = now; break;
            }
            case 'G': if (_aiming) { if (v[0] != _sum) Jump(v[0], tables); _target = (v[0], _aim.ToArray()); _aiming = false; } break;
            case 'S':
            {
                if (_target is not { } g) break;
                int smooth = v[0], jump = v[1], asked = v[2], given = v[3]; var rows = new List<Why.Row>(g.Rows);
                if (smooth != g.Raw) rows.Add(new("smooth", D: -.75 * (smooth - g.Raw)));
                if (asked != smooth) rows.Add(Kind(jump != 0 ? "tipAngle" : "gap", jump != 0 ? Recent(x => x.StartsWith("Резкое нажатие газа: с какого", StringComparison.Ordinal)) : Array.Empty<int>()) with { D = -.75 * (asked - smooth) });
                if (given != asked) rows.Add(new("limit", D: -.75 * (given - asked)));
                _spark = new(t, Deg(given), rows.ToArray()); break;
            }
        }
    }
    private int _kOf;
}
