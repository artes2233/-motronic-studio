using System.Diagnostics;
using System.Globalization;
using System.Text;

namespace MotronicApp;

/// <summary>The only owner of the ECU, the firmware image and the log. Every screen reads this one session.</summary>
public sealed partial class Session : IDisposable
{
    public const int SlotMs = 40, SlotsPerFrame = 2, MaxLog = 45000; // one hour at 12.5 Hz
    private static readonly int MaxFastLog = int.TryParse(Environment.GetEnvironmentVariable("MOTRONIC_MAXLOG"), out var max) ? max : 120000; // half an hour from a car, then the next part begins; the tests take less
    private readonly object _gate = new();
    private readonly Firmware _fw = new();
    private readonly List<Frame> _log = new();
    private readonly Projects _projects;
    private VirtualEcu? _ecu;
    private Thread? _thread;
    private volatile bool _stop;
    private Frame? _last;
    private bool _recording, _paused, _diagOpen;
    private string _diagOwner = ""; // a diagnostic reply belongs to this exact attached source
    private string _error = "";
    // A completed recording must retain the acquisition source, layout and
    // calibration; the open project and current ECU can subsequently change.
    private sealed record LogOrigin(Block Block, byte[] Cal, string Run, string Owner, bool Car, bool Stock, string StartHash, string EndHash, bool Mixed);
    private LogOrigin? _logOrigin;
    private readonly List<double> _marks = new(); // moments the user marked while recording
    private long _seq;
    // Bench hardware survives engine stop: it is what is "bolted on".
    private static readonly string[] Parts = { "maf", "tps", "ect", "iat", "lambda", "cam", "crank", "injector", "ews" };
    private readonly HashSet<string> _broken = new();
    private double _injectors = 1, _maf = 1, _shape; // _shape: how much more a foreign MAF reads at high flow than at low
    private CarEcu? _car;
    private Drive? _drive;
    private AutoTune? _tune;
    private IWhy? _why;
    private string _run = ""; // this run of the bench: its recordings can be asked how every spark came about
    private readonly List<(string Run, double T, byte[] Json)> _steps = new();
    private const int MaxSteps = 18000; // about twenty minutes

    /// <param name="projects">Folder of the projects; null: the user's own.</param>
    public Session(string? projects = null) { _projects = new Projects(projects); _projects.Resume(_fw); }

    public object State()
    {
        lock (_gate)
            return new
            {
                seq = _seq, run = _run, source = _ecu?.Kind ?? (_car != null ? CarEcu.Kind : "none"), wide = _wide?.View(), car = _car?.View(_fw.Cal()), paused = _paused, error = _error, frame = _last,
                bench = new { speed = _speed, reached = Math.Round(_reached, 1), injectors = _injectors, maf = _maf, shape = _shape, opening = _opening, volt = _volt, sensor = _sensorName, litres = _litres, own = Own is { } own ? new { from = own.From, say = own.Say } : null, ride = _ride is { } rd ? new { running = rd.Running, done = Math.Round(rd.Done, 3), name = rd.Name, error = rd.Error, from = rd.From, say = rd.Say } : null, pull = PullState(), fuel = _fuel, broken = _broken, drive = _drive == null ? null : new { progress = _drive.Progress, rpm = _drive.Point.Rpm, pedal = _drive.Point.Pedal } },
                diagOwner = _diagOwner, diag = _diagOpen || _car is { Factory: true } or { Fast: true }, trim = (_trim?.Values ?? _car?.Trims)?.Select(v => (int)v).ToArray(), trimLimits = _car != null ? LiveTrim.CarLimits.Select(q => new[] { q.Low, q.High }).ToArray() : null, trimZero = (LiveTrim.Fits(_fw) ? LiveTrim.Neutral(_fw) : Array.Empty<byte>()).Select(v => (int)v).ToArray(), tuning = _tune?.On ?? false, link = _ecu?.Link?.View(_last?.T ?? 0) ?? _ecu?.Live?.View ?? _car?.Link,
                recording = _recording, logCount = _log.Count, marks = _marks.Count,
                file = new { name = _projects.Cur?.Name ?? _fw.Name, source = _fw.Name, project = _projects.Cur?.Id, saved = _projects.Saved, saveError = _projects.Error, revision = _fw.Revision, undo = _fw.CanUndo, redo = _fw.CanRedo, codeIsStock = _fw.CodeIsStock, engine = _fw.Block.Bench ? Motor().Litres : 0, block = new { id = _fw.Block.Id, title = _fw.Block.Title, engine = _fw.Block.Engine, bench = _fw.Block.Bench, full = _fw.Block.Full, diag = _fw.Block.Diag, tune = _fw.Block.Tunes ? TuneSet.For(_fw.Block).View : null, goals = _fw.Block.Tunes ? TuneSet.For(_fw.Block).Goals : null, family = _fw.Block.Family, carBauds = _fw.Block.CarWays, benchBauds = _fw.Block.Full ? new[] { 31250, 14400, 2400 } : _fw.Block.Siemens || _fw.Block.Ms41 || FrameBench.Windowed(_fw.Block) ? ZeroCal.Bauds(_fw.Block).Reverse().ToArray() : Array.Empty<int>() } }
            };
    }

    public object Cal()
    {
        lock (_gate)
            return new
            {
                block = _fw.Block.Id, layout = _fw.Block.DirAt, catalogVariant = _fw.CatalogVariant, start = _fw.Block.Start, revision = _fw.Revision, name = _projects.Cur?.Name ?? _fw.Name, source = _fw.Name,
                data = Convert.ToHexString(_fw.Cal()), original = Convert.ToHexString(_fw.OriginalCal()), stock = Convert.ToHexString(_fw.RefCal()), air40 = Ms40Air.View(_fw), m173Sha256 = _fw.Block.Id=="m17_660" ? _fw.Sha : null
            };
    }

    /// <summary>How the ECU came to the spark and the injection: now, or at a moment of a recording made in this run of the bench.</summary>
    public byte[] Steps(string? run, double? t)
    {
        lock (_gate)
        {
            byte[] No(string why) => System.Text.Json.JsonSerializer.SerializeToUtf8Bytes(new { none = why });
            if (t is { } at)
            {
                var l = _steps.Where(s => s.Run == (run ?? _run) && Math.Abs(s.T - at) < .3).ToArray();
                return l.Length == 0 ? No("old") : l.MinBy(s => Math.Abs(s.T - at)).Json;
            }
            if (_ecu == null) return No("off");
            if (_why == null) return No("code");
            return _steps.Count > 0 && _steps[^1].Run == _run && _last is { } f && f.T - _steps[^1].T < 1 ? _steps[^1].Json : No("still");
        }
    }

    public object Passport() { lock (_gate) return _fw.Passport(); }
    /// <summary>Another file, only to look at: nothing in the project changes.</summary>
    /// <summary>Only the air meter curve of another program, of any Bosch block: 4 to a kg/h in all of them. m31: the ECU whose input takes 1.9 V off.</summary>
    public static object MeterOf(byte[] file, string name)
    {
        var (k, d) = Block.Detect(file); if (k.Ms41) { var t = k.Table(20000 + 0x2B4A); return new { name, title = k.Title, m31 = false, curve = Enumerable.Range(0, 256).Select(i => (int)Math.Round((d[k.Start + t.At + 2 * i] | d[k.Start + t.At + 1 + 2 * i] << 8) * t.K * 4)) }; } // a quarter of a kg/h here, whatever it is there
        if (k.M17 != null) throw new InvalidOperationException($"У {k.Title} расходомер с заслонкой, его таблица устроена иначе.");
        if (k.Meter == 0) throw new InvalidOperationException($"У {k.Title} кривая ДМРВ лежит не в этой прошивке.");
        return new { name, title = k.Title, m31 = k.Proto == null, curve = Enumerable.Range(0, 256).Select(i => d[k.Meter + 2 * i] | d[k.Meter + 2 * i + 1] << 8) };
    }
    public object Other(byte[] file, string name)
    {
        if (Block.Parted(file) != null) lock (_gate) file = Block.ResolveCalibrationInput(file, Remembered);
        var (k, d) = Block.Detect(file);
        // Validate and capture one immutable layout together: a file switch must not
        // replace the layout between the identity check and calculation.
        Block mine;
        lock (_gate)
        {
            mine = _fw.Block;
            if (k.Id != mine.Id) throw new InvalidOperationException($"Это {k.Title}, а открыт {mine.Title}. У них разные карты, сравнивать их ячейка к ячейке нельзя.");
        }
        return new { name, block = mine.Id, layout = mine.DirAt, data = Convert.ToHexString(k.As(mine, d)), passport = Firmware.Passport(k, d) };
    }
    public byte[] Catalog() { lock (_gate) return _fw.Catalog; }

