using System.Diagnostics;
using System.Globalization;
using System.Text;

namespace MotronicApp;

/// <summary>
/// A real ECU on a K-Line adapter, with Full Online or with its factory program (baud 0, or 187500 for its fast mode). READ ONLY: the wire refuses everything except the
/// online request A5 and the questions of the four protocols (R; ID, READ and telemetry; RAM, ROM, ADC of the factory diagnostics; the list of cells of the fast mode), so no
/// edit can reach the ECU from here. Owns the port and its own thread.
/// </summary>
public sealed class CarEcu : IDisposable
{
    public const string Kind = "car";
    private readonly object _gate = new();
    private readonly IWire _wire;
    private readonly ILiveLink _link;
    private readonly Thread _thread;
    private readonly Stopwatch _clock = Stopwatch.StartNew();
    private readonly Action<Frame> _onFrame;
    private readonly Block _block;
    private readonly StockLink? _stock;
    private readonly FastLink? _fast;
    private readonly ZeroCalLink? _zero;
    private byte _permit; private int _orders; // used by the K-Line thread only
    private readonly System.Collections.Concurrent.ConcurrentQueue<(int Id, int A, int N, TaskCompletionSource<string> Done)> _jobs = new();
    private double _cleanFrom, _faultsRead = double.NegativeInfinity, _clicked = double.NegativeInfinity; private int _cleanFrames;
    private readonly string _trustFile; private bool _trusted; private double _testUntil; // a valve or the heater is being switched by the ECU, up to this moment
    /// <summary>A minute of reading without a single lost answer, with this very ECU. Until then nothing but questions leaves the program.</summary>
    public const double CleanSeconds = 60, TestSeconds = 60;
    private volatile bool _stop, _wantCal;
    private string _stage = "enter", _text = "Включаю онлайн…", _error = "";
    private double _progress, _readSeconds, _onlineAt, _longestGap, _lastFrame;
    private byte[]? _window;
    private int _frames, _rpmMin = int.MaxValue, _rpmMax, _breaks;
    private long _heard, _sent;
    private Frame? _last;
    public string Port { get; }
    public bool Factory => _stock != null;
    /// <summary>Frames in a row from Full Online: up to a hundred a second as well.</summary>
    public bool Streams => _zero != null;
    /// <summary>A hundred frames a second.</summary>
    public bool Fast => _fast != null;
    public string[] Ident => _stock?.Ident ?? _fast?.Ident ?? Array.Empty<string>();
    public int Baud { get; }

    public CarEcu(string port, Block block, int baud, Action<Frame> onFrame, string trustFile, bool knock = false, string? hold = null, double final = Gears.Final)
    {
        _trustFile = trustFile;
        bool stock = baud == 0, fast = baud == FastLink.LineBaud;
        if (fast ? !FastLink.Fits(block) : stock ? !block.StockCar : !block.CarBauds.Contains(baud)) throw new InvalidOperationException(stock ? "Заводскую диагностику этого блока программа ещё не читает." : "Скорость K-Line для этого блока: " + string.Join(", ", block.CarBauds) + ".");
        Port = port; Baud = stock ? StockLink.BaudOf(block) : baud; _onFrame = onFrame; _block = block;
        _wire = ComPort.Open(port, Baud, stock || fast);
        _link = fast ? _fast = new FastLink(_wire, block, ApproveFast, () => _stop, knock, hold, final) : stock ? _stock = new StockLink(_wire, block, Approve, () => _stop) : block.Proto == null ? _zero = new ZeroCalLink(block, baud, Send) { Stream = true } : new FrameLink(block, baud, Send);
        _thread = new Thread(Work) { IsBackground = true, Name = "K-Line" };
        _thread.Start();
    }

