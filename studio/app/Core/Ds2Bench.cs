using System.Text.Json;

namespace MotronicApp;

/// <summary>
/// Full Online for MS41 and MS41.3 on the BENCH. The factory program carries our addition (data/live41.py): it works from copies of its main tables in RAM, the factory question of the
/// workshop tester 07 00 (DS2, 8E1) may write them, the line is opened at the factory's 9600 baud and goes over to 187500, and the program sends the cells of the map tracker by itself
/// a hundred times a second. An edit stops that stream, is compared with the RAM before and read back after; on any difference the old numbers go back. Then the stream goes on.
/// The program lets a tester in only below 2000 rpm, so the line is opened with the ignition on.
/// Only VirtualEcu makes one of these, and it speaks to nothing but the emulated line: nothing written here reaches a real ECU.
/// </summary>
public sealed class Ds2Bench
{
    public const int Factory = 9600, Fast = 187500, Most = 200;
    /// <summary>In RAM: the speed after the next answer, 12 MHz / 32 / (byte + 1), and behind it whether the stream runs.</summary>
    private const int Speed = 0xE31E;
    private readonly Func<string, string> _command;
    private readonly Block _b;
    private readonly int _cells;
    private readonly List<byte> _rest = new();
    private readonly Queue<double> _good = new();
    private bool _streams;
    private int _count = -1;
    public int Baud { get; private set; } = Factory;
    public string Mark { get; }
    public int Writes { get; private set; }
    public int Lost { get; private set; }
    /// <summary>The cells of the last frame, in the order of the catalogue ("watch"). Empty until the first one.</summary>
    public string Track { get; private set; } = "";
    public Ds2Bench(Block b, Func<string, string> command)
    {
        _b = b; _command = command; string want = ZeroCal.Kits.First(k => k.Block == b.Id).Mark;
        using (var d = JsonDocument.Parse(b.Json)) _cells = d.RootElement.GetProperty("proto").GetProperty("watch").EnumerateArray().Sum(x => x[1].GetInt32());
        Mark = System.Text.Encoding.ASCII.GetString(Peek(0x3E000, 16)).TrimEnd('\0');
        if (Mark != want) throw new IOException($"В ЭБУ другая программа: ждали {want}, а в чипе «{Mark}».");
        Stream(true); Baud = Fast; // the answer to this one still came at 9600
    }
    /// <summary>The body of the answer behind its acknowledge A0, or null.</summary>
    private byte[]? Ask(params byte[] body) => Whole(body) is [0xA0, ..] r ? r[1..] : null;
    /// <summary>The body of the answer. A question that meets a frame of the stream is lost, so it is asked again at another moment.</summary>
    private byte[]? Whole(byte[] body)
    {
        for (int k = 0, tries = _streams ? 40 : 4; k < tries; k++)
        {
            string r = _command(FormattableString.Invariant($"DS2 {Convert.ToHexString(body).ToLowerInvariant()} {(_streams ? k * 7 % 11 : 2)} {(_streams ? 30 : 700)}")); if (!r.StartsWith("DS2 12", StringComparison.Ordinal)) continue;
            var a = Convert.FromHexString(r[4..].Trim()); if (a.Length < 4 || a[1] != a.Length) return null;
            _streams = false; return a[2..^1];
        }
        return null;
    }
    /// <summary>A question of the workshop page: the factory's own commands answer here as before. After 9F, the end of the talk, the stream is opened again like after any other question.</summary>
    public byte[]? Question(byte[] body) { try { return Whole(body); } finally { Stream(true); } }
    private byte[] Peek(int at, int len)
    {
        var o = new byte[len];
        for (int i = 0; i < len; i += Most)
        {
            int n = Math.Min(Most, len - i), a = at + i; var d = Ask(6, 0, (byte)(a >> 16), (byte)(a >> 8), (byte)a, (byte)n);
            (d?.Length == n ? d : throw new IOException("ЭБУ не ответил на чтение по K-Line.")).CopyTo(o, i);
        }
        return o;
    }
    private void Poke(int at, byte[] v)
    {
        for (int i = 0; i < v.Length; i += Most)
        {
            var part = v.Skip(i).Take(Most).ToArray(); int a = at + i; var d = Ask(new byte[] { 7, 0, (byte)(a >> 16), (byte)(a >> 8), (byte)a, (byte)part.Length }.Concat(part).ToArray());
            if (d is not { Length: > 0 } || d[^1] != 1) throw new IOException("ЭБУ не принял запись по K-Line.");
        }
    }
    private void Stream(bool on) { Poke(Speed, new byte[] { 12_000_000 / 32 / Fast - 1, (byte)(on ? 1 : 0) }); _streams = on; _count = -1; _rest.Clear(); }
    public static string NotInRam => "Эту таблицу ЭБУ читает из чипа, в памяти её нет, и на ходу её не поправить. Остановите стенд или запустите его с заводской прошивкой.";
    private int Place(int addr, int len) => FrameBench.Ram(_b, addr, len) is >= 0 and var r ? r : throw new InvalidOperationException(NotInRam);
    /// <summary>File addresses, as the project has them.</summary>
    public byte[] Read(int addr, int len) { int r = Place(addr, len); try { return Peek(r, len); } finally { Stream(true); } }
    public void Write(int addr, byte[] expected, byte[] next)
    {
        int r = Place(addr, next.Length);
        try
        {
            if (!Peek(r, next.Length).AsSpan().SequenceEqual(expected)) throw new IOException("В ЭБУ другие значения, запись отменена.");
            try { Poke(r, next); if (!Peek(r, next.Length).AsSpan().SequenceEqual(next)) throw new IOException("ЭБУ не подтвердил запись: прочитано другое."); Writes++; }
            catch (IOException) { try { Poke(r, expected); } catch (IOException) { } throw; }
        }
        finally { Stream(true); }
    }
    /// <summary>What the line has brought: frames 12, length, 5A, a counter, the cells, the sum of all by XOR.</summary>
    public void Take(double now, byte[] got)
    {
        _rest.AddRange(got); int i = 0, whole = _cells + 5;
        for (; i + whole <= _rest.Count; i++)
        {
            if (_rest[i] != 0x12 || _rest[i + 1] != whole || _rest[i + 2] != 0x5A) continue;
            int x = 0; for (int k = 0; k < whole; k++) x ^= _rest[i + k]; if (x != 0) continue;
            int n = _rest[i + 3]; if (_count >= 0) Lost += (n - _count - 1) & 255; _count = n;
            Track = Convert.ToHexString(_rest.GetRange(i + 4, _cells).ToArray()).ToLowerInvariant(); _good.Enqueue(now); i += whole - 1;
        }
        _rest.RemoveRange(0, Math.Min(i, _rest.Count)); while (_good.Count > 0 && now - _good.Peek() > 5) _good.Dequeue();
        if (_streams && now - _heard > 1 && _good.Count == 0 && double.IsFinite(_heard)) { _heard = now; Stream(true); } else if (_good.Count > 0 || !double.IsFinite(_heard)) _heard = now;
    }
    private double _heard = double.NaN;
    public object View => new { baud = Baud, mark = Mark, writes = Writes, live = true, lost = Lost, rate = Math.Round(_good.Count / 5.0, 1) };
}
