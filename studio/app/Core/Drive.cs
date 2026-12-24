namespace MotronicApp;

/// <summary>Bench driver: holds the engine at a list of speed/pedal points with the brake, like a chassis dyno.</summary>
public sealed class Drive
{
    private const int FramesPerPoint = 50; // 4 s: 2 s to arrive, the rest is steady
    private static readonly (int Rpm, int Pedal)[] Points = Build();
    private int _frame;
    private double _trim;
    public bool Done => _frame >= Points.Length * FramesPerPoint;
    public double Progress => Math.Min(1, _frame / (double)(Points.Length * FramesPerPoint));
    public (int Rpm, int Pedal) Point => Points[Math.Min(Points.Length - 1, _frame / FramesPerPoint)];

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

    /// <summary>Pedal and brake for the next frame.</summary>
    public (double Pedal, double Brake) Next(Frame? last)
    {
        var (rpm, pedal) = Point;
        if (_frame % FramesPerPoint == 0) _trim = 0;
        _frame++;
        if (rpm == 0 || last == null) return (0, 0);
        double e = last.Rpm - rpm;
        _trim = Math.Clamp(_trim + e * .01, -40, 40);
        return (pedal, Math.Clamp(last.Net + e * .3 + _trim * .3, 0, 390));
    }
}
