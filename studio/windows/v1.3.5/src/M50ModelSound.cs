using System;
using System.Runtime.InteropServices;
using System.Threading;

namespace MotronicNative
{
    /// <summary>Optional synthesized model sound. This class never reads an ECU and starts disabled.</summary>
    public sealed class M50ModelSound : IDisposable
    {
        private const int SampleRate = 24000, FramesPerBlock = 432, Blocks = 3;
        private static bool Windows { get { return Environment.OSVersion.Platform == PlatformID.Win32NT; } }
        private readonly object gate = new object();
        private readonly AutoResetEvent changed = new AutoResetEvent(false);
        private bool enabled, disposed;
        private double volume = .28, rpm, load;
        private bool running, starter;
        private int outputGeneration, stopGeneration;
        private Thread thread;
        private volatile bool hasOutput;

        public bool Enabled
        {
            get { lock (gate) return enabled; }
            set
            {
                lock (gate)
                {
                    if (disposed || enabled == value) return;
                    enabled = value;
                    outputGeneration++;
                    if (!enabled) hasOutput = false;
                    if (enabled && thread == null && Windows)
                    {
                        try
                        {
                            thread = new Thread(AudioLoop) { IsBackground = true, Name = "M50 model audio" };
                            thread.Start();
                        }
                        catch (InvalidOperationException) { thread = null; }
                    }
                    changed.Set();
                }
            }
        }

        /// <summary>Master level 0..1. Non-finite values mute.</summary>
        public double Volume
        {
            get { lock (gate) return volume; }
            set { lock (gate) { if (!disposed) { volume = Clamp(value, 1); changed.Set(); } } }
        }

        /// <summary>True only while the optional Windows playback stream is open.</summary>
        public bool HasOutput { get { return hasOutput; } }

        public void SetInput(double rpm, double loadFraction, bool running, bool starter)
        {
            lock (gate)
            {
                if (disposed) return;
                this.rpm = Clamp(rpm, 8200);
                load = Clamp(loadFraction, 1);
                this.running = running;
                this.starter = starter;
                if (enabled) changed.Set();
            }
        }

        /// <summary>Discard queued sound and clear the current model state. No driver call on the caller thread.</summary>
        public void Stop()
        {
            lock (gate)
            {
                if (disposed) return;
                running = starter = false;
                rpm = load = 0;
                stopGeneration++;
                hasOutput = false;
                changed.Set();
            }
        }

        public void Dispose()
        {
            lock (gate)
            {
                if (disposed) return;
                disposed = true;
                enabled = false;
                hasOutput = false;
                if (thread == null) changed.Close(); else changed.Set();
            }
        }

        private static double Clamp(double x, double max)
        {
            return Double.IsNaN(x) || Double.IsInfinity(x) || x < 0 ? 0 : Math.Min(x, max);
        }

        private struct State
        {
            internal bool Enabled, Disposed, Running, Starter;
            internal double Rpm, Load, Volume;
            internal int Version, StopVersion;
            internal bool Active { get { return Rpm > 0 && Volume > 0 && (Running || Starter); } }
        }

        private State Snapshot()
        {
            lock (gate)
                return new State { Enabled = enabled, Disposed = disposed, Running = running, Starter = starter,
                    Rpm = rpm, Load = load, Volume = volume, Version = outputGeneration, StopVersion = stopGeneration };
        }

