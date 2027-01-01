using System.Globalization;

namespace MotronicApp;

/// <summary>
/// The dyno: the program that is open now and the file as it was opened turn the same engine at full throttle, each in a virtual ECU of its own, and give torque and power by speed.
/// The running bench, the project and the car are not touched. The speed is held by the dyno, everything else the ECU decides itself.
/// </summary>
public sealed partial class Session
{
    public sealed record PullRow(int Rpm, double Nm, double Afr, double Ign, double Load, double Air, double Ms, double Duty, double? Knock);
    /// <param name="Kind">open: the file as it was opened; now: with the edits it had at that moment.</param> <param name="Limit">The speed at which the ECU cuts the fuel; null: it did not up to the end.</param>
    public sealed record PullRun(string Id, string Kind, DateTime Time, bool Road, string Key, PullRow[] Rows, int? Limit);
    private sealed class PullJob { public volatile bool Running = true, Stop; public double[] Part = Array.Empty<double>(); public string Error = ""; public double Done => Part.Length == 0 ? 0 : Part.Average(); }
    private const int PullFrom = 1500, PullStep = 250, PullTo = 7000, PullKeep = 8; // above 7000 the model of the engine knows nothing
    private PullJob? _pull; private readonly List<PullRun> _pulls = new(); private string _pullsOf = ""; private int _pullRev;

    /// <summary>What BMW published for the engine of this file. The benches were fitted to these numbers, or stand beside them to show how far the model is.</summary>
    private static (string Name, double Kw, int KwAt, double Nm, int NmAt)? Factory(Block b, string engine, double litres) => engine switch
    {
        "" => null, "m42" => ("M42B18", 100, 6000, 175, 4500), "m43b18" => ("M43B18", 85, 5500, 168, 3900), "m43b16" => ("M43B16", 75, 5500, 150, 3900),
        "m40b18" => b.Id == "m17_520a" ? ("M40B18 в E36", 85, 5500, 165, 4250) : ("M40B18 в E30", 83, 5500, 162, 4250), "m40b16" => ("M40B16 в E36", 75, 5500, 143, 4250),
        _ => ((string, double, int, double, int)?)null
    } ?? (b.Proto?.Tele, b.Id, litres) switch
    {
        (null, _, 2.0) => ("M50B20", 110, 5900, 190, 4700), (null, _, 2.5) => ("M50B25", 141, 5900, 245, 4700),
        ("413", "413m3", _) => ("S50B30 США", 179, 6000, 305, 4250), ("413", _, 2.5) => ("M50B25 с VANOS", 141, 5900, 245, 4200),
        ("404", _, 4.0) => ("M60B40", 210, 5800, 400, 4500), ("404", _, 3.0) => ("M60B30", 160, 5800, 290, 4500),
        ("ms40", "ms40_0", 2.0) => ("M50B20", 110, 5900, 190, 4700), ("ms40", _, 2.0) => ("M50B20 с VANOS", 110, 5900, 190, 4200),
        ("ms41", _, 2.0) => ("M52B20", 110, 5900, 190, 4200), ("ms41", _, 2.5) => ("M52B25", 125, 5500, 245, 3950), ("ms41", _, 2.8) => ("M52B28", 142, 5300, 280, 3950), ("ms41", _, 3.2) => ("S52B32", 179, 6000, 320, 3800),
        _ => null
    };

