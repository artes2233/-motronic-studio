using System.Globalization;
using System.Security.Cryptography;

namespace MotronicApp;

/// <summary>
/// AutoTune from a finished recording: from the car, or from the bench. The rows are played back into the same AutoTune the live engine uses, so the rules
/// for what is a usable sample, the delay of the sensor, the locks and the three goals are the same.
/// A recording over the factory diagnostics has 1.4 points a second, AutoTune expects 12 frames: between two neighbouring points the values are taken as going straight.
/// </summary>
public static class LogTune
{
    private const double Frame = .08, Gap = 1.7; // a longer hole breaks the recording: nothing is known about the time inside it
    public sealed record Row(double T, double Rpm, double Load, double Afr, double Tps, double Ect, bool Cut, double Trim, int Flags, double Corr = double.NaN, bool? Vanos = null, double Net = double.NaN, int Mode = -1);
    public sealed record Input(string Source, string Block, string Cal, List<Row> Rows)
    {
        public bool Wide => Rows.Count(r => r.Afr is > 9 and < 20) > Rows.Count / 10;
        public bool Narrow => Rows.Count(r => double.IsFinite(r.Trim)) > Math.Max(3, Rows.Count / 20);
    }
    public static string Hash(byte[] cal) => Convert.ToHexString(SHA256.HashData(cal))[..8];

    public static Input Read(string csv)
    {
        var l = csv.TrimStart('\uFEFF').Trim().Split('\n').Select(x => x.TrimEnd('\r')).ToArray();
        if (l.Length < 3 || !l[0].StartsWith("source=", StringComparison.Ordinal) || !l[1].StartsWith("Time_s,RPM,Load_ms,AFR_model", StringComparison.Ordinal) && !l[1].StartsWith("Time_s,RPM,Load_mg,AFR_model", StringComparison.Ordinal)) throw new InvalidOperationException("Это не журнал Motronic Studio.");
        var head = l[0].Split(' '); string source = head[0][7..], cal = head.FirstOrDefault(x => x.StartsWith("cal=", StringComparison.Ordinal))?[4..] ?? "";
        string block = new[] { "CAR_ZERO_CAL_KLINE_", "CAR_FACTORY_KLINE_", "VIRTUAL_12MHZ_" }.Where(p => source.StartsWith(p, StringComparison.Ordinal)).Select(p => source[p.Length..]).FirstOrDefault() ?? "";
        var h = l[1].Split(','); int At(string n) => Array.IndexOf(h, n); int cut = At("FuelCut"), trim = At("Lambda_trim_pct"), flags = At("ECU_flags"), corr = At("Fuel_corr_pct"), vanos = At("VANOS"), net = At("Fuel_net_us"), mode = At("ECU_mode"), live = At("Live_fuel_pct");
        var rows = new List<Row>(); bool turns = flags >= 0 && source.StartsWith("CAR_FACTORY_KLINE_", StringComparison.Ordinal) && Block.All.FirstOrDefault(b => b.Id == block) is { Proto: null }; // there the flags come in turns, and a row without them does not tell whether the loop was closed
        bool half = turns && trim >= 0 && At("Learnt_add_ms") < 0; // before 28.12.2026 the time the ECU adds to every injection was not recorded: such a correction is a tenth too low at idle
        foreach (var s in l.Skip(2))
        {
            var c = s.Split(','); double V(int i) => i >= 0 && i < c.Length && double.TryParse(c[i], NumberStyles.Float, CultureInfo.InvariantCulture, out var v) && double.IsFinite(v) ? v : double.NaN;
            if (!double.IsFinite(V(0)) || !double.IsFinite(V(1))) continue;
            bool off = Math.Abs(V(live)) > .1; // a live correction of the fuel was on: this mixture is not the work of the table
            rows.Add(new Row(V(0), V(1), V(2), V(3), off ? double.NaN : V(5), V(6), V(cut) == 1, off || half || turns && !double.IsFinite(V(flags)) ? double.NaN : V(trim), double.IsFinite(V(flags)) ? (int)V(flags) : turns ? -2 : -1, V(corr), double.IsFinite(V(vanos)) ? V(vanos) == 1 : null, V(net), double.IsFinite(V(mode)) ? (int)V(mode) : -1));
        }
        if (rows.Count < 10) throw new InvalidOperationException("В записи слишком мало точек.");
        if (half && !rows.Any(r => r.Afr is > 0 and < 25)) throw new InvalidOperationException("Запись сделана прежней версией программы. В ней нет времени, которое ЭБУ сам добавил к каждому впрыску, и поправка по лямбде вышла бы неверной. Сделайте новую запись.");
        return new Input(source, block, cal, rows);
    }