    private void NeedCar() { if (_fw.Block.CarWays.Length == 0) throw new InvalidOperationException($"Для {_fw.Block.Title} связи с машиной ещё нет."); }
    private void NeedBench() { if (!_fw.Block.Bench) throw new InvalidOperationException($"Для {_fw.Block.Title} стенда ещё нет."); }
    private void NeedDiagnostics() { if (!_fw.Block.Diag) throw new InvalidOperationException($"Диагностика для {_fw.Block.Title} ещё не сделана."); }
    /// <param name="baud">0: factory program, the tracker reads the emulator directly. Otherwise Full Online R4, everything over the K-line.</param>
    public void StartVirtual(double coolant, int baud = 0, bool crank = true, int? diagnosticRevision = null)
    {
        lock (_gate)
        {
            if (_ecu != null) throw new InvalidOperationException("ЭБУ уже подключён.");
            if (_car != null) throw new InvalidOperationException("Сначала отключитесь от машины.");
            if (diagnosticRevision != null)
            {
                NeedDiagnostics();
                if (diagnosticRevision != _fw.Revision)
                    throw new InvalidOperationException("Открытая прошивка изменилась. Повторите запрос диагностики.");
            }
            NeedBench();
            _error = ""; _last = null; _paused = false; _diagOpen = false;
            if ((_fw.Block.Siemens || _fw.Block.Ms41 || FrameBench.Windowed(_fw.Block)) && baud != 0) { if (!ZeroCal.Bauds(_fw.Block).Contains(baud)) throw new InvalidOperationException($"Full Online для {_fw.Block.Title}: {string.Join(", ", ZeroCal.Bauds(_fw.Block))} бод."); } // the owner's frame Full Online, maps in RAM
            else if (baud is not (0 or 2400 or 14400 or 31250)) throw new InvalidOperationException("Скорость K-Line: 2400, 14400 или 31250.");
            else if (!_fw.Block.Full) baud = 0; // the tracker reads this program directly
            var ecu = new VirtualEcu(baud == 0 ? _fw.ExportFactory() : _fw.ExportZeroCal(baud), _fw.Block, _fw.Original()) { OnFrame = Lived };
            try
            {
                ecu.Command(FormattableString.Invariant($"SET_COOLANT {Math.Clamp(coolant, -30, 110):F1}"));
                ecu.Watch(_fw.Block); FitOwn(ecu); Fit(ecu); FitSensor(ecu); FitOpening(ecu); if (_volt > 0 || Own != null) FitVolt(ecu);
                foreach (var x in _broken) ecu.Command($"SET_FAULT {x} 1");
                if (_fw.Block.Proto?.Knock != null) Pour(ecu);
                _run = Guid.NewGuid().ToString("N")[..8]; _why = Why.For(_fw.Block) is { } steps && ecu.Explain((steps as WhyMs41)?.Tables ?? "") ? steps : null;
                if (_why != null) ecu.OnNotes = f => { if (_why?.Feed(f.Notes, f.T) is { } w) { _steps.Add((_run, f.T, Why.Pack(w))); if (_steps.Count > MaxSteps + 2000) _steps.RemoveRange(0, 2000); } };
                ecu.Run(10); // power up before cranking
                if (baud != 0) ecu.GoOnline(_fw.Block, baud); // ignition on, engine still off, as on the car
                if (crank) ecu.Command("START_ENGINE");
            }
            catch { ecu.Dispose(); throw; }
            _ecu = ecu; _diagOwner = Guid.NewGuid().ToString("N"); _ident = Array.Empty<string>(); _stop = false;
            _thread = new Thread(Pump) { IsBackground = true, Name = "ECU" };
            _thread.Start();
        }
    }

    public void StopVirtual()
    {
        _stop = true;
        var t = _thread;
        if (t != null && t != Thread.CurrentThread) t.Join(3000);
        lock (_gate) { _ecu?.Dispose(); _ecu = null; _thread = null; _last = null; Idle(); _seq++; }
    }
    /// <summary>A real ECU over a K-Line adapter, reading only. Edits stay in the project.</summary>
    private Wideband? _wide;
    public object CarStart(string port, int baud, string? wide = null, bool knock = false, string? hold = null, double final = Gears.Final)
    {
        _parting?.Dispose(); _parting = null; // waits for its thread
        lock (_gate)
        {
            if (_ecu != null) throw new InvalidOperationException("Сначала выключите двигатель на стенде.");
            if (_car != null) throw new InvalidOperationException("Подключение уже открыто.");
            NeedCar();
            _error = ""; _last = null; _diagOpen = false;
            if (!string.IsNullOrEmpty(wide) && wide == port) throw new InvalidOperationException("Зонд и K-Line не могут быть на одном порту.");
            _wide = string.IsNullOrEmpty(wide) ? null : new Wideband(wide);
            try { _car = new CarEcu(port, _fw.Block, baud, Heard, Path.Combine(Path.GetDirectoryName(_projects.Root)!, _projects.Root.EndsWith("projects", StringComparison.Ordinal) ? "car_ok.txt" : Path.GetFileName(_projects.Root) + "_car_ok.txt"), knock, hold, final is > 1.5 and < 6 ? final : Gears.Final); } catch { _wide?.Dispose(); _wide = null; throw; }
            _diagOwner = Guid.NewGuid().ToString("N"); _ident = Array.Empty<string>(); _seq++;
        }
        return State();
    }
    /// <summary>The adapter on its own, before the car: does it hear itself, at 9600 and at 187500 baud.</summary>
    public object CarCable(string port) { lock (_gate) if (_car != null) throw new InvalidOperationException("Сначала отключитесь от машины."); return CableTest.Check(port); }
    /// <summary>The factory link tells only the air meter code; the project's curve turns it into air, as the ECU does (4 to a kg/h).</summary>
    private Frame Weigh(Frame f)
    {
        if (_wide != null) f = f with { Wide = _wide.Now }; if (_fw.Block.Siemens) f = f with { NetUs = TuneSet.For(_fw.Block).Net(_car?.Window ?? _fw.Cal(), f.FuelWord, f.Vbat) };
        if (f.Adc.Length != 1 || f.Adc[0] < 0 || !double.IsNaN(f.AirGs) || _fw.Block.Meter == 0) return f;
        int at = _fw.Block.Meter - _fw.Block.Start + (Math.Min(f.Adc[0], 1023) >> 2) * 2; var c = _fw.Cal();
        return f with { AirGs = (c[at] | c[at + 1] << 8) / 14.4 };
    }
    public object CarMaps() { lock (_gate) { (_car ?? throw new InvalidOperationException("Подключения к машине нет.")).ReadMaps(); return State(); } }
    public object CarDump(string parts) { lock (_gate) { (_car ?? throw new InvalidOperationException("Подключения к машине нет.")).ReadAll(parts.Split(',', StringSplitOptions.RemoveEmptyEntries)); return State(); } }
    public object CarDumpStop() { lock (_gate) { if (_car?.Memory is { } d) d.Running = false; return State(); } }
    /// <summary>The archive, or the chip alone to be opened as a project.</summary>
    public (byte[] Data, string Name) CarDumpFile(bool chip)
    {
        lock (_gate)
        {
            var d = _car?.Memory; if (d is not { Any: true }) throw new InvalidOperationException("Из блока ещё ничего не прочитано."); string at = d.At.ToString("yyyyMMdd-HHmm");
            return chip ? (d.File ?? throw new InvalidOperationException("Карты прочитаны ещё не все."), $"mashina_{at}.bin") : (d.Zip(string.Join(", ", _car!.Ident)), $"damp_{_fw.Block.Id}_{at}.zip");
        }
    }
    /// <summary>The code the converter gave, 0-1020: the program of 405 keeps only what its table made of it, so the table is read backwards. -1 when no cell holds this number: another table is in the ECU.</summary>
    private int MafCode(int air, byte[] cal)
    {
        int at = (_fw.Block.Id == "400" ? 0x6BF8 : 0x6BFC) - Firmware.CalStart, lo = -1, hi = -1; for (int i = 0; i < 256; i++) if ((cal[at + 2 * i] | cal[at + 2 * i + 1] << 8) == air) { if (lo < 0) lo = i; hi = i; }
        return lo < 0 ? -1 : (lo + hi) / 2 * 4;
    }
    private void Heard(Frame f) { while (!Monitor.TryEnter(_gate, 10)) if (_car is { Busy: true }) return; try { if (_car == null) return; f = Held(Weigh(f)); if (f.AirNow >= 0 && f.Adc.Length > 0) f.Adc[0] = MafCode(f.AirNow, _car.Window ?? _fw.Cal()); _last = f; _seq++; if (_recording) { _log.Add(f); if (_log.Count >= (_car.Fast || _car.Streams ? MaxFastLog : MaxLog)) { StopLog(); StartLog(); } } // a long drive goes on in the next file: nobody at the wheel sees a recording end by itself
        } finally { Monitor.Exit(_gate); } }
    /// <summary>The connection that is being closed. It may still be taking its corrections back out of the ECU, which takes half a second; a new one that spoke in between left the ECU repeating one byte until the ignition went off.</summary>
    private volatile CarEcu? _parting;
    public object CarStop()
    {
        CarEcu? c; Wideband? w; lock (_gate) { c = _car; _parting = c ?? _parting; _car = null; w = _wide; _wide = null; _last = null; Idle(); _seq++; }
        w?.Dispose();
        c?.Dispose(); // outside the lock: its thread may be handing over a frame
        return State();
    }
    public string CarReport() { lock (_gate) return _car?.Report(_fw.Cal()) ?? throw new InvalidOperationException("Подключения к машине нет."); }
    /// <summary>The calibration read from the car, shown like another file. Bytes outside the Full Online window are the project's own.</summary>
    public object CarCal()
    {
        lock (_gate)
        {
            var w = _car?.Window ?? throw new InvalidOperationException("Карты из ЭБУ ещё не прочитаны.");
            var cal = _fw.Cal(); w.CopyTo(cal, 0);
            return new { name = "ЭБУ", data = Convert.ToHexString(cal), passport = new { code = 0 } };
        }
    }

