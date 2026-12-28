using System.Globalization;
using System.Text.Json;

namespace MotronicApp;

public interface IWhy { Why.View? Feed(string notes, double t); }

/// <summary>The same for the 80C196KB programs, 413, M3, 404 and 484: puts together the notes of tools/worker12/why196.inc. A note carries the running value after a step and the tables read for it,
/// so a step is the difference to the note before. What does not add up is shown as such and never filled in.</summary>
public sealed class WhyFrame : IWhy
{
    private readonly Dictionary<int, (int Addr, int Size, int Width)> _maps = new();
    private readonly Dictionary<int, int> _heads = new(); // where the axes of a table begin: the program names it by that, the catalogue by its number
    private readonly double _zero; private readonly bool _v8;

    public WhyFrame(Block block)
    {
        _v8 = block.Proto!.Tele == "404"; _zero = _v8 ? 54 : 78;
        using var d = JsonDocument.Parse(block.Json);
        foreach (var m in d.RootElement.GetProperty("maps").EnumerateArray())
        {
            int width = m.GetProperty("bits").GetInt32() / 8;
            int id = m.GetProperty("id").GetInt32(), addr = m.GetProperty("addr").GetInt32(), head = addr; var axes = m.GetProperty("axes").EnumerateArray().ToArray();
            foreach (var a in axes) head -= 2 + a.GetProperty("raw").GetArrayLength();
            if (axes.Length > 0) _heads.TryAdd(head, id);
            _maps[id] = (addr, m.GetProperty("rows").GetInt32() * m.GetProperty("cols").GetInt32() * width, width);
        }
    }

    private static int[] Numbers(string s) => s.Split(',').Select(x => int.Parse(x, CultureInfo.InvariantCulture)).ToArray();
    private static bool Near(double a, double b, double by) => Math.Abs(a - b) <= by;
    private Why.Row Cell(string kind, int addr)
    {
        foreach (var (id, m) in _maps) if (addr >= m.Addr && addr < m.Addr + m.Size) return new(kind, id, C: new[] { (addr - m.Addr) / m.Width });
        return new(kind);
    }
    private Why.Row Tables(string[] parts, double? d = null, double? x = null)
    {
        var t = parts.Skip(1).Select(p =>
        {
            var v = Numbers(p);
            if (!_heads.TryGetValue(v[0], out int id)) return new Why.Row("gap"); var m = _maps[id];
            return new Why.Row("map", id, C: v.Skip(1).Select(a => a - m.Addr).Where(a => a >= 0 && a < m.Size).Select(a => a / m.Width).Distinct().OrderBy(a => a).ToArray());
        }).ToArray();
        return t.Length == 0 ? new("gap", D: d, X: x) : t[0] with { D = d, X = x, With = t.Length > 1 ? t[1..] : null };
    }

    // ---- spark: 0.75 degrees a step, more is later
    private List<Why.Row> _aim = new(), _late = new();
    private (int Raw, Why.Row[] Rows)? _target;
    private int _sum, _now, _late0;
    // ---- mixture and injection
    private List<Why.Row> _chain = new();
    private (double Value, Why.Row[] Rows)? _total;
    private double _product, _load, _smooth, _x, _made, _tip, _learnt; private bool _crank;
    private readonly List<Why.Row> _steps = new();
    private Why.Sum? _spark, _fuel;

    public Why.View? Feed(string notes, double t)
    {
        _spark = _fuel = null;
        foreach (var note in notes.Split(';', StringSplitOptions.RemoveEmptyEntries)) { var parts = note[1..].Split('|'); Step(note[0], Numbers(parts[0]), parts); }
        return _spark == null && _fuel == null ? null : new(t, _spark, _fuel);
    }

    /// <summary>Degrees of a step of the target, and the new running value.</summary>
    private double Aim(int now) { double d = (_sum - now) * .75; _sum = now; return d; }
    private double Late(int now) { double d = (_now - now) * .75; _now = now; return d; }