    /// <summary>The flags of the program at this row: recorded, or worked out from the throttle in older recordings. Bit 0 full throttle, 1 closed, 14 the ECU listens to its sensor. -2: the recording has them, this row does not.</summary>
    private static int Flags(Row r) => r.Flags >= 0 ? r.Flags : (r.Tps < 1.5 ? 2 : r.Tps > 65 ? 1 : 0) | (double.IsFinite(r.Trim) ? 0x4000 : 0);

    private static Frame At(Row a, Row b, double t, Block block, byte[] cal)
    {
        double k = b.T > a.T ? (t - a.T) / (b.T - a.T) : 0; double Mix(double x, double y) => double.IsFinite(x) && double.IsFinite(y) ? x + (y - x) * k : x;
        double rpm = Mix(a.Rpm, b.Rpm), load = Mix(a.Load, b.Load); int f = Flags(a), g = Flags(b);
        bool m31 = block.Proto == null;
        if (block.Siemens || block.Ms41)
        {
            // its injection against its own tables tells the correction, so the recording needs the injection and the mode of the program
            f = a.Mode; g = b.Mode; var p = f < 0 ? null : TuneSet.For(block).Work(cal, rpm, load, Mix(a.Net, b.Net), (f & 1) != 0, (f & 2) != 0, (f & 8) != 0, a.Cut || b.Cut, a.Vanos == b.Vanos ? a.Vanos : null);
            return Made(p ?? new TuneSet.Point(false, false, false, null, 0, 0, double.NaN));
        }
        // M3.1 has no correction while its loop is open. The chip of M3.3.1 may still apply what was learnt, and a recording without it tells only half of the fuel.
        bool loop = m31 ? (f & 0x4000) != 0 : double.IsFinite(a.Trim); double trim = double.IsFinite(a.Corr) ? 1 + Mix(a.Corr, b.Corr) / 100 : double.IsFinite(a.Trim) ? 1 + Mix(a.Trim, b.Trim) / 100 : m31 && !loop && (a.Flags != -2 || (f & 1) != 0) ? 1 : double.NaN;
        var seen = new TuneSet.Point((f & 2) != 0, (f & 1) != 0, loop, a.Vanos == b.Vanos ? a.Vanos : null, Math.Clamp((int)Math.Round(rpm / 40), 0, 255), double.IsFinite(load) ? Math.Clamp((int)Math.Round(load / .05), 0, 255) : 0, trim);
        return Made(seen);
        // The pedal crossed a switch between the two points: when exactly is not known.
        Frame Made(TuneSet.Point seen) => new Frame(t, rpm, Mix(a.Tps, b.Tps), double.NaN, double.NaN, double.NaN, double.NaN, Mix(a.Ect, b.Ect), double.NaN, load, (int)rpm, 0, a.Cut || b.Cut || ((f ^ g) & 3) != 0, (f & 4) != 0, false,
            double.NaN, double.NaN, 0, "", Mix(a.Afr, b.Afr), double.NaN, 0, double.NaN, Array.Empty<int>(), double.NaN, 0, 0, "", false, Array.Empty<int>()) { Seen = seen };
    }

    public sealed record Result(string Name, double Seconds, double Used, double Rate, object[] Why, bool Wide, bool Narrow, string Note);

