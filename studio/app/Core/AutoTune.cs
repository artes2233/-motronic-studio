using System.Text.Json;

namespace MotronicApp;

/// <summary>
/// Fuel correction from a wideband reading. Only steady, warm, uncut running is used.
/// Fuel is proportional to the cell value (verified on the bench), so cell * measured/target gives the target mixture.
/// Works on the three fuel tables 25, 26 and 27; the firmware's own idle/full-throttle flags select the table.
/// </summary>
public sealed class AutoTune
{
    public sealed record Options(double Idle, double Part, double Wot, bool Auto, double Step, double Limit);
    public const double Enough = 10; // weighted samples, about one second in the middle of a cell
    private const int Settle = 14;   // frames (80 ms) that must be steady

    private sealed record Table(int Id, int Addr, int Rows, int Cols, int[] R, int[] C) { public int Cells => Rows * Cols; }
    private static readonly Table[] Stock = Load();
    private readonly Table[] Tables; // same places, breakpoints of the opened file
    public static readonly int Start = Stock.Min(t => t.Addr), Length = Stock.Max(t => t.Addr + t.Cells) - Stock.Min(t => t.Addr);

    private readonly Queue<Frame> _recent = new();
    private readonly double[] _w = new double[Length], _s = new double[Length], _need = new double[Length]; // _need: last full estimate relative to Base
    private readonly bool[] _is = new bool[Length];
    private byte[] _seen;
    private int _hold, _leanFrames, _sinceApply;
    public byte[] Base { get; }
    public Options Opt { get; private set; }
    public bool On { get; set; } = true;
    public string Status { get; set; } = "Жду данные";
    public bool Collecting { get; private set; }
    public string Alarm { get; private set; } = "";
    public int Accepted { get; private set; }
    public int Skipped { get; private set; }

    public AutoTune(byte[] region, Options o, byte[] cal)
    {
        Tables = Stock.Select(t => { var a = Firmware.Axes(cal, t.Addr, t.C.Length > 1 ? new[] { t.R.Length, t.C.Length } : new[] { t.R.Length }); return t with { R = a[0], C = a.Length > 1 ? a[1] : t.C }; }).ToArray();
        Base = (byte[])region.Clone(); _seen = (byte[])region.Clone(); Opt = Check(o);
        foreach (var t in Tables) for (int i = 0; i < t.Cells; i++) _is[t.Addr - Start + i] = true;
    }

    private static Options Check(Options o)
    {
        bool Afr(double x) => double.IsFinite(x) && x is >= 10 and <= 16.5;
        if (!Afr(o.Idle) || !Afr(o.Part) || !Afr(o.Wot)) throw new InvalidOperationException("Цель смеси должна быть от 10 до 16,5.");
        if (o.Wot > 13.5) throw new InvalidOperationException("Для полного газа цель беднее 13,5 опасна для двигателя.");
        if (!(o.Step is >= 1 and <= 10) || !(o.Limit is >= 2 and <= 40)) throw new InvalidOperationException("Шаг: от 1 до 10%. Предел: от 2 до 40%.");
        return o;
    }

    private static Table[] Load()
    {
        using var d = JsonDocument.Parse(Res.Bytes("maps.json"));
        int[] Raw(JsonElement a) => a.GetProperty("raw").EnumerateArray().Select(x => x.GetInt32()).ToArray();
        return d.RootElement.EnumerateArray().Where(m => m.GetProperty("id").GetInt32() is 25 or 26 or 27).Select(m =>
        {
            var ax = m.GetProperty("axes");
            return new Table(m.GetProperty("id").GetInt32(), m.GetProperty("addr").GetInt32(), m.GetProperty("rows").GetInt32(),
                m.GetProperty("cols").GetInt32(), Raw(ax[0]), ax.GetArrayLength() > 1 ? Raw(ax[1]) : new[] { 0 });
        }).ToArray();
    }

    private static (int I, double F) Pos(int[] a, int x)
    {
        if (a.Length == 1 || x <= a[0]) return (0, 0);
        for (int i = 1; i < a.Length; i++) if (x <= a[i]) return (i - 1, (x - a[i - 1]) / (double)(a[i] - a[i - 1]));
        return (a.Length - 2, 1);
    }

    private string? Reject(Frame f, bool idle, bool wot, bool lambdaLoop)
    {
        if (f.Cranking || f.Start || !(f.Rpm > 400)) return "Жду, пока двигатель заработает";
        if (f.Ect < 70) return $"Жду прогрева: {f.Ect:F0} °C, нужно 70";
        if (f.Cut) return "Сброс газа: топливо выключено, такие данные не годятся";
        if (lambdaLoop && !wot) return "ЭБУ сам правит смесь по лямбда-зонду и прячет ошибку. Отключите лямбда-зонд";
        if (!double.IsFinite(f.Wide) || f.Wide < 9 || f.Wide > 20) return "Смесь вне рабочего диапазона датчика";
        if (_recent.Count < Settle) return "Жду ровный режим";
        double Span(Func<Frame, double> k) => _recent.Max(k) - _recent.Min(k);
        if (_recent.Any(x => x.Cut || x.Start) || Span(x => x.Rpm) > Math.Max(90, f.Rpm * .05) || Span(x => x.LoadMs) > Math.Max(.21, f.LoadMs * .06)
            || Span(x => x.Pedal) > 1.5 || Span(x => x.Wide) > (idle ? 1.2 : .8)) return "Режим меняется. Подержите обороты и педаль ровно";
        return null;
    }

