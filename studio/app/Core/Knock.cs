namespace MotronicApp;

/// <summary>
/// What the ECU itself does against knock: by how many degrees it holds the spark of every cylinder back at this moment. Only the blocks with knock sensors: the 413 family, the V8, MS40 and MS41.
/// Bosch: the memory for the present zone of speed and load (or one common number while the sensors are off) plus the quick part after a jump of load, 0.75 degrees a step.
/// The bytes stand behind the registers in every track: zone and common number, the quick part two bytes a cylinder, the row of the memory. MS40: one signed byte a cylinder, 0.375 degrees. MS41: the bench says it itself, see ms41.inc.
/// Names: the cylinders in the order of the program. On Bosch it starts with the second one of the firing order; for the V8 that is taken over from the 413, not proven.
/// </summary>
public sealed record KnockCells(int Zone, int Jump, int Cylinders)
{
    /// <summary>The memory: 21 rows, one for each zone and a last one for a cold engine.</summary>
    public const int Memory = 0x11EC;
    /// <summary>Where the bytes begin in the track of the frame programs, of MS40.</summary>
    public const int At = 68, AtMs40 = 56;
    public string[] Names => Jump == 0 ? new[] { "1", "5", "3", "6", "2", "4" } : Cylinders == 8 ? new[] { "5", "4", "8", "6", "3", "7", "2", "1" } : new[] { "5", "3", "6", "2", "4", "1" };

    public double[]? Read(string track)
    {
        int B(int i) => track.Length >= i * 2 + 2 && track[i * 2] != '-' ? Convert.ToInt32(track.Substring(i * 2, 2), 16) : -1;
        var o = new double[Cylinders];
        if (Jump == 0)
        {
            for (int i = 0; i < Cylinders; i++) { int v = B(AtMs40 + i); if (v < 0) return null; o[i] = Math.Max(0, -(sbyte)v * .375); }
            return o;
        }
        int flags = B(0xC5 - 0xAE), common = B(At + 3); bool off = flags >= 0 && (flags & 0x80) != 0;
        for (int i = 0; i < Cylinders; i++)
        {
            int slow = off ? common : B(At + 20 + i), quick = B(At + 4 + 2 * i); if (slow < 0) return null; // the quick part lives a few turns only, the fast mode leaves it out
            o[i] = .75 * (slow + Math.Max(0, quick));
        }
        return o;
    }
}