    private void Idle() { StopLog(); _diagOwner = ""; _diagOpen = false; _ident = Array.Empty<string>(); _trim = null; _drive = null; if (_tune is { On: true }) { _tune.On = false; _tune.Status = "Двигатель выключен, настройка остановлена"; } }
    /// <summary>The engine on the bench: chosen by hand, or guessed by the injector constant of the opened file. Files for the 2.5 made from a 2.0 calibration need the first.</summary>
    private double _litres;
    /// <summary>The fuel on the bench: 0 stands any spark, otherwise so many degrees before the best spark the engine begins to knock.</summary>
    private double _fuel;
    private void Pour(VirtualEcu e) => e.Command(_fuel == 0 ? "SET_KNOCK off" : FormattableString.Invariant($"SET_KNOCK {-_fuel:F1}"));
    /// <summary>How much longer than the opened file says the injectors take to open, 1 = as it says. And what the generator holds, 0 = 13.85 V.</summary>
    private double _opening = 1, _volt;
    /// <summary>The table of the opening time of the injectors by voltage: 9 in the 32 KB programs, found by name in 413, the M3 and the V8; Siemens: «Задержка форсунки от напряжения», 106 in MS40.0, 109 in MS40.1.</summary>
    private static (int Id, int Addr)? OpeningMap(Block b) => b.M17 is { } m ? (b.Maps.First(x => x.Addr == m.Dead).Id, m.Dead) : (b.Ms41 ? 20000 + 0x59C : b.Siemens ? b.Id == "ms40_1" ? 109 : 106 : b.Full ? 9 : b.Proto?.Tele == "413" ? 40 : b.Proto?.Tele == "404" ? 22 : -1) is var id && b.Maps.Any(x => x.Id == id) ? b.Maps.First(x => x.Id == id) : null;
    /// <summary>Bosch: five cells of 0.01 ms with their axis of 0.0681 V just before them; Motronic 1.3 and 1.7: four, 15 to a volt from 10. Siemens: eight cells of 0.032 ms, the axis of 0.1 V elsewhere in the file.</summary>
    private (double[] Volts, int Cells, double Ms) OpeningCells(byte[] cal, int at, int id)
    {
        if (_fw.Block.M17 != null) return (Firmware.Axes(cal, at, new[] { 4 })[0].Select(v => (v + 10) / 15.0).ToArray(), 4, .01);
        if (!_fw.Block.Mass) return (Firmware.Axes(cal, at, new[] { 5 })[0].Select(v => v * .0681).ToArray(), 5, .01);
        using var d = System.Text.Json.JsonDocument.Parse(_fw.Block.Json);
        var m = d.RootElement.GetProperty("maps").EnumerateArray().First(x => x.GetProperty("id").GetInt32() == id);
        int axis = m.GetProperty("axes")[0].GetProperty("at").GetInt32() - _fw.Block.Start, n = m.GetProperty("rows").GetInt32();
        return (Enumerable.Range(0, n).Select(i => cal[axis + i] * (_fw.Block.Ms41 ? .10196 : .1)).ToArray(), n, _fw.Block.Ms41 ? .0426667 : .032);
    }
    /// <param name="cal">The maps the ECU has; null: those that are open now.</param>
    private void FitOpening(VirtualEcu e, byte[]? cal = null)
    {
        if (OpeningMap(_fw.Block) is not { } m) return; int at = m.Addr - _fw.Block.Start; var (was, now) = (_fw.OriginalCal(), cal ?? _fw.Cal());
        var (volts, n, ms) = OpeningCells(was, at, m.Id); bool same = _opening == 1 && was.AsSpan(at, n).SequenceEqual(now.AsSpan(at, n));
        string Pairs(byte[] c, double k) => string.Concat(Enumerable.Range(0, n).Select(i => FormattableString.Invariant($" {volts[i]:F3} {c[at + i] * ms * k:F4}")));
        e.Command("SET_OPENING" + (same ? "" : Pairs(was, _opening)));
        // the 7951 shows in RAM what it allowed for; the frame programs do not, the bench is told their table
        if (!_fw.Block.Full && !_fw.Block.Mass && _fw.Block.M17 == null) e.Command("SET_OPENING_ECU" + (same ? "" : Pairs(now, 1))); // Siemens keeps its allowance in RAM too, the injection of 1.3 and 1.7 is taken from the pins
    }
    private void FitVolt(VirtualEcu e) => e.Command(FormattableString.Invariant($"SET_VOLT {(_volt > 0 ? _volt : Own?.Volt ?? 0):F2}"));
    private (double Litres, double Injectors) Motor() => _fw.Block.M17 != null ? _fw.Engine() : Own is { } o ? (2.5, o.Injectors) : _litres > 0 ? (_litres, 1) : _fw.Engine();
    /// <summary>The engine of the car, made out of its recording. It belongs to the project.</summary>
    private EngineFit? Own => _fw.Block.Full ? _projects.Engine() : null;
    private void FitOwn(VirtualEcu e) { if (_fw.Block.Full && !e.Command("SET_ENGINE " + (Own?.Set ?? "off")).StartsWith("SET_OK", StringComparison.Ordinal)) throw new InvalidOperationException("Стенд не принял мотор из записи."); }
    /// <param name="csv">Empty: back to the usual engine.</param>
    public object Engine(string csv, string name)
    {
        lock (_gate)
        {
            NeedBench(); if (_ride is { Running: true }) throw new InvalidOperationException("Дождитесь конца поездки на стенде.");
            if (!_fw.Block.Full) throw new InvalidOperationException("Мотор по записи умеют только 405, 403 и 400.");
            _projects.Engine(_fw, csv == "" ? null : EngineFit.Of(name, csv, Meter(_fw.Cal())));
            if (_ecu != null) { FitOwn(_ecu); Fit(_ecu); FitVolt(_ecu); } _tune?.Forget(); _seq++; return State();
        }
    }
    private int[] Meter(byte[] cal) { int at = _fw.Block.Meter - _fw.Block.Start; return Enumerable.Range(0, 256).Select(i => cal[at + 2 * i] | cal[at + 2 * i + 1] << 8).ToArray(); }

    /// <summary>A trip of the car once more, on the bench and with the maps that are open now: the throttle, the speed and the temperatures are those of the recording, all the rest the ECU decides itself.</summary>
    private sealed class Trip { public bool Running = true, Stop; public double Done; public string Name = "", Error = "", From = ""; public string[] Say = Array.Empty<string>(); }
    private Trip? _ride;
    public object RideStop() { lock (_gate) { if (_ride != null) _ride.Stop = true; return State(); } }
    public object Ride(string csv, string name, double from, double to)
    {
        lock (_gate)
        {
            NeedBench(); if (_ride is { Running: true }) throw new InvalidOperationException("Поездка на стенде уже идёт.");
            if (Own == null) throw new InvalidOperationException("Сначала сделайте мотор стенда по записи.");
            var d = EngineFit.Columns(csv, out _); double[] C(string n) => d.TryGetValue(n, out var v) ? v : throw new InvalidOperationException("В записи нет нужных колонок.");
            foreach (var n in new[] { "RPM", "TPS_pct", "Coolant_C", "Load_ms", "Spark_deg", "FuelWord", "FuelCut", "Air_temp_C", "Air_kgh" }) Fill(C(n));
            double[] t = C("Time_s"), p = C("TPS_pct"); double t0 = t[0], a = t0 + Math.Max(0, from), b = Math.Min(t[^1], t0 + to);
            if (b - a > 300 && from <= 0 && to >= t[^1] - t0) // the whole recording was asked for: the five minutes with most driving in them
            {
                int best = -1, j = 0, sum = 0; for (int i = 0; i < t.Length; i++) { if (p[i] > 3) sum++; while (t[i] - t[j] > 300) { if (p[j] > 3) sum--; j++; } if (sum > best) { best = sum; b = t[i]; } }
                a = Math.Max(t0, b - 300); b = Math.Min(t[^1], a + 300);
            }
            if (b - a < 5) throw new InvalidOperationException("Участок слишком короткий."); int at = Math.Max(0, Array.FindIndex(t, x => x >= a));
            var ecu = new VirtualEcu(_fw.ExportFactory(), _fw.Block); var ride = _ride = new Trip { From = name };
            try
            {
                ecu.Command(FormattableString.Invariant($"SET_COOLANT {C("Coolant_C")[at]:F1}")); ecu.Command(FormattableString.Invariant($"SET_AIR {C("Air_temp_C")[at]:F1}"));
                FitOwn(ecu); Fit(ecu); FitSensor(ecu); FitOpening(ecu); FitVolt(ecu); ecu.Command("START_ENGINE");
            }
            catch { ecu.Dispose(); _ride = null; throw; }
            string head = $"source=VIRTUAL_12MHZ_{_fw.Block.Id} cal={LogTune.Hash(_fw.Cal())} ride=1\n"; var block = _fw.Block; var cal = _fw.Cal(); string? project = _projects.Cur?.Id;
            new Thread(() => Go(ecu, ride, d, at, a, b, head, block, cal, project)) { IsBackground = true, Name = "Ride" }.Start(); _seq++; return State();
        }
    }
    private static void Fill(double[] v) { double x = v.FirstOrDefault(double.IsFinite); for (int i = 0; i < v.Length; i++) if (double.IsFinite(v[i])) x = v[i]; else v[i] = x; }
    private void Go(VirtualEcu ecu, Trip ride, Dictionary<string, double[]> d, int at, double a, double b, string head, Block block, byte[] cal, string? project)
    {
        var o = new List<Frame>(); var pairs = new List<(int Row, Frame F)>();
        try
        {
            double[] t = d["Time_s"], rpm = d["RPM"], tps = d["TPS_pct"], ect = d["Coolant_C"], iat = d["Air_temp_C"]; double was = -1; ecu.Run(200); int n = (int)((b - a) / .04);
            for (int k = 0, i = at; k < n && !ride.Stop; k++)
            {
                double now = a + k * .04; while (i + 1 < t.Length && t[i + 1] <= now) i++;
                if (tps[i] != was) ecu.Command(FormattableString.Invariant($"SET_PEDAL {was = tps[i]:F1}")); ecu.Command(FormattableString.Invariant($"SET_RPM {rpm[i]:F0}"));
                if (k % 25 == 0) { ecu.Command(FormattableString.Invariant($"SET_COOLANT {ect[i]:F1}")); ecu.Command(FormattableString.Invariant($"SET_AIR {iat[i]:F1}")); }
                var f = ecu.Run(1) with { T = now }; o.Add(f); pairs.Add((i, f)); if (k % 25 == 0) { ride.Done = (double)k / n; _seq++; }
            }
            lock (_gate)
            {
                if (o.Count > 100 && _projects.Cur?.Id == project) { _projects.SaveLog(_fw, Text(o, new List<double>(), head, block, cal, false)); ride.Name = _projects.Logs().FirstOrDefault() ?? ""; }
                ride.Say = EngineFit.Compare(pairs, d);
            }
        }
        catch (Exception e) when (e is IOException or InvalidOperationException) { ride.Error = e.Message; }
        finally { ecu.Dispose(); ride.Done = 1; ride.Running = false; _seq++; }
    }
    /// <summary>The MAF that is bolted on. Default: the one the opened file is made for, so an edited table shows its effect at once.</summary>
    private int[]? _sensor; private string _sensorName = "";
    private void FitSensor(VirtualEcu e)
    {
        if (_fw.Block.Meter == 0) return;
        var c = _sensor; int at = _fw.Block.Meter - _fw.Block.Start;
        if (c == null) { var o = _fw.OriginalCal(); c = Enumerable.Range(0, 256).Select(i => o[at + 2 * i] | o[at + 2 * i + 1] << 8).ToArray(); }
        e.Command("SET_MAF_CURVE " + string.Concat(c.Select(x => x.ToString("X4"))));
    }
    public object BenchSensor(string name, int[]? curve)
    {
        lock (_gate)
        {
            NeedBench();
            if (curve != null && _fw.Block.M17 != null) throw new InvalidOperationException($"У {_fw.Block.Title} расходомер с заслонкой, его таблица устроена иначе. Датчик с другой кривой здесь примерить нельзя.");
            if (curve != null && _fw.Block.Meter == 0) throw new InvalidOperationException($"У {_fw.Block.Title} кривая ДМРВ лежит не в этой прошивке, а в другом процессоре блока. Датчик с другой кривой здесь примерить нельзя.");
            if (curve != null && (curve.Length != 256 || curve.Any(x => x is < 0 or > 65535) || curve.Zip(curve.Skip(1)).Any(p => p.Second < p.First))) throw new InvalidOperationException("Кривая датчика должна быть из 256 точек и не убывать.");
            _sensor = curve; _sensorName = curve == null ? "" : name.Length > 60 ? name[..60] : name; if (_ecu != null) FitSensor(_ecu);
            _tune?.Forget(); _seq++; return State();
        }
    }
    /// <summary>Several places at once, one step for undo: a change of hardware touches more than one table.</summary>
    public object Patch((int Addr, byte[] Expected, byte[] Next)[] edits)
    {
        lock (_gate)
        {
            if (edits.Length is 0 or > 64) throw new InvalidOperationException("Нечего записывать.");
            var e = edits.Where(x => !x.Expected.AsSpan().SequenceEqual(x.Next)).Select(x => _fw.Prepare(x.Addr, x.Expected, x.Next)).ToArray();
            if (e.Length > 0) Apply(e, () => _fw.Commit(e)); return Cal();
        }
    }
    private void Fit(VirtualEcu e) => e.Command(FormattableString.Invariant($"SET_HARDWARE {_injectors * Motor().Injectors:F4} {_maf:F3} {_shape:F3} {Motor().Litres:F1}"));