    /// <summary>
    /// Every block of the factory diagnostics passes here before its first byte. Questions always pass. Erase faults (05), actuator test (04) and CO until
    /// ignition off (22) need a permit, given for one block at a time after a clean reading run and the owner's click. Burning (0B, 23) never passes.
    /// </summary>
    private void Approve(byte[] f)
    {
        bool allowed = f.Length >= 4 && f[0] == f.Length - 1 && f[^1] == 3 && (f[2] is 1 or 3 && f.Length == 7 || f[2] == 8 && f.Length == 5 || f[2] == 0x21 && f.Length == 5 && f[3] == 1 || f[2] is 6 or 7 or 9 or 0x12 && f.Length == 4);
        if (!allowed && _permit != 0 && f.Length >= 4 && f[2] == _permit && f[^1] == 3 && f.Length == f[0] + 1) { allowed = true; _permit = 0; _orders++; }
        if (!allowed) throw new InvalidOperationException("Запись в ЭБУ машины выключена.");
        _sent += f.Length;
    }
    /// <summary>The same for the fast mode: the stop byte, the question "send these cells" and the live corrections. Its other commands write to the ECU and never pass.</summary>
    private void ApproveFast(byte[] f)
    {
        // The live corrections: only this one command, only inside the limits, and only after the owner's click. Taking them back is always allowed.
        bool trim = f.Length == 18 && f[0] == 17 && f[1] == 0 && f[2] == 2 && f[3] == 0x53 && f[4] == 10 && f[5] == 0 && f[6] == 1 && f[17] == 3 && _block.Full && LiveTrim.Safe(f.AsSpan(7, 10)) && (_armed || f.AsSpan(7, 10).SequenceEqual(LiveTrim.Neutral(_block)));
        if (!(trim || f.Length == 1 && f[0] == 0 || f.Length == 7 && f[0] == 6 && f[1] == 0 && f[2] == 1 && f[6] == 3 && (f[3] & 15) is > 0 and var n && (f[3] >> 4) + n <= 8)) throw new InvalidOperationException("Запись в ЭБУ машины выключена.");
        _sent += f.Length;
    }
    /// <summary>The only way out to the adapter for Full Online.</summary>
    private void Send(byte[] f)
    {
        bool allowed = f.Length == 1 && f[0] == 0xA5 || f.Length == 5 && f[0] == (byte)'R'
            // "Send n frames" of R3 and later. In older versions the same letters clear the fault memory, so it leaves only after the ECU has named its version.
            || f.Length == 4 && f[0] == (byte)'C' && f[1] == 3 && f[2] > 0 && f[3] == (byte)(f[0] ^ f[1] ^ f[2]) && _zero is { Online: true }
            // A block of the maps: into their copy in the RAM alone, the chip cannot be written at all. After the owner's click.
            || _armed && _zero is { Online: true } && f.Length >= 6 && f[0] == (byte)'B' && f[3] > 0 && f.Length == f[3] + 5 && (f[1] | f[2] << 8) is var at && at >= ZeroCalLink.Window && at + f[3] <= _block.RamEnd
            || f.Length >= 5 && f[0] == 0x3C && f.Length == f[1] + 4 && f[2] is 1 or 2 or 6;
        if (!allowed) throw new InvalidOperationException("Запись в ЭБУ машины выключена.");
        _sent += f.Length;
        if (!_link.SlowBytes) { _wire.Send(f); return; }
        foreach (var b in f) // R3 at 14400 needs a pause between bytes
        {
            long t = Stopwatch.GetTimestamp(); _wire.Send(new[] { b });
            while ((Stopwatch.GetTimestamp() - t) * 1000.0 / Stopwatch.Frequency < 4.7) Thread.SpinWait(200); // 0.7 ms for the byte itself, 4 ms of silence
        }
    }
    // ---- the permit to change something in the running ECU of the car
    private volatile bool _armed; private int _lostAt;
    public bool Armed => _armed;
    /// <summary>The corrections in the ECU now, null when this link has none.</summary>
    public byte[]? Trims => _armed && _fast != null ? _fast.Trims : null;
    /// <summary>The owner's click. It holds for this connection: after a break of the line it has to be given again. First comes a minute of reading without a break, once for every ECU.</summary>
    public void Arm(bool on)
    {
        if (!on) { if (_fast != null && _armed) _fast.Want(LiveTrim.Neutral(_block)); _armed = false; Say("live", Calm, 1); return; }
        lock (_gate) if (_stage != "live") throw new InvalidOperationException("Подождите, пока связь установится.");
        if (_fast == null && _zero == null || !_block.Full) throw new InvalidOperationException("Менять что-то на ходу в машине можно у 405, 403 и 400: поправки в режиме «заводская, 100 раз в секунду» или карты с Full Online.");
        if (_fast is { Unlocked: false }) throw new InvalidOperationException("В картах чипа закрыт замок живых поправок. Откройте его в проекте, сохраните файл и прошейте чип.");
        if (!_trusted) throw new InvalidOperationException($"Сначала прогон только на чтение: {CleanSeconds:0} секунд без обрыва. Осталось {Math.Max(1, CleanSeconds - (_clock.Elapsed.TotalSeconds - _cleanFrom)):0} с.");
        lock (_gate) _permitted = (byte[]?)_window?.Clone(); _armed = true; Say("live", Calm, 1);
    }
    private byte[]? _permitted;
    /// <summary>The maps as they stood when the owner gave his permit.</summary>
    public byte[]? Permitted { get { lock (_gate) return _permitted; } }
    private string Calm => _fast != null ? _armed ? "На связи, быстрый режим, поправки разрешены" : "На связи, быстрый режим, только чтение" : _armed ? "На связи, правка карт в ОЗУ разрешена" : "На связи, только чтение";
    private void Begin() { _armed = false; _cleanFrom = _clock.Elapsed.TotalSeconds; _cleanFrames = 0; _lostAt = _link.Lost; _trusted = Known(); }
    /// <summary>Counts the clean minute. In the fast mode a question under a frame is asked again, that is its nature: only many of them, or a break, are a bad line.</summary>
    private void Watch(double now)
    {
        if (_trusted) return; if (_link.Lost - _lostAt > (_fast != null ? 25 : 0)) { _cleanFrom = now; _cleanFrames = 0; _lostAt = _link.Lost; return; }
        if (++_cleanFrames >= 30 && now - _cleanFrom >= CleanSeconds) Trust();
    }
    public void Correct(byte[] v)
    {
        if (_fast == null || !_armed) throw new InvalidOperationException("Сначала разрешите поправки на машине.");
        if (!LiveTrim.Safe(v)) throw new InvalidOperationException("Для машины это слишком много: угол от 15° позже до 3° раньше, топливо от −5 до +25 %, холостой ход ±200 об/мин, один цилиндр до 6° позже.");
        _fast.Want(v);
    }
    private readonly System.Collections.Concurrent.ConcurrentQueue<(int Addr, byte[] Was, byte[] Next, TaskCompletionSource<bool> Done)> _edits = new();
    /// <summary>A write is under way and its caller holds the lock of the session: frames are dropped meanwhile instead of waiting for him.</summary>
    public volatile bool Busy;
    /// <summary>One change of the maps in the RAM of a Full Online ECU: compared, written, read back by the line thread. The caller waits.</summary>
    public void Write(int addr, byte[] was, byte[] next)
    {
        if (_zero == null || !_armed) throw new IOException("Правка карт в машине не разрешена.");
        var done = new TaskCompletionSource<bool>(TaskCreationOptions.RunContinuationsAsynchronously); Busy = true;
        try
        {
            _edits.Enqueue((addr, was, next, done)); if (!done.Task.Wait(90_000)) throw new IOException("ЭБУ не ответил на запись.");
        }
        catch (AggregateException e) when (e.InnerException is { } x) { throw x is IOException ? x : new IOException(x.Message); }
        finally { Busy = false; }
    }
    private void Edits(ZeroCalLink z)
    {
        while (_edits.TryDequeue(out var e))
            try
            {
                z.Write(e.Addr - Firmware.CalStart + ZeroCalLink.Window, e.Was, e.Next, Wait);
                lock (_gate) if (_window != null) e.Next.CopyTo(_window, e.Addr - _block.Start); e.Done.TrySetResult(true);
            }
            catch (OperationCanceledException) { e.Done.TrySetException(new IOException("Связь закрыта.")); throw; }
            catch (Exception x) { e.Done.TrySetException(x); }
    }
    private (double, byte[]) Wait() { if (_stop) throw new OperationCanceledException(); Thread.Sleep(Baud > 14400 ? 5 : 20); return Take(); }
    private (double, byte[]) Step() { if (_stop) throw new OperationCanceledException(); Thread.Sleep(36 + Random.Shared.Next(9)); return Take(); } // Enter counts in 40 ms steps
    private (double, byte[]) Take() { var d = _wire.Take(); _heard += d.Length; return (_clock.Elapsed.TotalSeconds, d); }
    private void Say(string stage, string text, double progress = 0) { lock (_gate) { _stage = stage; _text = text; _progress = progress; } }