        private void AudioLoop()
        {
            WaveOutput output = null;
            ModelPcm pcm = new ModelPcm();
            short[] samples = new short[FramesPerBlock];
            int failedVersion = Int32.MinValue, stopped = Int32.MinValue, activeVersion = Int32.MinValue;
            try
            {
                for (;;)
                {
                    State s = Snapshot();
                    if (s.Disposed) return;
                    if (!s.Enabled || stopped != s.StopVersion || activeVersion != s.Version)
                    {
                        CloseOutput(ref output);
                        stopped = s.StopVersion;
                        activeVersion = s.Version;
                        if (!s.Enabled) { changed.WaitOne(); continue; }
                    }
                    if (output == null)
                    {
                        if (!s.Active || failedVersion == s.Version) { changed.WaitOne(); continue; }
                        try { output = new WaveOutput(); }
                        catch (Exception) { failedVersion = s.Version; continue; }
                        State refreshed = Snapshot();
                        if (!refreshed.Enabled || refreshed.Disposed || refreshed.Version != s.Version ||
                            refreshed.StopVersion != s.StopVersion)
                        {
                            CloseOutput(ref output);
                            continue;
                        }
                        s = refreshed;
                        hasOutput = true;
                    }
                    if (!s.Active && pcm.IsQuiet)
                    {
                        CloseOutput(ref output);
                        changed.WaitOne();
                        continue;
                    }
                    bool sent = false;
                    try
                    {
                        for (int b = 0; b < Blocks; b++)
                            if (output.CanWrite(b))
                            {
                                pcm.Fill(samples, s.Rpm, s.Load, s.Running, s.Starter, s.Volume);
                                output.Write(b, samples);
                                sent = true;
                            }
                    }
                    catch (Exception)
                    {
                        CloseOutput(ref output);
                        failedVersion = s.Version;
                    }
                    if (!sent) changed.WaitOne(6);
                }
            }
            catch (Exception)
            {
                // The optional sound worker cannot terminate the model or the UI.
                hasOutput = false;
            }
            finally
            {
                CloseOutput(ref output);
                lock (gate) { if (disposed) changed.Close(); else thread = null; }
            }
        }

        private void CloseOutput(ref WaveOutput output)
        {
            hasOutput = false;
            if (output == null) return;
            try { output.Dispose(); }
            catch (Exception) { /* A driver failure never propagates to the model. */ }
            finally { output = null; }
        }

        /// <summary>The same phase-continuous monophonic generator used by playback and offline acceptance.</summary>
        internal sealed class ModelPcm
        {
            internal const int Rate = SampleRate;
            private const double Tau = Math.PI * 2;
            private static readonly double RpmStep = 1 - Math.Exp(-1.0 / (Rate * .040));
            private static readonly double LoadStep = 1 - Math.Exp(-1.0 / (Rate * .033));
            private static readonly double AttackStep = 1 - Math.Exp(-1.0 / (Rate * .026));
            private static readonly double ReleaseStep = 1 - Math.Exp(-1.0 / (Rate * .051));
            private double phase, crank, smoothRpm, smoothLoad, amplitude;
            internal bool IsQuiet { get { return amplitude < .00002; } }

            internal void Fill(short[] dest, double rpm, double load, bool running, bool starter, double volume)
            {
                rpm = Clamp(rpm, 8200);
                load = Clamp(load, 1);
                volume = Clamp(volume, 1);
                bool fires = running && rpm > 0;
                bool cranks = !running && starter && rpm > 0;
                double goal = (fires ? .21 + .48 * load : cranks ? .18 : 0) * volume;
                for (int i = 0; i < dest.Length; i++)
                {
                    smoothRpm += (rpm - smoothRpm) * RpmStep;
                    smoothLoad += (load - smoothLoad) * LoadStep;
                    amplitude += (goal - amplitude) * (goal > amplitude ? AttackStep : ReleaseStep);
                    if (amplitude < .00002 && goal == 0) amplitude = 0;
                    // Six cylinders, four stroke: three firing intervals per turn.
                    phase += smoothRpm * 3 / (60 * Rate);
                    crank += smoothRpm / (60 * Rate);
                    if (phase >= 1) phase -= 1;
                    if (crank >= 1) crank -= 1;
                    double a = phase * Tau;
                    // Bounded harmonic mix; load changes timbre. No sampled audio or physical units implied.
                    double shape = .46 * Math.Sin(a) + (.21 + .08 * smoothLoad) * Math.Sin(2 * a + .36)
                        + .12 * Math.Sin(3 * a - .24) + (.069 + .055 * smoothLoad) * Math.Sin(5 * a + .81)
                        + .038 * Math.Sin(7 * a) + .040 * Math.Sin(crank * Tau);
                    // |shape| <= 1.072, max amplitude .69, factor .87 leaves deterministic headroom.
                    dest[i] = (short)Math.Round(32767 * .87 * amplitude * shape);
                }
            }
        }

