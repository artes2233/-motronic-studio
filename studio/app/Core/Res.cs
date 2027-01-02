using System.Reflection;
using System.Security.Cryptography;

namespace MotronicApp;

public static class Res
{
    public static bool Has(string name) => Assembly.GetExecutingAssembly().GetManifestResourceInfo(name) != null;
    public static byte[] Bytes(string name)
    {
        using var s = Assembly.GetExecutingAssembly().GetManifestResourceStream(name)
            ?? throw new FileNotFoundException("В сборке нет ресурса " + name);
        using var m = new MemoryStream();
        s.CopyTo(m);
        return m.ToArray();
    }

    /// <summary>Unpack an embedded file into a content-addressed folder; reuse it only when the bytes match.</summary>
    public static string Unpack(string name, string fileName)
    {
        byte[] data = Bytes(name);
        string sha = Convert.ToHexString(SHA256.HashData(data))[..16].ToLowerInvariant();
        string bench = Environment.GetEnvironmentVariable("MOTRONIC_BENCH_CACHE") ??
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "MotronicStudio", "bench");
        string dir = Path.Combine(bench, sha);
        string file = Path.Combine(dir, fileName);
        if (File.Exists(file) && File.ReadAllBytes(file).AsSpan().SequenceEqual(data)) return file;
        Directory.CreateDirectory(dir);
        File.WriteAllBytes(file, data);
#if NET8_0_OR_GREATER
        if (!OperatingSystem.IsWindows() && name == "worker")
            File.SetUnixFileMode(file, UnixFileMode.UserRead | UnixFileMode.UserWrite | UnixFileMode.UserExecute);
#endif
        return file;
    }
}