    private void Work()
    {
        try
        {
            if (_stock != null) { Diagnose(_stock); return; }
            if (_fast != null) { Stream(_fast); return; }
            Enter("Включаю онлайн. Зажигание должно быть включено.");
            _onlineAt = _clock.Elapsed.TotalSeconds;
            var w = _link.ReadCal(Wait, x => Say("read", "Читаю карты из ЭБУ", x));
            lock (_gate) { _window = w; _readSeconds = _clock.Elapsed.TotalSeconds - _onlineAt; }
            Begin(); Say("live", Calm, 1);
            _lastFrame = _clock.Elapsed.TotalSeconds; int seen = _link.Updates;
            while (!_stop)
            {
                Thread.Sleep(4);
                var (now, got) = Take();
                _link.Tick(now, got);
                if (_zero != null)
                {
                    if (_link.Updates != seen) Watch(now); if (!_edits.IsEmpty) { Edits(_zero); _lastFrame = _clock.Elapsed.TotalSeconds; }
                    seen = _link.Updates;
                    while (_zero.Points.TryDequeue(out var p)) Show(Decode(p));
                }
                if (_link.Updates != seen)
                {
                    seen = _link.Updates; var f = _block.Proto is { } pr ? DecodeFrame(_block.Siemens ? _block.Id : pr.Tele, _link.Snapshot(now), now) : _block.M17 != null ? Decode17(_link.Snapshot(now), now) : Decode(_link.Snapshot(now), now);
                    Show(f);
                }
                else if (now - _lastFrame > 5)
                {
                    lock (_gate) { _breaks++; _last = null; }
                    for (bool back = false; !back && !_stop;)
                        try { Enter("ЭБУ замолчал. Жду его: проверьте зажигание и разъём."); back = true; } catch (IOException) when (!_link.Refused) { }
                    // The ECU may have been switched off: then its RAM holds the maps of the chip again. What stands there is read once more before anything may be changed.
                    if (_zero != null) { w = _link.ReadCal(Wait, x => Say("read", "Читаю карты из ЭБУ", x)); lock (_gate) _window = w; }
                    Begin(); Say("live", Calm, 1); _lastFrame = _clock.Elapsed.TotalSeconds; seen = _link.Updates;
                }
            }
        }
        catch (OperationCanceledException) { }
        catch (Exception e) { lock (_gate) { _error = e.Message; _stage = "error"; _text = e.Message; _last = null; } }
        finally { _armed = false; while (_edits.TryDequeue(out var x)) x.Done.TrySetException(new IOException("Связь закрыта.")); while (_jobs.TryDequeue(out var j)) j.Done.TrySetException(new InvalidOperationException("Связь закрыта.")); _stock?.Bye(); _fast?.Bye(); _wire.Dispose(); }
    }
    /// <summary>The fast mode of the factory program: the frames come by themselves, a hundred a second.</summary>
    private void Stream(FastLink k)
    {
        Say("enter", "Включаю быстрый режим заводской программы. Зажигание должно быть включено.");
        for (int fails = 0, seen = 0; !_stop;)
        {
            try
            {
                k.Enter(); fails = 0; seen = k.Updates; if (_onlineAt == 0) _onlineAt = _clock.Elapsed.TotalSeconds; else lock (_gate) _breaks++;
                Begin(); Say("live", Calm, 1); _lastFrame = _clock.Elapsed.TotalSeconds;
                while (!_stop)
                {
                    if (_armed && (_wantCal && _window == null || _dump is { Running: true } || !_jobs.IsEmpty)) { _armed = false; Say("live", Calm, 1); } // reading takes the line, and the way back from it begins with the stop byte: the corrections are gone
                    if (_wantCal && _window == null)
                    {
                        double t = _clock.Elapsed.TotalSeconds; var w = k.ReadCal(x => Say("read", "Читаю карты из ЭБУ, живых данных пока нет", x)); lock (_gate) { _window = w; _readSeconds += _clock.Elapsed.TotalSeconds - t; }
                        _wantCal = false; seen = k.Updates; _lastFrame = _clock.Elapsed.TotalSeconds; Say("live", Calm, 1);
                    }
                    if (_dump is { Running: true } d) { Collect(k, d); seen = k.Updates; _lastFrame = _clock.Elapsed.TotalSeconds; Say("live", Calm, 1); }
                    if (_jobs.TryDequeue(out var j)) { Tell(k, j); seen = k.Updates; _lastFrame = _clock.Elapsed.TotalSeconds; }
                    if (!k.Next()) throw new IOException("Кадры прекратились.");
                    if (k.Updates != seen) { seen = k.Updates; Watch(_clock.Elapsed.TotalSeconds); Show(k.Read(_block)); }
                    k.Correct();
                    k.Refresh();
                }
            }
            catch (IOException e) when (!_stop && !k.Refused)
            {
                k.Fail(); fails++; while (_jobs.TryDequeue(out var j)) j.Done.TrySetException(new InvalidOperationException("Связь оборвалась, повторите."));
                if (_onlineAt == 0 && fails >= 5) throw new IOException(!k.Heard
                    ? "На линии тишина, даже своих байтов адаптер не слышит. Проверьте порт, питание адаптера 12 В, массу и провод K-Line."
                    : "Адаптер работает, но в быстром режиме ЭБУ не ответил. Проверьте: зажигание включено, в ЭБУ заводская программа, переключатель кабеля стоит на линии 7. Если всё верно, этот кабель не успевает за скоростью 187500: подключитесь обычным способом. " + e.Message);
                if (_onlineAt > 0 && fails >= 3) { lock (_gate) _last = null; Say("enter", "ЭБУ замолчал. Жду его: проверьте зажигание и разъём."); }
                Until(fails < 3 ? .1 : 1);
            }
        }
    }
    private volatile Dump? _dump;
    public Dump? Memory => _dump;
    /// <summary>The whole memory of the ECU, or a part of it. What was read before stays.</summary>
    public void ReadAll(string[] parts)
    {
        if (_fast == null || !MotronicApp.Dump.Fits(_block)) throw new InvalidOperationException("Блок целиком читается только в быстром режиме («заводская, 100 раз в секунду») у 405, 403 и 400.");
        lock (_gate) if (_stage != "live") throw new InvalidOperationException("Подождите, пока связь установится.");
        (_dump ??= new Dump(_block)).Start(parts);
    }
    private void Collect(FastLink k, Dump d)
    {
        double from = _clock.Elapsed.TotalSeconds;
        while (!_stop && d.Running && d.Next() is { } n)
        {
            double t = _clock.Elapsed.TotalSeconds; Say("read", "Читаю память блока, живых данных пока нет"); d.Put(n.Piece, k.Piece(n.Addr), _clock.Elapsed.TotalSeconds - t);
            while (_jobs.TryDequeue(out var j)) j.Done.TrySetException(new InvalidOperationException("Идёт чтение памяти блока. Подождите или остановите его."));
        }
        lock (_gate) { _readSeconds += _clock.Elapsed.TotalSeconds - from; if (d.Maps is { } c) _window = c; }
        if (!_stop) k.Resume();
    }
    /// <summary>What of the workshop functions can be had by reading memory alone, in the words of the usual link.</summary>
    private static void Tell(FastLink k, (int Id, int A, int N, TaskCompletionSource<string> Done) j)
    {
        static string Hex(byte[] b) => Convert.ToHexString(b).ToLowerInvariant();
        try
        {
            int a = j.Id == 3 && j.A >= 0x200 ? j.A + 0x3E00 : j.A; // the workshop protocol counts RAM from 0200
            j.Done.SetResult(j.Id switch
            {
                1 or 6 or 33 => "status=OK", 2 => "status=STATIC_INFO", 7 => "status=READ payload=" + Hex(k.Faults()), 3 or 4 => $"status=READ addr=0x{j.A:x4} data={Hex(k.Peek(a, j.N))}",
                _ => throw new InvalidOperationException("Для этого нужно обычное подключение, «заводская», с линией L. В быстром режиме память можно только читать.")
            });
        }
        catch (InvalidOperationException e) { j.Done.TrySetException(e); }
        catch (IOException) { j.Done.TrySetException(new InvalidOperationException("Связь оборвалась, повторите.")); throw; }
    }
    private void Show(Frame f)
    {
        double now = _clock.Elapsed.TotalSeconds;
        lock (_gate) { _frames++; _longestGap = Math.Max(_longestGap, now - _lastFrame); _lastFrame = now; _last = f; if (f.Rpm > 0) { _rpmMin = Math.Min(_rpmMin, f.EcuRpm); _rpmMax = Math.Max(_rpmMax, f.EcuRpm); } }
        _onFrame(f);
    }
    /// <summary>The factory program: wake it, then ask for one working point after another. It wakes only below 2000 rpm.</summary>
    private void Diagnose(StockLink k)
    {
        bool once = false;
        while (!_stop)
        {
            Say("enter", once ? "ЭБУ замолчал. Бужу снова: отпустите педаль, связь начинается ниже 2000 об/мин." : "Бужу заводскую диагностику, это несколько секунд. Обороты должны быть ниже 2000.");
            for (int tries = 1; ; tries++)
            {
                try { k.Enter(Wait); break; }
                catch (IOException) when (!_stop && (once || tries < 4)) { Until(1.5); } // the ECU forgets a failed greeting only after a silence
                catch (IOException e)
                {
                    throw new IOException(k.Heard ? "ЭБУ отзывается, но связь срывается. Проверьте массу и контакты, закройте другие программы и попробуйте ещё раз. " + e.Message
                        : "ЭБУ не проснулся. Проверьте: зажигание включено, обороты ниже 2000, у адаптера есть линия L (контакт 15 в штекере OBD, 15 в круглом разъёме BMW), питание 12 В и масса. Оба способа включить линию L программа уже попробовала.");
                }
            }
            if (!once) _onlineAt = _clock.Elapsed.TotalSeconds;
            _testUntil = 0; once = true; _lastFrame = _cleanFrom = _clock.Elapsed.TotalSeconds; _cleanFrames = 0; _trusted = Known(); Say("live", "На связи по заводской диагностике, карты только читаются", 1);
            for (int lost = k.Lost; !_stop && k.Lost == lost && k.Awake;)
            {
                if (_wantCal && _window == null)
                {
                    try { double t = _clock.Elapsed.TotalSeconds; var w = k.ReadCal(_block, x => Say("read", "Читаю карты из ЭБУ, живых данных пока нет", x)); lock (_gate) { _window = w; _readSeconds = _clock.Elapsed.TotalSeconds - t; } }
                    catch (IOException) { break; }
                    _wantCal = false; _lastFrame = _clock.Elapsed.TotalSeconds; Say("live", "На связи по заводской диагностике, карты только читаются", 1);
                }
                if (_jobs.TryDequeue(out var j)) { Do(k, j); continue; }
                if (_testUntil > 0)
                {
                    // The program of the ECU drops the test at the first question, so while it runs there are only acknowledges and no live data.
                    if (_clock.Elapsed.TotalSeconds < _testUntil) { k.Idle(); _lastFrame = _clock.Elapsed.TotalSeconds; Until(.05); continue; }
                    _testUntil = 0; Say("live", "На связи по заводской диагностике, карты только читаются", 1);
                }
                int seen = k.Updates; k.Tick(0, Array.Empty<byte>()); if (k.Updates == seen) continue;
                double now = _clock.Elapsed.TotalSeconds; var f = _block.M17 != null ? Decode17(k.Snapshot(now), now) : (_block.Proto is { } pr ? DecodeFrame(_block.Siemens ? _block.Id : pr.Tele, k.Snapshot(now), now) : Decode(k.Snapshot(now), now)) with { Adc = new[] { k.Maf } };
                Show(f);
                if (!_trusted && ++_cleanFrames >= 30 && now - _cleanFrom >= CleanSeconds) Trust();
            }
            while (_jobs.TryDequeue(out var j)) j.Done.TrySetException(new InvalidOperationException("Связь оборвалась, бужу ЭБУ снова."));
            if (!_stop) { lock (_gate) { _breaks++; _last = null; } Until(1.5); }
        }
    }
    private void Until(double seconds) { for (double end = _clock.Elapsed.TotalSeconds + seconds; !_stop && _clock.Elapsed.TotalSeconds < end;) Thread.Sleep(20); }
    /// <summary>One function of the factory diagnostics, between two working points. The caller waits; the answer comes in the words of the bench.</summary>
    public string Job(int id, int a, int n)
    {
        if (_stock == null && _fast == null) throw new InvalidOperationException("Подключение идёт через Full Online, заводская диагностика при этом молчит. Подключитесь с прошивкой «заводская».");
        lock (_gate) if (_stage != "live") throw new InvalidOperationException("Подождите, пока связь установится.");
        var done = new TaskCompletionSource<string>(TaskCreationOptions.RunContinuationsAsynchronously); _jobs.Enqueue((id, a, n, done));
        if (!done.Task.Wait(12000)) throw new InvalidOperationException("ЭБУ не ответил."); // the queue is emptied by the line thread, also when the link breaks
        return done.Task.GetAwaiter().GetResult();
    }
    private void Do(StockLink k, (int Id, int A, int N, TaskCompletionSource<string> Done) j)
    {
        try
        {
            double now = _clock.Elapsed.TotalSeconds;
            if (_testUntil > 0) _testUntil = double.Epsilon; // any other order ends the test
            if (j.Id == 33) { j.Done.SetResult("status=OK"); return; } // the next question does it
            if (j.Id is 8 or 31 || Workshop.Moves(j.Id))
            {
                if (!_trusted) throw new InvalidOperationException($"Сначала прогон только на чтение: {CleanSeconds:0} секунд связи без единой потери. Осталось {Math.Max(1, CleanSeconds - (now - _cleanFrom)):0} с.");
                if (j.Id == 8 && now - _faultsRead > 300) throw new InvalidOperationException("Сначала прочитайте ошибки: программа сохранит их в проекте.");
                if (Workshop.Moves(j.Id) && j.Id != 39 && _last is not { Rpm: 0 }) throw new InvalidOperationException("Заглушите мотор, зажигание оставьте включённым.");
                if (Workshop.Clicks(j.Id) && now - _clicked < 5) throw new InvalidOperationException("Каждый щелчок даёт топливо в цилиндр. Подождите пять секунд.");
                if (Workshop.Clicks(j.Id)) _clicked = now;
                _permit = (byte)(j.Id == 8 ? 5 : j.Id == 31 ? 0x22 : Workshop.Mover(_block));
            }
            string r = k.Job(j.Id, j.A, j.N); if (j.Id == 7) _faultsRead = r.StartsWith("status=READ", StringComparison.Ordinal) ? _clock.Elapsed.TotalSeconds : double.NegativeInfinity; // a list that was cut short opens no erasing
            if (j.Id is >= 15 and <= 17 or >= 37 and <= 39 && r.StartsWith("status=ACK")) { _testUntil = _clock.Elapsed.TotalSeconds + TestSeconds; Say("live", "Идёт проверка узла, живых данных пока нет. Через минуту она остановится сама", 1); }
            j.Done.SetResult(r);
        }
        catch (IOException e) { j.Done.SetException(new InvalidOperationException(e.Message)); }
        catch (Exception e) { j.Done.SetException(e); }
        finally { _permit = 0; }
    }
    private string Me => _stock != null ? string.Join(" ", _stock.Ident.Take(3)) : _fast != null ? "fast " + string.Join(" ", _fast.Ident.Take(3)) : "zero " + _link.Mark;
    private bool Known() { try { return File.Exists(_trustFile) && File.ReadLines(_trustFile).Any(l => l.StartsWith(Me + " | ", StringComparison.Ordinal)); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return false; } }
    private void Trust()
    {
        _trusted = true;
        try { Directory.CreateDirectory(Path.GetDirectoryName(_trustFile)!); File.AppendAllText(_trustFile, $"{Me} | {DateTime.Now:yyyy-MM-dd HH:mm} | {CleanSeconds:0} s, {_cleanFrames} points, 0 lost\r\n"); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { } // the run counts for this connection only
    }

    /// <summary>The factory link reads the maps only when asked: it takes a minute and a half.</summary>
    public void ReadMaps() { if (_stock == null && _fast == null || _window != null) throw new InvalidOperationException("Карты уже прочитаны."); _wantCal = true; }

    private void Enter(string text)
    {
        Say("enter", text); long heard = _heard, sent = _sent;
        try { _link.Enter(Step); }
        catch (IOException) when (!_link.Refused)
        {
            // The adapter normally hears its own bytes on the single wire, which tells a dead line from a silent ECU.
            throw new IOException(_heard == heard
                ? "На линии тишина, даже своих байтов адаптер не слышит. Проверьте порт, питание адаптера 12 В, массу и провод K-Line."
                : _heard - heard >= (_sent - sent) / 2
                    ? "Адаптер работает, но ЭБУ не ответил. Проверьте: зажигание включено, в ЭБУ стоит Full Online, скорость та же, что в имени файла прошивки."
                    : "На линии помехи: слышны обрывки. Проверьте массу, контакт K-Line и попробуйте другой адаптер.");
        }
    }

    /// <summary>Gauges from the tracker cells, in the scales checked on the bench. What the ECU does not report stays NaN.</summary>
    internal static Frame Decode(string track, double t)
    {
        var f = Blank(track, t);
        double V(int a, double k, double b = 0) { int v = f.Ram(a); return v < 0 ? double.NaN : v * k + b; }
        int rpm = Math.Max(0, f.Ram(0xCD)) * 40, target = f.Ram(0xAB);
        return f with
        {
            Rpm = rpm, EcuRpm = rpm, LoadMs = rpm > 0 ? V(0xD2, .05) : double.NaN, Tps = rpm > 0 ? V(0xCB, .5) : double.NaN, Ect = V(0xD4, .75, -48), Iat = V(0xD0, .75, -48), Vbat = f.Ram(0xD5) > 0 ? V(0xD5, .0681) : double.NaN, // the 7951 fills these only once the engine turns
            Ign = rpm > 0 ? V(0xAE, -.75, 78) : double.NaN, Start = rpm > 0 && (f.Ram(0xB6) & 4) != 0, Cut = rpm > 0 && f.Ram(0xC5) is var c && c >= 0 && (c & 2) != 0, IdleTarget = target < 0 ? 0 : target * 10,
            IdleValve = rpm > 0 ? V(0x465B, Drive31, Rest31) : double.NaN, LambdaVolt = V(0x4640, .005), Speed = V(0x4642, 1.156), Listens = rpm > 0 && f.Ram(0xB7) is >= 0 and var b7 ? (b7 & 0x40) != 0 : null
        };
    }

    /// <summary>A frame of the stream: the same cells, and what only it has, the exact speed, the injection and the code of the air meter.</summary>
    internal static Frame Decode(ZeroCalLink.Point p)
    {
        var f = Decode(p.Track, p.T); bool on = f.Ram(0xCD) > 0;
        return on ? f with { Rpm = p.Word / 4.0, EcuRpm = p.Word / 4, FuelWord = f.Cut ? 0 : p.Ti, AirGs = p.Air >= 0 ? p.Air / 14.4 : double.NaN, Vent = p.Vent, Adc = new[] { p.Meter << 2 } } : f with { Adc = new[] { p.Meter << 2 } };
    }

    private const double Drive31 = .249, Rest31 = 25.9;
    /// <summary>M3.1: the cell of the idle valve in percent of its drive. The bench writes the same into a recording, not how far its model valve is open.</summary>
    public static double Valve31(int cell) => cell * Drive31 + Rest31;
    /// <summary>Which of the two sets of maps works: VANOS on. Bits 2 and 3 of E2 on the 413 family, C9.2 on MS40.1; the other engines have none. The same rule as in ui/app.js.</summary>
    internal static bool? Vanos(Block block, string track)
    {
        bool late = block.Id == "ms40_1"; if (block.Proto is not { Tele: "413" } && !late) return null;
        int at = late ? 24 + 0xC9 - 0xB0 : 0xE2 - 0xAE; if (track.Length < at * 2 + 2 || track[at * 2] == '-') return null;
        int b = Convert.ToInt32(track.Substring(at * 2, 2), 16); return late ? (b >> 2 & 1) == 1 : (b >> 2 & 1) == (b >> 3 & 1);
    }
    /// <summary>The usual 2.5 kOhm sensor on a 1 kOhm pull-up, read as 0-255: the density table of MS40 puts exactly these temperatures at its codes.</summary>
    internal static double Ntc(int code)
    {
        if (code is <= 0 or >= 255) return double.NaN;
        double r = 1000.0 * code / (256 - code); int i = 1; while (i < NtcT.Length - 1 && r < NtcR[i]) i++;
        return NtcT[i - 1] + (NtcT[i] - NtcT[i - 1]) * Math.Log(r / NtcR[i - 1]) / Math.Log(NtcR[i] / NtcR[i - 1]);
    }
    private static readonly double[] NtcT = { -30, -20, -10, 0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120, 130 }, NtcR = { 26114, 15462, 9397, 5896, 3792, 2500, 1707, 1175, 834, 596, 436, 323, 243, 187, 144, 113, 89 };
    /// <summary>Motronic 1.3 and 1.7: the inner RAM as far as it was read, then the converter channels 0 to 5. The scales are those of Workshop17, checked on the bench.</summary>
    internal static Frame Decode17(string snap, double t)
    {
        var parts = snap.Split('|'); string cells = parts[0], adc = parts.Length > 1 ? parts[1] : "";
        int C(int a) => cells.Length >= a * 2 + 2 && cells[a * 2] != '-' ? Convert.ToInt32(cells.Substring(a * 2, 2), 16) : -1;
        int A(int ch) => adc.Length >= ch * 2 + 2 && adc[ch * 2] != '-' ? Convert.ToInt32(adc.Substring(ch * 2, 2), 16) : -1;
        double S(int v, Func<int, double> k) => v < 0 ? double.NaN : k(v);
        int rpm = Math.Max(0, C(0x3B)) * 40, flags = C(0x28), hi = C(0x5B), lo = C(0x5C); bool run = rpm > 0;
        return Blank("", t) with
        {
            Rpm = rpm, EcuRpm = rpm, LoadMs = run ? S(C(0x40), x => x) : double.NaN, Ign = run ? S(C(0x50), x => 106.5 - .75 * x) : double.NaN,
            FuelWord = run && hi >= 0 && lo >= 0 ? (int)(2.0 * (65536 - (hi << 8 | lo))) : 0, Start = run && flags >= 0 && (flags & 2) != 0,
            Ect = S(A(3), Ntc), Iat = S(A(2), Ntc), Vbat = S(A(1), x => (x + 10) / 15.0), LambdaVolt = S(A(5), x => x / 210.0),
            Adc = A(0) is >= 0 and var m ? new[] { m << 2 } : Array.Empty<int>()
        };
    }
    private static Frame Blank(string track, double t) => new(t, 0, double.NaN, double.NaN, double.NaN, double.NaN, double.NaN, double.NaN, double.NaN, double.NaN, 0, 0, false, false, false,
        double.NaN, double.NaN, 0, "", double.NaN, double.NaN, 0, double.NaN, Array.Empty<int>(), double.NaN, 0, 0, track, false, Array.Empty<int>());
    /// <summary>The 80C196KB programs in the scales of the owner's protocol. Spark: 78 - 0.75x on 413, 54 - 0.75x on 404 and 484. MS40 sends twelve words: speed, load, flow, injection, spark, air and coolant sensors, supply, throttle; what they are was read in its program and seen on the bench.</summary>
    internal static Frame DecodeFrame(string tele, string track, double t)
    {
        var f = Blank(track, t); int B(int i) => track.Length >= i * 2 + 2 && track[i * 2] != '-' ? Convert.ToInt32(track.Substring(i * 2, 2), 16) : -1;
        int W(int i) => B(i) < 0 ? -1 : B(i) | B(i + 1) << 8;
        if (tele.StartsWith("ms40", StringComparison.Ordinal))
        {
            bool late = tele == "ms40_1", run = W(0) > 0; int flags = B(24 + (late ? 8 : 6)); double O(int b, double k, double z = 0) => B(b) < 0 ? double.NaN : B(b) * k + z;
            return f with
            {
                Rpm = Math.Max(0, W(0)), EcuRpm = Math.Max(0, W(0)), LoadMs = run ? W(2) / 256.0 * (late ? 2.71285 : 5.4257) : double.NaN, AirGs = run ? W(4) * .25 / 3.6 : double.NaN,
                FuelWord = run ? W(6) * 4 : 0, Ign = run ? O(9, .375, -23.625) : double.NaN, Iat = Ntc(B(11)), Ect = Ntc(B(12)), Vbat = B(13) > 0 ? O(13, .1) : double.NaN, Tps = O(14, 100 / 193.0), Start = run && flags >= 0 && (flags & 0x80) != 0, Listens = run && B(64) >= 0 ? (B(64) & 4) != 0 : null
            };
        }
        int R(int a) => B(a - 0xAE); // AE..ED in a row
        double V(int a, double k, double b = 0) => R(a) < 0 ? double.NaN : R(a) * k + b;
        // the register D0 is zero with the engine stopped, the exact counter is not always
        double rpm = R(0xD0) <= 0 ? 0 : W(64) > 0 ? W(64) / 4.0 : R(0xD0) * 40; bool on = rpm > 0;
        // Behind the registers and the knock control of the 413 family (96 bytes) stand the correction by the oxygen sensor and the state of its loop, see FrameLink.
        // The V8 has two banks there, then the state of the loop.
        bool v8 = tele == "404"; double corr = !on ? double.NaN : tele == "413" && W(96) >= 0 ? (W(96) - 0x8000) / 655.36 : v8 && W(96) >= 0 && W(98) >= 0 ? ((W(96) + W(98)) / 2.0 - 0x8000) / 655.36 : double.NaN;
        bool? listens = !on ? null : tele == "413" && B(98) >= 0 ? (B(98) & 8) != 0 : v8 && B(100) >= 0 ? (B(100) & 8) != 0 : null;
        return f with
        {
            Corr = corr, Listens = listens, Loop = listens == true ? corr : double.NaN,
            Rpm = rpm, EcuRpm = (int)rpm, LoadMs = on ? V(0xD5, .05) : double.NaN, AirGs = on && W(66) >= 0 ? W(66) * .25 / 3.6 : double.NaN, Tps = on ? V(0xCC, .392) : double.NaN,
            Ect = V(0xD7, .75, -48), Iat = V(0xD3, .75, -48), Vbat = R(0xD8) > 0 ? V(0xD8, .0681) : double.NaN, Ign = on ? V(0xAE, -.75, tele == "404" ? 54 : 78) : double.NaN,
            Start = on && (R(0xB6) & 4) != 0, Cut = on && R(0xB6) >= 0 && (R(0xB6) & 8) != 0 // on the bench this flag and the packets without fuel come and go together
        };
    }

    private double _loop, _loopAt = double.NegativeInfinity;
    public object View(byte[] project)
    {
        lock (_gate)
        {
            double now = _clock.Elapsed.TotalSeconds, trim = _last is { } l ? TuneSet.LoopPercent(_block, l, project) : double.NaN; int b7 = _last?.Ram(0xB7) ?? -1;
            // the correction comes only every second or so in some ways of reading: the last one stands in the line of text for a few seconds
            if (double.IsFinite(trim)) (_loop, _loopAt) = (trim, now); bool? listens = double.IsFinite(trim) ? true : _last?.Listens ?? (_block.Proto == null && b7 >= 0 ? (b7 & 0x40) != 0 : null);
            return new { listens = now - _loopAt < 4 ? true : listens, trim = now - _loopAt < 4 ? Math.Round(_loop, 1) : (double?)null, port = Port, baud = Baud, stage = _stage, text = _text, mark = _link.Mark, stock = _stock != null, fast = _fast != null, trusted = _trusted, clean = _stage == "live" && !_trusted ? Math.Round(Math.Max(0, CleanSeconds - (now - _cleanFrom))) : 0, ident = _stock?.Ident ?? _fast?.Ident, progress = Math.Round(_progress, 2), error = _error, frames = _frames, lost = _link.Lost, seconds = _onlineAt > 0 ? Math.Round(now - _onlineAt) : 0,
                dump = _dump?.View(), dumps = _fast != null && MotronicApp.Dump.Fits(_block),
                armed = _armed, unlocked = _fast != null && _block.Full ? _fast.Unlocked : (bool?)null, writes = _block.Full && (_fast != null || _zero != null), differs = _window == null ? (int?)null : _window.Where((b, i) => b != project[i]).Count() };
        }
    }
    public Frame? Last { get { lock (_gate) return _last; } }
    public object? Link => _last == null ? null : _link.View(_clock.Elapsed.TotalSeconds);
    public byte[]? Window { get { lock (_gate) return _window; } }

    /// <summary>What the first read-only run showed. Plain text for the owner to keep or send.</summary>
    public string Report(byte[] project)
    {
        lock (_gate)
        {
            var b = new StringBuilder(); var c = CultureInfo.InvariantCulture; double live = _onlineAt > 0 ? _clock.Elapsed.TotalSeconds - _onlineAt - _readSeconds : 0;
            void L(string k, object v) => b.Append(k).Append(": ").Append(Convert.ToString(v, c)).Append("\r\n");
            L("Проверка на чтение, Motronic Studio", DateTime.Now.ToString("yyyy-MM-dd HH:mm", c));
            L("Источник", "ЭБУ на адаптере K-Line, не стенд"); L("Порт", Port + ", " + (_stock != null ? "заводская диагностика" : _fast != null ? "быстрый режим заводской программы, 187500 бод" : Baud + " бод")); L("Состояние", _text);
            L("Блок проекта", _block.Title); L(Factory || Fast ? "ЭБУ назвал себя" : "Отметка прошивки в ЭБУ", Ident.Length > 0 ? string.Join(", ", Ident) : _link.Mark != "" ? _link.Mark : "не прочитана");
            L("Карты прочитаны полностью", _window == null ? "нет" : $"да, {_window.Length} байт за {_readSeconds.ToString("0.0", c)} с");
            if (_window != null)
            {
                L("Отличий от образца (" + _block.RefTitle + ")", _window.Where((x, i) => x != _block.Ref[_block.Start + i]).Count() + " байт");
                L("Отличий от проекта", _window.Where((x, i) => x != project[i]).Count() + " байт");
            }
            L("Живых данных", live.ToString("0", c) + " с, кадров " + _frames + (live > 1 ? ", в секунду " + (_frames / live).ToString("0.0", c) : ""));
            L("Ответов потеряно", _link.Lost); L("Самая долгая пауза", _longestGap.ToString("0.00", c) + " с"); L("Обрывов связи", _breaks + (_stock is { Why.Length: > 0 } s ? ". Последний: " + s.Why : ""));
            L("Обороты", _rpmMax > 0 ? _rpmMin + "–" + _rpmMax : "мотор не работал");
            if (_last is { } f) L("Последние показания", string.Create(c, $"двигатель {f.Ect:0} °C, воздух {f.Iat:0} °C") + (f.Rpm > 0 ? string.Create(c, $", сеть {f.Vbat:0.0} В, дроссель {f.Tps:0.0} %, нагрузка {(_block.Siemens ? f.LoadMs.ToString("0", c) + " мг/ход" : f.LoadMs.ToString("0.00", c) + " мс")}, угол {f.Ign:0.0}°") : ""));
            if (_stock != null) L("Прогон только на чтение", _trusted ? "пройден" : "ещё не пройден");
            L("Записано в ЭБУ", "0 байт, запись выключена" + (_orders > 0 ? $". Команд проверки узлов, стирания ошибок и CO: {_orders}" : ""));
            return b.ToString();
        }
    }

    public void Dispose() { _stop = true; if (Thread.CurrentThread != _thread) _thread.Join(3000); }
}
