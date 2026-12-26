using System.Text.Json;

namespace MotronicApp;

/// <summary>
/// Fuel correction from a wideband sensor or from the ECU's own closed loop on the stock narrowband sensor.
/// Every steady, warm, uncut sample says: "here the engine needs this many times the fuel the ECU gives before its lambda correction".
/// The same samples feed three answers, and the user picks one: the fuel tables 25/26/27, the MAF curve, or one number for all injectors.
/// Fuel is proportional to each of them (checked on the bench).
/// </summary>
public sealed class AutoTune
{
    public sealed record Options(double Idle, double Part, double Wot, bool Auto, double Step, double Limit, string Sensor = "wide", string Goal = "tables", bool Pull = true, double Lag = 1, double Need = 10, int MinRpm = 0, int MaxRpm = 8000, int[]? Lock = null);
    private double Enough => Opt.Need; // weighted samples, 10 is about one second in the middle of a cell
    private const int Settle = 14;   // frames (80 ms) that must be steady; also longer than the exhaust-to-sensor delay above idle
    private const double Stoich = 14.7, EnoughFlow = 6; // a curve point is shared by many samples, so less weight is enough
    public const int Nodes = 17; // MAF curve correction points, every 16 of 256
    /// <summary>EA1C multiplies all fuel and nothing else: load and spark stay as they were, unlike the injector constant EA16.</summary>
    public static readonly (int Addr, int Len) Fuel = (0x6A1C, 2);
    private readonly (int Addr, int Len) Maf;

    private sealed record Table(int Id, int Addr, int Rows, int Cols, int[] R, int[] C) { public int Cells => Rows * Cols; }
    private static readonly Table[] Stock = Load();
    private readonly Table[] Tables; // same places, breakpoints of the opened file
    private readonly int Start; // the 400 keeps its tables 4 bytes lower than 7951
    public static readonly int Length = Stock.Max(t => t.Addr + t.Cells) - Stock.Min(t => t.Addr);
    private readonly (int Addr, int Len)[] Areas;

    private readonly Queue<Frame> _recent = new();
    private readonly List<Frame> _past = new(); // about two seconds, to look up where the engine was when the gas now at the sensor was burnt
    private bool _owed; // automatic mode writes after a pull, not in the middle of it
    private readonly Queue<double> _trims = new(); // the correction starts from zero and creeps: only its settled swing counts
    private readonly double[] _w = new double[Length], _s = new double[Length];
    private readonly double[] _nw = new double[Nodes], _ns = new double[Nodes], _nq = new double[Nodes]; // by air flow: weight, sum, sum of squares
    private readonly bool[] _is = new bool[Length];
    private byte[] _seen;
    private readonly byte[] _baseCal;
    private int _hold, _leanFrames, _sinceApply;
    public Options Opt { get; private set; }
    public bool On { get; set; } = true;
    public string Status { get; set; } = "Жду данные";
    public bool Collecting { get; private set; }
    public string Alarm { get; private set; } = "";
    public int Accepted { get; private set; }
    public int Skipped { get; private set; }

    public AutoTune(Block block, byte[] cal, Options o)
    {
        int Place(int id) => block.Maps.First(m => m.Id == id).Addr;
        Start = Stock.Min(t => Place(t.Id)); Maf = (Place(100), 512); Areas = new[] { (Start, Length), Maf, Fuel };
        Tables = Stock.Select(t => t with { Addr = Place(t.Id) }).Select(t => { var a = Firmware.Axes(cal, t.Addr, t.C.Length > 1 ? new[] { t.R.Length, t.C.Length } : new[] { t.R.Length }); return t with { R = a[0], C = a.Length > 1 ? a[1] : t.C }; }).ToArray();
        _baseCal = (byte[])cal.Clone(); _seen = Watch(cal); Opt = Check(o);
        foreach (var t in Tables) for (int i = 0; i < t.Cells; i++) _is[t.Addr - Start + i] = true;
    }

