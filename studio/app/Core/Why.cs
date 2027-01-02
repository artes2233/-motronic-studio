using System.Globalization;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace MotronicApp;

/// <summary>Puts together the notes of tools/worker12/why.inc: which tables and corrections made the last spark and the last injection of 405, 403 and 400.
/// Every step is the arithmetic of the factory program. What does not add up is shown as such and never filled in.</summary>
public sealed class Why : IWhy
{
    /// <param name="K">What it is: map, retard, smooth, gap... The window has the words for it.</param>
    /// <param name="D">Degrees this step adds to the spark.</param><param name="X">How many times it changes the injection.</param><param name="Ms">Milliseconds it adds.</param>
    /// <param name="With">Another table of the same step: a share, a correction by time.</param>
    public sealed record Row(string K, int Id = 0, double? D = null, double? X = null, double? Ms = null, int[]? C = null, Row[]? With = null);
    public sealed record Sum(double T, double Value, Row[] Rows, bool Cut = false, bool Start = false, int Channel = 0);
    public sealed record View(double T, Sum? Spark, Sum? Fuel);

    private sealed record Map(int Id, int Addr, int Size, int Width);
    private readonly Dictionary<int, Map> _heads = new();
    private readonly List<Map> _maps = new();
    private static readonly JsonSerializerOptions Plain = new(JsonSerializerDefaults.Web) { DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull };

    public static IWhy? For(Block b) => b.Full ? new Why(b) : b.Proto is { Tele: "413" or "404" } ? new WhyFrame(b) : b.Siemens ? new WhyMs40(b) : b.Ms41 ? new WhyMs41(b) : b.M17 != null ? new WhyM17(b) : null;
    public Why(Block block)
    {
        using var d = JsonDocument.Parse(block.Json);
        foreach (var m in d.RootElement.GetProperty("maps").EnumerateArray())
        {
            int width = m.GetProperty("bits").GetInt32() / 8, addr = m.GetProperty("addr").GetInt32(), head = addr;
            var map = new Map(m.GetProperty("id").GetInt32(), addr, m.GetProperty("rows").GetInt32() * m.GetProperty("cols").GetInt32() * width, width);
            _maps.Add(map);
            var axes = m.GetProperty("axes").EnumerateArray().ToArray();
            foreach (var a in axes) head -= 2 + a.GetProperty("raw").GetArrayLength();
            if (axes.Length > 0) _heads.TryAdd(head, map);
        }
    }

    private Row Cell(int cpu)
    {
        int a = cpu - 0x8000;
        foreach (var m in _maps) if (a >= m.Addr && a < m.Addr + m.Size) return new("map", m.Id, C: new[] { (a - m.Addr) / m.Width });
        return new("map");
    }
    private Row[] Tables(string[] parts) => parts.Skip(1).Select(p =>
    {
        var v = Numbers(p);
        return _heads.TryGetValue(v[0] - 0x8000, out var m) ? new Row("map", m.Id, C: v.Skip(1).Select(x => x - 0x8000 - m.Addr).Where(x => x >= 0 && x < m.Size).Select(x => x / m.Width).Distinct().OrderBy(x => x).ToArray()) : new Row("map");
    }).ToArray();
    private static int[] Numbers(string s) => s.Split(',').Select(x => int.Parse(x, CultureInfo.InvariantCulture)).ToArray();
    private static Row Join(Row[] t, string kind, double? d = null, double? x = null) => t.Length == 0 ? new(kind == "map" ? "gap" : kind, D: d, X: x) : t[0] with { K = kind, D = d, X = x, With = t.Length > 1 ? t[1..] : null };
    private static short Signed(int v) => unchecked((short)v);
    private static bool Near(double a, double b, double by) => Math.Abs(a - b) <= by;

    // ---- spark
    private List<Row> _aim = new();
    private (int Raw, Row[] Rows)? _target;
    private double _sum; // of the target, in units of 0.75 degrees counted towards later
    private readonly List<Row> _late = new();
    // ---- injection
    private List<Row> _chain = new();
    private (int Value, Row[] Rows, double Product)? _mix, _next, _total;
    private double _product = 1, _base, _smooth, _accel = 1, _count = 1, _learned, _extra, _used = 1, _x;
    private Row? _countCell;
    private Row[] _rows = Array.Empty<Row>();
    private bool _crank, _known;
    private int _word;
    private Sum? _spark, _fuel;

