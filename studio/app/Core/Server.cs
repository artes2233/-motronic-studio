using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Hosting.Server;
using Microsoft.AspNetCore.Hosting.Server.Features;
using Microsoft.AspNetCore.Http;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging;

namespace MotronicApp;

/// <summary>Loopback-only server for the window. Every API call needs the per-run key and our own origin.</summary>
public sealed class Server : IAsyncDisposable
{
    public sealed record WriteBody(int Addr, string Expected, string Next);
    public sealed record LogBody(string Csv, string Name, double From, double To, AutoTune.Options Options);
    public sealed record ArmBody(bool On, bool Push);
    public sealed record ControlBody(string What, double Value, string? Owner = null);
    public sealed record SensorBody(string Name, int[]? Curve);
    public sealed record Air40Body(double[]? K);
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web)
    { NumberHandling = JsonNumberHandling.AllowNamedFloatingPointLiterals };
    private readonly WebApplication _app;
    private readonly Session _session;
    private readonly string _key = Convert.ToHexString(RandomNumberGenerator.GetBytes(24));
    public string Url { get; private set; } = "";
    public Task Stopped() => Microsoft.Extensions.Hosting.HostingAbstractionsHostExtensions.WaitForShutdownAsync(_app);

    public Server(int port = 0)
    {
        _session = new Session(Environment.GetEnvironmentVariable("MOTRONIC_PROJECTS"));
#if NET8_0_OR_GREATER
        var b = WebApplication.CreateSlimBuilder();
#else
        var b = WebApplication.CreateBuilder(new WebApplicationOptions { ContentRootPath = AppContext.BaseDirectory });
#endif
        b.Logging.ClearProviders();
        b.WebHost.UseUrls("http://127.0.0.1:" + port);
        _app = b.Build();
        _app.Use(Guard);
        _app.MapGet("/", (HttpContext c) =>
        {
            c.Response.Headers.CacheControl = "no-store";
            c.Response.Headers.ContentSecurityPolicy = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'";
            return Results.Content(Encoding.UTF8.GetString(Res.Bytes("ui/index.html")).Replace("%KEY%", _key), "text/html; charset=utf-8");
        });
        _app.MapGet("/m173_archive.js", () => Results.Bytes(Res.Bytes("ui/m173_archive.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/app.js", () => Results.Bytes(Res.Bytes("ui/app.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/notes.js", () => Results.Bytes(Res.Bytes("ui/notes.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/analyze.js", () => Results.Bytes(Res.Bytes("ui/analyze.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/sound.js", () => Results.Bytes(Res.Bytes("ui/sound.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/activity.js", () => Results.Bytes(Res.Bytes("ui/activity.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/diag.js", () => Results.Bytes(Res.Bytes("ui/diag.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/car.js", () => Results.Bytes(Res.Bytes("ui/car.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/tabs.js", () => Results.Bytes(Res.Bytes("ui/tabs.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/replay.js", () => Results.Bytes(Res.Bytes("ui/replay.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/study.js", () => Results.Bytes(Res.Bytes("ui/study.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/pull.js", () => Results.Bytes(Res.Bytes("ui/pull.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/trim.js", () => Results.Bytes(Res.Bytes("ui/trim.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/dock.js", () => Results.Bytes(Res.Bytes("ui/dock.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/modules.js", () => Results.Bytes(Res.Bytes("ui/modules.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/project.js", () => Results.Bytes(Res.Bytes("ui/project.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/guard.js", () => Results.Bytes(Res.Bytes("ui/guard.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/modes.js", () => Results.Bytes(Res.Bytes("ui/modes.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/log.js", () => Results.Bytes(Res.Bytes("ui/log.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/parts.js", () => Results.Bytes(Res.Bytes("ui/parts.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/file.js", () => Results.Bytes(Res.Bytes("ui/file.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/v12_pair.js", () => Results.Bytes(Res.Bytes("ui/v12_pair.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/engine.js", () => Results.Bytes(Res.Bytes("ui/engine.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/looks.js", () => Results.Bytes(Res.Bytes("ui/looks.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/looks.css", () => Results.Bytes(Res.Bytes("ui/looks.css"), "text/css; charset=utf-8"));
        _app.MapGet("/views.js", () => Results.Bytes(Res.Bytes("ui/views.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/views.css", () => Results.Bytes(Res.Bytes("ui/views.css"), "text/css; charset=utf-8"));
        _app.MapGet("/font/{name}", (string name) => Res.Has("font/" + name) ? Results.Bytes(Res.Bytes("font/" + name), "font/woff2") : Results.NotFound());
        _app.MapGet("/style.css", () => Results.Bytes(Res.Bytes("ui/style.css"), "text/css; charset=utf-8"));
        _app.MapGet("/api/catalog", () => Results.Bytes(_session.Catalog(), "application/json"));
        _app.MapGet("/api/why", (string? run, double? t) => Results.Bytes(_session.Steps(run, t), "application/json"));
        _app.MapGet("/why.js", () => Results.Bytes(Res.Bytes("ui/why.js"), "text/javascript; charset=utf-8"));
        _app.MapGet("/api/cal", () => Ok(_session.Cal()));
        _app.MapGet("/api/state", () => Ok(_session.State()));
        _app.MapGet("/api/log", () => Ok(_session.Log()));
        _app.MapGet("/api/log.csv", () => Results.File(Encoding.UTF8.GetBytes(_session.Csv()), "text/csv", $"motronic_{DateTime.Now:yyyyMMdd_HHmm}.csv"));
        _app.MapGet("/api/save", (int? zc) => { var (d, n) = _session.Export(zc ?? 0); return Results.File(d, "application/octet-stream", n + (zc > 0 ? $"_FULL_ONLINE_{zc}.bin" : "_edit.bin")); });
        _app.MapGet("/api/save/original", () => { var (d, n) = _session.ExportOriginal(); return Results.File(d, "application/octet-stream", n); });
        _app.MapGet("/api/save/part", () => { var (d, n) = _session.ExportPart(); return Results.File(d, "application/octet-stream", n); });
        _app.MapGet("/api/zerocal", (int baud) => { _session.Export(baud, false); return Ok(new { ok = true }); }); // the reason of a refusal, before the download starts
        _app.MapPost("/api/ecu/start", (double coolant, int? baud) => { _session.StartVirtual(coolant, baud ?? 0); return Ok(_session.State()); });
        _app.MapPost("/api/ecu/stop", () => { _session.StopVirtual(); return Ok(_session.State()); });
        _app.MapPost("/api/control", (ControlBody x) => { _session.Control(x.What, x.Value, x.Owner); return Ok(_session.State()); });
        _app.MapPost("/api/bench", (ControlBody x) => { _session.Bench(x.What, x.Value); return Ok(_session.State()); });
        _app.MapPost("/api/bench/engine", (LogBody x) => Ok(_session.Engine(x.Csv, x.Name)));
        _app.MapPost("/api/bench/ride", (LogBody x) => Ok(_session.Ride(x.Csv, x.Name, x.From, x.To)));
        _app.MapPost("/api/bench/ride/stop", () => Ok(_session.RideStop()));
        _app.MapGet("/api/pull", () => Ok(_session.PullView()));
        _app.MapPost("/api/pull", (bool? road) => Ok(_session.Pull(road == true)));
        _app.MapPost("/api/pull/stop", () => Ok(_session.PullStop()));
        _app.MapPost("/api/bench/sensor", (SensorBody x) => Ok(_session.BenchSensor(x.Name, x.Curve)));
        _app.MapPost("/api/air40", (Air40Body x) => Ok(_session.Air40(x.K)));
        _app.MapPost("/api/patch", (WriteBody[] x) => Ok(_session.Patch(x.Select(e => (e.Addr, Convert.FromHexString(e.Expected), Convert.FromHexString(e.Next))).ToArray())));
        _app.MapGet("/api/tune", () => Ok(_session.TuneState()));
        _app.MapPost("/api/tune/start", (AutoTune.Options x) => Ok(_session.TuneStart(x)));
        _app.MapPost("/api/tune/log", (LogBody x) => Ok(_session.TuneLog(x.Csv, x.Name, x.From, x.To, x.Options)));
        _app.MapGet("/api/tune/notes", () => Ok(_session.TuneNotesView()));
        _app.MapGet("/api/tune/note", (int n) => Ok(_session.TuneNote(n)));
        _app.MapPost("/api/tune/check", (int n, AutoTune.Options x) => Ok(_session.TuneCheck(n, x)));
        _app.MapGet("/api/cell", (int addr, int len) => Ok(_session.CellStory(addr, len)));
        _app.MapPost("/api/tune/stop", () => Ok(_session.TuneStop()));
        _app.MapPost("/api/tune/apply", (double? part) => Ok(_session.TuneApply(part ?? 1)));
        _app.MapPost("/api/tune/lock", (int[] cells) => Ok(_session.TuneLock(cells)));
        _app.MapPost("/api/tune/revert", () => Ok(_session.TuneRevert()));
        _app.MapPost("/api/tune/goal", (string goal) => Ok(_session.TuneGoal(goal)));
        _app.MapPost("/api/write", (WriteBody x) => Ok(_session.Write(x.Addr, Convert.FromHexString(x.Expected), Convert.FromHexString(x.Next))));
        _app.MapPost("/api/car/arm", (ArmBody x) => Ok(_session.CarArm(x.On, x.Push)));
        _app.MapPost("/api/trim", (int[] x) => Ok(_session.Trim(x.Length == 0 ? null : x)));
        _app.MapPost("/api/undo", () => Ok(_session.Undo()));
        _app.MapPost("/api/redo", () => Ok(_session.Redo()));
        _app.MapGet("/api/logs", () => Ok(_session.Logs()));
        _app.MapGet("/api/logs/get", (string name) => Results.File(_session.SavedLog(name), "text/csv", "motronic_" + name));
        _app.MapPost("/api/mark", () => Ok(_session.Mark()));
        _app.MapPost("/api/record", (bool on) => { _session.Record(on); return Ok(_session.State()); });
        _app.MapPost("/api/job/{id:int}", (int id, int? a, int? n, string? owner) => Ok(_session.Job(id, a, n, owner)));
        _app.MapPost("/api/diag/start", () => Ok(_session.DiagStart()));
        _app.MapPost("/api/open", async (HttpRequest r, string name) =>
        {
            return Ok(_session.Open(await File(r), name));
        });
        _app.MapPost("/api/other", async (HttpRequest r, string name) => Ok(_session.Other(await File(r), name)));
        _app.MapPost("/api/meter", async (HttpRequest r, string name) => Ok(Session.MeterOf(await File(r), name)));
        _app.MapGet("/api/ports", () => Ok(ComPort.List()));
        _app.MapPost("/api/car/cable", (string port) => Ok(_session.CarCable(port)));
        _app.MapPost("/api/car/start", (string port, int baud, string? wide, bool? knock, string? hold, double? final) => Ok(_session.CarStart(port, baud, wide, knock == true, hold, final ?? Gears.Final)));
        _app.MapPost("/api/car/stop", () => Ok(_session.CarStop()));
        _app.MapPost("/api/car/maps", () => Ok(_session.CarMaps()));
        _app.MapPost("/api/car/dump", (string parts) => Ok(_session.CarDump(parts)));
        _app.MapPost("/api/car/dump/stop", () => Ok(_session.CarDumpStop()));
        _app.MapGet("/api/car/dump.zip", () => { var (d, n) = _session.CarDumpFile(false); return Results.File(d, "application/zip", n); });
        _app.MapGet("/api/car/dump/chip", () => { var (d, n) = _session.CarDumpFile(true); return Ok(new { name = n, data = Convert.ToHexString(d) }); });
        _app.MapGet("/api/car/cal", () => Ok(_session.CarCal()));
        _app.MapGet("/api/car/report", () => Results.File(Encoding.UTF8.GetBytes("\uFEFF" + _session.CarReport()), "text/plain; charset=utf-8", $"ecu_read_check_{DateTime.Now:yyyyMMdd_HHmm}.txt"));
        _app.MapGet("/api/projects", () => Ok(_session.ProjectList()));
        _app.MapPost("/api/projects/open", (string id) => Ok(_session.ProjectOpen(id)));
        _app.MapPost("/api/projects/new", () => Ok(_session.ProjectNew()));
        _app.MapPost("/api/projects/remove", (string id) => Ok(_session.ProjectRemove(id)));
        _app.MapPost("/api/projects/rename", (string name) => Ok(_session.ProjectRename(name)));
        _app.MapPost("/api/projects/import", async (HttpRequest r) => Ok(_session.ProjectImport(await File(r, 8 << 20, "Файл слишком большой, это не проект Motronic Studio."))));
        _app.MapGet("/api/projects/export", () => { var (d, n) = _session.ProjectPack(); return Results.File(d, "application/octet-stream", string.Concat(n.Select(c => "\\/:*?\"<>|".Contains(c) ? '_' : c)) + ".mstudio"); });
        _app.MapGet("/api/history", () => Ok(_session.History()));
        _app.MapGet("/api/history/cal", (int n) => Ok(_session.PointCal(n)));
        _app.MapPost("/api/history/add", (string? text) => Ok(_session.PointAdd(text ?? "")));
        _app.MapPost("/api/history/note", (int n, string? text) => Ok(_session.PointNote(n, text ?? "")));
        _app.MapPost("/api/history/restore", (int n) => Ok(_session.Restore(n)));
        _app.MapGet("/api/passport", () => Ok(_session.Passport()));
        _app.MapPost("/api/m173/cpu", async () => Ok(await _session.ProbeM173Cpu()));
        _app.MapPost("/api/raw/inspect", async (HttpRequest r, string? profile) =>
            Ok(RawInspector.Inspect(await File(r, RawInspector.MaxBytes, "RAW: максимум 16 МиБ."), profile)));
    }

    private static async Task<byte[]> File(HttpRequest r, int max = 1048576, string big = "Файл больше 1 МБ, это не прошивка такого блока.")
    {
        using var m = new MemoryStream();
        var chunk = new byte[16384];
        for (int n; (n = await r.Body.ReadAsync(chunk)) > 0;)
        {
            m.Write(chunk, 0, n);
            if (m.Length > max) throw new InvalidOperationException(big);
        }
        return m.ToArray();
    }

    private static IResult Ok(object o) => Results.Json(o, Json);

    private async Task Guard(HttpContext c, RequestDelegate next)
    {
        string host = c.Request.Host.Value ?? "";
        bool ok = Url.Length > 0 && "http://" + host == Url;
        if (ok && c.Request.Path.StartsWithSegments("/api"))
        {
            string key = c.Request.Headers["X-Key"].FirstOrDefault() ?? c.Request.Query["k"].FirstOrDefault() ?? "";
            ok = CryptographicOperations.FixedTimeEquals(Encoding.ASCII.GetBytes(key), Encoding.ASCII.GetBytes(_key));
            string? origin = c.Request.Headers.Origin.FirstOrDefault();
            if (origin != null && origin != Url) ok = false;
        }
        if (!ok) { c.Response.StatusCode = 403; return; }
        try { await next(c); }
        catch (Exception e) when (!c.Response.HasStarted)
        {
            c.Response.StatusCode = 400;
            await c.Response.WriteAsJsonAsync(new { error = e is InvalidOperationException or IOException ? e.Message : "Ошибка: " + e.Message });
        }
    }

    public async Task StartAsync()
    {
        await _app.StartAsync();
        Url = _app.Services.GetRequiredService<IServer>().Features.Get<IServerAddressesFeature>()!.Addresses.First();
    }

    public async ValueTask DisposeAsync() { _session.Dispose(); await _app.StopAsync(); await _app.DisposeAsync(); }
}
