namespace MotronicApp;

/// <summary>
/// The gear, told from the engine speed and the road speed read at the same moment. Five gears of the E34 525i: ZF S5D 320Z 4,21 2,49 1,66 1,24 1,00; the Getrag 250 differs by less than two percent.
/// The first car (28.12.2026) fitted the fourth three times out of three, 6 % off, which a smaller tyre explains; between two gears lie at least 20 %, so 10 % either way is still that gear.
/// </summary>
public static class Gears
{
    private static readonly double[] Ratio = { 4.21, 2.49, 1.66, 1.24, 1.00 };
    /// <summary>One turn of the wheel, m: 205/65 R15 and its like.</summary>
    private const double Turn = 1.99;
    public const double Final = 3.23;
    /// <summary>1 to 5, or 0: neutral, the clutch, or too slow to tell.</summary>
    public static int Of(double rpm, double kmh, double final = Final)
    {
        if (!(kmh >= 8) || !(rpm >= 900) || final <= 0) return 0;
        double r = rpm / kmh * 60 * Turn / 1000 / final; int best = 0; for (int i = 1; i < Ratio.Length; i++) if (Math.Abs(Math.Log(r / Ratio[i])) < Math.Abs(Math.Log(r / Ratio[best]))) best = i;
        return Math.Abs(r / Ratio[best] - 1) <= .1 ? best + 1 : 0;
    }
}
