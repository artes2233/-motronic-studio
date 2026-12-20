using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using MotronicNative;

internal static class OfflinePcmCheck
{
    private const int Rate = M50ModelSound.ModelPcm.Rate;
    private static void Need(bool ok, string label)
    {
        if (!ok) throw new InvalidOperationException(label);
    }

    private static void Main(string[] args)
    {
        using (var output = new M50ModelSound())
        {
            Need(!output.Enabled && !output.HasOutput, "disabled by default");
            output.SetInput(850, .27, true, false);
            Need(!output.HasOutput, "SetInput never opts in");
            output.Volume = Double.NaN;
            Need(output.Volume == 0, "non-finite volume muted");
            output.Volume = 2;
            Need(output.Volume == 1, "volume capped");
            output.Stop();
            Need(!output.HasOutput, "Stop does not open output");
            output.Dispose();
            output.SetInput(Double.NaN, Double.NaN, false, false);
        }
        var a = new M50ModelSound.ModelPcm();
        var b = new M50ModelSound.ModelPcm();
        short[] contiguous = new short[4800];
        a.Fill(contiguous, 850, .14, true, false, .55);
        for (int k = 0; k < 16; k++)
        {
            short[] chunk = new short[300];
            b.Fill(chunk, 850, .14, true, false, .55);
            for (int i = 0; i < chunk.Length; i++)
                Need(chunk[i] == contiguous[k * 300 + i], "sample split continuity");
        }

        var pcm = new M50ModelSound.ModelPcm();
        var clips = new List<short[]>();
        short[] idle = Add(clips, pcm, .80, 850, .15, true, false, .60);
        Add(clips, pcm, .22, 2200, .65, true, false, .60);
        short[] blip = Add(clips, pcm, .65, 3400, .82, true, false, .60);
        Add(clips, pcm, .22, 1650, .10, true, false, .60);
        short[] release = Add(clips, pcm, .80, 850, .03, true, false, .60);
        short[] quiet = Add(clips, pcm, .85, 0, 0, false, false, .60);
        short[] starter = Add(new List<short[]>(), new M50ModelSound.ModelPcm(), .50, 190, 0, false, true, .6);
        short[] max = Add(new List<short[]>(), new M50ModelSound.ModelPcm(), .50, 8200, 1, true, false, 1);
        double fIdle = Estimate(idle, 42.5), fBlip = Estimate(blip, 170), fEnd = Estimate(release, 42.5);
        int peak = Peak(max, 0);
        Need(Math.Abs(fIdle - 42.5) < 1 && Math.Abs(fBlip - 170) < 2 && Math.Abs(fEnd - 42.5) < 1, "model pitch order");
        Need(Peak(blip, 0) > Peak(idle, 0) && Peak(blip, 0) > Peak(release, 0), "load envelope");
        Need(Peak(quiet, quiet.Length - Rate / 10) == 0 && pcm.IsQuiet, "silent tail");
        Need(Peak(starter, 0) > 0, "starter input");
        Need(peak > 5000 && peak < 24000, "headroom at 8200 and max level");
        WriteWave(args[0], clips);
        Console.WriteLine("PASS disabled default; no device opened; 4800 exactly split samples; starter branch audible in PCM");
        Console.WriteLine("PASS idle {0:F2} Hz, blip {1:F2} Hz, release {2:F2} Hz, final 100ms all PCM zero; peak {3}/32767 (8200 rpm; volume and load 1)",
                          fIdle, fBlip, fEnd, peak);
    }

    private static short[] Add(List<short[]> stages, M50ModelSound.ModelPcm pcm, double seconds,
                               double rpm, double load, bool running, bool starter, double volume)
    {
        short[] samples = new short[(int)Math.Round(Rate * seconds)];
        pcm.Fill(samples, rpm, load, running, starter, volume);
        stages.Add(samples);
        return samples;
    }

    private static int Peak(short[] data, int start)
    {
        int peak = 0;
        for (int i = start; i < data.Length; i++) peak = Math.Max(peak, Math.Abs((int)data[i]));
        return peak;
    }

    private static double Estimate(short[] x, double expected)
    {
        int baseLag = (int)Math.Round(Rate / expected), best = baseLag;
        double bestCoef = 0;
        int start = x.Length - Rate / 5;
        for (int p = (int)(baseLag * .88); p <= baseLag * 1.12; p++)
        {
            double corr = 0, a = 0, b = 0;
            for (int i = start; i < x.Length - p; i++)
            {
                double u = x[i], v = x[i + p];
                corr += u * v;
                a += u * u;
                b += v * v;
            }
            double coef = corr / Math.Sqrt(a * b);
            if (coef > bestCoef) { bestCoef = coef; best = p; }
        }
        return (double)Rate / best;
    }

    private static void WriteWave(string path, List<short[]> stages)
    {
        int n = 0;
        foreach (short[] group in stages) n += group.Length;
        using (var stream = File.Open(path, FileMode.CreateNew))
        using (var w = new BinaryWriter(stream, Encoding.ASCII))
        {
            w.Write(Encoding.ASCII.GetBytes("RIFF"));
            w.Write(36 + 2 * n);
            w.Write(Encoding.ASCII.GetBytes("WAVEfmt "));
            w.Write(16); w.Write((short)1); w.Write((short)1);
            w.Write(Rate); w.Write(Rate * 2); w.Write((short)2); w.Write((short)16);
            w.Write(Encoding.ASCII.GetBytes("data")); w.Write(2 * n);
            foreach (short[] group in stages) foreach (short v in group) w.Write(v);
        }
    }
}
