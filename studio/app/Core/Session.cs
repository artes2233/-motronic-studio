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

    public object State()
    {
        lock (_gate)
            return new
            {
                seq = _seq, source = _ecu?.Kind ?? "none", paused = _paused, error = _error, frame = _last,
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
        lock (_gate) { _ecu?.Dispose(); _ecu = null; _thread = null; _last = null; _recording = false; _seq++; }
    }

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
                        _last = _ecu.Run(SlotsPerFrame);
                        _seq++;
                        if (_recording) { _log.Add(_last); if (_log.Count >= MaxLog) _recording = false; }
                    }
                }
            }
            catch (Exception e)
            {
                lock (_gate) { _error = e.Message; _ecu?.Dispose(); _ecu = null; _last = null; _recording = false; _seq++; }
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
                case "pedal": e.Command("SET_PEDAL " + v); break;
                case "load": e.Command("SET_LOAD " + v); break;
                case "start": e.Command("START_ENGINE"); break;
                case "kill": e.Command("STOP_ENGINE"); break;
                case "pause": _paused = value != 0; _seq++; break;
                default: throw new InvalidOperationException("Неизвестная команда.");
            }
        }
    }

    /// <summary>ECU first (compare, write, read back), then the project. A refused write changes nothing.</summary>
    private void Apply(Firmware.Edit e, Action commit) { _ecu?.Write(e.Addr, e.Before, e.After); commit(); _seq++; }

    public object Write(int addr, byte[] expected, byte[] next)
    {
        lock (_gate) { var e = _fw.Prepare(addr, expected, next); if (!expected.AsSpan().SequenceEqual(next)) Apply(e, () => _fw.Commit(e)); return Cal(); }
    }
    public object Undo() { lock (_gate) { Apply(_fw.PeekUndo(), _fw.CommitUndo); return Cal(); } }
    public object Redo() { lock (_gate) { Apply(_fw.PeekRedo(), _fw.CommitRedo); return Cal(); } }

    public object Open(byte[] file, string name)
    {
        lock (_gate)
        {
            if (_ecu != null) throw new InvalidOperationException("Сначала остановите ЭБУ, затем откройте файл.");
            _fw.Load(file, name); _seq++;
            return Cal();
        }
    }
    public (byte[] Data, string Name) Export() { lock (_gate) return (_fw.Export(), Path.GetFileNameWithoutExtension(_fw.Name)); }

    public void Record(bool on) { lock (_gate) { if (on) { Ecu(); _log.Clear(); } _recording = on; _seq++; } }
    public object Log() { lock (_gate) return _log.Select(f => new[] { f.T, f.Rpm, f.LoadMs, f.Afr, f.Ign, f.Tps, f.Ect, f.Nm, f.Vbat }.Select(x => double.IsFinite(x) ? x : (double?)null)).ToArray(); }
    public string Csv()
    {
        lock (_gate)
        {
            var b = new StringBuilder("source=VIRTUAL_7951_12MHZ\nTime_s,RPM,Load_ms,AFR_model,Spark_deg,TPS_pct,Coolant_C,Torque_model_Nm,Battery_V,ECU_RPM,FuelWord,FuelCut,ECU_restarts\n");
            foreach (var f in _log)
                b.Append(string.Join(',', new[] { f.T, f.Rpm, f.LoadMs, f.Afr, f.Ign, f.Tps, f.Ect, f.Nm, f.Vbat, f.EcuRpm, f.FuelWord, f.Cut ? 1 : 0, f.Resets }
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