        private sealed class WaveOutput : IDisposable
        {
            private const uint WaveMapper = 0xffffffff, Done = 1;
            private static readonly int HeaderSize = Marshal.SizeOf(typeof(WaveHeader));
            private static readonly int FlagsOffset = Marshal.OffsetOf(typeof(WaveHeader), "Flags").ToInt32();
            private sealed class Block { internal IntPtr Data, Header; internal bool Prepared, Queued; }
            private readonly Block[] buffer = new Block[Blocks];
            private IntPtr device;

            internal WaveOutput()
            {
                WaveFormat fmt = new WaveFormat { Tag = 1, Channels = 1, Samples = SampleRate,
                    BytesPerSecond = SampleRate * 2, Align = 2, Bits = 16, ExtraSize = 0 };
                uint result = waveOutOpen(out device, WaveMapper, ref fmt, IntPtr.Zero, IntPtr.Zero, 0);
                if (result != 0) { device = IntPtr.Zero; throw new InvalidOperationException("Optional waveOut unavailable."); }
                try
                {
                    for (int i = 0; i < Blocks; i++)
                    {
                        Block b = new Block();
                        buffer[i] = b;
                        b.Data = Marshal.AllocHGlobal(FramesPerBlock * 2);
                        b.Header = Marshal.AllocHGlobal(HeaderSize);
                        Marshal.StructureToPtr(new WaveHeader { Data = b.Data, Length = FramesPerBlock * 2 }, b.Header, false);
                        Check(waveOutPrepareHeader(device, b.Header, (uint)HeaderSize));
                        b.Prepared = true;
                    }
                }
                catch { Dispose(); throw; }
            }

            internal bool CanWrite(int i)
            {
                Block b = buffer[i];
                return !b.Queued || ((uint)Marshal.ReadInt32(b.Header, FlagsOffset) & Done) != 0;
            }

            internal void Write(int i, short[] samples)
            {
                Block b = buffer[i];
                Marshal.Copy(samples, 0, b.Data, FramesPerBlock);
                Check(waveOutWrite(device, b.Header, (uint)HeaderSize));
                b.Queued = true;
            }

            public void Dispose()
            {
                if (device == IntPtr.Zero) return;
                waveOutReset(device);
                foreach (Block b in buffer)
                    if (b != null && b.Prepared &&
                        waveOutUnprepareHeader(device, b.Header, (uint)HeaderSize) == 0) b.Prepared = false;
                bool closed = waveOutClose(device) == 0;
                foreach (Block b in buffer)
                    if (b != null && (!b.Prepared || closed))
                    {
                        if (b.Header != IntPtr.Zero) Marshal.FreeHGlobal(b.Header);
                        if (b.Data != IntPtr.Zero) Marshal.FreeHGlobal(b.Data);
                    }
                // Never free a buffer a failing native driver might still own.
                device = IntPtr.Zero;
            }

            private static void Check(uint code)
            {
                if (code != 0) throw new InvalidOperationException("Optional waveOut failed.");
            }

            [StructLayout(LayoutKind.Sequential, Pack = 2)]
            private struct WaveFormat
            {
                public ushort Tag, Channels;
                public uint Samples, BytesPerSecond;
                public ushort Align, Bits, ExtraSize;
            }

            [StructLayout(LayoutKind.Sequential)]
            private struct WaveHeader
            {
                public IntPtr Data;
                public uint Length, Recorded;
                public UIntPtr User;
                public uint Flags, Loops;
                public IntPtr Next;
                public UIntPtr Reserved;
            }

            [DllImport("winmm.dll", ExactSpelling = true)]
            private static extern uint waveOutOpen(out IntPtr device, uint index, ref WaveFormat format,
                                                   IntPtr callback, IntPtr instance, uint flags);
            [DllImport("winmm.dll", ExactSpelling = true)]
            private static extern uint waveOutPrepareHeader(IntPtr device, IntPtr header, uint size);
            [DllImport("winmm.dll", ExactSpelling = true)]
            private static extern uint waveOutWrite(IntPtr device, IntPtr header, uint size);
            [DllImport("winmm.dll", ExactSpelling = true)]
            private static extern uint waveOutReset(IntPtr device);
            [DllImport("winmm.dll", ExactSpelling = true)]
            private static extern uint waveOutUnprepareHeader(IntPtr device, IntPtr header, uint size);
            [DllImport("winmm.dll", ExactSpelling = true)]
            private static extern uint waveOutClose(IntPtr device);
        }
    }
}
