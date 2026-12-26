namespace MotronicApp;

/// <summary>
/// The samples of one table cell or one point of the MAF curve: the mean, and how far it can be trusted.
/// Samples of one stay in the cell look alike, so a long stay says less than coming back: every stay ("visit") is kept apart.
/// A sample far from the rest counts for less, so one odd moment does not move the cell.
/// </summary>
public sealed class Stat
{
    private sealed class Visit { public double W, S, Q, From, To; }
    /// <summary>The answer counts as the same when a repeated drive gives it within this much.</summary>
    public const double Same = .02;
    // Guesses, not measurements: until there are several visits, two drives are taken to differ by 2 % (as much as two readings would weigh).
    private const double Differ = .02, DifferN = 2;
    private const double Second = 12.5;     // weight of one second in the middle of a cell; within a second samples are not independent
    private const double Away = 3, Long = 30; // seconds outside the cell that end a visit; a long steady stay is cut in pieces
    private const int Keep = 6; // older visits are forgotten, so a slow change is followed
    private readonly List<Visit> _v = new();
    private readonly double _cap;
    public Stat(double cap) => _cap = cap;

    public double W { get; private set; }
    private double S => _v.Sum(v => v.S);
    public double Mean => W > 0 ? S / W : 1;
    public int Visits => _v.Count;
    /// <summary>Sum of squares around the mean of everything, for telling a wrong curve from wrong tables.</summary>
    public double Scatter { get { double m = Mean; return Math.Max(0, _v.Sum(v => v.Q) - W * m * m); } }
    /// <summary>Scatter inside the visits, as a deviation.</summary>
    public double Inside => W > 0 ? Math.Sqrt(Math.Max(0, _v.Sum(v => v.Q - v.S * v.S / v.W)) / W) : 0;

    public void Clear() { _v.Clear(); W = 0; }
    public void Add(double t, double x, double w)
    {
        if (W >= 5) { double far = Math.Abs(x - Mean), sd = 2.5 * Math.Max(.02, Inside); if (far > sd) w *= sd / far; }
        var v = _v.Count > 0 ? _v[^1] : null;
        if (v == null || t < v.To || t - v.To > Away || t - v.From > Long) { _v.Add(v = new Visit { From = t }); if (_v.Count > Keep) _v.RemoveAt(0); }
        if (v.W > _cap) { v.W *= .5; v.S *= .5; v.Q *= .5; } // a long stay must not outweigh the others, and its end counts for more than its beginning
        v.To = t; v.W += w; v.S += w * x; v.Q += w * x * x; W = _v.Sum(o => o.W);
    }

    /// <summary>Visits that carry weight: one long and one very short are not two.</summary>
    private double Real => W > 0 ? W * W / _v.Sum(v => v.W * v.W) : 0;
    private double Apart { get { double m = Mean; return W > 0 ? _v.Sum(v => v.W * Math.Pow(v.S / v.W - m, 2)) / W : 0; } }
    private double Between => (DifferN * Differ * Differ + Real * Apart) / (DifferN + Real - 1) / Real;
    private double Noise => Inside * Inside / (W / Second);
    /// <summary>How much the mean may be off, one standard deviation. 1 when there is nothing.</summary>
    public double Error => W > 0 ? Math.Sqrt(Between + Noise) : 1;
    /// <summary>Probability that a repeated drive gives the same answer within 2 %. It knows nothing of a sensor that lies all the time.</summary>
    public double Sure => W > 0 ? Within(Same, Error) : 0;
    public static double Within(double limit, double error) => error <= 0 ? 1 : Erf(limit / error / Math.Sqrt(2));
    /// <summary>What to do to be surer: more time, a steadier foot, one more drive, or find out why the drives disagree.</summary>
    public string Weak(double enough) => W < enough ? "few" : Sure >= .8 ? "" : Real >= 1.5 && Apart > 2 * Differ * Differ ? "apart" : Noise > Between ? "noise" : "once";

    private static double Erf(double x) // Abramowitz and Stegun 7.1.26, better than 2e-7
    {
        double t = 1 / (1 + .3275911 * x);
        return 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - .284496736) * t + .254829592) * t * Math.Exp(-x * x);
    }
}