    private static Options Check(Options o)
    {
        bool Afr(double x) => double.IsFinite(x) && x is >= 10 and <= 16.5;
        if (o.Sensor is not ("wide" or "narrow") || o.Goal is not ("tables" or "maf" or "injectors")) throw new InvalidOperationException("Неизвестный режим настройки.");
        if (!Afr(o.Idle) || !Afr(o.Part) || !Afr(o.Wot)) throw new InvalidOperationException("Цель смеси должна быть от 10 до 16,5.");
        if (o.Wot > 13.5) throw new InvalidOperationException("Для полного газа цель беднее 13,5 опасна для двигателя.");
        if (!(o.Lag is >= 0 and <= 4) || !(o.Need is >= 4 and <= 100) || o.MinRpm < 0 || o.MaxRpm <= o.MinRpm) throw new InvalidOperationException("Проверьте задержку лямбды, число замеров и границы оборотов.");
        if (!(o.Step is >= 1 and <= 10) || !(o.Limit is >= 2 and <= 40)) throw new InvalidOperationException("Шаг: от 1 до 10%. Предел: от 2 до 40%.");
        return o;
    }
    /// <summary>The samples answer all three questions at once, so the goal may change without collecting again.</summary>
    public void SetGoal(string goal) => Opt = Check(Opt with { Goal = goal });
    /// <summary>Cells the user does not want to be touched, offsets from the first fuel table.</summary>
    public void SetLock(int[] cells) => Opt = Opt with { Lock = cells.Where(i => i >= 0 && i < Length).Distinct().ToArray() };

    /// <summary>
    /// How long the mixture burnt now takes to show on the sensor: pipe and sensor together, shorter with more revolutions.
    /// A first guess for a sensor in the downpipe of an M50. The user scales it with Lag: further back means longer.
    /// </summary>
    public static double SensorDelay(double rpm) => .07 + 480 / Math.Max(600, rpm);