    /// <summary>The notes of a frame. Returns the last finished spark and injection of it.</summary>
    public View? Feed(string notes, double t)
    {
        _spark = _fuel = null;
        foreach (var note in notes.Split(';', StringSplitOptions.RemoveEmptyEntries))
        {
            var parts = note[1..].Split('|');
            Step(note[0], Numbers(parts[0]), parts);
        }
        return _spark == null && _fuel == null ? null : new(t, _spark, _fuel);
    }
    public static byte[] Pack(View v) => JsonSerializer.SerializeToUtf8Bytes(v, Plain);

    private void Step(char tag, int[] v, string[] parts)
    {
        switch (tag)
        {
            // The target: tables count 30 as zero, a unit is 0.75 degrees.
            case 'Z': _aim = new(); _sum = v[0]; if (v[0] != 104) _aim.Add(new("ref", 319, (104 - v[0]) * .75)); break;
            case 'I' or 'A': _aim.Add(Join(Tables(parts), "map", (v[0] - 30) * .75)); _sum += 30 - v[0]; break;
            case 'R': { int late = v[1] >> 8; _aim.Add(Join(Tables(parts).Reverse().ToArray(), "retard", -late * .75, v[0] / 256.0)); _sum += late; break; }
            case 'C': _aim.Add(Cell(v[1]) with { D = (v[0] - 30) * .75 }); _sum += 30 - v[0]; break;
            case 'V': _aim.Add(new("live", D: (v[0] - 30) * .75)); _sum += 30 - v[0]; break;
            case 'G':
                if (!Near(Math.Clamp(_sum, 0, 255), v[0], .1)) _aim.Add(new("gap", D: (_sum - v[0]) * .75)); else if (_sum is < 0 or > 255) _aim.Add(new("limit", D: (_sum - v[0]) * .75));
                _target = (v[0], _aim.ToArray()); break;
            case 'F': _late.Clear(); break;
            case 'E': _late.RemoveAll(r => r.K != "smooth"); break;
            case 'W': _late.Add(new("live", D: -v[0] * .75)); break;
            case 'P': if (v[0] != 0) _late.Add(new("hot", 59, -v[0] * .75)); break;
            case 'Y': _late.Add(Cell(v[1]) with { D = -v[0] * .75 }); break;
            case 'U': _late.Add(Cell(v[1]) with { K = "idle", D = -v[0] * .75 }); break;
            case 'X': _late.Add(new("ask", D: double.NaN)); break;
            case 'S': Spark(v); break;

            // The mixture: a product of factors, 1.0 when nothing is to be added.
            case 'K': _chain = new(); _product = v[0] / 128.0; if (v[0] != 128) _chain.Add(Cell(v[1]) with { X = v[0] / 128.0 }); break;
            case 'M':
            {
                double x = v[1] * (v[2] != 0 ? 2.0 : 1) / (v[0] switch { 0x9861 => 2048, 0x9877 or 0x9887 or 0x98AA or 0x98E9 or 0x9A73 => 65536, 0x98C3 or 0x98D9 or 0x9A30 => 4096, _ => 32768 });
                _product *= x; _chain.Add(v[0] == 0x9B8A ? new("live", X: x) : v[0] == 0x9B61 ? new("cool", 432, X: x) : v[0] == 0x98AA ? new("map", 324, X: x) : v[0] == 0x9A73 ? new("map", 480, X: x) : Join(Tables(parts), "map", x: x));
                break;
            }
            case 'D': _mix = (v[0], _chain.ToArray(), _product); break;
            case 'Q':
            {
                var rows = _mix?.Rows ?? new[] { new Row("gap") }; double fast = (v[3] - 32768) / 32768.0, slow = (v[1] - 32768) / 32768.0, learnt = Signed(v[2]) / 32768.0;
                var lam = new Row("lambda", 0, X: v[0] / 32768.0, With: new[] { new Row("fast", X: fast), new Row("slow", X: slow), new Row("learnt", X: learnt) });
                _next = (0, rows.Append(lam).ToArray(), (_mix?.Product ?? 1) * v[0] / 32768.0); break;
            }
            case 'J': _total = (v[0], _mix?.Rows ?? new[] { new Row("gap") }, _mix?.Product ?? 1); break; // while cranking the oxygen sensor has no say
            case 'H': if (_next is { } q) _total = (v[0], q.Rows, q.Product); break;
            case 'z': _base = _smooth = v[0]; _crank = true; _accel = 1; break;
            case 'b': _base = v[0]; _crank = false; _accel = 1; break;
            case 's': _smooth = v[0]; break;
            case 'a': _accel = v[0] / 128.0; break;
            case 'm':
                _x = v[0]; _used = v[1] / Math.Pow(2, 256 - v[2]); _known = _total is { } e && e.Value == v[1];
                _rows = _known ? _total!.Value.Rows : Array.Empty<Row>(); _count = 1; _countCell = null; _learned = _extra = 0; break;
            case 'c': _count = v[0] / 64.0; _countCell = Cell(v[1]) with { X = _count }; break;
            case 'l': _learned = v[0]; break;
            case 'p': _extra = v[0]; break;
            case 'w': _word = v[0]; break;
            case 'f': Fuel(v); break;
        }
    }

