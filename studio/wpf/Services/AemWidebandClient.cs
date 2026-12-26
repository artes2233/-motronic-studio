using System;
using System.Globalization;
using System.IO.Ports;

namespace MotronicStudio.Wpf.Services;

/// <summary>
/// Serial ASCII reader for AEM 30-0300 X-Series Wideband UEGO (9600 8N1, newline-delimited AFR).
/// Kept strictly separate from K-line / KW71 COM port.
/// </summary>
public sealed class AemWidebandClient : IDisposable
{
    private readonly object _sync = new();
    private SerialPort? _port;
    private double? _lastAfr;
    private DateTimeOffset? _lastUpdatedUtc;

    public bool IsOpen => _port is { IsOpen: true };
    public string? PortName { get; private set; }

    public double? LastAfr { get { lock (_sync) return _lastAfr; } }
    public double? LastLambda { get { lock (_sync) return _lastAfr is double a ? a / 14.7 : null; } }
    public DateTimeOffset? LastUpdatedUtc { get { lock (_sync) return _lastUpdatedUtc; } }

    public event Action<double, DateTimeOffset>? SampleReceived;

    public void Open(string portName, int baudRate = 9600)
    {
        Close();
        PortName = portName;
        var port = new SerialPort(portName, baudRate, Parity.None, 8, StopBits.One)
        {
            NewLine = "\n",
            ReadTimeout = 500,
            DtrEnable = true,
            RtsEnable = true
        };
        port.DataReceived += OnDataReceived;
        port.Open();
        _port = port;
    }

    public void Close()
    {
        var port = _port;
        _port = null;
        if (port is not null)
        {
            try { port.DataReceived -= OnDataReceived; } catch { }
            try { port.Close(); } catch { }
            try { port.Dispose(); } catch { }
        }
        lock (_sync)
        {
            _lastAfr = null;
            _lastUpdatedUtc = null;
        }
        PortName = null;
    }

    public void Dispose() => Close();

    private void OnDataReceived(object sender, SerialDataReceivedEventArgs e)
    {
        var port = _port;
        if (port is not { IsOpen: true }) return;
        try
        {
            while (port.BytesToRead > 0)
            {
                var line = port.ReadLine().Trim();
                if (TryParseAfr(line, out double afr))
                {
                    var now = DateTimeOffset.UtcNow;
                    lock (_sync)
                    {
                        _lastAfr = afr;
                        _lastUpdatedUtc = now;
                    }
                    SampleReceived?.Invoke(afr, now);
                }
            }
        }
        catch { }
    }

    public static bool TryParseAfr(string raw, out double afr)
    {
        afr = double.NaN;
        if (string.IsNullOrWhiteSpace(raw)) return false;
        if (!double.TryParse(raw.Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out var val))
            return false;
        if (!double.IsFinite(val) || val < 8.0 || val > 22.0)
            return false;
        afr = val;
        return true;
    }
}