    /// <summary>Engine time spent while the wire was busy with a write also belongs to the log.</summary>
    private Frame Held(Frame f) => Lifted(Knocks(f));
    private Frame Lifted(Frame f) => (_trim?.Values ?? _car?.Trims) is { } v && LiveTrim.Shift(_fw, v) is var (spark, fuel) ? f with { LiveSpark = spark, LiveFuel = fuel } : f;
    private Frame Knocks(Frame f) => !_fw.Block.Ms41 && _fw.Block.Proto?.Knock is { } k ? f with { Knock = f.Knock ?? (_car is { Fast: true } ? null : k.Read(f.Track)), Vanos = CarEcu.Vanos(_fw.Block, f.Track) is { } v ? v ? 1 : 0 : null } : f;
    private void Lived(Frame f) { if (_ecu == null) return; f = Held(f); _last = f; _seq++; if (_recording && _log.Count < MaxLog) _log.Add(f); }

    // The bench lives in ECU time: running it faster changes nothing for the firmware, the engine or the K-line. 0 = as fast as this PC can.
    private double _speed = Environment.GetEnvironmentVariable("MOTRONIC_FAST") == "1" ? 0 : 1, _reached = 1;
    private void Pump()
    {
        var clock = Stopwatch.StartNew();
        double due = 0, markWall = 0, markModel = 0;
        double rested = 0;
        while (!_stop)
        {
            double lived = SlotMs * SlotsPerFrame;
            try
            {
                lock (_gate)
                {
                    if (_ecu == null) return;
                    if (!_paused)
                    {
                        if (_drive != null) Steer(_ecu);
                        double was = _last?.T ?? 0;
                        _last = Held(_diagOpen ? _ecu.Hold(SlotsPerFrame) : _ecu.Run(SlotsPerFrame));
                        if (_diagOpen && !_last.Kw) _diagOpen = false; // the ECU hung up
                        if (was > 0 && _last.T > was) lived = (_last.T - was) * 1000;
                        if (_tune is { On: true }) Tune(_last);
                        _seq++;
                        if (_recording) { _log.Add(_last); if (_log.Count >= MaxLog) StopLog(); }
                    }
                }
            }
            catch (Exception e)
            {
                lock (_gate) { _error = e.Message; _ecu?.Dispose(); _ecu = null; _last = null; Idle(); _seq++; }
                return;
            }
            double speed; lock (_gate) speed = _speed;
            markModel += lived;
            if (clock.Elapsed.TotalMilliseconds - markWall is > 1000 and var span) { _reached = markModel / span; markWall += span; markModel = 0; }
            due += speed == 0 ? 0 : Math.Min(lived, 400) / speed; // a tester telegram may stretch the step a little; keep model time equal to wall time
            double wait = due - clock.Elapsed.TotalMilliseconds;
            if (wait < -500) { due = clock.Elapsed.TotalMilliseconds; wait = 1; } // slow PC: run late, never skip model time
            if (speed == 0) { due = clock.Elapsed.TotalMilliseconds; if (due - rested > 100) { Thread.Sleep(1); rested = due; } else Thread.Yield(); } else Thread.Sleep(Math.Max(1, (int)wait)); // a yield alone does not let the window have the lock: at full speed it once waited for good
        }
    }

    private VirtualEcu Ecu() => _ecu ?? throw new InvalidOperationException("Сначала запустите виртуальный ЭБУ.");

    public void Control(string what, double value, string? owner = null)
    {
        lock (_gate)
        {
            // UI inputs carry the owner at the moment of the gesture, not
            // when a queued HTTP request finally reaches the application.
            // Keep the existing owner-less local API compatible.
            if (owner != null && (_ecu == null || owner.Length == 0 || owner != _diagOwner))
                throw new InvalidOperationException("Сеанс виртуального ЭБУ сменился; команда не применена.");
            if (what == "speed") { _speed = value is 0 or 1 or 2 or 5 ? value : throw new InvalidOperationException("Скорость стенда: 1, 2, 5 или максимум."); _seq++; return; }
            var e = Ecu();
            string v = value.ToString("F1", CultureInfo.InvariantCulture);
            switch (what)
            {
                case "pedal": _drive = null; e.Command("SET_PEDAL " + v); break;
                case "load": _drive = null; e.Command("SET_LOAD " + v); break;
                case "drive": if (value == 2) _drive = Drive.Pulls(Strong, _fw.Block.Siemens || _fw.Block.Ms41); else if (value != 0) _drive = _tune is { On: true } t ? new Drive(t.Opt.Goal, t.Opt.Sensor == "narrow", Strong, _fw.Block.Siemens || _fw.Block.Ms41) : new Drive(brake: Strong, gentle: _fw.Block.Siemens || _fw.Block.Ms41); else { _drive = null; e.Command("SET_PEDAL 0"); e.Command("SET_LOAD 0"); } _seq++; break;
                case "start": e.Command("START_ENGINE"); break;
                case "kill": e.Command("STOP_ENGINE"); break;
                case "pause": _paused = value != 0; _seq++; break;
                default: throw new InvalidOperationException("Неизвестная команда.");
            }
        }
    }

    /// <summary>Parts on the bench engine. Allowed with the engine off as well.</summary>
    public void Bench(string what, double value)
    {
        lock (_gate)
        {
            if (what is "injectors" or "maf-scale")
            {
                if (!(value is >= .5 and <= 2)) throw new InvalidOperationException("Допустимо от 50 до 200% от штатного.");
                if (what == "injectors") _injectors = value; else _maf = value;
                if (_ecu != null) Fit(_ecu);
            }
            else if (what == "opening")
            {
                if (OpeningMap(_fw.Block) == null) throw new InvalidOperationException("У этого блока нет таблицы времени открытия форсунок.");
                if (!(value is >= .5 and <= 2)) throw new InvalidOperationException("Допустимо от 50 до 200% от штатного.");
                _opening = value; if (_ecu != null) FitOpening(_ecu);
            }
            else if (what == "volt")
            {
                if (!(value is 0 or >= 11 and <= 15)) throw new InvalidOperationException("Напряжение: от 11 до 15 В, 0 = обычное.");
                _volt = value; if (_ecu != null) FitVolt(_ecu);
            }
            else if (what == "litres")
            {
                if (_fw.Block.M17 != null && value != 0) throw new InvalidOperationException("Мотор здесь выбирается по прошивке.");
                if (!(value is 0 or 2.0 or 2.5 || _fw.Block.Ms41 && value is 2.8 or 3.2)) throw new InvalidOperationException(_fw.Block.Ms41 ? "Объём: 2,0, 2,5, 2,8 или 3,2." : "Объём: 2,0 или 2,5.");
                _litres = value; if (_ecu != null) Fit(_ecu);
            }
            else if (what == "maf-shape")
            {
                if (!(value is >= -.3 and <= .3)) throw new InvalidOperationException("Допустимо от −30 до 30%.");
                _shape = value; if (_ecu != null) Fit(_ecu);
            }
            else if (what == "fuel")
            {
                if (_fw.Block.Proto?.Knock == null) throw new InvalidOperationException("У этого блока нет датчиков детонации, на стенде он её не услышит.");
                if (value is not (0 or 3 or 8)) throw new InvalidOperationException("Бензин: хороший, похуже или плохой.");
                _fuel = value; if (_ecu != null) Pour(_ecu);
            }
            else if (Parts.Contains(what))
            {
                if (value != 0) _broken.Add(what); else _broken.Remove(what);
                _ecu?.Command($"SET_FAULT {what} {(value != 0 ? 1 : 0)}");
            }
            else throw new InvalidOperationException("Неизвестная деталь.");
            _tune?.Forget();
            _seq++;
        }
    }

    private double Strong => _fw.Block.Tunes ? TuneSet.For(_fw.Block).Brake : _fw.Block.M17 != null ? 270 : 390;
    private void Steer(VirtualEcu e)
    {
        var (pedal, brake) = _drive!.Next(_last, _tune?.Accepted ?? 0);
        e.Command(FormattableString.Invariant($"SET_PEDAL {pedal:F1}"));
        e.Command(FormattableString.Invariant($"SET_LOAD {brake:F1}"));
        if (_drive.Done) _drive = null;
    }

