using System.Diagnostics;
using System.Globalization;
using System.Text;

namespace MotronicApp;

/// <summary>
/// A real 0261200405 with Zero Cal R3 on a K-Line adapter. READ ONLY: the wire refuses everything except the online request A5
/// and the read command R, so no edit can reach the ECU from here. Owns the port and its own thread.
/// </summary>
public sealed class CarEcu : IDisposable
{
    public const string Kind = "car";
    private readonly object _gate = new();
    private readonly IWire _wire;
    private readonly ZeroCalLink _link;
    private readonly Thread _thread;
    private readonly Stopwatch _clock = Stopwatch.StartNew();
    private readonly Action<Frame> _onFrame;
    private readonly bool _slowBytes;
    private volatile bool _stop;
    private string _stage = "enter", _text = "Включаю онлайн…", _error = "";
    private double _progress, _readSeconds, _onlineAt, _longestGap, _lastFrame;
    private byte[]? _window;
    private int _frames, _rpmMin = int.MaxValue, _rpmMax, _breaks;
    private long _heard, _sent;
    private Frame? _last;
    public string Port { get; }
    public int Baud { get; }

    public CarEcu(string port, int baud, Action<Frame> onFrame)
    {
        if (baud is not (2400 or 14400)) throw new InvalidOperationException("Скорость K-Line: 2400 или 14400.");
        Port = port; Baud = baud; _onFrame = onFrame; _slowBytes = baud > 2400;
        _wire = ComPort.Open(port, baud);
        _link = new ZeroCalLink(baud, Send);
        _thread = new Thread(Work) { IsBackground = true, Name = "K-Line" };
        _thread.Start();
    }

    /// <summary>The only way out to the adapter.</summary>
    private void Send(byte[] f)
    {
        bool allowed = f.Length == 1 && f[0] == 0xA5 || f.Length == 5 && f[0] == (byte)'R';
        if (!allowed) throw new InvalidOperationException("Запись в ЭБУ машины выключена.");
        _sent += f.Length;
        if (!_slowBytes) { _wire.Send(f); return; }
        foreach (var b in f) // at 14400 the ECU needs a pause between bytes
        {
            long t = Stopwatch.GetTimestamp(); _wire.Send(new[] { b });
            while (Stopwatch.GetElapsedTime(t).TotalMilliseconds < 4.7) Thread.SpinWait(200); // 0.7 ms for the byte itself, 4 ms of silence
        }
    }
    private (double, byte[]) Wait() { if (_stop) throw new OperationCanceledException(); Thread.Sleep(20); return Take(); }
    private (double, byte[]) Step() { var a = Wait(); var b = Wait(); return (b.Item1, a.Item2.Concat(b.Item2).ToArray()); } // Enter counts in 40 ms steps
    private (double, byte[]) Take() { var d = _wire.Take(); _heard += d.Length; return (_clock.Elapsed.TotalSeconds, d); }
    private void Say(string stage, string text, double progress = 0) { lock (_gate) { _stage = stage; _text = text; _progress = progress; } }

    private void Work()
    {
        try
        {
            Enter("Включаю онлайн. Зажигание должно быть включено.");
            _onlineAt = _clock.Elapsed.TotalSeconds;
            var w = new byte[ZeroCalLink.WindowEnd - ZeroCalLink.Window];
            for (int i = 0; i < w.Length; i += 32)
            {
                Say("read", "Читаю карты из ЭБУ", i / (double)w.Length);
                int n = Math.Min(32, w.Length - i);
                _link.Read(ZeroCalLink.Window + i, n, Wait).CopyTo(w, i);
            }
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
                    seen = _link.Updates; var f = Decode(_link.Snapshot(now), now);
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
        finally { _wire.Dispose(); }
    }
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
                    ? "Адаптер работает, но ЭБУ не ответил. Проверьте: зажигание включено, в ЭБУ стоит Zero Cal R3, скорость та же, что у прошивки (2400 или 14400)."
                    : "На линии помехи: слышны обрывки. Проверьте массу, контакт K-Line и попробуйте другой адаптер.");
        }
    }

    /// <summary>Gauges from the tracker cells, in the scales checked on the bench. What the ECU does not report stays NaN.</summary>
    internal static Frame Decode(string track, double t)
    {
        var f = new Frame(t, 0, double.NaN, double.NaN, double.NaN, double.NaN, double.NaN, double.NaN, double.NaN, double.NaN, 0, 0, false, false, false,
            double.NaN, double.NaN, 0, "", double.NaN, double.NaN, 0, double.NaN, Array.Empty<int>(), double.NaN, 0, 0, track, false, Array.Empty<int>());
        double V(int a, double k, double b = 0) { int v = f.Ram(a); return v < 0 ? double.NaN : v * k + b; }
        int rpm = Math.Max(0, f.Ram(0xCD)) * 40, target = f.Ram(0xAB);
        return f with
        {
            Rpm = rpm, EcuRpm = rpm, LoadMs = rpm > 0 ? V(0xD2, .05) : double.NaN, Tps = rpm > 0 ? V(0xCB, .5) : double.NaN, Ect = V(0xD4, .75, -48), Iat = V(0xD0, .75, -48), Vbat = f.Ram(0xD5) > 0 ? V(0xD5, .0681) : double.NaN, // the 7951 fills these only once the engine turns
            Ign = rpm > 0 ? V(0xAE, -.75, 78) : double.NaN, Start = rpm > 0 && (f.Ram(0xB6) & 4) != 0, IdleTarget = target < 0 ? 0 : target * 10,
            IdleValve = rpm > 0 ? V(0x465B, .249, 25.9) : double.NaN, LambdaVolt = V(0x4640, .005)
        };
    }

    public object View(byte[] project)
    {
        lock (_gate)
        {
            double now = _clock.Elapsed.TotalSeconds;
            return new { port = Port, baud = Baud, stage = _stage, text = _text, progress = Math.Round(_progress, 2), error = _error, frames = _frames, lost = _link.Lost, seconds = _onlineAt > 0 ? Math.Round(now - _onlineAt) : 0,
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
            L("Источник", "ЭБУ на адаптере K-Line, не стенд"); L("Порт", Port + ", " + Baud + " бод"); L("Состояние", _text);
            L("Отметка прошивки ZCAL-R3", _onlineAt > 0 ? "прочитана" : "нет");
            L("Карты прочитаны полностью", _window == null ? "нет" : $"да, {_window.Length} байт за {_readSeconds.ToString("0.0", c)} с");
            if (_window != null)
            {
                L("Отличий от стока 7951", _window.Where((x, i) => x != Firmware.Stock[Firmware.CalStart + i]).Count() + " байт");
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