    /// <summary>One frame. Returns the new table bytes when automatic mode wants to write, otherwise null.</summary>
    public byte[]? Feed(Frame f, byte[] region, bool lambdaLoop)
    {
        for (int i = 0; i < Length; i++) if (region[i] != _seen[i]) { _w[i] = _s[i] = 0; _hold = Settle; } // edited by hand, undo or us
        _seen = (byte[])region.Clone();
        _recent.Enqueue(f); if (_recent.Count > Settle) _recent.Dequeue();
        _sinceApply++;
        if (f.Ram(0xB6) < 0) { Collecting = false; Status = "Жду данные по K-Line"; return null; }
        int V(int reg) => f.Ram(reg);
        bool idle = (V(0xB6) & 2) != 0, wot = (V(0xB6) & 1) != 0;

        _leanFrames = wot && !f.Cut && f.Wide > Opt.Wot + 1.5 && f.Rpm > 1500 ? _leanFrames + 1 : 0;
        if (_leanFrames > 6) Alarm = $"Бедная смесь на полном газе: {f.Wide:F1}. Отпустите педаль.";
        else if (!wot) Alarm = "";

        Collecting = false;
        if (_hold > 0) { _hold--; Status = "Карта записана, жду, пока смесь установится"; return null; }
        string? why = Reject(f, idle, wot, lambdaLoop);
        if (why != null) { Status = why; Skipped++; return null; }

        var t = Tables.First(x => x.Id == (idle ? 25 : wot ? 26 : 27));
        double target = idle ? Opt.Idle : wot ? Opt.Wot : Opt.Part, ratio = Math.Clamp(f.Wide / target, .5, 1.8);
        var (r, fr) = Pos(t.R, V(0xCD)); var (c, fc) = Pos(t.C, V(0xD2));
        for (int a = 0; a < 2; a++) for (int b = 0; b < 2; b++)
        {
            double w = (a == 0 ? 1 - fr : fr) * (b == 0 ? 1 - fc : fc);
            if (w < .12) continue; // a far neighbour says little about itself
            int i = t.Addr - Start + (r + a) * t.Cols + c + b;
            if (_w[i] > 60) { _s[i] *= .5; _w[i] *= .5; } // keep following slow changes
            _w[i] += w; _s[i] += w * ratio;
            if (_w[i] >= Enough && Base[i] > 0) _need[i] = region[i] / (double)Base[i] * _s[i] / _w[i];
        }
        Accepted++; Collecting = true; Status = "Коплю данные";
        if (!Opt.Auto || _sinceApply < 12) return null;
        var next = Proposal(region, true);
        if (next.AsSpan().SequenceEqual(region)) return null;
        _sinceApply = 0;
        return next;
    }

    /// <summary>New table bytes for all cells with enough data. Each cell stays within the limit around the starting tables.</summary>
    public byte[] Proposal(byte[] region, bool stepwise)
    {
        var o = (byte[])region.Clone();
        for (int i = 0; i < Length; i++)
        {
            if (!_is[i] || _w[i] < Enough) continue;
            double k = _s[i] / _w[i];
            if (Math.Abs(k - 1) < .012) continue; // finer than one table unit
            if (stepwise) k = Math.Clamp(k, 1 - Opt.Step / 100, 1 + Opt.Step / 100);
            double lo = Math.Max(1, Base[i] * (1 - Opt.Limit / 100)), hi = Math.Min(255, Base[i] * (1 + Opt.Limit / 100));
            o[i] = (byte)Math.Round(Math.Clamp(region[i] * k, lo, Math.Max(lo, hi)));
        }
        return o;
    }

    /// <summary>All cells wrong by the same amount: the hardware scale is wrong, not the tables.</summary>
    public (double Factor, int Cells)? Common()
    {
        var k = _need.Where(x => x > 0).ToArray();
        if (k.Length < 6) return null;
        double m = k.Average(), sd = Math.Sqrt(k.Sum(x => (x - m) * (x - m)) / k.Length);
        return Math.Abs(m - 1) > .04 && sd < .05 ? (m, k.Length) : null;
    }

    public void Forget() { Array.Clear(_w); Array.Clear(_s); Array.Clear(_need); _recent.Clear(); _hold = Settle; }

    public object View(byte[] region, bool scaleChanged)
    {
        var next = Proposal(region, false);
        var g = Common();
        return new
        {
            on = On, status = Status, collecting = Collecting, alarm = Alarm, accepted = Accepted, skipped = Skipped, options = Opt,
            ready = Enumerable.Range(0, Length).Count(i => next[i] != region[i]),
            changed = Enumerable.Range(0, Length).Count(i => _is[i] && Base[i] != region[i]),
            common = g is { } x ? new { factor = x.Factor, cells = x.Cells } : null,
            scaleChanged,
            tables = Tables.Select(t => new
            {
                id = t.Id,
                error = Enumerable.Range(t.Addr - Start, t.Cells).Select(i => _w[i] > 1 ? Math.Round((_s[i] / _w[i] - 1) * 100, 1) : (double?)null),
                data = Enumerable.Range(t.Addr - Start, t.Cells).Select(i => Math.Round(Math.Min(1, _w[i] / Enough), 2)),
                was = Enumerable.Range(t.Addr - Start, t.Cells).Select(i => (int)Base[i]),
                next = Enumerable.Range(t.Addr - Start, t.Cells).Select(i => (int)next[i])
            })
        };
    }
}
