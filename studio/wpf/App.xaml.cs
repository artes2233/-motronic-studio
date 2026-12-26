using System;
using System.IO;
using System.Windows;
using System.Windows.Threading;

namespace MotronicStudio.Wpf;

public partial class App : Application
{
    protected override void OnStartup(StartupEventArgs e)
    {
        DispatcherUnhandledException += OnFatalUiException;
        base.OnStartup(e);
    }

    private void OnFatalUiException(object sender, DispatcherUnhandledExceptionEventArgs e)
    {
        // Only safe support metadata; do not persist exception message, stack, project
        // data, paths from the exception, or any device/session payload.
        try
        {
            var dir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "MotronicStudio");
            Directory.CreateDirectory(dir);
            File.AppendAllText(Path.Combine(dir, "crash.log"),
                $"{DateTimeOffset.UtcNow:O} {e.Exception.GetType().Name} 0x{e.Exception.HResult:X8}{Environment.NewLine}");
        }
        catch { /* A support log is optional; a fatal startup is not. */ }
        e.Handled = true;
        Shutdown(1);
    }
}