    /// <summary>
    /// A pull with the pedal on the floor: revolutions climb, load hardly changes. On the road the full-throttle table is filled in no other way.
    /// Returns the frame the gas at the sensor comes from. Null with a reason while it cannot be used: right after the pedal the ECU adds fuel of its own.
    /// </summary>
    private Frame? Pull(Frame f, out string why)
    {
        why = "Режим меняется. Подержите обороты и педаль ровно";
        if (!Opt.Pull || Opt.Sensor != "wide" || (f.Ram(0xB6) & 1) == 0) return null;
        double lag = SensorDelay(f.Rpm) * Opt.Lag; why = "Разгон: жду, пока закончится обогащение от педали";
        var from = _past.FindIndex(x => x.T >= f.T - lag - .7);
        if (from < 0 || _past.Count == 0 || _past[0].T > f.T - lag - .7) return null;
        for (int i = from; i < _past.Count; i++) { var x = _past[i]; if ((x.Ram(0xB6) & 1) == 0 || x.Cut || x.Start) return null; }
        double lo = _past.Skip(from).Min(x => x.LoadMs), hi = _past.Skip(from).Max(x => x.LoadMs), rate = (f.Rpm - _past[from].Rpm) / Math.Max(.1, f.T - _past[from].T);
        if (hi - lo > .14 * hi) { why = "Разгон: нагрузка меняется слишком быстро"; return null; }
        if (rate is > 2200 or < -300) { why = "Разгон слишком быстрый: включите передачу выше"; return null; }
        why = "Разгон на полном газу, коплю данные";
        return _past.MinBy(x => Math.Abs(x.T - (f.T - lag)));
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

    private static byte[] Part(byte[] cal, (int Addr, int Len) a) => cal.AsSpan(a.Addr - Firmware.CalStart, a.Len).ToArray();
    private byte[] Watch(byte[] cal) => Areas.SelectMany(a => Part(cal, a)).ToArray();
    private static int Word(byte[] cal, int addr) => cal[addr - Firmware.CalStart] | cal[addr - Firmware.CalStart + 1] << 8;
    private static double Mult(byte[] cal) => Word(cal, Fuel.Addr) / 32768.0;

    private static (int I, double F) Pos(int[] a, int x)
    {
        if (a.Length == 1 || x <= a[0]) return (0, 0);
        for (int i = 1; i < a.Length; i++) if (x <= a[i]) return (i - 1, (x - a[i - 1]) / (double)(a[i] - a[i - 1]));
        return (a.Length - 2, 1);
    }

    /// <summary>What the ECU's lambda control multiplies the fuel by, 1 = nothing. NaN when its cells are not known.</summary>
    internal static double Trim(Frame f, byte[] cal)
    {
        int W(int a) { int l = f.Ram(a), h = f.Ram(a + 1); return l < 0 || h < 0 ? -1 : l | h << 8; }
        int reg = W(0x44DE), slow = W(0x44EA), learnt = W(0x4114);
        return reg < 0 || slow < 0 || learnt < 0 ? double.NaN : (reg + (slow - 32768) + (short)learnt) / 32768.0 / Mult(cal);
    }

    /// <summary>The same in percent, only while the ECU really listens to its sensor (bit 6 of B7). NaN otherwise.</summary>
    internal static double LoopPercent(Frame f, byte[] cal) => double.IsFinite(f.Loop) ? f.Loop : f.Rpm > 0 && f.Ram(0xB7) is var b && b >= 0 && (b & 0x40) != 0 ? (Trim(f, cal) - 1) * 100 : double.NaN;

    private string? Reject(Frame f, bool idle, bool wot, bool loop, double trim)
    {
        if (f.Cranking || f.Start || !(f.Rpm > 400)) return "Жду, пока двигатель заработает";
        if (f.Rpm < Opt.MinRpm || f.Rpm > Opt.MaxRpm) return $"Вне заданных оборотов: {Opt.MinRpm}–{Opt.MaxRpm}";
        if (f.Ect < 70) return $"Жду прогрева: {f.Ect:F0} °C, нужно 70";
        if (f.Cut) return "Сброс газа: топливо выключено, такие данные не годятся";
        if (Opt.Sensor == "narrow")
        {
            if (wot) return "Полный газ: штатный зонд видит только 14,7 и здесь не годится";
            if (!loop) return "ЭБУ сейчас не слушает лямбда-зонд. Он должен быть подключён и прогрет";
        }
        else
        {
            if (!double.IsFinite(f.Wide) || f.Wide < 9 || f.Wide > 20) return "Смесь вне рабочего диапазона датчика";
            if (loop && !wot && Opt.Goal == "tables" && Math.Abs((idle ? Opt.Idle : Opt.Part) - Stoich) > .25) return "ЭБУ сам держит 14,7 по лямбда-зонду. Для другой цели отключите зонд";
        }
        if (loop && !double.IsFinite(trim)) return "Жду лямбда-поправку от ЭБУ";
        if (loop && (_trims.Count < 2 * Settle || Math.Abs(_trims.Take(Settle).Average() - _trims.Skip(Settle).Average()) > .012)) return "Жду, пока ЭБУ подберёт поправку по лямбде";
        if (_recent.Count < Settle) return "Жду ровный режим";
        double Span(Func<Frame, double> k) => _recent.Max(k) - _recent.Min(k);
        if (_recent.Any(x => x.Cut || x.Start) || Span(x => x.Rpm) > Math.Max(90, f.Rpm * .05) || Span(x => x.LoadMs) > Math.Max(.21, f.LoadMs * .06)
            || double.IsFinite(f.Pedal) && Span(x => x.Pedal) > 1.5 || Opt.Sensor == "wide" && !loop && Span(x => x.Wide) > (idle ? 1.2 : .8)) return "Режим меняется. Подержите обороты и педаль ровно";
        return null;
    }

    /// <summary>One frame. Returns the bytes to write when automatic mode wants to, otherwise null.</summary>
    public (int Addr, byte[] Next)? Feed(Frame f, byte[] cal)
    {
        var now = Watch(cal);
        if (!now.AsSpan().SequenceEqual(_seen)) // edited by hand, undo or us: old samples describe the old fuel
        {
            bool all = !now.AsSpan(Length).SequenceEqual(_seen.AsSpan(Length));
            for (int i = 0; i < Length; i++) if (all || now[i] != _seen[i]) _w[i] = _s[i] = 0;
            if (all) { Array.Clear(_nw); Array.Clear(_ns); Array.Clear(_nq); }
            _hold = Settle; _seen = now;
        }
        _recent.Enqueue(f); if (_recent.Count > Settle) _recent.Dequeue();
        _sinceApply++;
        if (_past.Count > 0 && f.T < _past[^1].T) _past.Clear();
        _past.Add(f); while (_past[0].T < f.T - 3.5) _past.RemoveAt(0);
        if (f.Ram(0xB6) < 0) { Collecting = false; Status = "Жду данные по K-Line"; return null; }
        bool idle = (f.Ram(0xB6) & 2) != 0, wot = (f.Ram(0xB6) & 1) != 0, loop = (f.Ram(0xB7) & 0x40) != 0;

        _leanFrames = Opt.Sensor == "wide" && wot && !f.Cut && f.Wide > Opt.Wot + 1.5 && f.Rpm > 1500 ? _leanFrames + 1 : 0;
        if (_leanFrames > 6) Alarm = $"Бедная смесь на полном газе: {f.Wide:F1}. Отпустите педаль.";
        else if (!wot) Alarm = "";

        Collecting = false;
        if (_hold > 0) { _hold--; Status = "Записано, жду, пока смесь установится"; return null; }
        double trim = loop ? Trim(f, cal) : 1;
        if (!loop || !double.IsFinite(trim)) _trims.Clear(); else { _trims.Enqueue(trim); if (_trims.Count > 2 * Settle) _trims.Dequeue(); }
        string? why = Reject(f, idle, wot, loop, trim);
        var at = f; // where the engine was when this mixture was burnt
        if (_owed && !wot) { _owed = false; _sinceApply = 0; if (Proposal(cal, true) is { } late) return late; }
        if (why != null)
        {
            if (!wot || !why.StartsWith("Режим меняется", StringComparison.Ordinal) || Pull(f, out why) is not { } p) { Status = why; Skipped++; return null; }
            at = p;
        }

        var t = Tables.First(x => x.Id == (idle ? 25 : wot ? 26 : 27));
        var (r, fr) = Pos(t.R, at.Ram(0xCD)); var (c, fc) = Pos(t.C, at.Ram(0xD2));
        double asked = 0; // the multiplier the tables give at this point: 1.10 means the ECU wants 14.7 / 1.10
        for (int a = 0; a < 2; a++) for (int b = 0; b < 2; b++)
        {
            double w = (a == 0 ? 1 - fr : fr) * (b == 0 ? 1 - fc : fc);
            if (w > 0) asked += w * cal[t.Addr - Firmware.CalStart + (r + a) * t.Cols + c + b] / 128.0;
        }
        bool narrow = Opt.Sensor == "narrow";
        double seen = narrow ? 1 : f.Wide / Stoich, target = (idle ? Opt.Idle : wot ? Opt.Wot : Opt.Part) / Stoich;
        // In closed loop the ECU aims at 14.7 whatever the table says, so there the table multiplier is not "asked".
        double byTable = Math.Clamp(trim * seen / (loop ? 1 : target), .5, 1.9), byHardware = Math.Clamp(trim * seen * (loop ? 1 : asked), .5, 1.9);
        for (int a = 0; a < 2; a++) for (int b = 0; b < 2; b++)
        {
            double w = (a == 0 ? 1 - fr : fr) * (b == 0 ? 1 - fc : fc);
            if (w < .12) continue; // a far neighbour says little about itself
            int i = t.Addr - Start + (r + a) * t.Cols + c + b;
            if (_w[i] > 60) { _s[i] *= .5; _w[i] *= .5; } // keep following slow changes
            _w[i] += w; _s[i] += w * byTable;
        }
        double x = MafIndex(at, cal) / 16; int n = Math.Clamp((int)x, 0, Nodes - 2); double fx = Math.Clamp(x - n, 0, 1);
        foreach (var (k, w) in new[] { (n, 1 - fx), (n + 1, fx) })
        {
            if (w < .12) continue;
            if (_nw[k] > 120) { _nw[k] *= .5; _ns[k] *= .5; _nq[k] *= .5; }
            _nw[k] += w; _ns[k] += w * byHardware; _nq[k] += w * byHardware * byHardware;
        }
        Accepted++; Collecting = true; Status = why ?? "Коплю данные";
        if (at != f) { _owed = Opt.Auto; return null; }
        if (!Opt.Auto || _sinceApply < (Opt.Goal == "tables" ? 12 : 100)) return null;
        var next = Proposal(cal, true);
        if (next == null) return null;
        _sinceApply = 0;
        return next;
    }

    /// <summary>Where on the MAF curve the engine runs, 0..255. Worked out from load and speed, which every source has.</summary>
    private double MafIndex(Frame f, byte[] cal)
    {
        double raw = f.Ram(0xD2) * .05 * f.EcuRpm * 4 / 87 * 43478 / Math.Max(1, Word(cal, 0x6A16));
        for (int i = 1; i < 256; i++) { int v = Word(cal, Maf.Addr + 2 * i); if (raw <= v) { int u = Word(cal, Maf.Addr + 2 * i - 2); return i - 1 + (v > u ? Math.Clamp((raw - u) / (v - u), 0, 1) : 1); } }
        return 255;
    }

    /// <summary>The samples of a recording belong to the maps it was made with, whatever happens to the project later; "back" returns the project as it was before.</summary>
    public void Recorded(byte[] before) => _before = (byte[])before.Clone();
    private byte[]? _before;

    /// <summary>New bytes for the chosen goal, null when there is nothing worth changing. Everything stays within the limit around the start.</summary>
    /// <param name="part">1: the whole correction, .5: half of it, the usual way to be careful.</param>
    public (int Addr, byte[] Next)? Proposal(byte[] cal, bool stepwise, double part = 1)
    {
        double lo = 1 - Opt.Limit / 100, hi = 1 + Opt.Limit / 100;
        var from = _before == null ? cal : _baseCal; // what the factors multiply
        double Step(double k) { k = 1 + (k - 1) * part; return stepwise ? Math.Clamp(k, 1 - Opt.Step / 100, 1 + Opt.Step / 100) : k; }
        if (Opt.Goal == "tables")
        {
            var now = Part(cal, (Start, Length)); var was = Part(_baseCal, (Start, Length)); var src = Part(from, (Start, Length)); var o = (byte[])now.Clone();
            var wot = Tables.First(x => x.Id == 26);
            for (int i = 0; i < Length; i++)
            {
                if (!_is[i] || _w[i] < Enough || Opt.Lock != null && Array.IndexOf(Opt.Lock, i) >= 0) continue;
                double k = _s[i] / _w[i];
                if (i >= wot.Addr - Start && i < wot.Addr - Start + wot.Cells && k < 1) k = Math.Min(1, k + .02); // lean out full throttle less boldly than enrich it
                if (Math.Abs(k - 1) < .012) continue; // finer than one table unit
                double min = Math.Max(1, was[i] * lo), max = Math.Min(255, was[i] * hi);
                o[i] = (byte)Math.Round(Math.Clamp(src[i] * Step(k), min, Math.Max(min, max)));
            }
            return o.AsSpan().SequenceEqual(now) ? null : (Start, o);
        }
        if (Opt.Goal == "injectors")
        {
            if (Overall() is not { } g || Math.Abs(g.Factor - 1) < .01) return null;
            // From stock both ways the whole range is allowed: twice the injectors is a legitimate change, unlike a cell off by half.
            int v = (int)Math.Round(Math.Clamp(Word(from, Fuel.Addr) * (stepwise ? Math.Clamp(g.Factor, .9, 1.1) : 1 + (g.Factor - 1) * part), .4 * 32768, 65000));
            return v == Word(cal, Fuel.Addr) ? null : (Fuel.Addr, new[] { (byte)v, (byte)(v >> 8) });
        }
        var c = MafFactors();
        if (c == null || c.All(k => Math.Abs(k - 1) < .012)) return null;
        var m = new byte[Maf.Len]; int prev = 0;
        for (int i = 0; i < 256; i++)
        {
            int n = Math.Min(i / 16, Nodes - 2); double fx = i / 16.0 - n, b = Word(_baseCal, Maf.Addr + 2 * i);
            int v = (int)Math.Round(Math.Clamp(Word(from, Maf.Addr + 2 * i) * Step(c[n] * (1 - fx) + c[n + 1] * fx), b * lo, Math.Min(65535, b * hi)));
            prev = v = Math.Max(v, prev); // more volts never mean less air
            m[2 * i] = (byte)v; m[2 * i + 1] = (byte)(v >> 8);
        }
        return m.AsSpan().SequenceEqual(Part(cal, Maf)) ? null : (Maf.Addr, m);
    }

    /// <summary>Smoothed factor for every curve point. Between visited points it is interpolated, outside them the nearest one holds.</summary>
    private double[]? MafFactors()
    {
        var at = Enumerable.Range(0, Nodes).Where(i => _nw[i] >= EnoughFlow).ToArray();
        if (at.Length < 2) return null;
        var k = at.Select(i => _ns[i] / _nw[i]).ToArray();
        var s = k.Select((v, i) => (v * 2 + k[Math.Max(0, i - 1)] + k[Math.Min(k.Length - 1, i + 1)]) / 4).ToArray();
        return Enumerable.Range(0, Nodes).Select(n =>
        {
            int j = Array.FindIndex(at, a => a >= n);
            return j < 0 ? s[^1] : j == 0 || at[j] == n ? s[j] : s[j - 1] + (s[j] - s[j - 1]) * (n - at[j - 1]) / (at[j] - at[j - 1]);
        }).ToArray();
    }

    /// <summary>One factor for everything: the mean over air flow, each part of the range counted once.</summary>
    public (double Factor, double Spread, int Points)? Overall()
    {
        var k = Enumerable.Range(0, Nodes).Where(i => _nw[i] >= EnoughFlow).Select(i => _ns[i] / _nw[i]).ToArray();
        if (k.Length < 3) return null;
        double m = k.Average();
        return (m, Math.Sqrt(k.Sum(x => (x - m) * (x - m)) / k.Length), k.Length);
    }

    /// <summary>What the error looks like: none, the same everywhere (injectors), following the air flow (MAF), or neither (tables).</summary>
    public string Cause()
    {
        if (Overall() is not { Points: >= 4 } g) return "";
        if (g.Spread < .035) return Math.Abs(g.Factor - 1) < .03 ? "none" : "injectors";
        double inside = 0, w = 0;
        for (int i = 0; i < Nodes; i++) if (_nw[i] >= EnoughFlow) { double m = _ns[i] / _nw[i]; inside += _nq[i] - _nw[i] * m * m; w += _nw[i]; }
        return Math.Sqrt(Math.Max(0, inside / w)) < g.Spread * .6 ? "maf" : "tables";
    }

    /// <summary>A hole in a recording: what was before it says nothing about what comes after. The samples stay.</summary>
    public void Break() { _recent.Clear(); _past.Clear(); _trims.Clear(); _owed = false; }
    public double Multiplier(byte[] cal) => Mult(cal);
    public void Forget() { Array.Clear(_w); Array.Clear(_s); Array.Clear(_nw); Array.Clear(_ns); Array.Clear(_nq); _recent.Clear(); _past.Clear(); _trims.Clear(); _hold = Settle; _owed = false; }
    /// <summary>Everything this run changed, back to the values at its start.</summary>
    public IEnumerable<(int Addr, byte[] Bytes)> Undone(byte[] cal) => Areas.Where(a => !Part(cal, a).AsSpan().SequenceEqual(Part(_before ?? _baseCal, a))).Select(a => (a.Addr, Part(_before ?? _baseCal, a)));

    public object View(byte[] cal, LogTune.Result? log = null)
    {
        var p = Proposal(cal, false); var now = Part(cal, (Start, Length)); var was = Part(_baseCal, (Start, Length));
        int ready = p == null ? 0 : Opt.Goal == "tables" ? Enumerable.Range(0, Length).Count(i => p.Value.Next[i] != now[i]) : 1;
        var g = Overall(); var next = Opt.Goal == "maf" && p is { } q ? q.Next : null;
        return new
        {
            on = On, log, status = Status, collecting = Collecting, alarm = Alarm, accepted = Accepted, skipped = Skipped, options = Opt, ready,
            changed = Undone(cal).Any(), cause = Cause(),
            overall = g is { } x ? new { factor = Math.Round(x.Factor, 4), spread = Math.Round(x.Spread, 4), points = x.Points } : null,
            fuel = new { now = Math.Round(Mult(cal), 4), was = Math.Round(Mult(_baseCal), 4), next = Opt.Goal == "injectors" && p is { } y ? Math.Round((y.Next[0] | y.Next[1] << 8) / 32768.0, 4) : (double?)null },
            maf = new
            {
                error = Enumerable.Range(0, Nodes).Select(i => _nw[i] > 1 ? Math.Round((_ns[i] / _nw[i] - 1) * 100, 1) : (double?)null),
                data = Enumerable.Range(0, Nodes).Select(i => Math.Round(Math.Min(1, _nw[i] / EnoughFlow), 2)),
                was = Enumerable.Range(0, 256).Select(i => Word(_baseCal, Maf.Addr + 2 * i)), now = Enumerable.Range(0, 256).Select(i => Word(cal, Maf.Addr + 2 * i)),
                next = next == null ? null : Enumerable.Range(0, 256).Select(i => next[2 * i] | next[2 * i + 1] << 8)
            },
            tables = Tables.Select(t => new
            {
                id = t.Id,
                start = t.Addr - Start,
                error = Enumerable.Range(t.Addr - Start, t.Cells).Select(i => _w[i] > 1 ? Math.Round((_s[i] / _w[i] - 1) * 100, 1) : (double?)null),
                data = Enumerable.Range(t.Addr - Start, t.Cells).Select(i => Math.Round(Math.Min(1, _w[i] / Enough), 2)),
                was = Enumerable.Range(t.Addr - Start, t.Cells).Select(i => (int)was[i])
            })
        };
    }
}