    // ---- AutoTune
    private Firmware.Edit Change(int addr, byte[] next) => _fw.Prepare(addr, _fw.Read(addr, next.Length), next);
    private void Tune(Frame f)
    {
        if (_tune!.Feed(f, _fw.Cal()) is not { } p) return;
        var e = new[] { Change(p.Addr, p.Next) }; var (cal, why) = (_fw.Cal(), _tune.Explain(p, _fw.Cal()));
        try { Apply(e, () => _fw.Commit(e, _tune), "tune"); Noted(cal, why, 1, true); }
        catch (IOException x) { _tune.On = false; _tune.Status = "Запись не подтверждена, настройка остановлена: " + x.Message; }
    }
    public object TuneState() { lock (_gate) return _tune == null ? new { on = false } : _tune.View(_fw.Cal(), _tuneLog, Checking()); }
    private LogTune.Result? _tuneLog;
    /// <summary>The same answers from a finished recording. Nothing is written: the result waits for "apply".</summary>
    public object TuneLog(string csv, string name, double from, double to, AutoTune.Options o)
    {
        lock (_gate)
        {
            NeedTune(); if (_tune is { On: true }) throw new InvalidOperationException("Сначала остановите автонастройку.");
            var x = LogTune.Read(csv); if (x.Block != _fw.Block.Id) throw new InvalidOperationException($"Запись сделана с другим блоком: {(x.Block == "" ? "неизвестным" : x.Block)}. Откройте прошивку этого блока.");
            if (!x.Wide && !x.Narrow) throw new InvalidOperationException("В записи нет ни широкополосного зонда, ни поправки по штатной лямбде: настраивать не по чему.");
            o = o with { Auto = false, Sensor = o.Sensor == "wide" && !x.Wide ? "narrow" : o.Sensor == "narrow" && !x.Narrow ? "wide" : o.Sensor };
            // The samples say how wrong the maps were that the ECU had while recording. Edited since then: a point of the history may still have them.
            var now = _fw.Cal(); var then = now; string note = "";
            if (x.Cal == "") note = "Запись старая, в ней не отмечено, с какими картами она сделана. Поправка посчитана к картам, открытым сейчас.";
            else if (x.Cal != LogTune.Hash(now))
            {
                if (_projects.ByHash(x.Cal) is { } p) { then = p.Cal; note = $"После записи карты уже менялись. Поправка посчитана к точке истории {p.N}, с которой запись сделана."; }
                else note = "Запись сделана с другими картами, в истории проекта их нет. Поправка посчитана к картам, открытым сейчас, и может быть неверной.";
            }
            double step = x.Rows.Count > 2 ? (x.Rows[^1].T - x.Rows[0].T) / (x.Rows.Count - 1) : .1; // few points a second: ask for more seconds in a cell
            var t = new AutoTune(_fw.Block, then, o with { Need = Math.Min(100, o.Need * Math.Clamp(step / .3, 1, 3)) });
            _tuneLog = LogTune.Play(t, x, then, name, note, from, to); t.On = false; t.Status = "Запись разобрана"; t.Recorded(now); _tune = t; _auto = null;
            // the recording was made with the maps of a correction: it is the control drive for it
            _check = _projects.Tunes().LastOrDefault(e => !e.Undone && x.Cal != "" && (x.Cal == LogTune.Hash(now) || then != now) && e.After == t.Key(then)); _checkLog = name;
            _seq++; return TuneState();
        }
    }

    // ---- what was corrected and why; the control drive
    private TuneNotes.Entry? _auto, _check; private string _checkLog = "";
    private string TuneSource => _tuneLog != null ? "log" : _ecu != null ? "virtual" : _car != null ? "car" : "";
    private void Noted(byte[] before, (int Addr, List<TuneNotes.Item> Items) why, double part, bool auto)
    {
        var t = _tune!; string after = t.Key(_fw.Cal()); var l = _projects.Tunes(); int point = _projects.Cur!.Points[^1].N;
        if (auto && _auto is { } a && l.Contains(a) && a.Goal == t.Opt.Goal && a.Point == point) TuneNotes.Merge(a, why.Items, after);
        else
        {
            var e = new TuneNotes.Entry { N = l.Count == 0 ? 1 : l.Max(x => x.N) + 1, Time = DateTime.UtcNow, Point = point, Source = TuneSource, Log = _tuneLog?.Name ?? "", Sensor = t.Opt.Sensor, Goal = t.Opt.Goal, Part = part, Auto = auto, Before = t.Key(before), After = after, Addr = why.Addr, Items = why.Items };
            l.Add(e); _auto = auto ? e : null; _check = auto || _tuneLog != null ? null : e; _checkLog = ""; // the engine runs on: what comes now is already the check
        }
        _projects.SaveTunes();
    }
    /// <summary>The state of the control drive. It is kept with the correction as soon as it says something.</summary>
    private object? Checking()
    {
        if (_check == null || _tune == null) return null;
        var c = TuneNotes.Compare(_check, _tune, TuneSource, _checkLog); var old = _check.Checked;
        if (c.Verdict != "few" && (old == null || old.Done != c.Done || old.Verdict != c.Verdict || Math.Abs(old.Left - c.Left) > .3 || old.Source != c.Source || old.Log != c.Log)) { _check.Checked = c; _projects.SaveTunes(); }
        return new { _check.N, _check.Time, _check.Goal, c.Of, c.Done, c.Was, c.Expected, c.Left, c.Verdict, places = c.Places };
    }
    public object TuneNotesView() { lock (_gate) return _fw.Block.Tunes ? TuneNotes.View(_projects.Tunes(), AutoTune.Key(_fw.Block, _fw.Cal())) : Array.Empty<object>(); }
    private TuneNotes.Entry Note(int n) => _projects.Tunes().FirstOrDefault(e => e.N == n) ?? throw new InvalidOperationException("Такой поправки в проекте нет.");
    public object TuneNote(int n) { lock (_gate) return Note(n); }
    /// <summary>A drive in which nothing is written: the same places are measured again.</summary>
    public object TuneCheck(int n, AutoTune.Options o)
    {
        lock (_gate)
        {
            Ecu(); NeedTune(); var e = Note(n);
            if (e.Undone || e.After != AutoTune.Key(_fw.Block, _fw.Cal())) throw new InvalidOperationException("После этой поправки карты топлива уже менялись, проверять нечего. Проверить можно последнюю.");
            _tuneLog = null; _auto = null; var old = _tune; _tune = new AutoTune(_fw.Block, _fw.Cal(), o with { Auto = false, Goal = e.Goal }); if (old != null) _tune.BackTo(old, _fw.Cal());
            _check = e; _checkLog = ""; (_ecu!.Link as ZeroCalLink)?.Watch(0x44DE); _seq++; return TuneState();
        }
    }
    /// <summary>The history of one cell of any map.</summary>
    public object CellStory(int addr, int len)
    {
        lock (_gate)
        {
            if (len is not (1 or 2) || addr < _fw.Block.Start || addr + len > _fw.Block.End) throw new InvalidOperationException("Такой ячейки нет.");
            if (!_fw.Block.Tunes) return _projects.Cell(addr - _fw.Block.Start, len, _ => null);
            var set = TuneSet.For(_fw.Block); int maf = set.Maf.Addr;
            return _projects.Cell(addr - _fw.Block.Start, len, e =>
            {
                int i = e.Goal == "tables" ? set.Number(addr) is >= 0 and var no ? no : -2 : e.Goal == "maf" && addr >= maf && addr < maf + 512 ? (addr - maf + 16) / 32 : e.Goal == "injectors" && (addr == e.Addr || set.Whole && set.Number(addr) >= 0) ? -1 : -2;
                if (i == -2) return null; bool tables = e.Goal == "tables";
                if (i == -1) return (null, null, e.Items.Count == 0 ? null : e.Items[0] with { Err = Math.Round(e.Items.Average(x => x.Err), 1), Sure = (int)e.Items.Average(x => x.Sure) }, null);
                var x = tables ? e.Items.FirstOrDefault(y => y.I == i && y.Old != y.Now) : e.Items.MinBy(y => Math.Abs(y.I - i)); if (x == null) return null;
                return (tables ? x.Old : null, tables ? x.Now : null, x, e.Checked?.Places.FirstOrDefault(y => y.I == x.I));
            });
        }
    }
    private void NeedTune() { if (!_fw.Block.Tunes) throw new InvalidOperationException($"Автонастройка для {_fw.Block.Title} ещё не сделана."); }
    private void NeedFull(string what) { if (!_fw.Block.Full) throw new InvalidOperationException($"{what} для {_fw.Block.Title} ещё не сделана."); }
    public object TuneStart(AutoTune.Options o) { lock (_gate) { Ecu(); NeedTune(); _tuneLog = null; _auto = null; _check = null; _tune = new AutoTune(_fw.Block, _fw.Cal(), o); (_ecu!.Link as ZeroCalLink)?.Watch(0x44DE); _seq++; return TuneState(); } }
    public object TuneStop() { lock (_gate) { if (_tune != null) { _tune.On = false; _tune.Status = "Остановлено"; } _seq++; return TuneState(); } }
    public object TuneGoal(string goal) { lock (_gate) { Tuned().SetGoal(goal); _seq++; return TuneState(); } }
    private AutoTune Tuned() => _tune ?? throw new InvalidOperationException("Сначала запустите автонастройку.");
    public object TuneLock(int[] cells) { lock (_gate) { Tuned().SetLock(cells); return TuneState(); } }
    public object TuneApply(double part = 1)
    {
        lock (_gate)
        {
            var p = Tuned().Proposal(_fw.Cal(), false, part is > 0 and <= 1 ? part : 1) ?? throw new InvalidOperationException("Пока нечего применять.");
            var e = new[] { Change(p.Addr, p.Next) }; var (cal, why) = (_fw.Cal(), _tune!.Explain(p, _fw.Cal()));
            Apply(e, () => _fw.Commit(e), "tune"); Noted(cal, why, part is > 0 and <= 1 ? part : 1, false);
            return Cal();
        }
    }
    public object TuneRevert()
    {
        lock (_gate)
        {
            var e = Tuned().Undone(_fw.Cal()).Select(x => Change(x.Addr, x.Bytes)).ToArray();
            if (e.Length > 0) Apply(e, () => _fw.Commit(e), "tune");
            _tune!.On = false; _tune.Status = "Возвращено как было"; if (_tuneLog == null) _tune.Forget();
            return Cal();
        }
    }