    private void Step(char tag, int[] v, string[] parts)
    {
        const double ms = 1 / 500.0;
        switch (tag)
        {
            case 'Z': _aim = new(); _sum = v[0]; if (!Near(_zero, v[0] * .75, .01)) _aim.Add(new("ref", 1337, _zero - v[0] * .75)); break;
            case 'T': _aim.Add(Tables(parts, Aim(v[0]))); break;
            case 'N': _aim.Add(Cell("map", v[1]) with { D = Aim(v[0]) }); break;
            case 'V': _aim.Add(new("live", D: Aim(v[0]))); break;
            case 'O': _aim.Add(new("shift", D: Aim(v[0]))); break;
            case 'G': if (v[0] != _sum) _aim.Add(new(v[1] is 0 or 255 && (_sum < 0 || _sum > 255) ? "limit" : "gap", D: Aim(v[0]))); _target = (v[0], _aim.ToArray()); break;
            case 'F': _late = new(); _now = _late0 = v[1]; break;
            case 'W': _late.Add(new("live", D: Late(v[0]))); break;
            case 'P' or 'Y': { double d = Late(v[0]); if (d != 0) { int i = _late.FindIndex(r => r.K == "knock"); if (i < 0) _late.Add(new("knock", D: d)); else _late[i] = _late[i] with { D = _late[i].D + d }; } break; }
            case 'L': _late.Add(new("ask", D: Late(v[0]))); break;
            case 'U': _late.Add(Cell("idle", v[1]) with { D = Late(v[0]) }); break;
            case 'S': Spark(v); break;

            // The mixture. The number the program starts from stands for one when it is 128.
            case 'k': _chain = new(); _product = v[0] / 128.0; if (v[0] != 128) _chain.Add(Cell("map", v[1]) with { X = _product }); break;
            case 'm':
            {
                double now = v[0] * Math.Pow(2, v[1]), x = _product > 0 ? now / _product : 1; _product = now;
                _chain.Add(v[2] switch { 5 => new("live", X: x), 6 => new("knockFuel", X: x), 7 or 8 => Cell("map", v[3]) with { X = x }, 9 when parts.Length == 1 => new("fade", X: x), _ => Tables(parts, x: x) }); break;
            }
            case 'd': _total = (v[0] * Math.Pow(2, v[1]), _chain.ToArray()); break;

            // The injection itself, in steps of two microseconds.
            case 'c': _steps.Clear(); _crank = true; _load = _smooth = _made = v[0]; _steps.Add(new("crank", Ms: v[0] * ms)); break;
            case 'b': _steps.Clear(); _crank = false; _load = _smooth = _made = v[0]; _steps.Add(new("base", 1001, Ms: v[0] * ms)); break;
            case 's': Times("filter", v[0]); _smooth = v[0]; break;
            case 'a': Times("accel", v[0], v[1]); break;
            case 'x':
                if (_total is { } m)
                {
                    _steps.AddRange(m.Rows); double should = _made * m.Value;
                    if (!Near(should, v[0], 2 + should * .002)) _steps.Add(new("gap", X: should > 0 ? v[0] / should : null)); _made = v[0];
                }
                else Times("gap", v[0]);
                break;
            case 'r': Times("again", v[0], v[1]); break;
            case 'l': _tip = v[1]; _learnt = v[0] - v[1] - _made; if (_learnt != 0) _steps.Add(new("learntAdd", Ms: _learnt * ms)); if (_tip != 0) _steps.Add(new("tip", Ms: _tip * ms)); _made = v[0]; break;
            case 'n':
            {
                if (v[0] != _made) _steps.Add(new(v[0] > _made ? "min" : "gap", Ms: (v[0] - _made) * ms));
                // The injector chip has the last word: it multiplies by the share of the cylinder and by the correction of the oxygen sensor, a V8 has one for each bank. 8000 is one, 65536 is another one on top.
                double one = 1 + (v[1] - 32768) / 65536.0, two = 1 + (v[2] - 32768) / 65536.0, lam = _crank ? 1 : _v8 ? (one + two) / 2 : one, own = _crank ? 1 : 1 + (v[6] - 128) / 256.0;
                if (own != 1) _steps.Add(new("map", 1457, X: own, C: new[] { v[3] }));
                if (!_crank) _steps.Add(new("lambda", X: lam, With: _v8 ? new Why.Row[] { new("bank1", X: one - 1), new("bank2", X: two - 1) } : null));
                _fuel = new(v[5] / 1000.0, v[0] * lam * own * ms, _steps.ToArray(), false, v[4] != 0, v[3]); _steps.Clear(); break;
            }
            case 'z': _steps.Clear(); _fuel = new(v[2] / 1000.0, 0, new[] { new Why.Row("cut") }, true, v[1] != 0, v[0]); break;
        }
    }
    private void Times(string kind, double now, int addr = 0)
    {
        if (now != _made) _steps.Add((addr > 0 ? Cell(kind, addr) : new(kind)) with { X = _made > 0 ? now / _made : null }); _made = now;
    }

    private void Spark(int[] v)
    {
        double Deg(double raw) => _zero - .75 * raw;
        var rows = new List<Why.Row>();
        if (_target is { } g && g.Raw == v[1]) rows.AddRange(g.Rows); else rows.Add(new("gap", D: Deg(v[1])));
        if (_late0 != v[1]) rows.Add(new("smooth", D: (v[1] - _late0) * .75));
        rows.AddRange(_late); if (_now != v[0]) rows.Add(new("limit", D: (_now - v[0]) * .75));
        _late = new(); _spark = new(v[5] / 1000.0, Deg(v[0]), rows.ToArray(), Channel: (v[3] + v[4]) % (_v8 ? 8 : 6));
    }
}
