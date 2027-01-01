using System.Diagnostics;
using System.Reflection;
using System.Security.Cryptography;
using MotronicApp;

const string Resource = "race.payload";
var payload = Res.Bytes(Resource);
string sha = Convert.ToHexString(SHA256.HashData(payload))[..16].ToLowerInvariant();
string cache = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "MotronicStudio", "bench", sha);

if (args.Length == 3 && args[0] == "--client")
{
    var clock = Stopwatch.StartNew();
    while (!File.Exists(args[2]))
    {
        if (clock.Elapsed > TimeSpan.FromSeconds(15)) throw new TimeoutException("Barrier not released");
        Thread.Sleep(2);
    }
    string result = Res.Unpack(Resource, args[1]);
    if (Path.GetFullPath(result) != Path.GetFullPath(Path.Combine(cache, args[1])) ||
        !File.ReadAllBytes(result).AsSpan().SequenceEqual(payload))
        throw new InvalidOperationException("Published path or bytes differ");
    return;
}

string unique = "unpack-test-" + Guid.NewGuid().ToString("N") + ".bin";
string resultPath = Path.Combine(cache, unique);
string barrier = Path.Combine(Path.GetTempPath(), Guid.NewGuid().ToString("N") + ".unpack-gate");
Directory.CreateDirectory(cache);
try
{
    if (File.Exists(resultPath)) throw new InvalidOperationException("Cache test entry is not empty");
    Race();
    Check();
    Console.WriteLine("PASS 12 simultaneous first opens, exact published resource");

    DateTime prior = File.GetLastWriteTimeUtc(resultPath);
    // Like a running Windows executable, this handle denies writing/deleting
    // and permits readers. Valid cache reuse must not try to publish another copy.
    using (var busy = new FileStream(resultPath, FileMode.Open, FileAccess.Read, FileShare.Read))
    {
        Race();
        Check();
        if (File.GetLastWriteTimeUtc(resultPath) != prior)
            throw new InvalidOperationException("Valid cached resource was rewritten");
    }
    Console.WriteLine("PASS 12 simultaneous reopens of valid read-locked entry, timestamp unchanged");

    File.WriteAllBytes(resultPath, new byte[] { 1, 2, 3 });
    Race();
    Check();
    Console.WriteLine("PASS 12 simultaneous reopens repair invalid cache exactly");

    if (Directory.EnumerateFiles(cache, "." + unique + ".*.tmp").Any())
        throw new InvalidOperationException("Temporary publication files remain");
    Console.WriteLine("PASS cleanup and isolation of resource cache entry");
}
finally
{
    File.Delete(barrier);
    File.Delete(resultPath);
}

void Check()
{
    if (!File.ReadAllBytes(resultPath).AsSpan().SequenceEqual(payload))
        throw new InvalidOperationException("Cache output differs from embedded bytes");
}
void Race()
{
    var children = new List<Process>();
    try
    {
        for (int n = 0; n < 12; n++)
        {
            string executable = Environment.ProcessPath ?? throw new InvalidOperationException("No process executable");
            var info = new ProcessStartInfo(executable) { UseShellExecute=false, RedirectStandardOutput=true, RedirectStandardError=true };
            if (string.Equals(Path.GetFileNameWithoutExtension(executable), "dotnet", StringComparison.OrdinalIgnoreCase))
                info.ArgumentList.Add(Assembly.GetExecutingAssembly().Location);
            info.ArgumentList.Add("--client");
            info.ArgumentList.Add(unique);
            info.ArgumentList.Add(barrier);
            children.Add(Process.Start(info) ?? throw new InvalidOperationException("Could not start test child"));
        }
        File.WriteAllText(barrier, "go");
        foreach (var p in children)
        {
            if (!p.WaitForExit(45000)) throw new TimeoutException("Child failed to finish");
            if (p.ExitCode != 0)
                throw new InvalidOperationException("Child failed " + p.ExitCode + ": " + p.StandardError.ReadToEnd() + p.StandardOutput.ReadToEnd());
        }
    }
    finally
    {
        foreach (var p in children)
        {
            if (!p.HasExited) p.Kill(entireProcessTree: true);
            p.Dispose();
        }
        File.Delete(barrier);
    }
}
