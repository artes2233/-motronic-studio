using System.Globalization;
using System.Text;

namespace MotronicApp;

/// <summary>
/// The bench engine made out of a recording of the car: what the idle valve and the throttle really let through, how the cylinders fill at full throttle, how much fuel a millisecond of injection brings,
/// what gets in past the air meter, how heavy the crankshaft is and what the engine spends at idle. Only for M3.1 through its fast mode: no other line gives the valve and the injection.
/// The oxygen sensor tells nothing about full throttle, so the mixture there is an extrapolation.
/// </summary>
public sealed record EngineFit(string From, string Set, double Injectors, double Volt, string[] Say)
{
    // The same numbers as in tools/worker12/plant_m50.inc: this class turns its formulas around.
    private const double Air = .49, Cylinders = 6, PerWord = 1.016, Heat = 43000 * .4063, Drag = 17, DragPerRpm = .0036, Pumping = 14, RadPerRpm = Math.PI / 30;
    private static readonly (double X, double Y)[] Plain = { (0, .766), (1000, .820), (2000, .875), (3000, .941), (4000, 1.028), (4700, 1.083), (5300, 1.078), (5900, 1.050), (6500, .963), (7000, .875) };
    private static readonly (double X, double Y)[] Small = { (0, 3.0), (4, 2.46), (8, 1.82), (16, 1.63), (32, 2.14), (48, 2.28), (70, 1.6), (100, 1.0) };
    private static double Line(IReadOnlyList<(double X, double Y)> v, double x) { if (x <= v[0].X) return v[0].Y; for (int i = 1; i < v.Count; i++) if (x <= v[i].X) return v[i - 1].Y + (v[i].Y - v[i - 1].Y) * (x - v[i - 1].X) / (v[i].X - v[i - 1].X); return v[^1].Y; }
    private static double Throttle(double p) => 420 * Math.Pow(p / 100, 1.7) * Line(Small, p);
    private static double Mid(IEnumerable<double> v) { var a = v.Where(double.IsFinite).OrderBy(x => x).ToArray(); return a.Length == 0 ? double.NaN : (a[(a.Length - 1) / 2] + a[a.Length / 2]) / 2; }
    /// <summary>The nearest curve that never falls.</summary>
    private static double[] Rising(double[] y, double[] w)
    {
        var o = new List<(double Y, double W, int N)>();
        for (int i = 0; i < y.Length; i++) { o.Add((y[i], w[i], 1)); while (o.Count > 1 && o[^2].Y > o[^1].Y) { var (b, a) = (o[^1], o[^2]); o.RemoveRange(o.Count - 2, 2); o.Add(((a.Y * a.W + b.Y * b.W) / (a.W + b.W), a.W + b.W, a.N + b.N)); } }
        return o.SelectMany(q => Enumerable.Repeat(q.Y, q.N)).ToArray();
    }

    /// <summary>The columns of a recording, NaN where a cell is empty.</summary>
    public static Dictionary<string, double[]> Columns(string csv, out string head)
    {
        var l = csv.TrimStart('\uFEFF').Split('\n').Select(x => x.TrimEnd('\r')).Where(x => x != "").ToArray(); if (l.Length < 3 || !l[0].StartsWith("source=", StringComparison.Ordinal)) throw new InvalidOperationException("Это не журнал Motronic Studio.");
        head = l[0]; var h = l[1].Split(','); var o = h.Distinct().ToDictionary(n => n, _ => new double[l.Length - 2]);
        for (int i = 2; i < l.Length; i++) { var c = l[i].Split(','); for (int k = 0; k < h.Length; k++) o[h[k]][i - 2] = k < c.Length && double.TryParse(c[k], NumberStyles.Float, CultureInfo.InvariantCulture, out var v) ? v : double.NaN; }
        return o;
    }