    /// <summary>Live corrections of the factory program, only in the virtual ECU.</summary>
    private ILive? _trim;
    public object Trim(int[]? values)
    {
        lock (_gate)
        {
            if (values == null && _car != null) { _car.Arm(false); _seq++; return State(); }
            if (values == null) { _trim?.Off(); _trim = null; _seq++; return State(); }
            if (_car != null)
            {
                if (values.Length != 10 || values.Any(v => v is < 0 or > 255)) throw new InvalidOperationException("Поправок должно быть 10, каждая от 0 до 255.");
                _car.Correct(values.Select(v => (byte)v).ToArray()); _seq++; return State();
            }
            if (!LiveTrim.Fits(_fw)) throw new InvalidOperationException($"Для {_fw.Block.Title} живая настройка не проверена.");
            if (_ecu == null) throw new InvalidOperationException("Сначала запустите двигатель на стенде.");
            if (_ecu.Link != null) throw new InvalidOperationException("Живая настройка есть только в заводской программе. Запустите стенд с ней.");
            if (_diagOpen) throw new InvalidOperationException("Сейчас открыта диагностика, она занимает ту же линию. Закройте её.");
            int n = LiveTrim.Neutral(_fw).Length; if (values.Length != n || values.Any(v => v is < 0 or > 255)) throw new InvalidOperationException($"Поправок должно быть {n}, каждая от 0 до 255.");
            _trim ??= LiveTrim.Start(_ecu, _fw); _trim.Set(values.Select(v => (byte)v).ToArray()); _seq++; return State();
        }
    }
    private void Unlive() { _trim?.Off(); _trim = null; }
    /// <summary>A slip of the finger must not reach a running engine: against the maps at the moment of the permit a spark cell may go 5 degrees earlier, a fuel cell 10 % leaner. Further takes a new permit.</summary>
    private static readonly Dictionary<int, int> Judged = new() { [25] = 18, [26] = 16, [27] = 192, [46] = 4, [49] = 4, [51] = 6, [53] = 4, [55] = 8, [57] = 96, [58] = 192 }; // number of the table, its cells
    private void Sober(CarEcu c, Firmware.Edit e)
    {
        var was = c.Permitted; if (was == null) return;
        foreach (var m in _fw.Block.Maps.Where(m => Judged.ContainsKey(m.Id)))
            for (int i = Math.Max(e.Addr, m.Addr); i < Math.Min(e.Addr + e.After.Length, m.Addr + Judged[m.Id]); i++)
            {
                int old = was[i - _fw.Block.Start], now = e.After[i - e.Addr]; bool fuel = m.Id <= 27; if (now == e.Before[i - e.Addr] || (fuel ? now >= old * .9 : (now - old) * .75 <= 5)) continue;
                throw new InvalidOperationException((fuel ? "Для машины на ходу это слишком бедно: больше чем на 10 % от карты в момент разрешения." : "Для машины на ходу это слишком рано: больше чем на 5° от карты в момент разрешения.") + " Если так и задумано, запретите и снова разрешите правку карт.");
            }
    }
    /// <summary>The owner's permit to change something in his running ECU: live corrections of the factory program, or the maps in the RAM with Full Online. See CarEcu.Arm.</summary>
    /// <param name="push">Full Online only, engine stopped: the maps of the project go into the RAM first where they differ.</param>
    public object CarArm(bool on, bool push)
    {
        lock (_gate)
        {
            var c = _car ?? throw new InvalidOperationException("Подключения к машине нет.");
            if (on && !c.Fast)
            {
                var w = c.Window; var cal = _fw.Cal(); if (w == null) throw new InvalidOperationException("Сначала дождитесь, пока прочитаются карты.");
                var other = Enumerable.Range(0, w.Length).Where(i => w[i] != cal[i]).ToArray();
                if (other.Length > 0 && !push) throw new InvalidOperationException($"В ЭБУ и в проекте разные карты, отличий {other.Length} байт. Откройте прошивку, которая стоит в чипе, или заглушите мотор и запишите карты проекта в ОЗУ.");
                if (other.Length > 0 && c.Last is not { Rpm: 0 }) throw new InvalidOperationException("Чтобы записать все карты, заглушите мотор и оставьте зажигание включённым.");
                c.Arm(true);
                try
                {
                    for (int i = 0; i < other.Length;) // runs of changed bytes, holes up to eight are taken along
                    {
                        int a = other[i], b = a; while (++i < other.Length && other[i] - b <= 8) b = other[i];
                        c.Write(_fw.Block.Start + a, w[a..(b + 1)], cal[a..(b + 1)]);
                    }
                    if (other.Length > 0) c.Arm(true); // from here on the maps of the project are what an edit is measured against
                }
                catch { c.Arm(false); throw; }
            }
            else c.Arm(on);
            _seq++; return State();
        }
    }

    /// <summary>MS40 with another air meter: the addition in the program, its factors, or null to take it out. The program of the ECU changes, not its calibration, so the bench is stopped first.</summary>
    public object Air40(double[]? factors)
    {
        lock (_gate)
        {
            if (!Ms40Air.Fits(_fw.Block)) throw new InvalidOperationException("Вставка для другого ДМРВ есть только у MS40.0 и MS40.1.");
            var e = Ms40Air.Edits(_fw, factors); if (e.Length > 0) Apply(e, () => _fw.Commit(e)); return Cal();
        }
    }

    /// <summary>The immobiliser in the file, off or on again. One step of the history.</summary>

    /// <summary>ECU first (compare, write, read back), then the project. A refused write changes nothing.</summary>
    private void Apply(Firmware.Edit[] edits, Action commit, string kind = "edit")
    {
        int done = 0;
        // outside the calibration only the addition for another air meter of MS40 is written; the bench took the program when it started
        if (edits.Any(e => e.Addr < _fw.Block.Start || e.Addr + e.After.Length > _fw.Block.End))
        {
            if (!edits.All(e => e.Addr >= _fw.Block.Start && e.Addr + e.After.Length <= _fw.Block.End || Ms40Air.Covers(_fw.Block, e.Addr, e.After.Length))) throw new InvalidOperationException("Адрес вне области калибровок.");
            if (_ecu != null) throw new InvalidOperationException("Остановите стенд: вставка для другого ДМРВ меняет программу ЭБУ, стенд возьмёт её при следующем пуске.");
        }
        if (LiveTrim.Lock(_fw.Block) is var locked && edits.Any(e => e.Addr <= locked && e.Addr + e.After.Length > locked)) Unlive(); // that byte differs in the ECU while the corrections are on
        if (_ecu != null)
            try { foreach (var e in edits) { _ecu.Write(e.Addr, e.Before, e.After); done++; } }
            catch { while (done-- > 0) _ecu.Write(edits[done].Addr, edits[done].After, edits[done].Before); throw; }
        else if (_car is { Armed: true, Fast: false } c)
            try { foreach (var e in edits) Sober(c, e); foreach (var e in edits) { c.Write(e.Addr, e.Before, e.After); done++; } }
            catch { while (done-- > 0) try { c.Write(edits[done].Addr, edits[done].After, edits[done].Before); } catch (IOException) { } throw; }
        commit(); LogCalibrationChanged(); _projects.Touch(_fw, kind); _seq++;
        if (_ecu != null && OpeningMap(_fw.Block) is { } om && om.Addr is var nine && edits.Any(e => e.Addr < nine + 8 && e.Addr + e.After.Length > nine)) FitOpening(_ecu);
        if (_fw.Block.Tunes && _projects.Tunes() is { Count: > 0 } l && TuneNotes.Follow(l, AutoTune.Key(_fw.Block, _fw.Cal()))) _projects.SaveTunes();
        if (_check != null && (_check.Undone || _tuneLog == null && _check.After != AutoTune.Key(_fw.Block, _fw.Cal()))) _check = null;
    }

    public object Write(int addr, byte[] expected, byte[] next)
    {
        lock (_gate) { var e = new[] { _fw.Prepare(addr, expected, next) }; if (!expected.AsSpan().SequenceEqual(next)) Apply(e, () => _fw.Commit(e)); return Cal(); }
    }
    public object Undo() { lock (_gate) { Apply(_fw.PeekUndo(), _fw.CommitUndo); return Cal(); } }
    public object Redo() { lock (_gate) { Apply(_fw.PeekRedo(), _fw.CommitRedo); return Cal(); } }