    private string PullOf => _fw.Block.Id + "/" + Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(_fw.Original())); // the project comes to life only with the first edit
    /// <summary>Two pulls with the same key would come out the same: the maps, the parts on the bench and the way of turning.</summary>
    private string PullKey(byte[] cal, bool road) => LogTune.Hash(cal) + FormattableString.Invariant($"|{road}|{_injectors}|{_maf}|{_shape}|{_opening}|{_volt}|{Motor().Litres}|{_fuel}|{string.Join(",", _broken.OrderBy(x => x, StringComparer.Ordinal))}|{(_sensor == null ? "" : string.Join(",", _sensor)).GetHashCode()}|{Own?.Set}");
    private object? PullState() => _pull is { } p ? new { running = p.Running, done = Math.Round(p.Done, 3), error = p.Error, rev = _pullRev } : null;

    public object PullView()
    {
        lock (_gate)
        {
            if (_pullsOf != PullOf) { _pulls.Clear(); _pullsOf = PullOf; }
            var f = _fw.Block.Bench ? Factory(_fw.Block, _fw.Block.M17?.Of(_fw.Original()) ?? "", Motor().Litres) : null; var cal = _fw.Cal();
            return new
            {
                rev = _pullRev, runs = _pulls.ToArray(), key = new[] { PullKey(cal, false), PullKey(cal, true) }, edited = !cal.AsSpan().SequenceEqual(_fw.OriginalCal()), own = Own != null,
                factory = f is { } x ? new { name = x.Name, kw = x.Kw, kwAt = x.KwAt, nm = x.Nm, nmAt = x.NmAt } : null
            };
        }
    }
    public object PullStop() { lock (_gate) { if (_pull != null) _pull.Stop = true; return State(); } }

    /// <param name="road">The speed rises by 500 a second, as in third gear; otherwise every speed is held until the ECU has settled, as the factory measures.</param>
    public object Pull(bool road)
    {
        lock (_gate)
        {
            NeedBench(); if (_pull is { Running: true }) throw new InvalidOperationException("Прокатка уже идёт.");
            if (_pullsOf != PullOf) { _pulls.Clear(); _pullsOf = PullOf; }
            byte[] now = _fw.Cal(), was = _fw.OriginalCal(); string kOpen = PullKey(was, road), kNow = PullKey(now, road); bool edited = !now.AsSpan().SequenceEqual(was);
            var jobs = new List<(string Kind, string Key, VirtualEcu Ecu, Func<double, double> Opens)>(); var job = new PullJob();
            try
            {
                if (!edited || !_pulls.Any(r => r.Key == kOpen)) jobs.Add(("open", kOpen, Dyno(was, _fw.Block.Fix(ZeroCal.Without(_fw.Block, _fw.Original()))), Allowed(was)));
                if (edited) jobs.Add(("now", kNow, Dyno(now, _fw.ExportFactory()), Allowed(now)));
            }
            catch { foreach (var j in jobs) j.Ecu.Dispose(); throw; }
            job.Part = new double[jobs.Count]; _pull = job; var block = _fw.Block; string of = _pullsOf;
            var runs = new PullRun?[jobs.Count];
            var threads = jobs.Select((j, i) => new Thread(() =>
            {
                try { var (rows, limit) = Turn(j.Ecu, block, road, j.Opens, job, i); if (!job.Stop && rows.Length > 0) runs[i] = new PullRun(Guid.NewGuid().ToString("N")[..8], j.Kind, DateTime.Now, road, j.Key, rows, limit); }
                catch (Exception e) when (e is IOException or InvalidOperationException) { job.Error = e.Message; }
                finally { j.Ecu.Dispose(); job.Part[i] = 1; }
            }) { IsBackground = true, Name = "Pull" }).ToArray();
            foreach (var t in threads) t.Start();
            new Thread(() =>
            {
                foreach (var t in threads) t.Join();
                lock (_gate)
                {
                    if (of == _pullsOf && of == PullOf) foreach (var r in runs) if (r != null) { _pulls.RemoveAll(x => x.Key == r.Key); _pulls.Add(r); }
                    // the file as it was opened stays as long as anything does: every other pull is compared with it
                    // (with many settings tried there are many such pulls: then the oldest of them goes, never the pair just asked for)
                    while (_pulls.Count > PullKeep) _pulls.Remove(_pulls.Where(r => r.Key != kOpen && r.Key != kNow).OrderBy(r => r.Kind == "open").First());
                    _pullRev++; job.Running = false; _seq++;
                }
            }) { IsBackground = true, Name = "Pulls" }.Start();
            _seq++; return State();
        }
    }

    /// <summary>A second bench with the same engine and parts as the first, and the maps it is given.</summary>
    private VirtualEcu Dyno(byte[] cal, byte[] image)
    {
        var e = new VirtualEcu(image, _fw.Block, _fw.Original());
        try
        {
            e.Command("SET_COOLANT 85"); FitOwn(e); Fit(e); FitSensor(e); FitOpening(e, cal); if (_volt > 0 || Own != null) FitVolt(e);
            foreach (var x in _broken) e.Command($"SET_FAULT {x} 1");
            if (_fw.Block.Proto?.Knock != null) Pour(e);
            e.Run(10); e.Command("START_ENGINE"); return e;
        }
        catch { e.Dispose(); throw; }
    }
    /// <summary>How long the ECU keeps the injector open before fuel comes, ms by volts, out of its own table.</summary>
    private Func<double, double> Allowed(byte[] cal)
    {
        if (_fw.Block.M17 != null || OpeningMap(_fw.Block) is not { } m) return _ => 0; /* 1.3 and 1.7: the time is counted at the pin, the opening is in it */ int at = m.Addr - _fw.Block.Start; var (volts, n, ms) = OpeningCells(cal, at, m.Id);
        var p = Enumerable.Range(0, n).Select(i => (V: volts[i], T: cal[at + i] * ms)).ToArray();
        return v => { for (int i = 1; i < n; i++) if (v <= p[i].V) return p[i - 1].T + (p[i].T - p[i - 1].T) * Math.Clamp((v - p[i - 1].V) / Math.Max(.01, p[i].V - p[i - 1].V), 0, 1); return p[^1].T; };
    }

    private static (PullRow[] Rows, int? Limit) Turn(VirtualEcu e, Block block, bool road, Func<double, double> opens, PullJob job, int me)
    {
        var rows = new List<PullRow>(); double At(double rpm) => .1 + .9 * Math.Clamp((rpm - PullFrom) / (6600.0 - PullFrom), 0, 1); void Turns(double rpm) { e.Command(FormattableString.Invariant($"SET_RPM {rpm:F0}")); e.Command("SET_COOLANT 85"); /* the fan of the dyno: or the ECU takes spark away towards the end */ job.Part[me] = Math.Min(.99, At(rpm)); }
        PullRow Mean(IReadOnlyList<Frame> l, int rpm)
        {
            double M(Func<Frame, double> f) { var x = l.Select(f).Where(double.IsFinite).ToArray(); return x.Length == 0 ? double.NaN : x.Average(); }
            double ms = M(f => f.Cut ? 0 : f.FuelWord / (block.Mass || block.M17 != null ? 1000.0 : 500.0)), hold = block.Proto?.Knock is { } k ? l.Select(f => f.Knock ?? k.Read(f.Track)).Where(x => x is { Length: > 0 }).Select(x => x!.Max()).DefaultIfEmpty(double.NaN).Average() : double.NaN;
            double N(double v, int d) => double.IsFinite(v) ? Math.Round(v, d) : 0;
            return new PullRow(rpm, N(M(f => f.Net), 1), N(M(f => f.Afr), 2), N(M(f => f.Ign), 1), N(M(f => f.LoadMs), 2), N(M(f => f.AirGs) * 3.6, 0), N(ms, 2), N(ms > 0 ? (ms + opens(M(f => f.Vbat))) * rpm / (block.M17 != null ? 600 : 1200) /* 1.3 and 1.7 inject at every turn */ : 0, 0), double.IsFinite(hold) ? Math.Round(hold, 1) : null);
        }
        List<Frame> Look(int pieces, int slots) { var l = new List<Frame>(); for (int i = 0; i < pieces && !job.Stop; i++) l.Add(e.Run(slots)); return l; }
        // The brake turns the wheels: a Siemens lets a standing car have less speed.
        for (int i = 0; i < 10 && !job.Stop; i++) { e.Run(25); job.Part[me] = .1 * i / 10; }
        if (e.Run(1).Rpm < 400) throw new InvalidOperationException("Мотор на стенде не завёлся, прокатывать нечего. Запустите его на стенде и посмотрите, что мешает.");
        e.Command("SET_PEDAL 30"); e.Command("SET_LOAD 100"); Turns(PullFrom); e.Run(25); e.Command("SET_PEDAL 100"); e.Run(75);
        bool sags = block.M17 == null; // their factory fuel tables have a lean dip under 2500, the pins tell the limiter for certain
        bool Cuts(List<Frame> l, PullRow r) => l.Any(f => f.Cut) || sags && rows.Count > 0 && r.Nm < rows[^1].Nm * .75;
        if (road)
        {
            double rpm = PullFrom; var bin = new List<Frame>(); int at = PullFrom;
            while (rpm < PullTo + PullStep / 2 && !job.Stop)
            {
                Turns(rpm += 20); var f = e.Run(1); if (f.Cut || sags && rows.Count > 0 && f.Net < rows[^1].Nm * .6) { if (bin.Count > 5 && !bin.Any(x => x.Cut)) rows.Add(Mean(bin, at)); return (rows.ToArray(), (int)rpm); }
                if (rpm > at + PullStep / 2) { rows.Add(Mean(bin, at)); bin.Clear(); at += PullStep; } bin.Add(f);
            }
            return (rows.ToArray(), null);
        }
        for (int rpm = PullFrom; rpm <= PullTo && !job.Stop; rpm += PullStep)
        {
            Turns(rpm); e.Run(30); var l = Look(8, 4); var r = Mean(l, rpm); if (!Cuts(l, r)) { rows.Add(r); continue; }
            if (rows.Count == 0) throw new InvalidOperationException("На полном газу мотор на стенде не тянет: ЭБУ не льёт топливо.");
            int good = rows[^1].Rpm; PullRow? last = null; // where between the two it begins
            for (int q = good + 50; q < rpm && !job.Stop; q += 50) { Turns(q); e.Run(20); var z = Look(4, 4); var x = Mean(z, q); if (Cuts(z, x)) { rpm = q; break; } last = x; }
            if (last != null) rows.Add(last); return (rows.ToArray(), rpm);
        }
        return (rows.ToArray(), null);
    }
}
