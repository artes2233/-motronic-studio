namespace MotronicApp;

/// <summary>
/// Fuel correction from a wideband sensor or from the ECU's own closed loop on the stock narrowband sensor.
/// Every steady, warm, uncut sample says: "here the engine needs this many times the fuel the ECU gives before its lambda correction".
/// The same samples feed three answers, and the user picks one: the fuel tables, the MAF curve, or one number for all injectors. Where they stand is told by TuneSet.
/// Fuel is proportional to each of them (checked on the bench).
/// </summary>
public sealed class AutoTune
{
    public sealed record Options(double Idle, double Part, double Wot, bool Auto, double Step, double Limit, string Sensor = "wide", string Goal = "tables", bool Pull = true, double Lag = 1, double Need = 10, int MinRpm = 0, int MaxRpm = 8000, int[]? Lock = null, double Sure = 50);
    private double Enough => Opt.Need; // weighted samples, 10 is about one second in the middle of a cell
    private const int Settle = 14;   // frames (80 ms) that must be steady; also longer than the exhaust-to-sensor delay above idle
    private const double Stoich = 14.7, EnoughFlow = 6; // a curve point is shared by many samples, so less weight is enough
    public const int Nodes = 17; // MAF curve correction points, every 16 of 256
    private (int Addr, int Len) Fuel => Set.Fuel;
    private (int Addr, int Len) Maf => Set.Maf;

    private sealed record Table(TuneSet.Table Of, int[] R, int[] C) { public int Id => Of.Id; public int Mode => Of.Mode; public int Addr => Of.Addr; public int Cols => Of.Cols; public int Cells => Of.Cells; public int From; }
    private readonly Table[] Tables; // with the breakpoints of the opened file
    private readonly TuneSet Set;
    private readonly (int Addr, int Len)[] Areas;
    private int Start => Set.Range.Addr;
    private int Length => Set.Range.Len;
    /// <summary>How long a correction by the stock sensor must stand still. M3.3.1 moves it at idle by half a percent a second, for half a minute: a short look takes that for settled.</summary>
    private readonly int _still; private readonly double _creep; private readonly bool _m31, _ms, _m41, _m17; // _ms: a table gives the injection itself, MS40 and MS41

