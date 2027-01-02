using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Threading;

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
        // Multiple application/test-host processes can unpack the same embedded file.
        // Serialize validation and publication per cache path, not just within a process.
        string pathKey = Path.GetFullPath(file);
        if (OperatingSystem.IsWindows()) pathKey = pathKey.ToUpperInvariant();
        string mutexName = "MotronicStudio.Unpack." + Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(pathKey)));
        using var gate = new Mutex(false, mutexName);
        bool acquired = false;
        try
        {
            try { acquired = gate.WaitOne(TimeSpan.FromSeconds(30)); }
            catch (AbandonedMutexException) { acquired = true; }
            if (!acquired) throw new IOException("Не удалось дождаться подготовки ресурса " + name);

            // Never rewrite a valid executable: another process may be using it.
            if (File.Exists(file) && File.ReadAllBytes(file).AsSpan().SequenceEqual(data)) return file;
            Directory.CreateDirectory(dir);
            string temp = Path.Combine(dir, "." + fileName + "." + Guid.NewGuid().ToString("N") + ".tmp");
            try
            {
                File.WriteAllBytes(temp, data);
#if NET8_0_OR_GREATER
                if (!OperatingSystem.IsWindows() && name == "worker")
                    File.SetUnixFileMode(temp, UnixFileMode.UserRead | UnixFileMode.UserWrite | UnixFileMode.UserExecute);
#endif
                // Same directory: publish only complete bytes. Existing invalid cache
                // entries are replaced, but if the OS forbids that the error is real.
                File.Move(temp, file, overwrite: true);
            }
            finally { if (File.Exists(temp)) File.Delete(temp); }
            return file;
        }
        finally { if (acquired) gate.ReleaseMutex(); }
    }
}