    private void Spark(int[] v)
    {
        double Deg(double raw) => 78 - .75 * raw;
        var rows = new List<Row>();
        if (_target is { } g && g.Raw == v[1]) rows.AddRange(g.Rows); else rows.Add(new("gap", D: Deg(v[1])));
        if (v[2] != v[1]) rows.Add(new("smooth", 304, (v[1] - v[2]) * .75));
        double left = Deg(v[0]) - rows.Sum(r => r.D ?? 0) - _late.Where(r => r.K != "ask").Sum(r => r.D ?? 0);
        foreach (var r in _late) if (r.K != "ask") rows.Add(r);
        if (_late.Any(r => r.K == "ask")) { rows.Add(new("ask", D: left)); left = 0; }
        if (!Near(left, 0, .01)) rows.Add(new(v[0] == 0 || _late.Count == 0 && _target == null ? "gap" : "limit", D: left));
        _late.Clear();
        _spark = new(v[6] / 1000.0, Deg(v[0]), rows.ToArray(), Channel: v[5]);
    }

    private void Fuel(int[] v)
    {
        const double ms = 1 / 500.0;
        if ((v[0] & 0x40) != 0) { _fuel = new(v[2] / 1000.0, 0, new[] { new Row("cut") }, true, (v[0] & 0x80) != 0, v[0] & 7); return; }
        var rows = new List<Row> { new(_crank ? "crank" : "base", _crank ? 217 : 102, Ms: _base * ms) };
        if (!_crank && _smooth != _base) rows.Add(new("filter", 10, X: _base > 0 ? _smooth / _base : 1));
        if (_accel != 1) rows.Add(new("accel", 489, X: _accel));
        double expected = Math.Min(65535, _smooth * _accel);
        if (!Near(expected, _x, 2 + expected * .002)) rows.Add(new("gap", X: expected > 0 ? _x / expected : null));
        rows.AddRange(_rows);
        double sum = _x * _used * _count + _learned + _extra;
        if (!_known) rows.Add(new("gap", X: _used)); else if (!Near(_total!.Value.Product / _used, 1, .004)) rows.Add(new("gap", X: _used / _total.Value.Product));
        if (_countCell != null) rows.Add(_countCell);
        if (_learned != 0) rows.Add(new("learntAdd", Ms: _learned * ms));
        if (_extra != 0) rows.Add(new("tip", 34, Ms: _extra * ms));
        if (!Near(sum, _word, 3 + _word * .002)) rows.Add(sum < _word ? new("min", 203, Ms: (_word - sum) * ms) : new("gap", Ms: (_word - sum) * ms));
        _fuel = new(v[2] / 1000.0, v[1] * ms, rows.ToArray(), false, (v[0] & 0x80) != 0, v[0] & 7);
    }
}
