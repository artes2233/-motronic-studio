using System.Text.Json.Serialization;

namespace MotronicApp;

/// <summary>
/// What the tuning did to the maps and why: kept in the project (tune.json) next to its history. Each correction remembers the error it saw in every place,
/// so a drive made afterwards can be held against it: did the error go where the correction said it would?
/// </summary>
public static class TuneNotes
{
    /// <param name="I">Tables: offset from the first fuel table. Curve and injectors: point by air flow, 0..16.</param>
    /// <param name="Old">Value before, <paramref name="Now"/> after; equal when the place was measured but not touched.</param>
    /// <param name="Err">How much more fuel the place asked for, percent; <paramref name="Pm"/> one standard deviation, <paramref name="Sure"/> percent.</param>
    /// <param name="Base">Fuel follows Base + value, see TuneSet. <paramref name="From"/>: the base before, where the correction moved it too (the second table of MS41).</param>
    public sealed record Item(int I, double Old, double Now, double Err, double Pm, int Sure, int Visits, int Base = 0, int? From = null);
    public sealed record Seen(int I, double Err, double Pm, int Sure);
    public sealed record Check(DateTime Time, string Source, string Log, int Of, int Done, double Was, double Expected, double Left, string Verdict, List<Seen> Places);
    public sealed class Entry
    {
        public int N { get; set; }
        public DateTime Time { get; set; }
        /// <summary>The point of the project history the change went into.</summary>
        public int Point { get; set; }
        /// <summary>virtual, car: the engine was running. log: from the recording named in <see cref="Log"/>.</summary>
        public string Source { get; set; } = ""; public string Log { get; set; } = "";
        public string Sensor { get; set; } = ""; public string Goal { get; set; } = ""; public double Part { get; set; } = 1;
        public bool Auto { get; set; } public int Writes { get; set; } = 1; public bool Undone { get; set; }
        public string Before { get; set; } = ""; public string After { get; set; } = "";
        public int Addr { get; set; } public List<Item> Items { get; set; } = new(); public Check? Checked { get; set; }
        [JsonIgnore] public IEnumerable<Item> Touched => Goal == "tables" ? Items.Where(x => x.Old != x.Now) : Items;
        /// <summary>The error that is left in this place when the correction does what it promised.</summary>
        public static double Expect(Item x) => x.Base + x.Now > 0 ? ((1 + x.Err / 100) * ((x.From ?? x.Base) + x.Old) / (x.Base + x.Now) - 1) * 100 : x.Err;
    }

    /// <summary>The automatic mode writes in small steps, many times: one entry for the run, the first error and the first value stay.</summary>
    public static void Merge(Entry e, List<Item> more, string after)
    {
        foreach (var x in more)
        {
            int k = e.Items.FindIndex(y => y.I == x.I);
            if (k < 0) e.Items.Add(x); else { var y = e.Items[k]; e.Items[k] = y.Old == y.Now && x.Old != x.Now ? x : y with { Now = x.Now, Base = x.Base, From = y.From ?? (x.From == null ? null : y.Base), Pm = x.Pm, Sure = x.Sure, Visits = x.Visits }; }
        }
        e.Writes++; e.After = after;
    }

    /// <summary>The maps are now these. Undo, "back" and a jump in the history take corrections away and bring them back.</summary>
    public static bool Follow(List<Entry> l, string key)
    {
        bool moved = false; void Set(Entry e, bool undone) { if (e.Undone != undone) { e.Undone = undone; moved = true; } }
        int j = l.FindLastIndex(e => e.After == key);
        if (j >= 0) { for (int i = j + 1; i < l.Count; i++) Set(l[i], true); for (string k = key; j >= 0; j--) if (l[j].After == k) { Set(l[j], false); k = l[j].Before; } }
        else if ((j = l.FindLastIndex(e => e.Before == key)) >= 0) { while (j > 0 && l[j - 1].After == l[j].Before && l[j - 1].Before == key) j--; for (int i = j; i < l.Count; i++) Set(l[i], true); }
        return moved;
    }

    /// <summary>Holds new measurements against a correction made before.</summary>
    public static Check Compare(Entry e, AutoTune t, string source, string log)
    {
        var all = e.Touched.ToList(); var seen = new List<Seen>(); double was = 0, expected = 0, left = 0; int hit = 0;
        foreach (var x in all)
        {
            if (t.Now(e.Goal, x.I) is not { } n) continue;
            double want = Entry.Expect(x); seen.Add(new Seen(x.I, n.Err, n.Pm, n.Sure)); was += Math.Abs(x.Err); expected += Math.Abs(want); left += Math.Abs(n.Err);
            if (Math.Abs(n.Err - want) <= Math.Max(2.5, 1.5 * n.Pm)) hit++;
        }
        int d = seen.Count; if (d > 0) { was /= d; expected /= d; left /= d; }
        string verdict = d < Math.Max(Math.Min(3, all.Count), all.Count * .3) ? "few" : left <= 2 ? "good" : hit >= d * .7 && left < was ? "planned" : left < was * .6 ? "better" : left <= was * 1.2 ? "same" : "worse";
        return new Check(DateTime.UtcNow, source, log, all.Count, d, Math.Round(was, 1), Math.Round(expected, 1), Math.Round(left, 1), verdict, seen);
    }

    /// <summary>The list for the window, newest first, without the places.</summary>
    public static object View(List<Entry> l, string key) => l.AsEnumerable().Reverse().Select(e =>
    {
        var t = e.Touched.ToList();
        return new
        {
            e.N, e.Time, e.Source, e.Log, e.Sensor, e.Goal, e.Part, e.Auto, e.Undone, places = t.Count, error = t.Count == 0 ? 0 : Math.Round(t.Average(x => Math.Abs(x.Err)), 1), sure = t.Count == 0 ? 0 : (int)t.Average(x => x.Sure),
            now = !e.Undone && e.After == key, check = e.Checked is { } c ? new { c.Time, c.Source, c.Log, c.Of, c.Done, c.Was, c.Expected, c.Left, c.Verdict } : null
        };
    });
}
