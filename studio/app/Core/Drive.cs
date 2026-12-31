namespace MotronicApp;

/// <summary>Bench driver: holds the engine at a list of speed/pedal points with the brake, like a chassis dyno.</summary>
public sealed class Drive
{
    private const int Longest = 50; // 4 s: 2 s to arrive, the rest is steady
    private static readonly (int Rpm, int Pedal)[] All = Build(),
        Flow = { (0, 0), (1320, 8), (1720, 13), (2200, 13), (2520, 19), (2960, 19), (2960, 27), (3360, 27), (3760, 40), (4120, 40), (4520, 55), (5000, 55), (3360, 100), (4520, 100), (5400, 100), (5760, 100) },
        Few = { (0, 0), (1720, 13), (2520, 19), (3360, 27), (4120, 40), (3360, 100) };
    private readonly (int Rpm, int Pedal)[] _points;
    private readonly int _longest, _enough;
    private int _at, _frame, _from;
    private double _trim;
    private double _ramp; // pulls: the speed the road would allow now
    private int _pulls; private readonly double _brake; private readonly bool _gentle; private double _foot;
    /// <summary>Three pulls with the pedal on the floor from 1600 to 6000 at about 650 rpm a second: third gear on the road.</summary>
    public static Drive Pulls(double brake = 390, bool gentle = false) => new(brake: brake, gentle: gentle) { _pulls = 3 };

    /// <param name="goal">What AutoTune looks for: one number needs a handful of points, the MAF curve every air flow once, the tables every cell. Null: just drive.</param>
    /// <param name="narrow">Stock sensor: no full throttle, and longer averaging, because the ECU's correction swings around the right value.</param>
    /// <param name="gentle">Leave idle with a slow foot: with their sensor unplugged MS40.0 and MS41 idle so lean that a kick of the pedal stalls it.</param>
    /// <param name="brake">The strongest the brake may pull, Nm.</param>
    public Drive(string? goal = null, bool narrow = false, double brake = 390, bool gentle = false)
    {
        _brake = brake; _gentle = gentle;
        _points = (goal switch { "injectors" => Few, "maf" => Flow, _ => All }).Where(p => !narrow || p.Pedal < 100).ToArray();
        _enough = goal == null ? int.MaxValue : (goal == "injectors" ? 14 : 24) * (narrow ? 2 : 1);
        _longest = narrow ? Longest * 3 : Longest;
    }
    public bool Done => _pulls > 0 ? _at >= _pulls : _at >= _points.Length;
    public double Progress => _pulls > 0 ? Math.Min(1, (_at + Math.Clamp((_ramp - 1600) / 4400, 0, 1)) / _pulls) : Math.Min(1, (_at + Math.Min(1, _frame / (double)_longest)) / _points.Length);
    public (int Rpm, int Pedal) Point => _points[Math.Min(_points.Length - 1, _at)];

    private static (int, int)[] Build()
    {
        var p = new List<(int, int)> { (0, 0), (0, 0) };
        int[] speeds = { 1320, 1720, 2200, 2520, 2960, 3360, 3760, 4120, 4520, 5000 };
        for (int i = 0; i < speeds.Length; i++)
        {
            var pedals = new[] { 8, 13, 19, 27, 40, 55 }.Where(x => x * 160 >= speeds[i]).ToArray();
            p.AddRange((i % 2 == 0 ? pedals : pedals.Reverse()).Select(x => (speeds[i], x)));
        }
        p.AddRange(new[] { 1720, 2200, 2520, 2960, 3360, 3760, 4120, 4520, 5000, 5400, 5760, 6000 }.Select(x => (x, 100)));
        p.Add((0, 0)); p.Add((0, 0));
        return p.ToArray();
    }

    /// <summary>Pedal and brake for the next frame. Moves on as soon as AutoTune has taken enough samples at this point.</summary>
    public (double Pedal, double Brake) Next(Frame? last, int accepted)
    {
        if (_pulls > 0)
        {
            _frame++; if (last == null) return (0, 0);
            if (_ramp == 0) // settle at 1600 on a light pedal first
            {
                double d = last.Rpm - 1600; _trim = Math.Clamp(_trim + d * .01, -40, 40);
                if (_frame > 45) { _ramp = 1600; _trim = 0; }
                _foot = _gentle && last.Rpm < 1200 ? Math.Min(14, _foot + .8) : 14;
                return (_foot, Math.Clamp(last.Net + d * .3 + _trim * .3, 0, _brake));
            }
            _ramp += _frame < 60 ? 0 : 650 * .08; double e1 = last.Rpm - _ramp;
            if (_ramp > 6000) { _at++; _frame = 0; _ramp = 0; _trim = 0; _foot = 0; return (0, 0); }
            _trim = Math.Clamp(_trim + e1 * .01, -60, 60);
            return (100, Math.Clamp(last.Net + e1 * .3 + _trim * .3 - 15, 0, _brake));
        }
        if (_frame == 0) { _trim = 0; _from = accepted; }
        else if (_frame >= _longest || accepted - _from >= _enough) { _at++; _frame = 0; _trim = 0; _from = accepted; }
        var (rpm, pedal) = Point;
        _frame++;
        if (rpm == 0 || last == null) { _foot = 0; return (0, 0); }
        double e = last.Rpm - rpm;
        _trim = Math.Clamp(_trim + e * .01, -40, 40);
        _foot = _gentle && last.Rpm < 1200 ? Math.Min(pedal, _foot + .8) : pedal;
        return (_foot, Math.Clamp(last.Net + e * .3 + _trim * .3, 0, _brake));
    }
}