    public object Open(byte[] file, string name)
    {
        lock (_gate)
        {
            if (_ecu != null) throw new InvalidOperationException("Сначала остановите ЭБУ, затем откройте файл.");
            file = Block.ResolveCalibrationInput(file, Remembered);
            if (_car != null && Block.Detect(file).Block != _fw.Block) throw new InvalidOperationException("Это прошивка другого блока. Сначала отключитесь от машины.");
            if (_recording) throw new InvalidOperationException("Сначала остановите запись, затем откройте файл.");
            _fw.Load(file, name); if (_fw.Block.Part.Length > 0) Remember(_fw.Block.Id, file); _projects.Opened(_fw); _tune = null; if (!_fw.Block.Ms41 && _litres > 2.5) _litres = 0; _tuneLog = null; _auto = _check = null; _seq++;
            return Cal();
        }
    }
    /// <summary>The last full file of an MS41 program, kept beside the projects: files with the calibration alone are put into it.</summary>
    private string Whole(string id) => Path.Combine(_projects.Root, $"whole_{id}.bin");
    private byte[]? Remembered(Block k) { if (_fw.Block.Id == k.Id) return _fw.Original(); try { return File.ReadAllBytes(Whole(k.Id)) is var d && d.Length == k.Size ? d : null; } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; } }
    private void Remember(string id, byte[] file) { try { Directory.CreateDirectory(_projects.Root); if (!File.Exists(Whole(id)) || !File.ReadAllBytes(Whole(id)).AsSpan().SequenceEqual(file)) File.WriteAllBytes(Whole(id), file); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { } } // without it only the short files ask for the full one again
    /// <summary>The calibration alone, as MS41 Quickflash, MS4x Flasher and the like take it.</summary>
    public (byte[] Data, string Name) ExportPart()
    {
        Block k; lock (_gate) k = _fw.Block; if (k.Part.Length == 0) throw new InvalidOperationException("Настройки отдельным файлом бывают только у Siemens MS41, MS42 и MS43.");
        var (d, n) = Export(); d = k.PartOf(d); return (d, $"{n}_{d.Length / 1024}K.bin");
    }
    /// <summary>The project's baseline image (including standalone calibration-only files); never repairs checksums or changes history.</summary>
    public (byte[] Data, string Name) ExportOriginal()
    {
        lock (_gate)
        {
            string n = _fw.Name; if (n.EndsWith(".bin", StringComparison.OrdinalIgnoreCase)) n = n[..^4];
            return (_fw.Original(), string.Concat(n.Select(c => Path.GetInvalidFileNameChars().Contains(c) || "\\/:*?\"<>|".Contains(c) ? '_' : c)) + "_original.bin");
        }
    }

        public (byte[] Data, string Name) Export(int zeroCal = 0, bool mark = true)
    {
        lock (_gate)
        {
            var d = zeroCal > 0 ? _fw.ExportZeroCal(zeroCal) : _fw.Export();
            if (mark && _projects.Cur != null) _projects.Mark(_fw, "chip", zeroCal > 0 ? $"с Full Online, {zeroCal} бод" : "");
            string n = _projects.Cur?.Name ?? _fw.Name; if (n.EndsWith(".bin", StringComparison.OrdinalIgnoreCase)) n = n[..^4];
            return (d, string.Concat(n.Select(c => Path.GetInvalidFileNameChars().Contains(c) || "\\/:*?\"<>|".Contains(c) ? '_' : c)));
        }
    }

    // ---- projects
    private void Free(string what) { if (_ecu != null) throw new InvalidOperationException("Сначала выключите двигатель на стенде, затем " + what + "."); if (_car != null) throw new InvalidOperationException("Сначала отключитесь от машины, затем " + what + "."); }
    public object ProjectList() { lock (_gate) return _projects.View(); }
    public object History() { lock (_gate) return _projects.History(_fw.Block.Start); }
    public object PointCal(int n) { lock (_gate) return new { data = Convert.ToHexString(_projects.Cal(n)) }; }
    public object PointAdd(string text) { lock (_gate) { _projects.Mark(_fw, "note", ""); _projects.Note(_projects.Cur!.Points[^1].N, text); _seq++; return History(); } }
    public object PointNote(int n, string text) { lock (_gate) { _projects.Note(n, text); return History(); } }
    public object ProjectRename(string name) { lock (_gate) { _projects.Rename(_fw, name); _seq++; return Cal(); } }
    public object ProjectOpen(string id) { lock (_gate) { Free("откройте проект"); _projects.Open(id, _fw); _tune = null; _tuneLog = null; _auto = _check = null; _seq++; return Cal(); } }
    public object ProjectNew() { lock (_gate) { Free("начните новый проект"); _fw.Load(Firmware.Stock, "Сток 7951"); _projects.Forget(); _tune = null; _tuneLog = null; _auto = _check = null; _seq++; return Cal(); } }
    public object ProjectRemove(string id) { lock (_gate) { _projects.Remove(id); return _projects.View(); } }
    public object ProjectImport(byte[] file) { lock (_gate) { Free("откройте проект"); _projects.Unpack(file, _fw); _tune = null; _tuneLog = null; _auto = _check = null; _seq++; return Cal(); } }
    public (byte[] Data, string Name) ProjectPack() { lock (_gate) return _projects.Pack(_fw); }
    /// <summary>The calibration of a point back into the project, and into the running bench. One step for undo.</summary>
    public object Restore(int n)
    {
        lock (_gate)
        {
            byte[] to = _projects.Cal(n), now = _fw.Cal(); var e = new List<Firmware.Edit>(); int start = _fw.Block.Start;
            if (to.Length != now.Length) throw new InvalidOperationException("Точка не подходит к этой прошивке.");
            for (int i = 0; i < now.Length; i++)
            {
                if (now[i] == to[i]) continue;
                int j = i + 1, end = j; while (j < now.Length && j - i < 256 && j - end < 12) { if (now[j] != to[j]) end = j + 1; j++; }
                e.Add(Change(start + i, to[i..end])); i = end - 1;
            }
            if (e.Count > 0) { var a = e.ToArray(); Apply(a, () => _fw.Commit(a), "restore"); }
            return Cal();
        }
    }

    private void StartLog()
    {
        var cal = _fw.Cal(); string hash = LogTune.Hash(cal);
        _log.Clear(); _marks.Clear();
        _logOrigin = new LogOrigin(_fw.Block, cal, _run, _diagOwner, _car != null, _car is { Factory: true } or { Fast: true }, hash, hash, false);
        _recording = true;
    }
    private void LogCalibrationChanged()
    {
        if (!_recording || _logOrigin is not { } log) return;
        var cal = _fw.Cal();
        if (!log.Mixed && cal.AsSpan().SequenceEqual(log.Cal)) return;
        string hash = LogTune.Hash(cal);
        // A new map before the first sample is the actual baseline. Once
        // samples exist, even edit-and-undo is a mixed recording.
        _logOrigin = _log.Count == 0 ? log with { Cal = cal, StartHash = hash, EndHash = hash, Mixed = false }
                                     : log with { EndHash = hash, Mixed = true };
    }
    public void Record(bool on)
    {
        lock (_gate)
        {
            if (on) { if (_car == null) Ecu(); if (!_recording) StartLog(); }
            else StopLog();
            _seq++;
        }
    }
    /// <summary>The end of a recording: the log goes into the project by itself.</summary>
    private void StopLog() { if (!_recording) return; _recording = false; if (_log.Count > 3) _projects.SaveLog(_fw, Csv()); }
    public object Logs() { lock (_gate) return _projects.Logs(); }
    public byte[] SavedLog(string name) { lock (_gate) return _projects.Log(name); }
    public object Log() { lock (_gate) return _log.Select(f => new[] { f.T, f.Rpm, f.LoadMs, f.Wide < 25 ? f.Wide : double.NaN, f.Ign, f.Tps, f.Ect, f.Net, f.Vbat }.Select(x => double.IsFinite(x) ? x : (double?)null)).ToArray(); }
    public object Mark() { lock (_gate) { if (!_recording || _last == null) throw new InvalidOperationException("Метки ставятся во время записи."); _marks.Add(_last.T); _seq++; return State(); } }
    public string Csv()
    {
        lock (_gate)
        {
            var log = _logOrigin ?? throw new InvalidOperationException("Запись ещё не начиналась.");
            string source = log.Car ? log.Stock ? "CAR_FACTORY_KLINE" : "CAR_ZERO_CAL_KLINE" : "VIRTUAL_12MHZ";
            string cal = log.Mixed ? $"MIXED cal_start={log.StartHash} cal_end={log.EndHash}" : log.StartHash;
            // For a car the calibration is the project reference, not proof
            // of an exact byte-for-byte image read from the physical ECU.
            string head = $"source={source}_{log.Block.Id} cal={cal}{(log.Car ? " cal_basis=project owner=" + log.Owner : " run=" + log.Run)}\n";
            return Text(_log, _marks, head, log.Block, log.Cal, log.Car, log.Stock, log.Mixed);
        }
    }
    // Model_* is supplementary plant evidence, not vehicle telemetry. Keep the legacy AFR_model (Wide)
    // and all existing column positions; model-only values are blank for vehicle recordings.
    private string Text(List<Frame> log, List<double> marks, string head, Block block, byte[] cal, bool fromCar, bool stock = false, bool mixed = false)
    {
        {
            var b = new StringBuilder(head); b.Append("Time_s,RPM," + (block.Mass ? "Load_mg" : block.M17 != null ? "Load_raw" : "Load_ms") + ",AFR_model,Spark_deg,TPS_pct,Coolant_C,Torque_model_Nm,Battery_V,ECU_RPM,FuelWord,FuelCut,ECU_restarts,Air_kgh,MAF_adc,Lambda_V,Lambda_trim_pct,Mark,ECU_flags,Knock_deg,Knock_cyl,VANOS,Fuel_corr_pct,Fuel_net_us,ECU_mode,Air_temp_C,Idle_valve_pct,Speed_kmh,Loop_closed,Learnt_add_ms,Live_spark_deg,Live_fuel_pct,Gear,Tank_vent_pct,Model_AFR_instant,Model_Air_gs,Model_Pedal_pct,Model_Brake_Nm\n"); int mark = 0;
            foreach (var f in log)
            {
                int k = 0; while (mark < marks.Count && marks[mark] <= f.T) { mark++; k = mark; }
                b.Append(string.Join(',', new[] { f.T, f.Rpm, f.LoadMs, f.Wide, f.Ign, f.Tps, f.Ect, f.Net, f.Vbat, f.EcuRpm, f.FuelWord > 0 || !fromCar ? f.FuelWord : double.NaN, f.Cut ? 1 : 0, f.Resets, Math.Round(f.AirGs * 3.6, 1), f.Adc.Length > 0 && f.Adc[0] >= 0 ? f.Adc[0] : double.NaN, f.LambdaVolt, mixed ? double.NaN : Math.Round(TuneSet.LoopPercent(block, f, cal), 1), k > 0 ? k : double.NaN, TuneSet.Flags(block, f) is >= 0 and var fl ? fl : double.NaN,
                    f.Knock?.Max() ?? double.NaN, f.Knock is { } kn && kn.Max() > 0 && !(fromCar && stock) ? int.Parse(block.Proto!.Knock!.Names[Array.IndexOf(kn, kn.Max())], CultureInfo.InvariantCulture) : double.NaN, f.Vanos ?? double.NaN, Math.Round(f.Corr, 2), f.NetUs, !mixed && TuneSet.Mode(block, f, cal) is >= 0 and var md ? md : double.NaN,
                    Math.Round(f.Iat, 1), Math.Round(!fromCar && block.Full && f.Ram(0x465B) is >= 0 and var drive ? CarEcu.Valve31(drive) : f.IdleValve, 1), Math.Round(f.Speed, 1), f.Listens is { } li ? li ? 1 : 0 : double.NaN, Math.Round(TuneSet.PlusMs(block, f), 3), Math.Round(f.LiveSpark, 2), Math.Round(f.LiveFuel, 1), f.Gear > 0 ? f.Gear : double.NaN, Math.Round(f.Vent, 1),
                    fromCar ? double.NaN : f.Afr, fromCar ? double.NaN : f.AirGs, fromCar ? double.NaN : f.Pedal, fromCar ? double.NaN : f.Brake }
                    .Select(x => double.IsFinite(x) ? x.ToString("0.###", CultureInfo.InvariantCulture) : ""))).Append('\n');
            }
            return b.ToString();
        }
    }

    /// <summary>Ignition on for the workshop session. Full Online answers no KW71 until the next ignition cycle, so it is restarted on stock code.</summary>
    public object DiagStart()
    {
        double ect; int revision;
        lock (_gate)
        {
            NeedDiagnostics();
            if (_car != null) throw new InvalidOperationException("Диагностика машины пока не подключена.");
            ect = _last is { } f && double.IsFinite(f.Ect) ? f.Ect : 20;
            revision = _fw.Revision;
            if (_ecu is { Link: null }) return State();
        }
        StopVirtual();
        StartVirtual(ect, 0, crank: false, diagnosticRevision: revision);
        return State();
    }

    private void NeedDiagnosticOwner(string? owner)
    {
        // Existing non-UI clients may omit the optional token; the application
        // always supplies it, so a delayed operation cannot target a new source.
        if (owner != null && (owner.Length == 0 || owner != _diagOwner))
            throw new InvalidOperationException("Сеанс диагностики сменился. Повторите запрос.");
    }

    /// <summary>One DME31 job over the emulated K-line. The engine keeps running in ECU time while it answers.</summary>
    /// <param name="a">RAM or ROM address, ADC channel, or CO value.</param><param name="n">Bytes to read.</param>
    public object Job(int id, int? a = null, int? n = null, string? owner = null)
    {
        lock (_gate) NeedDiagnosticOwner(owner);
        if (id < 1 || id > Workshop.Last(_fw.Block)) throw new InvalidOperationException("Нет такой функции.");
        if (!_fw.Block.Diag) throw new InvalidOperationException($"Диагностика для {_fw.Block.Title} ещё не сделана.");
        if (_fw.Block.Ms41) return Job41(id, a, n, owner);
        bool frame = Workshop.Fits(_fw.Block); int last = _fw.Block.Siemens ? 3 : frame ? 7 : 14;
        string arg = "";
        if (id is 3 or 4)
        {
            int addr = a ?? (id == 3 ? frame ? _fw.Block.Siemens ? 0x9A : 0xD0 : 0xCD : frame ? _fw.Block.Siemens ? 0xFD63 : 0xFFBE : 0x8068), len = n ?? (id == 3 ? 2 : 4);
            // The 7951 adds 3E00 to every address above 00FF, so its external RAM 4000..5FFF is asked for as 0200..21FF.
            bool ok = frame ? id == 4 ? addr >= 0x2000 && addr + len <= 0x10000 : addr >= 0x18 && addr + len <= 0x2000 : id == 4 ? addr >= 0x2000 && addr + len <= 0x10000 && (addr < 0x4000 ? addr + len <= 0x4000 : addr >= 0x8000)
                : addr >= 0 && (addr + len <= 0x100 || addr >= 0x4000 && addr + len <= 0x6000);
            if (len is < 1 or > 24 || !ok) throw new InvalidOperationException(id == 3
                ? $"ОЗУ этого ЭБУ: {(frame ? "0018–1FFF" : "0000–00FF и 4000–5FFF")}. За один раз не больше 24 байт." : $"ПЗУ этого ЭБУ: {(frame ? "2000–FFFF" : "2000–3FFF и 8000–FFFF")}. За один раз не больше 24 байт.");
            (a, n) = (addr, len);
            arg = FormattableString.Invariant($" {(id == 3 && addr >= 0x4000 ? addr - 0x3E00 : addr):X4} {len}");
        }
        else if (id == 5) arg = a is null || a >= 0 && a <= last ? " " + (a ?? 0) : throw new InvalidOperationException($"Каналы АЦП: от 0 до {last}.");
        else if (id == 31) arg = a is >= 0 and <= 254 ? " " + a : throw new InvalidOperationException("Поправка CO: от 0 до 254, 128 = без поправки.");
        CarEcu? car; string carOwner; string? project;
        lock (_gate) { NeedDiagnosticOwner(owner); car = _car; carOwner = _diagOwner; project = _projects.Cur?.Id; }
        if (car != null)
        {
            if (id is 28 or 29 or 32) throw new InvalidOperationException("На машине программирование закрыто: обычный адаптер не даёт для него напряжения, а ячейки ПЗУ не стереть.");
            int addr = a ?? (id == 3 ? 0xCD : id == 4 ? 0x8068 : id == 31 ? 128 : 0); if (id == 3 && addr >= 0x4000) addr -= 0x3E00;
            string said = car.Job(id, addr, n ?? (id == 3 ? 2 : 4)); // the line thread takes the lock for every frame, so no lock here
            if (id == 7 && said.StartsWith("status=READ", StringComparison.Ordinal))
                lock (_gate) { if (_car == car && _diagOwner == carOwner && _projects.Cur?.Id == project) _projects.SaveFaults(_fw, said); }
            return new { id, status = said.Split(' ')[0][7..], raw = said, ident = car.Ident, owner = carOwner };
        }
        lock (_gate)
        {
            NeedDiagnosticOwner(owner);
            var e = Ecu();
            if (e.Link != null) throw new InvalidOperationException("Full Online сейчас в онлайне, и штатная диагностика молчит до выключения зажигания.");
            if (!_diagOpen && _last is { Rpm: > 1900 }) throw new InvalidOperationException("Штатная прошивка начинает диагностику только ниже 2000 об/мин. Отпустите педаль.");
            if (id == 33 && !_diagOpen) return new { id, status = "OK", raw = "status=OK reply=NOT_OPEN", ident = _ident, owner = _diagOwner };
            if (!_diagOpen || id == 1)
            {
                bool live = _trim != null; if (live) { Unlive(); e.Run(50); } // one line for both; the ECU listens for a slow address again only some time after the stop byte
                if (_diagOpen) { e.Command(frame ? "KW71_RAW 06" : "KW71_JOB 33"); e.Run(25); } // the ECU hears a new wake-up only after it has hung up
                string open = e.Command("KW71_OPEN"); for (int k = 0; live && k < 4 && !open.Contains("status=OK", StringComparison.Ordinal); k++) { e.Run(50); open = e.Command("KW71_OPEN"); }
                _diagOpen = open.Contains("status=OK", StringComparison.Ordinal);
                if (!_diagOpen) { _ident = Array.Empty<string>(); return new { id, status = "UNAVAILABLE", raw = open, ident = _ident, owner = _diagOwner }; }
                _ident = Ident(open);
                if (id == 1) return new { id, status = "OK", raw = open, ident = _ident, owner = _diagOwner };
            }
            string raw = frame ? Framed(e, id, a ?? (id == 31 ? 128 : 0), n ?? 0) : e.Command("KW71_JOB " + id.ToString("D2", CultureInfo.InvariantCulture) + arg);
            if (id == 33) _diagOpen = false;
            string status = raw.Split(' ').FirstOrDefault(x => x.StartsWith("status=", StringComparison.Ordinal))?[7..] ?? "UNKNOWN";
            if (status == "UNAVAILABLE") { _diagOpen = false; _ident = Array.Empty<string>(); } // silence is not "no faults"
            return new { id, status, raw, ident = _ident, owner = _diagOwner };
        }
    }
    /// <summary>MS41: another protocol, DS2, and nothing to open or to close: every question stands alone. The program lets a tester in below 2000 rpm.</summary>
    private object Job41(int id, int? a, int? n, string? owner)
    {
        int addr = a ?? (id == 3 ? 0xDA2A : id == 4 ? 0x5F28 : 0), len = n ?? (id == 3 ? 2 : 4);
        if (id is 3 or 4 && (len is < 1 or > 24 || (id == 3 ? addr < 0xD800 || addr + len > 0xF800 : addr < 0 || addr + len > 0x40000 || addr + len > 0xD000 && addr < 0x10000)))
            throw new InvalidOperationException(id == 3 ? "ОЗУ этого ЭБУ: D800–F7FF. За один раз не больше 24 байт." : "Память программы этого ЭБУ: 00000–0CFFF и 10000–3FFFF. За один раз не больше 24 байт.");
        if (id == 5 && addr is < 0 or > 27) throw new InvalidOperationException("Входы: от 0 до 7 и от 23 до 27.");
        lock (_gate)
        {
            NeedDiagnosticOwner(owner);
            if (_car != null) throw new InvalidOperationException("Связи с MS41 на машине в программе пока нет, диагностика работает на стенде.");
            var e = Ecu(); if (!_diagOpen && _last is { Rpm: > 1900 }) throw new InvalidOperationException("Программа MS41 начинает диагностику только ниже 2000 об/мин. Отпустите педаль.");
            string raw = Workshop41.Run(_fw.Block, id, addr, len, body => e.Ds2(body)); string status = raw.Split(' ')[0][7..];
            if (id is 1 or 6 && status == "OK") _ident = Workshop41.Names(raw[(raw.IndexOf("raw=", StringComparison.Ordinal) + 4)..]);
            _diagOpen = status != "UNAVAILABLE" && id != 33;
            if (status == "UNAVAILABLE") _ident = Array.Empty<string>();
            return new { id, status, raw, ident = _ident, owner = _diagOwner };
        }
    }
    /// <summary>The blocks of 413, the M3 and the V8: the bench only carries the bytes, what they mean is told by Workshop, the same for a car.</summary>
    private string Framed(VirtualEcu e, int id, int a, int n)
    {
        if (id == 33) { e.Command("KW71_RAW 06"); return "status=OK"; }
        try
        {
            return Workshop.Run(_fw.Block, id, a, n, body =>
            {
                string r = e.Command("KW71_RAW " + Convert.ToHexString(body)); int i = r.IndexOf("raw=", StringComparison.Ordinal);
                return i > 0 ? Convert.FromHexString(r[(i + 4)..]) : throw new IOException(r);
            });
        }
        catch (IOException x) { return x.Message; }
    }
    private string[] _ident = Array.Empty<string>();
    /// <summary>The wake-up answer: blocks F6 with ASCII written backwards (Bosch part, Bosch software, BMW part, change index).</summary>
    private static string[] Ident(string open)
    {
        string hex = open.Split(' ').FirstOrDefault(x => x.StartsWith("ident=", StringComparison.Ordinal))?[6..] ?? "";
        return Workshop.Names(hex.Split(',', StringSplitOptions.RemoveEmptyEntries).Select(x => Convert.FromHexString(x)[1..]));
    }

    public void Dispose() { StopVirtual(); CarStop(); lock (_gate) _projects.Dispose(); }
}
