using System.Diagnostics;
using System.Globalization;
using System.Text;

namespace MotronicApp;

/// <summary>
/// A real ECU on a K-Line adapter, with Zero Cal or with its factory program (baud 0). READ ONLY: the wire refuses everything except the
/// online request A5 and the questions of the three protocols (R; ID, READ and telemetry; RAM, ROM, ADC of the factory diagnostics), so no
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
    private volatile bool _stop, _wantCal;
    private string _stage = "enter", _text = "Включаю онлайн…", _error = "";
    private double _progress, _readSeconds, _onlineAt, _longestGap, _lastFrame;
    private byte[]? _window;
    private int _frames, _rpmMin = int.MaxValue, _rpmMax, _breaks;
    private long _heard, _sent;
    private Frame? _last;
    public string Port { get; }
    public bool Factory => _stock != null;
    public int Baud { get; }

    public CarEcu(string port, Block block, int baud, Action<Frame> onFrame)
    {
        bool stock = baud == 0;
        if (stock ? !block.StockCar : !block.CarBauds.Contains(baud)) throw new InvalidOperationException(stock ? "Заводскую диагностику этого блока программа ещё не читает." : "Скорость K-Line для этого блока: " + string.Join(", ", block.CarBauds) + ".");
        Port = port; Baud = stock ? StockLink.LineBaud : baud; _onFrame = onFrame; _block = block;
        _wire = ComPort.Open(port, Baud, stock);
        _link = stock ? _stock = new StockLink(_wire, Approve, () => _stop) : block.Proto == null ? new ZeroCalLink(block, baud, Send) : new FrameLink(block, baud, Send);
        _thread = new Thread(Work) { IsBackground = true, Name = "K-Line" };
        _thread.Start();
    }

    /// <summary>Every block of the factory diagnostics passes here before its first byte: RAM, ROM, ADC, acknowledge, good-bye. Erasing faults (05), actuators (04), CO and programming are not on the list.</summary>
    private void Approve(byte[] f)
    {
        bool allowed = f.Length >= 4 && f[0] == f.Length - 1 && f[^1] == 3 && (f[2] is 1 or 3 && f.Length == 7 || f[2] == 8 && f.Length == 5 || f[2] is 6 or 9 && f.Length == 4);
        if (!allowed) throw new InvalidOperationException("Запись в ЭБУ машины выключена.");
        _sent += f.Length;
    }
    /// <summary>The only way out to the adapter for Zero Cal.</summary>
    private void Send(byte[] f)
    {
        bool allowed = f.Length == 1 && f[0] == 0xA5 || f.Length == 5 && f[0] == (byte)'R'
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
    private (double, byte[]) Wait() { if (_stop) throw new OperationCanceledException(); Thread.Sleep(Baud > 14400 ? 5 : 20); return Take(); }
    private (double, byte[]) Step() { if (_stop) throw new OperationCanceledException(); Thread.Sleep(36 + Random.Shared.Next(9)); return Take(); } // Enter counts in 40 ms steps
    private (double, byte[]) Take() { var d = _wire.Take(); _heard += d.Length; return (_clock.Elapsed.TotalSeconds, d); }
    private void Say(string stage, string text, double progress = 0) { lock (_gate) { _stage = stage; _text = text; _progress = progress; } }

    private void Work()
    {
        try
        {
            if (_stock != null) { Diagnose(_stock); return; }
            Enter("Включаю онлайн. Зажигание должно быть включено.");
            _onlineAt = _clock.Elapsed.TotalSeconds;
            var w = _link.ReadCal(Wait, x => Say("read", "Читаю карты из ЭБУ", x));
            lock (_gate) { _window = w; _readSeconds = _clock.Elapsed.TotalSeconds - _onlineAt; }
            Say("live", "На связи, только чтение", 1);
            _lastFrame = _clock.Elapsed.TotalSeconds; int seen = _link.Updates;
            while (!_stop)
            {
                Thread.Sleep(4);
                var (now, got) = Take();
                _link.Tick(now, got);
                if (_link.Updates != seen)
                {
                    seen = _link.Updates; var f = _block.Proto is { } pr ? DecodeFrame(pr.Tele, _link.Snapshot(now), now) : Decode(_link.Snapshot(now), now);
                    lock (_gate) { _frames++; _longestGap = Math.Max(_longestGap, now - _lastFrame); _lastFrame = now; _last = f; if (f.Rpm > 0) { _rpmMin = Math.Min(_rpmMin, f.EcuRpm); _rpmMax = Math.Max(_rpmMax, f.EcuRpm); } }
                    _onFrame(f);
                }
                else if (now - _lastFrame > 5)
                {
                    lock (_gate) { _breaks++; _last = null; }
                    for (bool back = false; !back && !_stop;)
                        try { Enter("ЭБУ замолчал. Жду его: проверьте зажигание и разъём."); back = true; } catch (IOException) when (!_link.Refused) { }
                    Say("live", "На связи, только чтение", 1); _lastFrame = _clock.Elapsed.TotalSeconds; seen = _link.Updates;
                }
            }
        }
        catch (OperationCanceledException) { }
        catch (Exception e) { lock (_gate) { _error = e.Message; _stage = "error"; _text = e.Message; _last = null; } }
        finally { _stock?.Bye(); _wire.Dispose(); }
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
                catch (IOException) when (!_stop && (once || tries < 3)) { Until(1.5); } // the ECU forgets a failed greeting only after a silence
                catch (IOException e)
                {
                    throw new IOException(k.Heard ? "ЭБУ отзывается, но связь срывается. Проверьте массу и контакты, закройте другие программы и попробуйте ещё раз. " + e.Message
                        : "ЭБУ не проснулся. Проверьте: зажигание включено, обороты ниже 2000, у адаптера подключены линии K и L, питание 12 В и масса.");
                }
            }
            if (!once) _onlineAt = _clock.Elapsed.TotalSeconds;
            once = true; _lastFrame = _clock.Elapsed.TotalSeconds; Say("live", "На связи по заводской диагностике, только чтение", 1);
            for (int lost = k.Lost; !_stop && k.Lost == lost;)
            {
                if (_wantCal && _window == null)
                {
                    try { double t = _clock.Elapsed.TotalSeconds; var w = k.ReadCal(_block, x => Say("read", "Читаю карты из ЭБУ, живых данных пока нет", x)); lock (_gate) { _window = w; _readSeconds = _clock.Elapsed.TotalSeconds - t; } }
                    catch (IOException) { break; }
                    _wantCal = false; _lastFrame = _clock.Elapsed.TotalSeconds; Say("live", "На связи по заводской диагностике, только чтение", 1);
                }
                int seen = k.Updates; k.Tick(0, Array.Empty<byte>()); if (k.Updates == seen) continue;
                double now = _clock.Elapsed.TotalSeconds; var f = Decode(k.Snapshot(now), now) with { Adc = new[] { k.Maf } };
                lock (_gate) { _frames++; _longestGap = Math.Max(_longestGap, now - _lastFrame); _lastFrame = now; _last = f; if (f.Rpm > 0) { _rpmMin = Math.Min(_rpmMin, f.EcuRpm); _rpmMax = Math.Max(_rpmMax, f.EcuRpm); } }
                _onFrame(f);
            }
            if (!_stop) { lock (_gate) { _breaks++; _last = null; } Until(1.5); }
        }
    }
    private void Until(double seconds) { for (double end = _clock.Elapsed.TotalSeconds + seconds; !_stop && _clock.Elapsed.TotalSeconds < end;) Thread.Sleep(20); }
    /// <summary>The factory link reads the maps only when asked: it takes a minute and a half.</summary>
    public void ReadMaps() { if (_stock == null || _window != null) throw new InvalidOperationException("Карты уже прочитаны."); _wantCal = true; }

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
                    ? "Адаптер работает, но ЭБУ не ответил. Проверьте: зажигание включено, в ЭБУ стоит Zero Cal, скорость та же, что в имени файла прошивки."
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
            Ign = rpm > 0 ? V(0xAE, -.75, 78) : double.NaN, Start = rpm > 0 && (f.Ram(0xB6) & 4) != 0, IdleTarget = target < 0 ? 0 : target * 10,
            IdleValve = rpm > 0 ? V(0x465B, .249, 25.9) : double.NaN, LambdaVolt = V(0x4640, .005)
        };
    }

    private static Frame Blank(string track, double t) => new(t, 0, double.NaN, double.NaN, double.NaN, double.NaN, double.NaN, double.NaN, double.NaN, double.NaN, 0, 0, false, false, false,
        double.NaN, double.NaN, 0, "", double.NaN, double.NaN, 0, double.NaN, Array.Empty<int>(), double.NaN, 0, 0, track, false, Array.Empty<int>());
    /// <summary>The 80C196KB programs in the scales of the owner's protocol. Spark: 78 - 0.75x on 413, 54 - 0.75x on 404 and 484. MS40 has only its speed confirmed.</summary>
    internal static Frame DecodeFrame(string tele, string track, double t)
    {
        var f = Blank(track, t); int B(int i) => track.Length >= i * 2 + 2 && track[i * 2] != '-' ? Convert.ToInt32(track.Substring(i * 2, 2), 16) : -1;
        int W(int i) => B(i) < 0 ? -1 : B(i) | B(i + 1) << 8;
        if (tele == "ms40") return f with { Rpm = Math.Max(0, W(0)), EcuRpm = Math.Max(0, W(0)) };
        int R(int a) => B(a - 0xAE); // AE..ED in a row
        double V(int a, double k, double b = 0) => R(a) < 0 ? double.NaN : R(a) * k + b;
        // the register D0 is zero with the engine stopped, the exact counter is not always
        double rpm = R(0xD0) <= 0 ? 0 : W(64) > 0 ? W(64) / 4.0 : R(0xD0) * 40; bool on = rpm > 0;
        return f with
        {
            Rpm = rpm, EcuRpm = (int)rpm, LoadMs = on ? V(0xD5, .05) : double.NaN, AirGs = on && W(66) >= 0 ? W(66) * .25 / 3.6 : double.NaN, Tps = on ? V(0xCC, .392) : double.NaN,
            Ect = V(0xD7, .75, -48), Iat = V(0xD3, .75, -48), Vbat = R(0xD8) > 0 ? V(0xD8, .0681) : double.NaN, Ign = on ? V(0xAE, -.75, tele == "404" ? 54 : 78) : double.NaN,
            Start = on && (R(0xB6) & 4) != 0
        };
    }

    public object View(byte[] project)
    {
        lock (_gate)
        {
            double now = _clock.Elapsed.TotalSeconds;
            return new { port = Port, baud = Baud, stage = _stage, text = _text, mark = _link.Mark, stock = _stock != null, progress = Math.Round(_progress, 2), error = _error, frames = _frames, lost = _link.Lost, seconds = _onlineAt > 0 ? Math.Round(now - _onlineAt) : 0,
                differs = _window == null ? (int?)null : _window.Where((b, i) => b != project[i]).Count() };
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
            L("Источник", "ЭБУ на адаптере K-Line, не стенд"); L("Порт", Port + ", " + (_stock != null ? "заводская диагностика" : Baud + " бод")); L("Состояние", _text);
            L("Блок проекта", _block.Title); L(_stock != null ? "ЭБУ назвал себя" : "Отметка прошивки в ЭБУ", _stock is { Ident.Length: > 0 } ? string.Join(", ", _stock.Ident) : _link.Mark != "" ? _link.Mark : "не прочитана");
            L("Карты прочитаны полностью", _window == null ? "нет" : $"да, {_window.Length} байт за {_readSeconds.ToString("0.0", c)} с");
            if (_window != null)
            {
                L("Отличий от образца (" + _block.RefTitle + ")", _window.Where((x, i) => x != _block.Ref[_block.Start + i]).Count() + " байт");
                L("Отличий от проекта", _window.Where((x, i) => x != project[i]).Count() + " байт");
            }
            L("Живых данных", live.ToString("0", c) + " с, кадров " + _frames + (live > 1 ? ", в секунду " + (_frames / live).ToString("0.0", c) : ""));
            L("Ответов потеряно", _link.Lost); L("Самая долгая пауза", _longestGap.ToString("0.00", c) + " с"); L("Обрывов связи", _breaks);
            L("Обороты", _rpmMax > 0 ? _rpmMin + "–" + _rpmMax : "мотор не работал");
            if (_last is { } f) L("Последние показания", string.Create(c, $"двигатель {f.Ect:0} °C, воздух {f.Iat:0} °C") + (f.Rpm > 0 ? string.Create(c, $", сеть {f.Vbat:0.0} В, дроссель {f.Tps:0.0} %, нагрузка {f.LoadMs:0.00} мс, угол {f.Ign:0.0}°") : ""));
            L("Записано в ЭБУ", "0 байт, запись выключена");
            return b.ToString();
        }
    }

    public void Dispose() { _stop = true; if (Thread.CurrentThread != _thread) _thread.Join(3000); }
}
