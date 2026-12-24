using System.Diagnostics;
using System.Globalization;
using System.Text;

namespace MotronicApp;

/// <summary>The only owner of the ECU, the firmware image and the log. Every screen reads this one session.</summary>
public sealed class Session : IDisposable
{
    public const int SlotMs = 40, SlotsPerFrame = 2, MaxLog = 45000; // one hour at 12.5 Hz
    private readonly object _gate = new();
    private readonly Firmware _fw = new();
    private readonly List<Frame> _log = new();
    private VirtualEcu? _ecu;
    private Thread? _thread;
    private volatile bool _stop;
    private Frame? _last;
    private bool _recording, _paused, _diagOpen;
    private string _error = "";
    private long _seq;
    // Bench hardware survives engine stop: it is what is "bolted on".
    private static readonly string[] Parts = { "maf", "tps", "ect", "iat", "lambda", "cam", "crank", "injector" };
    private readonly HashSet<string> _broken = new();
    private double _injectors = 1, _maf = 1;
    private Drive? _drive;
    private AutoTune? _tune;
    private static readonly (int Addr, int Len) Injectors = (0x6A16, 2), MafCurve = (0x6BFC, 512);
    private Firmware.Edit[] _tuneScale = Array.Empty<Firmware.Edit>(); // values at the start of AutoTune

    public object State()
    {
        lock (_gate)
            return new
            {
                seq = _seq, source = _ecu?.Kind ?? "none", paused = _paused, error = _error, frame = _last,
                bench = new { injectors = _injectors, maf = _maf, broken = _broken, drive = _drive == null ? null : new { progress = _drive.Progress, rpm = _drive.Point.Rpm, pedal = _drive.Point.Pedal } },
                tuning = _tune?.On ?? false,
                recording = _recording, logCount = _log.Count,
                file = new { name = _fw.Name, revision = _fw.Revision, undo = _fw.CanUndo, redo = _fw.CanRedo, codeIsStock = _fw.CodeIsStock }
            };
    }

    public object Cal()
    {
        lock (_gate)
            return new
            {
                start = Firmware.CalStart, revision = _fw.Revision, name = _fw.Name,
                data = Convert.ToHexString(_fw.Cal()), original = Convert.ToHexString(_fw.OriginalCal()), stock = Convert.ToHexString(Firmware.StockCal())
            };
    }

