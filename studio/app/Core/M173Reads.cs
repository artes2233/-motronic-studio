using System.Diagnostics;

namespace MotronicApp;

public sealed partial class Session
{
    public sealed record ReadInputs(int Revision, int[] Adc, int Rpm = 0);
    private int _observing173;
    public object Read173(ReadInputs x)
    {
        if (Interlocked.Exchange(ref _observing173, 1) != 0)
            throw new InvalidOperationException("Идёт чтение карт.");
        try
        {
            byte[] image;
            lock (_gate)
            {
                Free("запустите наблюдение");
                if (_fw.Revision != x.Revision || _fw.Late is not { Pair: true, Checksum: true, KnownCode: true })
                    throw new InvalidOperationException("Проверьте версию проекта, маркировку, код и сумму исходного файла.");
                if (x.Adc is not { Length: 6 } || x.Adc.Any(v => v < 0 || v > 255))
                    throw new InvalidOperationException("Требуются шесть кодов АЦП от 0 до 255.");
                image = _fw.Export(); // checksummed project copy only
                if (x.Rpm < 0 || x.Rpm > 7000) throw new InvalidOperationException("Диапазон ДПКВ 0–7000 об/мин.");
            }
            if (!Res.Has("worker")) throw new InvalidOperationException("В этой сборке нет процессора стенда.");
            using var proc = Process.Start(new ProcessStartInfo(Res.Unpack("worker", "worker.exe"), "--m173-reads")
            {
                UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = true, RedirectStandardOutput = true
            }) ?? throw new InvalidOperationException("Не удалось запустить процессор.");
            var output = proc.StandardOutput.ReadToEndAsync();
            var input = Task.Run(async () =>
            {
                using var stream = proc.StandardInput;
                await stream.WriteLineAsync(Convert.ToHexString(image) + " " + string.Join(" ", x.Adc) + " " + x.Rpm);
            });
            if (!proc.WaitForExit(10000))
            {
                proc.Kill();
                throw new InvalidOperationException("Процессор не закончил прогон за 10 секунд.");
            }
            input.GetAwaiter().GetResult();
            if (proc.ExitCode != 0) throw new InvalidOperationException("Неполная трасса MOVC. Подсветка сброшена.");
            var trace = output.GetAwaiter().GetResult();
            lock (_gate)
            {
                Free("повторите наблюдение");
                if (_fw.Revision != x.Revision) throw new InvalidOperationException("Проект изменился. Повторите прогон.");
                return new { revision = x.Revision, run = Guid.NewGuid().ToString("N"), trace };
            }
        }
        finally { Interlocked.Exchange(ref _observing173, 0); }
    }
}