    /// <param name="meter">The curve of the air meter of the ECU, 256 numbers, 4 to a kg/h.</param>
    public static EngineFit Of(string name, string csv, int[] meter)
    {
        var d = Columns(csv, out _); double[] C(string n) => d.TryGetValue(n, out var v) ? v : throw new InvalidOperationException("В записи нет нужных колонок. Нужна запись с машины в быстром режиме, сделанная этой версией программы.");
        double[] t = C("Time_s"), r = C("RPM"), l = C("Load_ms"), p = C("TPS_pct"), kgh = C("Air_kgh"), iv = C("Idle_valve_pct"), ect = C("Coolant_C"), ti = C("FuelWord"), cut = C("FuelCut"), loop = C("Loop_closed"), lam = C("Lambda_V"), sp = C("Speed_kmh"), s = C("Spark_deg"), volt = C("Battery_V");
        int n = t.Length; if (!loop.Any(double.IsFinite) && d.TryGetValue("ECU_flags", out var fl)) loop = fl.Select(x => double.IsFinite(x) ? (int)x >> 14 & 1 : double.NaN).ToArray(); // the bench says it in the flags
        if (n < 500) throw new InvalidOperationException("Запись слишком короткая."); var say = new List<string>(); var ru = CultureInfo.GetCultureInfo("ru-RU"); string N(double x, int k = 0) => x.ToString("F" + k, ru);
        // The ECU takes the cell of the curve below the reading, so on the average it sees half a cell less than there is.
        var g = kgh.Select(a => { if (!double.IsFinite(a)) return double.NaN; int i = Array.FindIndex(meter, m => m >= a * 4 - .3); return i is < 1 or > 253 ? a / 3.6 : (a + (meter[i + 1] - meter[i]) / 8.0) / 3.6; }).ToArray();
        int[] Back(double sec) { var o = new int[n]; for (int i = 0, j = 0; i < n; i++) { while (t[i] - t[j] > sec) j++; o[i] = j; } return o; }
        int[] j3 = Back(.3), j45 = Back(.45);
        double Span(double[] x, int a, int b) { double lo = double.MaxValue, hi = double.MinValue; for (int i = a; i <= b; i++) if (double.IsFinite(x[i])) { lo = Math.Min(lo, x[i]); hi = Math.Max(hi, x[i]); } return hi - lo; }
        double Most(double[] x, int a, int b) { double hi = double.MinValue; for (int i = Math.Max(0, a); i <= Math.Min(n - 1, b); i++) if (x[i] > hi) hi = x[i]; return hi; }
        var all = Enumerable.Range(0, n).ToArray(); double Cap0(double rpm) => Air * Line(Plain, rpm) * rpm * Cylinders / 120;

        // full throttle: how the cylinders fill
        var wide = all.Where(i => p[i] > 70 && cut[i] == 0 && r[i] > 1200 && l[i] > 4 && double.IsFinite(g[i])).GroupBy(i => (int)(r[i] / 250)).Where(q => q.Count() >= 8).OrderBy(q => q.Key).Select(q =>
        { double op = Throttle(Mid(q.Select(i => p[i]))), x = Mid(q.Select(i => g[i] / Cap0(r[i]))), c = Mid(q.Select(i => Cap0(r[i]))); return (X: Math.Round(Mid(q.Select(i => r[i]))), Y: x / Math.Sqrt(Math.Max(.05, 1 - x * c / op * (x * c / op)))); }).ToList();
        var fill = Plain.ToList();
        if (wide.Count > 0) { fill = new[] { 0.0, 1000 }.Where(x => x < wide[0].X).Concat(wide.Select(q => q.X)).Concat(Plain.Select(q => q.X).Where(x => x > wide[^1].X + 200)).Select(x => (x, Math.Round(Line(Plain, x) * Line(wide, x), 3))).ToList(); say.Add($"Полный газ: цилиндры наполняются на {string.Join(", ", wide.Where((_, i) => i % Math.Max(1, (wide.Count + 2) / 4) == 0 || i == wide.Count - 1).Select(q => $"{N(100 * Line(Plain, q.X) * q.Y)} % при {N(q.X)}"))} об/мин."); }
        else say.Add("Полного газа в записи нет: наполнение осталось обычным для M50B25.");
        var cap = r.Select(x => Air * Line(fill, x) * x * Cylinders / 120).ToArray(); var opening = all.Select(i => g[i] / Math.Sqrt(Math.Max(.02, 1 - g[i] / cap[i] * (g[i] / cap[i])))).ToArray();

        // closed throttle: what comes through the idle valve
        var shut = all.Where(i => i >= 60 && i % 3 == 0 && p[i] == 0 && r[i] > 400 && double.IsFinite(iv[i] + opening[i]) && Most(p, j45[i], i) == 0 && Span(r, j45[i], i) < Math.Max(60, .12 * r[i])).GroupBy(i => (int)iv[i]).Where(q => q.Count() >= 15).OrderBy(q => q.Key).Select(q => (X: Mid(q.Select(i => iv[i])), Y: Mid(q.Select(i => opening[i])), W: Math.Sqrt(q.Count()))).ToArray();
        if (shut.Length < 2) throw new InvalidOperationException("В записи мало холостого хода. Нужно хотя бы полминуты прогретого холостого и несколько нажатий на газ.");
        var vy = Rising(shut.Select(q => q.Y).ToArray(), shut.Select(q => q.W).ToArray()); var valve = new List<(double X, double Y)> { (15, Math.Max(.5, vy[0] - .25 * (shut[0].X - 15))) }; valve.AddRange(shut.Select((q, i) => (q.X, vy[i]))); valve.Add((100, vy[^1] + .12 * (100 - shut[^1].X)));

        // open throttle
        double usual = Mid(all.Where(i => p[i] > 0).Select(i => iv[i])); if (!double.IsFinite(usual)) usual = shut[^1].X;
        double[] edge = { .4, 1.5, 3, 4.5, 6, 8, 10, 13, 17, 22, 28, 36, 46, 60 }; var open = all.Where(i => i >= 60 && i % 2 == 0 && p[i] > 0 && cut[i] == 0 && r[i] > 600 && g[i] / cap[i] < .9 && Span(p, j3[i], i) < Math.Max(1.2, .12 * p[i]) && Span(l, j3[i], i) < Math.Max(.25, .1 * l[i]) && Span(r, j3[i], i) < Math.Max(120, .1 * r[i])).ToArray();
        var gas = edge.Zip(edge.Skip(1)).Select(e => open.Where(i => p[i] >= e.First && p[i] < e.Second).ToArray()).Where(q => q.Length >= 12).Select(q => (X: Mid(q.Select(i => p[i])), Y: Math.Max(.05, Mid(q.Select(i => opening[i] - Line(valve, double.IsFinite(iv[i]) ? iv[i] : usual)))), W: Math.Sqrt(q.Length))).ToArray();
        var pedal = new List<(double X, double Y)> { (0, 0) }; double last = 0, ratio = 1;
        if (gas.Length > 0) { var gy = Rising(gas.Select(q => q.Y).ToArray(), gas.Select(q => q.W).ToArray()); pedal.AddRange(gas.Select((q, i) => (q.X, gy[i]))); last = gas[^1].X; ratio = gy[^1] / Throttle(last); }
        foreach (double x in new double[] { 2, 4, 6, 8, 12, 16, 22, 30, 40, 50, 60, 75, 100 }) if (x > last * 1.1) pedal.Add((x, Throttle(x) * (ratio + (1 - ratio) * Math.Min(1, (x - last) / 40))));
        for (int i = 1; i < pedal.Count; i++) if (pedal[i].Y < pedal[i - 1].Y) pedal[i] = (pedal[i].X, pedal[i - 1].Y);

        // mixture: where the ECU follows its sensor, its injection against the air is what the engine needs. More fuel for a small flow than for a large one means air the meter does not see.
        var mix = new List<(double Air, double Need, int N)>(); var fresh = all.Where(i => i >= 60 && ti[i] > 600 && ti[i] != ti[i - 1] && cut[i] == 0 && ect[i] > 66 && loop[i] == 1 && p[i] < 60 && double.IsFinite(kgh[i])).Where(i => { int e = Math.Min(n - 1, i + 3); for (int k = j45[i]; k <= e; k++) if (!double.IsFinite(l[k])) return false; return Span(l, j45[i], e) <= Math.Max(.15, .08 * l[i]) && Span(r, j45[i], e) <= Math.Max(80, .05 * r[i]); }).Select(i => (A: r[i] * (l[i] + .025) / 86.5, Y: ti[i] / 1000 / (l[i] + .025))).ToArray();
        double[] flow = { 8, 18, 30, 45, 65, 95, 400 }; foreach (var (a, b) in flow.Zip(flow.Skip(1))) { var q = fresh.Where(x => x.A >= a && x.A < b).ToArray(); if (q.Length >= 8) mix.Add((Mid(q.Select(x => x.A)), Mid(q.Select(x => x.Y)), q.Length)); }
        double inj = 1, leak = 0;
        if (mix.Count > 0)
        {
            double w0 = 0, w1 = 0, w2 = 0, y0 = 0, y1 = 0; foreach (var (a, y, c) in mix) { double w = Math.Min(c, 150), x = 1 / a; w0 += w; w1 += w * x; w2 += w * x * x; y0 += w * y; y1 += w * x * y; } // y = k (1 + leak / air)
            double det = w0 * w2 - w1 * w1, k = y0 / w0; if (mix.Count > 1 && det > 1e-9) { double c0 = (y0 * w2 - y1 * w1) / det, c1 = (y1 * w0 - y0 * w1) / det; if (c1 > 0 && c0 > .3) { k = c0; leak = Math.Min(8, c1 / c0); } }
            inj = Math.Clamp(PerWord / k, .6, 1.8);
            say.Add($"Топливо: на то же время впрыска приходит {(Math.Abs(inj - 1) < .02 ? "столько же, сколько" : N(Math.Abs(inj - 1) * 100) + (inj > 1 ? " % больше, чем" : " % меньше, чем"))} у штатных форсунок при 3,5 бара{(leak > .3 ? $"; мимо ДМРВ проходит около {N(leak, 1)} кг/ч воздуха" : "")}. {(mix.Count < 3 ? "Точек на ходу мало, это прикидка." : "")}".TrimEnd());
        }
        else say.Add("Лямбда в записи не работала: форсунки остались штатными.");
        leak /= 3.6;

        // idle: what the engine spends, by the formulas of the model
        var warm = all.Where(i => p[i] == 0 && r[i] is > 450 and < 950 && ect[i] > 66 && cut[i] == 0 && double.IsFinite(g[i]) && double.IsFinite(s[i])).ToArray(); if (warm.Length < 200) throw new InvalidOperationException("В записи мало прогретого холостого хода, нужно хотя бы полминуты при 66 °C и выше.");
        double r0 = Mid(warm.Select(i => r[i])), g0 = Mid(warm.Select(i => g[i])), s0 = Mid(warm.Select(i => s[i])), o0 = Mid(warm.Select(i => opening[i])), sum = g0 * (o0 + leak) / o0, share = sum / (Air * Line(fill, r0) * r0 / 20);
        double best = Math.Clamp(12 + .003 * r0 + 14 * (1 - share), 8, 45), spark = 1 - Math.Pow((s0 - best) / 58, 2), nm = sum / 14.7 * Heat * (1 - .3 * (1 - share)) * spark / (r0 * RadPerRpm), idle = Math.Clamp((nm - Drag - DragPerRpm * r0 - Pumping * (1 - share)) / Math.Clamp((1600 - r0) / 700, .1, 1), -20, 60);
        say.Insert(0, $"Холостой ход: {N(r0)} об/мин, {N(Mid(warm.Select(i => kgh[i])), 1)} кг/ч воздуха, нагрузка {N(Mid(warm.Select(i => l[i])), 2)} мс, угол {N(s0, 1)}°, клапан {N(Mid(warm.Select(i => iv[i])))} %.");

        // thick_oil: the first car at 36 °C did 861 rpm, 1.95 ms and 38.3 % of the valve, the bench with this number 790, 1.95 and 38.0. Colder than that nothing was measured.
        // coasting with the clutch out: the slope tells the weight
        var heavy = new List<double>(); for (int i = 0; i < n; i++) if (cut[i] == 1 && p[i] == 0 && r[i] > 1700) { int j = i; while (j + 1 < n && cut[j + 1] == 1 && p[j + 1] == 0 && r[j + 1] > 1650 && t[j + 1] - t[j] < .3) j++; double slope = (r[i] - r[j]) / Math.Max(.01, t[j] - t[i]), m = (r[i] + r[j]) / 2; if (t[j] - t[i] > .3 && Most(sp, i - 100, j + 100) <= 3 && slope > 50) heavy.Add((Drag + DragPerRpm * m + 13) / (slope * RadPerRpm)); i = j; }
        double inertia = .22; if (heavy.Count > 2) { heavy.Sort(); inertia = Math.Clamp(heavy[(heavy.Count - 1) / 4], .15, .5); say.Add($"Сбросы газа: обороты падают {(inertia > .25 ? "медленнее, чем" : inertia < .19 ? "быстрее, чем" : "как")} у модели, маховик взят {N(inertia, 2)} кг·м²."); }
        int voice = Array.FindIndex(lam, x => double.IsFinite(x)), alive = Array.FindIndex(lam, x => x < .38 || x > .52); double sensor = voice >= 0 && alive > voice && t[alive] - t[voice] > 20 ? ect[alive] : double.NaN; if (double.IsFinite(sensor)) say.Add($"Лямбда-зонд ожил при {N(sensor)} °C.");
        string L(IEnumerable<(double X, double Y)> v) => string.Join(",", v.Select(q => FormattableString.Invariant($"{q.X:0.#}:{q.Y:0.###}")));
        string set = FormattableString.Invariant($"filling={L(fill)} valve={L(Clean(valve))} throttle={L(Clean(pedal))} leak={leak:0.###} idle_nm={idle:0.#} inertia={inertia:0.###} thick_oil=0.12{(double.IsFinite(sensor) ? $" sensor={sensor:0.#}" : "")}");
        double v0 = Mid(warm.Select(i => volt[i])); return new EngineFit(name, set, Math.Round(inj, 4), v0 is > 11 and < 15 ? Math.Round(v0, 2) : 0, say.ToArray());
    }
    /// <summary>What the bench did with the trip against what the car did, by the way of driving.</summary>
    public static string[] Compare(List<(int Row, Frame F)> o, Dictionary<string, double[]> d)
    {
        double[] r = d["RPM"], l = d["Load_ms"], p = d["TPS_pct"], s = d["Spark_deg"], ti = d["FuelWord"], cut = d["FuelCut"]; var ru = CultureInfo.GetCultureInfo("ru-RU"); string N(double x, int k) => x.ToString("F" + k, ru); var say = new List<string>();
        // where the pedal has just moved the two are a tenth of a second apart and nothing can be compared
        var still = Enumerable.Range(0, o.Count).Where(i => i >= 12 && Enumerable.Range(i - 11, 11).All(k => Math.Abs(p[o[k + 1].Row] - p[o[k].Row]) <= 1) && cut[o[i].Row] == 0 && !o[i].F.Cut && o[i].F.Rpm > 300).ToArray();
        foreach (var (name, on) in new (string, Func<int, bool>)[] { ("Холостой ход", i => p[i] == 0 && r[i] < 800), ("Малый газ, до 9 %", i => p[i] is > 0 and < 9 && r[i] > 900), ("Средний газ, 9–30 %", i => p[i] is >= 9 and < 30 && r[i] > 900), ("Полный газ до 3000 об/мин", i => p[i] > 75 && r[i] is > 1200 and < 3000), ("Полный газ выше 3000", i => p[i] > 75 && r[i] >= 3000) })
        {
            var q = still.Where(i => on(o[i].Row)).ToArray(); if (q.Length < 12) continue; double afr = Mid(q.Where(i => (o[i].F.Ram(0xB7) & 0x40) == 0).Select(i => o[i].F.Afr).Where(x => x is > 5 and < 25)); // a short burst of full throttle still runs by the sensor
            say.Add($"{name}: нагрузка {N(Mid(q.Select(i => l[o[i].Row])), 2)} мс в записи и {N(Mid(q.Select(i => o[i].F.LoadMs)), 2)} на стенде, угол {N(Mid(q.Select(i => s[o[i].Row])), 1)}° и {N(Mid(q.Select(i => o[i].F.Ign)), 1)}°{(double.IsFinite(afr) && name.StartsWith("Полный", StringComparison.Ordinal) ? $", смесь на стенде {N(afr, 1)}" : "")}.");
        }
        return say.ToArray();
    }
    /// <summary>The bench takes only points that go up.</summary>
    private static IEnumerable<(double X, double Y)> Clean(IEnumerable<(double X, double Y)> v) { double x = double.MinValue; foreach (var q in v) if (Math.Round(q.X, 1) > x) { x = Math.Round(q.X, 1); yield return q; } }
}