    /// <summary>Plays the recording. The calibration is the one the ECU had then: the correction belongs to those tables.</summary>
    public static Result Play(AutoTune t, Input x, byte[] cal, string name, string note, double from, double to)
    {
        double first = x.Rows[0].T, used = 0, total = 0; var block = Block.All.First(b => b.Id == x.Block); var why = new Dictionary<string, double>();
        if (block.M17 != null) throw new InvalidOperationException("Motronic 1.3 и 1.7 настраиваются только на стенде: по записи не видно, какой из наборов карт читает программа.");
        var rows = x.Rows.Where(r => r.T - first >= from && r.T - first <= to).ToList(); if (rows.Count < 5) throw new InvalidOperationException("В выделенном участке слишком мало точек.");
        rows = Thin(rows);
        var steps = rows.Zip(rows.Skip(1), (a, b) => b.T - a.T).Where(d => d > 0).OrderBy(d => d).ToArray(); double usual = steps.Length > 0 ? steps[steps.Length / 2] : 1;
        for (int i = 0; i + 1 < rows.Count; i++)
        {
            var (a, b) = (rows[i], rows[i + 1]); double d = b.T - a.T; if (d <= 0) { t.Break(); continue; }
            if (d > Gap) { t.Break(); continue; }
            int n = Math.Max(1, (int)Math.Round(d / Frame));
            for (int k = 0; k < n; k++)
            {
                int was = t.Accepted; t.Feed(At(a, b, a.T + d * k / n, block, cal), cal); double dt = d / n; total += dt;
                if (t.Accepted > was) used += dt; else { string s = Short(t.Status); why[s] = why.GetValueOrDefault(s) + dt; }
            }
        }
        return new Result(name, Math.Round(total), Math.Round(used), Math.Round(1 / usual, 1), why.OrderByDescending(p => p.Value).Where(p => p.Value >= 1).Take(5).Select(p => (object)new { text = p.Key, seconds = Math.Round(p.Value) }).ToArray(), x.Wide, x.Narrow, note);
    }
    /// <summary>The fast mode writes a hundred points a second, AutoTune counts in frames of 80 ms: of a bunch that short the first point stays, and a fuel cut anywhere in it counts.</summary>
    private static List<Row> Thin(List<Row> rows)
    {
        var o = new List<Row>();
        foreach (var r in rows) if (o.Count == 0 || r.T < o[^1].T || r.T - o[^1].T > Frame - .005) o.Add(r); else if (r.Cut && !o[^1].Cut) o[^1] = o[^1] with { Cut = true };
        return o;
    }
    private static string Short(string s) =>
        s.StartsWith("Жду прогрева", StringComparison.Ordinal) ? "мотор холоднее 70 °C" :
        s.StartsWith("Режим меняется", StringComparison.Ordinal) || s.StartsWith("Жду ровный", StringComparison.Ordinal) ? "обороты или нагрузка меняются" :
        s.StartsWith("Сброс газа", StringComparison.Ordinal) ? "сброс газа или движение педали" :
        s.StartsWith("Полный газ: штатный", StringComparison.Ordinal) ? "полный газ, штатная лямбда его не видит" :
        s.StartsWith("ЭБУ сейчас не слушает", StringComparison.Ordinal) ? "ЭБУ не слушает лямбду" :
        s.StartsWith("Жду, пока ЭБУ подберёт", StringComparison.Ordinal) || s.StartsWith("Жду лямбда-поправку", StringComparison.Ordinal) ? "поправка по лямбде ещё не установилась" :
        s.StartsWith("ЭБУ сам держит", StringComparison.Ordinal) ? "ЭБУ сам держит 14,7 по штатной лямбде" :
        s.StartsWith("Смесь вне", StringComparison.Ordinal) ? "нет показаний широкополосного зонда" :
        s.StartsWith("Неизвестно, сколько топлива", StringComparison.Ordinal) ? "в записи нет поправки ЭБУ по лямбде" :
        s.StartsWith("VANOS", StringComparison.Ordinal) ? "VANOS переключался" : s.StartsWith("Не видно, включён ли VANOS", StringComparison.Ordinal) ? "в записи нет состояния VANOS" :
        s.StartsWith("Разгон", StringComparison.Ordinal) ? "разгон слишком короткий или быстрый" :
        s.StartsWith("Жду, пока двигатель", StringComparison.Ordinal) ? "мотор стоит или пускается" : s;
}