    public void StartVirtual(double coolant)
    {
        lock (_gate)
        {
            if (_ecu != null) throw new InvalidOperationException("ЭБУ уже подключён.");
            _error = ""; _last = null; _paused = false; _diagOpen = false;
            var ecu = new VirtualEcu(_fw.Export());
            try
            {
                ecu.Command(FormattableString.Invariant($"SET_COOLANT {Math.Clamp(coolant, -30, 110):F1}"));
                Fit(ecu);
                foreach (var x in _broken) ecu.Command($"SET_FAULT {x} 1");
                ecu.Run(10); // power up before cranking
                ecu.Command("START_ENGINE");
            }
            catch { ecu.Dispose(); throw; }
            _ecu = ecu; _stop = false;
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
    private void Idle() { _recording = false; _drive = null; if (_tune is { On: true }) { _tune.On = false; _tune.Status = "Двигатель выключен, настройка остановлена"; } }
    private void Fit(VirtualEcu e) => e.Command(FormattableString.Invariant($"SET_HARDWARE {_injectors:F3} {_maf:F3}"));

    private void Pump()
    {
        var clock = Stopwatch.StartNew();
        double due = 0;
        while (!_stop)
        {
            try
            {
                lock (_gate)
                {
                    if (_ecu == null) return;
                    if (!_paused)
                    {
                        if (_drive != null) Steer(_ecu);
                        _last = _ecu.Run(SlotsPerFrame);
                        if (_tune is { On: true }) Tune(_last);
                        _seq++;
                        if (_recording) { _log.Add(_last); if (_log.Count >= MaxLog) _recording = false; }
                    }
                }
            }
            catch (Exception e)
            {
                lock (_gate) { _error = e.Message; _ecu?.Dispose(); _ecu = null; _last = null; Idle(); _seq++; }
                return;
            }
            due += SlotMs * SlotsPerFrame;
            double wait = due - clock.Elapsed.TotalMilliseconds;
            if (wait < -500) { due = clock.Elapsed.TotalMilliseconds; wait = 1; } // slow PC: run late, never skip model time
            Thread.Sleep(Math.Max(1, (int)wait));
        }
    }

    private VirtualEcu Ecu() => _ecu ?? throw new InvalidOperationException("Сначала запустите виртуальный ЭБУ.");

    public void Control(string what, double value)
    {
        lock (_gate)
        {
            var e = Ecu();
            string v = value.ToString("F1", CultureInfo.InvariantCulture);
            switch (what)
            {
                case "pedal": _drive = null; e.Command("SET_PEDAL " + v); break;
                case "load": _drive = null; e.Command("SET_LOAD " + v); break;
                case "drive": if (value != 0) _drive = new Drive(); else { _drive = null; e.Command("SET_PEDAL 0"); e.Command("SET_LOAD 0"); } _seq++; break;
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

    private void Steer(VirtualEcu e)
    {
        var (pedal, brake) = _drive!.Next(_last);
        e.Command(FormattableString.Invariant($"SET_PEDAL {pedal:F1}"));
        e.Command(FormattableString.Invariant($"SET_LOAD {brake:F1}"));
        if (_drive.Done) _drive = null;
    }

    // ---- AutoTune
    private byte[] Region() => _fw.Read(AutoTune.Start, AutoTune.Length);
    private void Tune(Frame f)
    {
        var next = _tune!.Feed(f, Region(), !_broken.Contains("lambda"));
        if (next == null) return;
        var e = new[] { _fw.Prepare(AutoTune.Start, Region(), next) };
        try { Apply(e, () => _fw.Commit(e, _tune)); }
        catch (IOException x) { _tune.On = false; _tune.Status = "Запись не подтверждена, настройка остановлена: " + x.Message; }
    }
    public object TuneState() { lock (_gate) return _tune == null ? new { on = false } : _tune.View(Region(), _tuneScale.Any(Moved)); }
    public object TuneStart(AutoTune.Options o) { lock (_gate) { Ecu(); _tune = new AutoTune(Region(), o); _tuneScale = new[] { Injectors, MafCurve }.Select(x => new Firmware.Edit(x.Addr, Array.Empty<byte>(), _fw.Read(x.Addr, x.Len))).ToArray(); _seq++; return TuneState(); } }
    public object TuneStop() { lock (_gate) { if (_tune != null) { _tune.On = false; _tune.Status = "Остановлено"; } _seq++; return TuneState(); } }
    private bool Moved(Firmware.Edit was) => !_fw.Read(was.Addr, was.After.Length).AsSpan().SequenceEqual(was.After);
    private AutoTune Tuned() => _tune ?? throw new InvalidOperationException("Сначала запустите автонастройку.");
    public object TuneApply()
    {
        lock (_gate)
        {
            var now = Region(); var next = Tuned().Proposal(now, false);
            if (next.AsSpan().SequenceEqual(now)) throw new InvalidOperationException("Пока нечего применять.");
            var e = new[] { _fw.Prepare(AutoTune.Start, now, next) };
            Apply(e, () => _fw.Commit(e));
            return Cal();
        }
    }
    public object TuneRevert()
    {
        lock (_gate)
        {
            var e = _tuneScale.Append(new Firmware.Edit(AutoTune.Start, Array.Empty<byte>(), Tuned().Base)).Where(Moved)
                .Select(x => _fw.Prepare(x.Addr, _fw.Read(x.Addr, x.After.Length), x.After)).ToArray();
            if (e.Length > 0) Apply(e, () => _fw.Commit(e));
            _tune!.On = false; _tune.Status = "Карты возвращены как было"; _tune.Forget();
            return Cal();
        }
    }
    /// <summary>Move an equal error of all cells into the injector constant or the MAF curve; the tables return to the start.</summary>
    public object TuneCommon(string where)
    {
        lock (_gate)
        {
            var t = Tuned(); var now = Region();
            double k = t.Common()?.Factor ?? throw new InvalidOperationException("Общей ошибки сейчас не видно.");
            var (addr, len) = where switch { "injectors" => Injectors, "maf" => MafCurve, _ => throw new InvalidOperationException("Неизвестная цель.") };
            byte[] a = _fw.Read(addr, len), b = new byte[len];
            for (int i = 0; i < len; i += 2)
            {
                int v = (int)Math.Clamp(Math.Round((a[i] | a[i + 1] << 8) * k), 0, 65535);
                b[i] = (byte)v; b[i + 1] = (byte)(v >> 8);
            }
            var e = new List<Firmware.Edit> { _fw.Prepare(addr, a, b) };
            if (!now.AsSpan().SequenceEqual(t.Base)) e.Add(_fw.Prepare(AutoTune.Start, now, t.Base));
            var all = e.ToArray();
            Apply(all, () => _fw.Commit(all));
            t.Forget();
            return Cal();
        }
    }

    /// <summary>ECU first (compare, write, read back), then the project. A refused write changes nothing.</summary>
    private void Apply(Firmware.Edit[] edits, Action commit)
    {
        int done = 0;
        if (_ecu != null)
            try { foreach (var e in edits) { _ecu.Write(e.Addr, e.Before, e.After); done++; } }
            catch { while (done-- > 0) _ecu.Write(edits[done].Addr, edits[done].After, edits[done].Before); throw; }
        commit(); _seq++;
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
            _fw.Load(file, name); _tune = null; _seq++;
            return Cal();
        }
    }
    public (byte[] Data, string Name) Export() { lock (_gate) return (_fw.Export(), Path.GetFileNameWithoutExtension(_fw.Name)); }

    public void Record(bool on) { lock (_gate) { if (on) { Ecu(); _log.Clear(); } _recording = on; _seq++; } }
    public object Log() { lock (_gate) return _log.Select(f => new[] { f.T, f.Rpm, f.LoadMs, f.Wide < 25 ? f.Wide : double.NaN, f.Ign, f.Tps, f.Ect, f.Net, f.Vbat }.Select(x => double.IsFinite(x) ? x : (double?)null)).ToArray(); }
    public string Csv()
    {
        lock (_gate)
        {
            var b = new StringBuilder("source=VIRTUAL_7951_12MHZ\nTime_s,RPM,Load_ms,AFR_model,Spark_deg,TPS_pct,Coolant_C,Torque_model_Nm,Battery_V,ECU_RPM,FuelWord,FuelCut,ECU_restarts\n");
            foreach (var f in _log)
                b.Append(string.Join(',', new[] { f.T, f.Rpm, f.LoadMs, f.Wide, f.Ign, f.Tps, f.Ect, f.Net, f.Vbat, f.EcuRpm, f.FuelWord, f.Cut ? 1 : 0, f.Resets }
                    .Select(x => double.IsFinite(x) ? x.ToString("0.###", CultureInfo.InvariantCulture) : ""))).Append('\n');
            return b.ToString();
        }
    }

    /// <summary>One DME31 job over the emulated K-line. The engine keeps running in ECU time while it answers.</summary>
    public object Job(int id)
    {
        if (id < 1 || id > 34) throw new InvalidOperationException("Нет такой функции.");
        lock (_gate)
        {
            var e = Ecu();
            if (_last is { Rpm: > 1900 }) throw new InvalidOperationException("Штатная прошивка начинает диагностику только ниже 2000 об/мин. Отпустите педаль.");
            if (!_diagOpen || id == 1)
            {
                string open = e.Command("KW71_OPEN");
                _diagOpen = open.Contains("status=OK", StringComparison.Ordinal);
                if (!_diagOpen) return new { id, status = "UNAVAILABLE", raw = open };
            }
            string raw = e.Command("KW71_JOB " + id.ToString("D2", CultureInfo.InvariantCulture));
            if (id == 33) _diagOpen = false;
            string status = raw.Split(' ').FirstOrDefault(x => x.StartsWith("status=", StringComparison.Ordinal))?[7..] ?? "UNKNOWN";
            if (status == "UNAVAILABLE") _diagOpen = false; // reopen next time; silence is not "no faults"
            return new { id, status, raw };
        }
    }

    public void Dispose() => StopVirtual();
}