    private readonly Queue<Frame> _recent = new();
    private readonly List<Frame> _past = new(); // about two seconds, to look up where the engine was when the gas now at the sensor was burnt
    private bool _owed; // automatic mode writes after a pull, not in the middle of it
    private readonly Queue<double> _trims = new(); // the correction starts from zero and creeps: only its settled swing counts
    private readonly Stat[] _cell, _node; // by cell of the tables, and by air flow
    private readonly bool[] _is;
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
        Set = TuneSet.For(block); Areas = new[] { Set.Range, Maf, Fuel }.Where(a => a.Len > 0).ToArray(); _is = new bool[Length];
        Tables = Set.Tables.Select(t => { var a = Set.Axes(cal, t); return new Table(t, a[0], a.Length > 1 ? a[1] : new[] { 0 }) { From = Set.Number(t, 0) }; }).ToArray();
        _m17 = block.M17 != null; _m31 = block.Proto == null && !_m17; _m41 = block.Ms41; _ms = block.Siemens || _m41; (_still, _creep) = _m31 || o.Sensor != "narrow" ? (Settle, .012) : (28, .005);
        _baseCal = (byte[])cal.Clone(); _seen = Watch(cal); Opt = Check(o); if (!Set.Goals.Contains(Opt.Goal)) throw new InvalidOperationException(Refused); if (_m17 && Opt.Sensor != "wide") throw new InvalidOperationException(Narrow17);
        _cell = Enumerable.Range(0, Length).Select(_ => new Stat(Math.Max(40, 1.3 * Enough))).ToArray(); _node = Enumerable.Range(0, Nodes).Select(_ => new Stat(60)).ToArray();
        foreach (var t in Tables) for (int i = 0; i < t.Cells; i++) _is[t.From + i] = true;
    }

    private static Options Check(Options o)
    {
        bool Afr(double x) => double.IsFinite(x) && x is >= 10 and <= 16.5;
        if (o.Sensor is not ("wide" or "narrow") || o.Goal is not ("tables" or "maf" or "injectors")) throw new InvalidOperationException("Неизвестный режим настройки.");
        if (!Afr(o.Idle) || !Afr(o.Part) || !Afr(o.Wot)) throw new InvalidOperationException("Цель смеси должна быть от 10 до 16,5.");
        if (o.Wot > 13.5) throw new InvalidOperationException("Для полного газа цель беднее 13,5 опасна для двигателя.");
        if (!(o.Lag is >= 0 and <= 4) || !(o.Need is >= 4 and <= 100) || o.MinRpm < 0 || o.MaxRpm <= o.MinRpm) throw new InvalidOperationException("Проверьте задержку лямбды, число замеров и границы оборотов.");
        if (!(o.Sure is >= 0 and <= 95)) throw new InvalidOperationException("Достоверность: от 0 до 95%.");
        if (!(o.Step is >= 1 and <= 10) || !(o.Limit is >= 2 and <= 40)) throw new InvalidOperationException("Шаг: от 1 до 10%. Предел: от 2 до 40%.");
        return o;
    }
    /// <summary>The samples answer all three questions at once, so the goal may change without collecting again.</summary>
    public void SetGoal(string goal) { if (!Set.Goals.Contains(goal)) throw new InvalidOperationException(Refused); Opt = Check(Opt with { Goal = goal }); }
    private string Refused => _m17 ? "У Motronic 1.3 и 1.7 правятся только карты топлива: кривая расходомера и время форсунок здесь ещё не разобраны." : "У MS40 правятся только карты топлива: кривая ДМРВ лежит в другом процессоре блока, а константа форсунок читается при включении зажигания.";
    private const string Narrow17 = "Motronic 1.3 и 1.7 настраиваются только по широкополосному датчику: сколько ЭБУ сам добавляет по штатному зонду, у этих блоков не видно.";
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
    private Frame? Pull(Frame f, byte[] cal, out string why)
    {
        why = "Режим меняется. Подержите обороты и педаль ровно";
        bool Floor(Frame x) => Set.See(x, cal) is { Full: true };
        if (!Opt.Pull || Opt.Sensor != "wide" || !Floor(f)) return null;
        double lag = SensorDelay(f.Rpm) * Opt.Lag; why = "Разгон: жду, пока закончится обогащение от педали";
        var from = _past.FindIndex(x => x.T >= f.T - lag - .7);
        if (from < 0 || _past.Count == 0 || _past[0].T > f.T - lag - .7) return null;
        for (int i = from; i < _past.Count; i++) { var x = _past[i]; if (!Floor(x) || x.Cut || x.Start) return null; }
        double lo = _past.Skip(from).Min(x => x.LoadMs), hi = _past.Skip(from).Max(x => x.LoadMs), rate = (f.Rpm - _past[from].Rpm) / Math.Max(.1, f.T - _past[from].T);
        if (hi - lo > .14 * hi) { why = "Разгон: нагрузка меняется слишком быстро"; return null; }
        if (rate is > 2200 or < -300) { why = "Разгон слишком быстрый: включите передачу выше"; return null; }
        why = "Разгон на полном газу, коплю данные";
        return _past.MinBy(x => Math.Abs(x.T - (f.T - lag)));
    }

    private IEnumerable<T> Of<T>(Table t, Func<Stat, T> f) => _cell.Skip(t.From).Take(t.Cells).Select(f);
    private byte[] Part(byte[] cal, (int Addr, int Len) a) => Set.Bytes(cal, a);
    private byte[] Watch(byte[] cal) => Areas.SelectMany(a => Part(cal, a)).ToArray();
    private int Word(byte[] cal, int addr) => Set.Word(cal, addr);

    private static (int I, double F) Pos(int[] a, double x)
    {
        if (a.Length == 1 || x <= a[0]) return (0, 0);
        for (int i = 1; i < a.Length; i++) if (x <= a[i]) return (i - 1, (x - a[i - 1]) / (double)(a[i] - a[i - 1]));
        return (a.Length - 2, 1);
    }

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
        if (_m17 && loop) return "Штатный лямбда-зонд даёт сигнал, и ЭБУ сам правит смесь, а на сколько, у 1.3 и 1.7 не видно. Отключите зонд, тогда карты проверяются по широкополосному";
        if (!double.IsFinite(trim)) return loop || _m31 ? "Жду лямбда-поправку от ЭБУ" : "Неизвестно, сколько топлива ЭБУ сам добавил по лямбде: без этого карту не проверить";
        if (loop && (_trims.Count < 2 * _still || Math.Abs(_trims.Take(_still).Average() - _trims.Skip(_still).Average()) > _creep)) return "Жду, пока ЭБУ подберёт поправку по лямбде";
        if (_recent.Count < Settle) return "Жду ровный режим";
        double Span(Func<Frame, double> k) => _recent.Max(k) - _recent.Min(k);
        if (_recent.Any(x => x.Cut || x.Start) || Span(x => x.Rpm) > Math.Max(90, f.Rpm * .05) || Span(x => x.LoadMs) > Math.Max(Set.Calm, f.LoadMs * .06)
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
            foreach (var t0 in Tables) for (int i = 0; i < t0.Cells; i++) if (all || Worth(now, t0, i) != Worth(_seen, t0, i)) _cell[t0.From + i].Clear();
            if (_ms && Tables.Where(t => t.Of.Size > 1).Any(t => !now.AsSpan(t.Addr - Start, t.Cells * 2).SequenceEqual(_seen.AsSpan(t.Addr - Start, t.Cells * 2)))) { var top = Tables.First(t => t.Mode == TuneSet.Full); for (int i = 0; i < top.Cells; i++) _cell[top.From + i].Clear(); } // full throttle stands on the common table
            if (all || _m41) foreach (var o in _node) o.Clear(); // on MS41 the curve and the injectors are judged through the tables
            _hold = Settle; _seen = now;
        }
        _recent.Enqueue(f); if (_recent.Count > Settle) _recent.Dequeue();
        _sinceApply++;
        if (_past.Count > 0 && f.T < _past[^1].T) _past.Clear();
        _past.Add(f); while (_past[0].T < f.T - 3.5) _past.RemoveAt(0);
        if (Set.See(f, cal) is not { } here) { Collecting = false; Status = "Жду данные по K-Line"; return null; }
        bool idle = here.Idle, wot = here.Full, loop = here.Loop;

        _leanFrames = Opt.Sensor == "wide" && wot && !f.Cut && f.Wide > Opt.Wot + 1.5 && f.Rpm > 1500 ? _leanFrames + 1 : 0;
        if (_leanFrames > 6) Alarm = $"Бедная смесь на полном газе: {f.Wide:F1}. Отпустите педаль.";
        else if (!wot) Alarm = "";

        Collecting = false;
        if (_hold > 0) { _hold--; Status = "Записано, жду, пока смесь установится"; return null; }
        double trim = here.Trim;
        // With its sensor unplugged M3.3.1 goes on "listening" and stops at the limit of its correction. A correction that does not move at all holds no 14.7: the loop is as good as open.
        if (loop && !_m31 && _recent.Count == Settle && _recent.All(x => Set.See(x, cal) is { } q && Math.Abs(q.Trim - trim) < .0002)) loop = false;
        if (!loop || !double.IsFinite(trim)) _trims.Clear(); else { _trims.Enqueue(trim); if (_trims.Count > 2 * _still) _trims.Dequeue(); }
        string? why = Reject(f, idle, wot, loop, trim);
        var at = f; // where the engine was when this mixture was burnt
        if (_owed && !wot) { _owed = false; _sinceApply = 0; if (Proposal(cal, true) is { } late) return late; }
        if (why != null)
        {
            if (!wot || !why.StartsWith("Режим меняется", StringComparison.Ordinal) || Pull(f, cal, out why) is not { } p) { Status = why; Skipped++; return null; }
            at = p; here = Set.See(p, cal)!;
        }

        if (Set.At(here) is not { } place) { Status = _m17 ? "Не видно, какую из карт топлива программа читает сейчас: подержите режим ровно" : "Не видно, включён ли VANOS: какая из двух карт работает, неизвестно"; Skipped++; return null; }
        // The camshaft needs a moment to turn, and the mixture burnt before it did belongs to the other table.
        if (place.Vanos != null && _past.Any(x => x.T > at.T - .6 && x.T <= f.T && Set.See(x, cal)?.Vanos != here.Vanos)) { Status = "VANOS переключился, жду"; Skipped++; return null; }
        var t = Tables.First(x => x.Id == place.Id);
        var (r, fr) = Pos(t.R, here.Rpm); var (c, fc) = Pos(t.C, here.Load);
        double asked = 0; // the multiplier the tables give at this point: 1.10 means the ECU wants 14.7 / 1.10
        for (int a = 0; a < 2; a++) for (int b = 0; b < 2; b++)
        {
            double w = (a == 0 ? 1 - fr : fr) * (b == 0 ? 1 - fc : fc);
            if (w > 0 && !_ms) asked += w * Set.Byte(cal, t.Addr + (r + a) * t.Cols + c + b) / 128.0;
        }
        bool narrow = Opt.Sensor == "narrow";
        double seen = narrow ? 1 : f.Wide / Stoich, target = (idle ? Opt.Idle : wot ? Opt.Wot : Opt.Part) / Stoich;
        // In closed loop the ECU aims at 14.7 whatever the table says, so there the table multiplier is not "asked".
        double byTable = Math.Clamp(trim * seen / (loop ? 1 : target), .5, 1.9), byHardware = _m41 ? byTable : Math.Clamp(trim * seen * (loop ? 1 : asked), .5, 1.9); // MS41 keeps no mixture anywhere: its tables are taken as written for the wanted one
        for (int a = 0; a < 2; a++) for (int b = 0; b < 2; b++)
        {
            double w = (a == 0 ? 1 - fr : fr) * (b == 0 ? 1 - fc : fc);
            if (w < .12) continue; // a far neighbour says little about itself
            int i = t.From + (r + a) * t.Cols + c + b;
            _cell[i].Add(f.T, byTable, w); if (_ms && wot && b == 0) { _air[r + a] = _air[r + a] > 0 ? _air[r + a] * .9 + here.Load * .1 : here.Load; _early[r + a] = here.Vanos == true; }
        }
        if ((!_ms || _m41) && !_m17) // what mixture the table of MS40 was written for is not known, so nothing can be said about meter and injectors there
        {
        double x = MafIndex(here, at.EcuRpm, cal) / 16; int n = Math.Clamp((int)x, 0, Nodes - 2); double fx = Math.Clamp(x - n, 0, 1);
        foreach (var (k, w) in new[] { (n, 1 - fx), (n + 1, fx) })
        {
            if (w < .12) continue;
            _node[k].Add(f.T, byHardware, w);
        }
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
    private double MafIndex(TuneSet.Point p, double rpm, byte[] cal)
    {
        double raw = Set.Air(p, rpm, cal);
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
            foreach (var t in Tables) for (int j = 0; j < t.Cells; j++)
            {
                int i = t.From + j, at = t.Addr - Start + j * t.Of.Size; bool wide = t.Of.Size > 1; double Val(byte[] b) => Worth(b, t, j); double under = Under(o, t, j); // what the cell is added to, already corrected
                double shift = _ms && t.Mode == TuneSet.Full ? Moved(o, src, t, j) : t.Of.Over != null ? (Val(src) + under - Under(src, t, j)) / Math.Max(1, Val(src)) : 1;
                if (!Good(_cell[i], Enough) && Math.Abs(shift - 1) < .012 || Opt.Lock != null && Array.IndexOf(Opt.Lock, i) >= 0) continue;
                double k = Good(_cell[i], Enough) ? _cell[i].Mean : 1;
                if (t.Mode == TuneSet.Full && k < 1) k = Math.Min(1, k + .02); // lean out full throttle less boldly than enrich it
                k = Step(k) / shift;
                if (Math.Abs(k - 1) < .012) continue; // finer than one table unit
                if (t.Of.Over != null) k *= shift; // the sum of the two is what was measured
                double min = Math.Max(under != 0 ? under : 1, Val(was) * lo), max = Math.Min(under + (wide ? 65535 : 255), Val(was) * hi);
                int v = (int)Math.Round(Math.Clamp(Val(src) * k, min, Math.Max(min, max)) - under); o[at] = (byte)v; if (wide) o[at + 1] = (byte)(v >> 8);
            }
            return o.AsSpan().SequenceEqual(now) ? null : (Start, o);
        }
        if (Opt.Goal == "injectors")
        {
            if (Overall() is not { } g || Math.Abs(g.Factor - 1) < .01 || g.Sure < Opt.Sure / 100) return null;
            if (Set.Whole) { var all = Scaled(Part(from, (Start, Length)), stepwise ? Math.Clamp(g.Factor, .9, 1.1) : 1 + (g.Factor - 1) * part); return all.AsSpan().SequenceEqual(Part(cal, (Start, Length))) ? null : (Start, all); }
            var v = Set.Multiplier(Set.Raw(from) * (stepwise ? Math.Clamp(g.Factor, .9, 1.1) : 1 + (g.Factor - 1) * part));
            return v.AsSpan().SequenceEqual(Part(cal, Fuel)) ? null : (Fuel.Addr, v);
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

    /// <summary>What a cell stands on: 0 where it multiplies or is the injection, 256 at full throttle of Siemens, on MS41 the cell of the main table for the one that is added to it.</summary>
    private double Under(byte[] area, Table t, int j) { if (t.Of.Over is not { } m) return t.Of.Base; int at = m.Addr - Start + 2 * j; return (area[at] | area[at + 1] << 8) - 32768; }
    /// <summary>What the fuel follows: the cell with what it stands on.</summary>
    private double Worth(byte[] area, Table t, int j) { int at = t.Addr - Start + j * t.Of.Size; return Under(area, t, j) + (t.Of.Size > 1 ? area[at] | area[at + 1] << 8 : area[at]); }
    /// <summary>MS41: both tables of injection times with every cell k times as long. The share of full throttle stays: it multiplies them.</summary>
    private byte[] Scaled(byte[] area, double k)
    {
        var o = (byte[])area.Clone();
        foreach (var t in Tables.Where(t => t.Of.Size > 1)) for (int j = 0; j < t.Cells; j++) { int at = t.Addr - Start + 2 * j, zero = t.Of.Over != null ? 32768 : 0, v = (int)Math.Round(Math.Clamp(((area[at] | area[at + 1] << 8) - zero) * k + zero, 0, 65535)); o[at] = (byte)v; o[at + 1] = (byte)(v >> 8); }
        return o;
    }
    /// <summary>The same as one number, against the start: the mean of the main table.</summary>
    private double Share(byte[] area) { var b = Part(_baseCal, (Start, Length)); double S(byte[] x) => Enumerable.Range(0, Tables[0].Cells).Sum(j => Worth(x, Tables[0], j)); return S(area) / Math.Max(1, S(b)); }

    /// <summary>
    /// Siemens: full throttle takes the injection from the common table and adds its share. When part load corrects the cells it stands on, full throttle would move with them,
    /// also where nobody measured it, so the share gives that change back. The load of full throttle is the measured one, or the mean of the neighbours' until there is one.
    /// </summary>
    private double Moved(byte[] next, byte[] was, Table t, int row)
    {
        double air = _air[row]; if (!(air > 0)) { var known = _air.Where(x => x > 0).ToArray(); if (known.Length == 0) return 1; air = known.Average(); }
        double Sum(byte[] x) => Set.Between(x, Start, Tables[0].Of, Tables[0].R, Tables[0].C, t.R[row], air) + (_m41 && _early[row] ? Set.Between(x, Start, Tables[1].Of, Tables[1].R, Tables[1].C, t.R[row], air) - 32768 : 0);
        double a = Sum(was), b = Sum(next);
        return a > 0 ? b / a : 1;
    }
    private readonly double[] _air = new double[24]; private readonly bool[] _early = new bool[24]; // by speed: the load at full throttle, and whether the camshaft was early

    /// <summary>Smoothed factor for every curve point. Between visited points it is interpolated, outside them the nearest one holds.</summary>
    private double[]? MafFactors()
    {
        var at = Enumerable.Range(0, Nodes).Where(i => Good(_node[i], EnoughFlow)).ToArray();
        if (at.Length < 2) return null;
        var k = at.Select(i => _node[i].Mean).ToArray();
        var s = k.Select((v, i) => (v * 2 + k[Math.Max(0, i - 1)] + k[Math.Min(k.Length - 1, i + 1)]) / 4).ToArray();
        return Enumerable.Range(0, Nodes).Select(n =>
        {
            int j = Array.FindIndex(at, a => a >= n);
            return j < 0 ? s[^1] : j == 0 || at[j] == n ? s[j] : s[j - 1] + (s[j] - s[j - 1]) * (n - at[j - 1]) / (at[j] - at[j - 1]);
        }).ToArray();
    }

    /// <summary>One factor for everything: the mean over air flow, each part of the range counted once.</summary>
    public (double Factor, double Spread, int Points, double Error, double Sure)? Overall()
    {
        var at = _node.Where(x => x.W >= EnoughFlow).ToArray(); int n = at.Length;
        if (n < 3) return null;
        double m = at.Average(x => x.Mean), spread = Math.Sqrt(at.Sum(x => (x.Mean - m) * (x.Mean - m)) / n), error = Math.Sqrt(spread * spread / (n - 1) + at.Average(x => x.Error * x.Error) / n);
        return (m, spread, n, error, Stat.Within(Stat.Same, error));
    }

    /// <summary>What the error looks like: none, the same everywhere (injectors), following the air flow (MAF), or neither (tables).</summary>
    public string Cause()
    {
        if (Overall() is not { Points: >= 4 } g) return "";
        if (g.Spread < .035) return Math.Abs(g.Factor - 1) < .03 ? "none" : "injectors";
        double inside = 0, w = 0;
        foreach (var x in _node) if (x.W >= EnoughFlow) { inside += x.Scatter; w += x.W; }
        return Math.Sqrt(Math.Max(0, inside / w)) < g.Spread * .6 ? "maf" : "tables";
    }

    /// <summary>A hole in a recording: what was before it says nothing about what comes after. The samples stay.</summary>
    public void Break() { _recent.Clear(); _past.Clear(); _trims.Clear(); _owed = false; }
        public void Forget() { foreach (var x in _cell.Concat(_node)) x.Clear(); _recent.Clear(); _past.Clear(); _trims.Clear(); _hold = Settle; _owed = false; }
    /// <summary>Everything this run changed, back to the values at its start.</summary>
    public IEnumerable<(int Addr, byte[] Bytes)> Undone(byte[] cal) => Areas.Where(a => !Part(cal, a).AsSpan().SequenceEqual(Part(_home ?? _before ?? _baseCal, a))).Select(a => (a.Addr, Part(_home ?? _before ?? _baseCal, a)));
    private bool Good(Stat x, double enough) => x.W >= enough && x.Sure >= Opt.Sure / 100;

    /// <summary>A short name for the bytes this tuning reads and writes: the spark maps may change without making a correction another one.</summary>
    public string Key(byte[] cal) => LogTune.Hash(Watch(cal));
    public static string Key(Block b, byte[] cal) { var s = TuneSet.For(b); return LogTune.Hash(new[] { s.Range, s.Maf, s.Fuel }.Where(a => a.Len > 0).SelectMany(a => s.Bytes(cal, a)).ToArray()); }
    /// <summary>A new run after an old one: "back" still returns to where the old one began.</summary>
    public void BackTo(AutoTune old, byte[] cal) { if (old.Start == Start && old.Undone(cal).Any()) _home = (byte[])(old._home ?? old._before ?? old._baseCal).Clone(); }
    private byte[]? _home;
    /// <summary>
    /// For the notes: what stands behind a correction. Every measured place with its error, how sure it is, and what was done there.
    /// Tables: cells. The MAF curve and the injectors: points by air flow, because their correction reaches everything at once.
    /// </summary>
    public (int Addr, List<TuneNotes.Item> Items) Explain((int Addr, byte[] Next) p, byte[] cal)
    {
        var o = new List<TuneNotes.Item>(); var now = Part(cal, (p.Addr, p.Next.Length)); double Read(byte[] b, int at) => p.Next.Length < 2 ? b[at] : b[at] | b[at + 1] << 8;
        TuneNotes.Item Of(int i, Stat x, double old, double next) => new(i, old, next, Math.Round((x.Mean - 1) * 100, 1), Math.Round(x.Error * 100, 1), (int)Math.Round(x.Sure * 100), x.Visits);
        if (Opt.Goal == "tables") { foreach (var t in Tables) for (int j = 0; j < t.Cells; j++) { int i = t.From + j, at = t.Addr - Start + j * t.Of.Size; double V(byte[] b) => t.Of.Size > 1 ? b[at] | b[at + 1] << 8 : b[at]; if (_cell[i].W >= Enough || V(now) != V(p.Next)) o.Add(Of(i, _cell[i], V(now), V(p.Next)) with { Base = (int)Under(p.Next, t, j), From = t.Of.Over == null ? null : (int)Under(now, t, j) }); } return (p.Addr, o); }
        for (int i = 0; i < Nodes; i++)
            if (_node[i].W >= EnoughFlow) { if (Opt.Goal == "injectors" && Set.Whole) { o.Add(Of(i, _node[i], Math.Round(Share(now), 4), Math.Round(Share(p.Next), 4))); continue; } int a = Opt.Goal == "maf" ? 2 * Math.Min(255, 16 * i) : 0; o.Add(Of(i, _node[i], Read(now, a), Read(p.Next, a))); }
        return (p.Addr, o);
    }
    /// <summary>What is measured now in the places of a correction made before. Null: not enough data there yet.</summary>
    public (double Err, double Pm, int Sure)? Now(string goal, int i) =>
        (goal == "tables" ? (_cell[i], Enough) : (_node[i], EnoughFlow)) is var (x, n) && x.W >= n ? (Math.Round((x.Mean - 1) * 100, 1), Math.Round(x.Error * 100, 1), (int)Math.Round(x.Sure * 100)) : null;

    public object View(byte[] cal, LogTune.Result? log = null, object? check = null)
    {
        var p = Proposal(cal, false); var now = Part(cal, (Start, Length)); var was = Part(_baseCal, (Start, Length));
        int ready = p == null ? 0 : Opt.Goal == "tables" ? Tables.Sum(t => Enumerable.Range(0, t.Cells).Count(j => { int at = t.Addr - Start + j * t.Of.Size; return p.Value.Next[at] != now[at] || t.Of.Size > 1 && p.Value.Next[at + 1] != now[at + 1]; })) : 1;
        var g = Overall(); var next = Opt.Goal == "maf" && p is { } q ? q.Next : null;
        return new
        {
            on = On, log, check, status = Status, collecting = Collecting, alarm = Alarm, accepted = Accepted, skipped = Skipped, options = Opt, ready,
            changed = Undone(cal).Any(), cause = Cause(),
            overall = g is { } x ? new { factor = Math.Round(x.Factor, 4), spread = Math.Round(x.Spread, 4), points = x.Points, pm = Math.Round(x.Error * 100, 1), sure = (int)Math.Round(x.Sure * 100) } : null,
            fuel = new { now = Math.Round(Set.Whole ? Share(now) : Set.Mult(cal), 4), was = Math.Round(Set.Mult(_baseCal), 4), next = Opt.Goal == "injectors" && p is { } y ? Set.Whole ? Math.Round(Share(y.Next), 4) : Math.Round((y.Next.Length > 1 ? y.Next[0] | y.Next[1] << 8 : y.Next[0]) / (double)Set.One, 4) : (double?)null },
            goals = Set.Goals,
            maf = Maf.Len == 0 ? null : new
            {
                error = Enumerable.Range(0, Nodes).Select(i => _node[i].W > 1 ? Math.Round((_node[i].Mean - 1) * 100, 1) : (double?)null),
                data = _node.Select(x => Math.Round(Math.Min(1, x.W / EnoughFlow), 2)), sure = _node.Select(x => (int)Math.Round(x.Sure * 100)),
                was = Enumerable.Range(0, 256).Select(i => Word(_baseCal, Maf.Addr + 2 * i)), now = Enumerable.Range(0, 256).Select(i => Word(cal, Maf.Addr + 2 * i)),
                next = next == null ? null : Enumerable.Range(0, 256).Select(i => next[2 * i] | next[2 * i + 1] << 8)
            },
            tables = Tables.Select(t => new
            {
                id = t.Id, name = t.Of.Name,
                start = t.From,
                error = Of(t, x => x.W > 1 ? Math.Round((x.Mean - 1) * 100, 1) : (double?)null),
                data = Of(t, x => Math.Round(Math.Min(1, x.W / Enough), 2)),
                // how far the answer can be trusted: percent, plus or minus, separate visits, seconds, scatter, and what is missing
                sure = Of(t, x => (int)Math.Round(x.Sure * 100)), pm = Of(t, x => x.W > 1 ? Math.Round(x.Error * 100, 1) : (double?)null), visits = Of(t, x => x.Visits), time = Of(t, x => Math.Round(x.W / 12.5, 1)),
                noise = Of(t, x => Math.Round(x.Inside * 100, 1)), weak = Of(t, x => x.W > 1 ? x.Weak(Enough) : ""),
                was = Enumerable.Range(0, t.Cells).Select(i => Set.Cell(_baseCal, t.Of, i))
            })
        };
    }
}
