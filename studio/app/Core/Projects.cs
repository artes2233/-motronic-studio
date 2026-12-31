using System.IO.Compression;
using System.Security.Cryptography;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace MotronicApp;

/// <summary>
/// Projects on disk: the opened file untouched, the current image, and a history of calibrations. Saved by itself after every edit.
/// A folder per project: original.bin, current.bin (ready for the chip), project.json, points/NNNN.cal. Not thread-safe; Session locks it.
/// </summary>
public sealed class Projects : IDisposable
{
    public sealed class Point { public int N { get; set; } public DateTime Time { get; set; } public string Kind { get; set; } = ""; public string Note { get; set; } = ""; public string Sha { get; set; } = ""; }
    public sealed class Info
    {
        public string Id { get; set; } = ""; public string Name { get; set; } = ""; public string File { get; set; } = ""; public string Block { get; set; } = "";
        public DateTime Created { get; set; } public DateTime Changed { get; set; } public List<Point> Points { get; set; } = new();
    }

    private const int MaxPoints = 300, Merge = 10; // minutes of work that make one automatic point
    private static readonly Regex Good = new("^[0-9]{8}-[0-9]{6}-[0-9a-f]{4}$");
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web) { WriteIndented = true, Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping };
    private readonly object _io = new();
    private readonly Dictionary<string, byte[]> _pending = new();
    private readonly Timer _timer;
    public string Root { get; }
    public Info? Cur { get; private set; }
    /// <summary>Why the last save failed, empty when everything is on the disk.</summary>
    public string Error { get; private set; } = "";
    public DateTime? Saved { get; private set; }

    public Projects(string? root)
    {
        Root = root ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "MotronicStudio", "projects");
        _timer = new Timer(_ => Flush(), null, Timeout.Infinite, Timeout.Infinite);
    }

    private string Dir(string id) => Good.IsMatch(id) ? Path.Combine(Root, id) : throw new InvalidOperationException("Такого проекта нет.");
    private static string PointFile(string dir, int n) => Path.Combine(dir, "points", n.ToString("D4") + ".cal");
    private static string Hash(byte[] d) => Convert.ToHexString(SHA256.HashData(d))[..16].ToLowerInvariant();

    // ---- saving: whole files, first aside, then in place, so a power cut never leaves half a file
    private void Later(string file, byte[] data) { lock (_io) { _pending.Remove(file); _pending[file] = data; } _timer.Change(400, Timeout.Infinite); }
    public void Flush()
    {
        lock (_io)
        {
            if (_pending.Count == 0) return;
            try
            {
                foreach (var (file, data) in _pending.OrderBy(x => x.Key.EndsWith("project.json", StringComparison.Ordinal)).ToArray())
                {
                    Directory.CreateDirectory(Path.GetDirectoryName(file)!);
                    string tmp = file + ".tmp";
                    using (var s = new FileStream(tmp, FileMode.Create, FileAccess.Write)) { s.Write(data); s.Flush(true); }
                    File.Move(tmp, file, true);
                    _pending.Remove(file);
                }
                Error = ""; Saved = DateTime.UtcNow;
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { Error = "Проект не сохраняется на диск: " + e.Message; _timer.Change(5000, Timeout.Infinite); }
        }
    }
    private void Card() => Later(Path.Combine(Dir(Cur!.Id), "project.json"), JsonSerializer.SerializeToUtf8Bytes(Cur, Json));
    private void Last() => Later(Path.Combine(Root, "last.txt"), System.Text.Encoding.ASCII.GetBytes(Cur!.Id));

    /// <summary>A project for the image that is open now.</summary>
    public void Create(Firmware fw, string? name = null)
    {
        var now = DateTime.UtcNow; byte[] cal = fw.OriginalCal();
        Cur = new Info { Id = now.ToString("yyyyMMdd-HHmmss-") + Convert.ToHexString(RandomNumberGenerator.GetBytes(2)).ToLowerInvariant(), File = fw.Name, Name = Free(name ?? fw.Name), Block = fw.Block.Id, Created = now, Changed = now };
        string dir = Dir(Cur.Id);
        Later(Path.Combine(dir, "original.bin"), fw.Original());
        Later(Path.Combine(dir, "current.bin"), fw.Export());
        Put(cal, "open", "");
        Last();
    }
    private string Free(string name)
    {
        var used = List().Select(x => x.Name).ToHashSet(); if (!used.Contains(name)) return name;
        for (int i = 2; ; i++) if (!used.Contains($"{name} ({i})")) return $"{name} ({i})";
    }
    /// <summary>Opening a file: a project of the same file in which nothing was done is used again instead of a copy.</summary>
    public void Opened(Firmware fw)
    {
        var same = List().FirstOrDefault(p => p.File == fw.Name && p.Points.All(x => x.Kind == "open" && x.Note == "") && Read(Path.Combine(Dir(p.Id), "original.bin")) is { } o && o.AsSpan().SequenceEqual(fw.Original()));
        if (same == null) Create(fw); else { Cur = same; Last(); }
    }

    private void Put(byte[] cal, string kind, string note)
    {
        var p = new Point { N = Cur!.Points.Count == 0 ? 0 : Cur.Points.Max(x => x.N) + 1, Time = DateTime.UtcNow, Kind = kind, Note = note, Sha = Hash(cal) };
        Cur.Points.Add(p); Cur.Changed = p.Time;
        while (Cur.Points.Count > MaxPoints && Cur.Points.Skip(1).FirstOrDefault(x => x.Kind is "edit" or "tune" && x.Note == "") is { } old) Drop(old);
        Later(PointFile(Dir(Cur.Id), p.N), cal); Card();
    }
    private void Drop(Point p) { Cur!.Points.Remove(p); string f = PointFile(Dir(Cur.Id), p.N); lock (_io) { _pending.Remove(f); try { File.Delete(f); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { } } }

    /// <summary>The calibration has changed. Work without a break stays one point, so the history reads as steps, not as key presses.</summary>
    public void Touch(Firmware fw, string kind)
    {
        if (Cur == null) Create(fw);
        byte[] cal = fw.Cal(); var last = Cur!.Points[^1]; string sha = Hash(cal);
        Later(Path.Combine(Dir(Cur.Id), "current.bin"), fw.Export());
        if (last.Sha == sha && kind != "restore") { Card(); return; }
        if (last.Kind == kind && kind != "restore" && last.Note == "" && Cur.Points.Count > 1 && DateTime.UtcNow - last.Time < TimeSpan.FromMinutes(Merge))
        {
            if (Cur.Points[^2].Sha == sha) { Drop(last); Cur.Changed = DateTime.UtcNow; Card(); return; } // everything was undone
            last.Sha = sha; Cur.Changed = DateTime.UtcNow; Later(PointFile(Dir(Cur.Id), last.N), cal); Card(); return;
        }
        Put(cal, kind, "");
    }
    /// <summary>A point made on purpose: by the user, or because a file for the chip was saved.</summary>
    public void Mark(Firmware fw, string kind, string note)
    {
        if (Cur == null) Create(fw);
        byte[] cal = fw.Cal(); var last = Cur!.Points[^1];
        if (last.Sha == Hash(cal) && last.Note == "" && last.Kind is "edit" or "tune" && Cur.Points.Count > 1) { last.Kind = kind; last.Note = note; last.Time = Cur.Changed = DateTime.UtcNow; Card(); return; }
        if (kind == "chip" && last.Kind == kind && last.Note == note && last.Sha == Hash(cal)) return;
        Put(cal, kind, note);
    }
    // ---- what the tuning did, see TuneNotes
    private const int MaxTunes = 200;
    private (string Id, List<TuneNotes.Entry> List) _tunes = ("", new());
    public List<TuneNotes.Entry> Tunes()
    {
        if (Cur == null) return new(); if (_tunes.Id == Cur.Id) return _tunes.List;
        List<TuneNotes.Entry> l; try { l = Read(TuneFile) is { } d ? Sane(JsonSerializer.Deserialize<List<TuneNotes.Entry>>(d, Json)) : new(); } catch (JsonException) { l = new(); }
        _tunes = (Cur.Id, l); return l;
    }
    private string TuneFile => Path.Combine(Dir(Cur!.Id), "tune.json");
    // ---- the bench engine made out of a recording, see EngineFit
    private (string Id, EngineFit? Fit) _engine = ("", null);
    private string EngineFile => Path.Combine(Dir(Cur!.Id), "engine.json");
    public EngineFit? Engine()
    {
        if (Cur == null) return null; if (_engine.Id == Cur.Id) return _engine.Fit;
        EngineFit? f; try { f = Read(EngineFile) is { Length: > 4 } d ? JsonSerializer.Deserialize<EngineFit>(d, Plain) : null; } catch (JsonException) { f = null; }
        if (f is not { Set: not null, Say: not null } || f.Set.IndexOfAny(new[] { '\n', '\r' }) >= 0 || !(f.Injectors is > .3 and < 3)) f = null; _engine = (Cur.Id, f); return f;
    }
    public void Engine(Firmware fw, EngineFit? f) { if (Cur == null) Create(fw); _engine = (Cur!.Id, f); Later(EngineFile, JsonSerializer.SerializeToUtf8Bytes(f, Plain)); }
    private static List<TuneNotes.Entry> Sane(List<TuneNotes.Entry>? l) => (l ?? new()).Where(e => e is { Items: not null, Goal: "tables" or "maf" or "injectors" } && e.Items.All(x => x != null)).Take(MaxTunes).ToList();
    public void SaveTunes() { var l = Tunes(); if (l.Count > MaxTunes) l.RemoveRange(0, l.Count - MaxTunes); Later(TuneFile, JsonSerializer.SerializeToUtf8Bytes(l, Plain)); }
    private static readonly JsonSerializerOptions Plain = new(JsonSerializerDefaults.Web) { Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping };

    /// <summary>Everything that ever happened to one cell, newest first: by hand, by the tuning (with the reason), by a jump in the history.</summary>
    public List<object> Cell(int offset, int len, Func<TuneNotes.Entry, (double? From, double? To, TuneNotes.Item? Why, TuneNotes.Seen? After)?> of)
    {
        var o = new List<object>(); if (Cur == null) return o; byte[]? before = null; int V(byte[] d) => len == 2 ? d[offset] | d[offset + 1] << 8 : d[offset];
        foreach (var p in Cur.Points)
        {
            if (Whole(Cur, p) is not { } d || offset + len > d.Length) continue;
            if (before != null && V(before) != V(d))
            {
                var why = p.Kind == "tune" ? Tunes().Where(e => e.Point == p.N && !e.Undone).Select(e => (E: e, W: of(e))).Where(x => x.W != null).ToList() : new();
                if (why.Count == 0) o.Add(new { p.Time, p.Kind, p.Note, from = V(before), to = V(d) });
                for (int i = 0; i < why.Count; i++)
                {
                    var (e, w) = why[i]; var (from, to, x, c) = w!.Value;
                    o.Add(new { e.Time, p.Kind, p.Note, from = from ?? (i == 0 ? V(before) : (double?)null), to = to ?? (i == why.Count - 1 ? V(d) : null), e.N, e.Source, e.Log, e.Sensor, e.Goal, e.Part, e.Auto, e.Writes, x?.Err, x?.Pm, x?.Sure, x?.Visits, left = c?.Err });
                }
            }
            before = d;
        }
        o.Reverse(); return o;
    }
    public void Note(int n, string text) { Find(n).Note = Line(text, 200); Card(); }
    public void Rename(Firmware fw, string name) { if (Cur == null) Create(fw); name = Line(name, 60); if (name == "") throw new InvalidOperationException("Введите название."); Cur!.Name = name; Card(); }
    private static string Line(string s, int max) { s = Regex.Replace(s ?? "", @"[\p{C}\s]+", " ").Trim(); return s.Length > max ? s[..max] : s; }
    private Point Find(int n) => Cur?.Points.FirstOrDefault(p => p.N == n) ?? throw new InvalidOperationException("Такой точки в истории нет.");

    // ---- reading
    private byte[]? Read(string file) { lock (_io) { if (_pending.TryGetValue(file, out var d)) return d; try { return File.Exists(file) ? File.ReadAllBytes(file) : null; } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; } } }
    public byte[] Cal(int n) { var p = Find(n); return Whole(Cur!, p) ?? throw new InvalidOperationException("Файл этой точки повреждён или удалён."); }
    /// <summary>The newest point whose maps have this short hash.</summary>
    public (int N, byte[] Cal)? ByHash(string hash) { if (Cur == null || hash == "") return null; for (int i = Cur.Points.Count - 1; i >= 0; i--) if (Whole(Cur, Cur.Points[i]) is { } d && LogTune.Hash(d) == hash) return (Cur.Points[i].N, d); return null; }
    private byte[]? Whole(Info i, Point p) => Read(PointFile(Dir(i.Id), p.N)) is { } d && Hash(d) == p.Sha ? d : null;

    private Info? Load(string id)
    {
        try
        {
            if (Read(Path.Combine(Dir(id), "project.json")) is not { } d || JsonSerializer.Deserialize<Info>(d, Json) is not { } i) return null;
            i.Id = id; return i.Points == null || i.Points.Count == 0 || i.Name == null || i.Block == null ? null : i;
        }
        catch (JsonException) { return null; }
    }
    public List<Info> List()
    {
        Flush();
        if (!Directory.Exists(Root)) return new();
        return Directory.GetDirectories(Root).Select(Path.GetFileName).Where(x => x != null && Good.IsMatch(x)).Select(x => Load(x!)).Where(x => x != null).Select(x => x!).OrderByDescending(x => x.Changed).ToList();
    }
    public object View() => new
    {
        root = Root, current = Cur?.Id, error = Error,
        list = List().Select(p => new { p.Id, p.Name, p.File, block = Block.All.FirstOrDefault(b => b.Id == p.Block)?.Title ?? p.Block, p.Created, p.Changed, points = p.Points.Count })
    };
    /// <summary>Points, newest first, each with the bytes it changed against the one before.</summary>
    public object History(int start)
    {
        if (Cur == null) return new { id = (string?)null, name = "", points = Array.Empty<object>() };
        var o = new List<object>(); byte[]? before = null;
        foreach (var p in Cur.Points)
        {
            var d = Whole(Cur, p); var runs = new List<int[]>();
            if (d != null && before != null && before.Length == d.Length)
                for (int i = 0; i < d.Length; i++) if (d[i] != before[i]) { if (runs.Count > 0 && runs[^1][0] + runs[^1][1] == start + i) runs[^1][1]++; else runs.Add(new[] { start + i, 1 }); }
            o.Add(new { p.N, p.Time, p.Kind, p.Note, bad = d == null, changed = runs }); before = d ?? before;
        }
        o.Reverse();
        return new { id = Cur.Id, name = Cur.Name, file = Cur.File, created = Cur.Created, dir = Dir(Cur.Id), points = o };
    }

    /// <summary>The project from the disk into the firmware. The newest intact point wins; damaged files never replace what is open.</summary>
    public void Open(string id, Firmware fw)
    {
        Flush();
        var i = Load(id) ?? throw new InvalidOperationException("Проект не читается: файл project.json повреждён или удалён.");
        byte[] file = Read(Path.Combine(Dir(id), "original.bin")) ?? throw new InvalidOperationException("В проекте нет исходного файла прошивки.");
        byte[]? cal = Enumerable.Reverse(i.Points).Select(p => Whole(i, p)).FirstOrDefault(x => x != null);
        fw.Load(file, i.File, cal);
        Cur = i; Last();
    }
    /// <summary>The project of the last run, when there is one and it is intact.</summary>
    public bool Resume(Firmware fw)
    {
        if (Read(Path.Combine(Root, "last.txt")) is not { } d) return false;
        string id = System.Text.Encoding.ASCII.GetString(d).Trim(); if (!Good.IsMatch(id) || Load(id) == null) return false;
        try { Open(id, fw); return true; } catch (InvalidOperationException) { return false; }
    }
    public void Forget() { Flush(); Cur = null; try { File.Delete(Path.Combine(Root, "last.txt")); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { } }
    /// <summary>Out of the list, but not off the disk: moved to the folder "deleted".</summary>
    public void Remove(string id)
    {
        if (Cur?.Id == id) throw new InvalidOperationException("Этот проект сейчас открыт. Сначала откройте другой.");
        Flush(); string to = Path.Combine(Root, "deleted"); Directory.CreateDirectory(to); Directory.Move(Dir(id), Path.Combine(to, id));
    }

    // ---- logs of the project: saved when recording stops
    private static readonly Regex LogName = new(@"^\d{8}-\d{6}\.csv$");
    public void SaveLog(Firmware fw, string csv)
    {
        if (Cur == null) Create(fw);
        Later(Path.Combine(Dir(Cur!.Id), "logs", DateTime.Now.ToString("yyyyMMdd-HHmmss") + ".csv"), System.Text.Encoding.UTF8.GetBytes(csv));
    }
    /// <summary>What the fault memory held, kept before anyone may erase it. One line per reading in one file.</summary>
    public void SaveFaults(Firmware fw, string answer)
    {
        if (Cur == null) Create(fw);
        string hex = answer.Split(' ').FirstOrDefault(x => x.StartsWith("payload=", StringComparison.Ordinal))?[8..] ?? "", at = Path.Combine(Dir(Cur!.Id), "faults.txt");
        var l = Enumerable.Range(0, hex.Length / 10).Select(i => Convert.FromHexString(hex.Substring(i * 10, 10))).Select(b => $"код {b[0]}, состояние {b[1]:X2}, значения {b[2]} и {b[3]}, счётчик {b[4]}").ToArray();
        Directory.CreateDirectory(Path.GetDirectoryName(at)!);
        System.IO.File.AppendAllText(at, $"{DateTime.Now:yyyy-MM-dd HH:mm:ss} ошибок {l.Length}\r\n" + string.Concat(l.Select(x => "    " + x + "\r\n")));
    }
    public string[] Logs()
    {
        if (Cur == null) return Array.Empty<string>();
        Flush(); string d = Path.Combine(Dir(Cur.Id), "logs");
        return Directory.Exists(d) ? Directory.GetFiles(d).Select(x => Path.GetFileName(x)).Where(x => LogName.IsMatch(x)).OrderByDescending(x => x, StringComparer.Ordinal).Take(200).ToArray() : Array.Empty<string>();
    }
    public byte[] Log(string name) => Cur != null && LogName.IsMatch(name) && Read(Path.Combine(Dir(Cur.Id), "logs", name)) is { } d ? d : throw new InvalidOperationException("Такого лога нет.");

    // ---- one file to carry to another computer
    public (byte[] Data, string Name) Pack(Firmware fw)
    {
        if (Cur == null) Create(fw); Flush();
        if (Error != "") throw new InvalidOperationException(Error);
        string dir = Dir(Cur!.Id); using var m = new MemoryStream();
        using (var z = new ZipArchive(m, ZipArchiveMode.Create, true))
            foreach (var f in new[] { "project.json", "original.bin", "current.bin", "tune.json" }.Concat(Cur.Points.Select(p => $"points/{p.N:D4}.cal")))
            {
                if (Read(Path.Combine(dir, f.Replace('/', Path.DirectorySeparatorChar))) is not { } d) continue;
                using var s = z.CreateEntry(f).Open(); s.Write(d);
            }
        return (m.ToArray(), Cur.Name);
    }
    public void Unpack(byte[] file, Firmware fw)
    {
        const string Bad = "Это не проект Motronic Studio.";
        var d = new Dictionary<string, byte[]>();
        try
        {
            using var z = new ZipArchive(new MemoryStream(file));
            if (z.Entries.Count > MaxPoints + 20) throw new InvalidOperationException(Bad);
            foreach (var e in z.Entries)
            {
                if (!Regex.IsMatch(e.FullName, @"^(project\.json|original\.bin|tune\.json|points/\d{4}\.cal)$")) continue; // names are never taken from the archive
                using var s = e.Open(); using var m = new MemoryStream(); var b = new byte[8192];
                for (int n; (n = s.Read(b)) > 0;) { m.Write(b, 0, n); if (m.Length > 1 << 20) throw new InvalidOperationException(Bad); }
                d[e.FullName] = m.ToArray();
            }
        }
        catch (InvalidDataException) { throw new InvalidOperationException(Bad); }
        Info i;
        try { i = d.TryGetValue("project.json", out var j) && JsonSerializer.Deserialize<Info>(j, Json) is { Points.Count: > 0 } x && d.ContainsKey("original.bin") ? x : throw new InvalidOperationException(Bad); }
        catch (JsonException) { throw new InvalidOperationException(Bad); }
        var (k, _) = Block.Detect(d["original.bin"]); int size = k.End - k.Start;
        i.Points = i.Points.Where(p => p != null && d.TryGetValue($"points/{p.N:D4}.cal", out var c) && c.Length == size && Hash(c) == p.Sha).GroupBy(p => p.N).Select(g => g.First()).OrderBy(p => p.N).ToList();
        if (i.Points.Count == 0) throw new InvalidOperationException("В проекте нет ни одной целой точки истории.");
        i.Id = DateTime.UtcNow.ToString("yyyyMMdd-HHmmss-") + Convert.ToHexString(RandomNumberGenerator.GetBytes(2)).ToLowerInvariant();
        i.Block = k.Id; i.Name = Free(Line(i.Name, 60) is { Length: > 0 } nm ? nm : "Проект"); i.File = Line(i.File, 120);
        foreach (var p in i.Points) { p.Note = Line(p.Note, 200); p.Kind = Line(p.Kind, 10); Later(PointFile(Dir(i.Id), p.N), d[$"points/{p.N:D4}.cal"]); }
        Later(Path.Combine(Dir(i.Id), "original.bin"), d["original.bin"]);
        if (d.TryGetValue("tune.json", out var tn)) try { Later(Path.Combine(Dir(i.Id), "tune.json"), JsonSerializer.SerializeToUtf8Bytes(Sane(JsonSerializer.Deserialize<List<TuneNotes.Entry>>(tn, Json)), Plain)); } catch (JsonException) { } // notes only, the maps are whole without them
        Later(Path.Combine(Dir(i.Id), "project.json"), JsonSerializer.SerializeToUtf8Bytes(i, Json));
        Open(i.Id, fw);
    }

    public void Dispose() { _timer.Dispose(); Flush(); }
}
