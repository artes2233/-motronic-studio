using System.Diagnostics;
using System.Text.Json;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace MotronicApp;

internal static class Program
{
    private static readonly string Home = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "MotronicStudio", "app");

    [STAThread]
    private static int Main(string[] args)
    {
        ApplicationConfiguration.Initialize();
        string? smoke = args.FirstOrDefault(a => a.StartsWith("--smoke=", StringComparison.Ordinal))?["--smoke=".Length..];
        using var once = new Mutex(true, @"Local\MotronicStudio.App", out bool first);
        if (!first) { MessageBox.Show("Motronic Studio уже открыта.", "Motronic Studio"); return 0; }
        Server? server = null;
        try
        {
            // A fixed port keeps browser-side preferences (theme, last map) between runs.
            server = Task.Run(async () =>
            {
                foreach (int port in new[] { 47951, 0 })
                {
                    var s = new Server(port);
                    try { await s.StartAsync(); return s; }
                    catch (IOException) when (port != 0) { await s.DisposeAsync(); }
                }
                throw new IOException("Не удалось запустить внутренний сервер программы.");
            }).GetAwaiter().GetResult();
            using var form = new MainForm(server.Url, Path.Combine(Home, "WebView2"), smoke);
            Application.Run(form);
            return form.ExitCode;
        }
        catch (Exception e)
        {
            if (smoke != null) { Directory.CreateDirectory(smoke); File.WriteAllText(Path.Combine(smoke, "error.txt"), e.ToString()); }
            else MessageBox.Show(e.Message, "Motronic Studio не запустилась", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
        finally { if (server != null) Task.Run(async () => await server.DisposeAsync()).Wait(5000); }
    }
}

internal sealed class MainForm : Form
{
    private readonly WebView2 _web = new() { Dock = DockStyle.Fill, DefaultBackgroundColor = Color.FromArgb(0x16, 0x19, 0x1d) };
    private readonly string? _smoke;
    public int ExitCode { get; private set; }

    public MainForm(string url, string profile, string? smoke)
    {
        _smoke = smoke;
        Text = "Motronic Studio";
        BackColor = Color.FromArgb(0x16, 0x19, 0x1d);
        MinimumSize = new Size(1020, 640);
        var area = Screen.PrimaryScreen?.WorkingArea ?? new Rectangle(0, 0, 1440, 860);
        ClientSize = new Size(Math.Min(1440, area.Width - 40), Math.Min(860, area.Height - 60));
        StartPosition = FormStartPosition.CenterScreen;
        Controls.Add(_web);
        Shown += async (_, _) => await OpenAsync(url, profile);
    }

    private async Task OpenAsync(string url, string profile)
    {
        try
        {
            var env = await CoreWebView2Environment.CreateAsync(null, profile);
            await _web.EnsureCoreWebView2Async(env);
            var core = _web.CoreWebView2;
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.AreDefaultContextMenusEnabled = false;
            core.Settings.IsStatusBarEnabled = false;
            core.Settings.AreBrowserAcceleratorKeysEnabled = false;
            core.NewWindowRequested += (_, e) => e.Handled = true;
            core.NavigationStarting += (_, e) => { if (!e.Uri.StartsWith(url + "/", StringComparison.Ordinal)) e.Cancel = true; };
            _web.Source = new Uri(url + "/");
            if (_smoke != null) await SmokeAsync();
        }
        catch (WebView2RuntimeNotFoundException) when (_smoke == null)
        {
            const string link = "https://go.microsoft.com/fwlink/p/?LinkId=2124703";
            var answer = MessageBox.Show("Для своего окна программе нужен компонент Microsoft WebView2.\n\nДа: открыть страницу загрузки.\nНет: работать в обычном браузере (Chrome, Edge или Firefox).", "Motronic Studio", MessageBoxButtons.YesNoCancel);
            if (answer == DialogResult.No) { InBrowser(url); return; }
            if (answer == DialogResult.Yes) Process.Start(new ProcessStartInfo(link) { UseShellExecute = true });
            ExitCode = 1; Close();
        }
        catch (Exception e)
        {
            ExitCode = 1;
            if (_smoke != null) { Directory.CreateDirectory(_smoke); File.WriteAllText(Path.Combine(_smoke, "error.txt"), e.ToString()); }
            else MessageBox.Show(e.Message, "Motronic Studio", MessageBoxButtons.OK, MessageBoxIcon.Error);
            Close();
        }
    }

    /// <summary>Without WebView2 the same page opens in the browser. This window stays: closing it ends the program and switches the bench off.</summary>
    private void InBrowser(string url)
    {
        Controls.Clear();
        MinimumSize = new Size(420, 170); ClientSize = new Size(460, 150);
        var open = new Button { Text = "Открыть ещё раз", AutoSize = true, Left = 20, Top = 96 };
        open.Click += (_, _) => Process.Start(new ProcessStartInfo(url + "/") { UseShellExecute = true });
        BackColor = SystemColors.Control;
        Controls.Add(new Label { Text = "Motronic Studio открыта в браузере.\nНе закрывайте это окно: вместе с ним программа выключится.", AutoSize = true, Left = 20, Top = 24 });
        Controls.Add(open);
        open.PerformClick();
    }

    /// <summary>Release gate: this very EXE opens its window, starts the 7951, edits a map and saves a picture.</summary>
    private async Task SmokeAsync()
    {
        Directory.CreateDirectory(_smoke!);
        async Task<bool> Js(string e) => JsonSerializer.Deserialize<bool>(await _web.CoreWebView2.ExecuteScriptAsync($"(()=>{{try{{return !!({e})}}catch{{return false}}}})()"));
        async Task Until(string e, int seconds)
        {
            for (int i = 0; i < seconds * 5; i++) { if (await Js(e)) return; await Task.Delay(200); }
            throw new TimeoutException("Smoke: " + e);
        }
        await Until("document.querySelectorAll('#grid td').length===192", 30);
        await Js("(document.getElementById('start').click(),1)");
        await Until("state.frame&&state.frame.rpm>600&&!state.frame.start&&!state.frame.cranking", 40);
        await Js("(OPS.inc(),1)");
        await Until("changed(map)===1&&state.file.undo", 10);
        await Js("(()=>{const p=document.getElementById('pedal');p.value=18;p.dispatchEvent(new Event('input'));const l=document.getElementById('load');l.value=60;l.dispatchEvent(new Event('input'));return 1})()");
        await Until("state.frame.loadMs>2&&Math.abs(state.frame.ecuRpm-state.frame.rpm)<120", 20);
        await Task.Delay(3000);
        await using (var f = File.Create(Path.Combine(_smoke!, "window.png")))
            await _web.CoreWebView2.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png, f);
        File.WriteAllText(Path.Combine(_smoke!, "ok.txt"), await _web.CoreWebView2.ExecuteScriptAsync("JSON.stringify(state)"));
        Close();
    }
}
