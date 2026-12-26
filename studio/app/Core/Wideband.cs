using System.Globalization;
using System.Text;

namespace MotronicApp;

/// <summary>
/// AEM 30-0300 and its kin on their own port: 9600 8N1, one reading per line, "14.7\r\n", lambda or AFR as the display is set (manual, p. 11).
/// During warm-up the gauge sends no number; an old number is not a reading either.
/// </summary>
public sealed class Wideband : IDisposable
{
    public const double Fresh = .6;
    private readonly object _gate = new();
    private readonly IWire _wire;
    private readonly Thread _thread;
    private volatile bool _stop;
    private double _value = double.NaN;
    private long _at;
    private string _error = "";
    private bool _heard;
    public string Port { get; }

    public Wideband(string port)
    {
        Port = port; _wire = ComPort.Open(port, 9600);
        _thread = new Thread(Work) { IsBackground = true, Name = "Wideband" }; _thread.Start();
    }
    private void Work()
    {
        var line = new StringBuilder();
        try
        {
            while (!_stop)
                foreach (var b in _wire.Wait(100))
                {
                    if (b is 10 or 13) { if (line.Length > 0) Line(line.ToString()); line.Clear(); }
                    else if (line.Length < 32) line.Append((char)b);
                }
        }
        catch (Exception e) { lock (_gate) _error = e.Message; }
        finally { _wire.Dispose(); }
    }
    private void Line(string s)
    {
        double v = Read(s);
        lock (_gate) { _heard = true; if (double.IsNaN(v)) return; _value = v; _at = Environment.TickCount64; }
    }
    /// <summary>AFR on the petrol scale, NaN when the line is not a reading.</summary>
    public static double Read(string s)
    {
        if (!double.TryParse(s.Trim().Replace(',', '.'), NumberStyles.AllowDecimalPoint, CultureInfo.InvariantCulture, out var v)) return double.NaN;
        return v is >= .5 and <= 1.6 ? v * 14.7 : v is >= 7 and <= 23 ? v : double.NaN;
    }
    public double Now { get { lock (_gate) return Environment.TickCount64 - _at < Fresh * 1000 ? _value : double.NaN; } }
    public object View() { double v = Now; lock (_gate) return new { port = Port, value = double.IsNaN(v) ? (double?)null : Math.Round(v, 1), error = _error, heard = _heard }; }
    public void Dispose() { _stop = true; _thread.Join(1000); }
}
