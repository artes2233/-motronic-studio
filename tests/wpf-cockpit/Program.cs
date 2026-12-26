using MotronicStudio.Wpf.Models;
using System.Globalization;

var originalCulture = CultureInfo.CurrentCulture;
CultureInfo.CurrentCulture = CultureInfo.GetCultureInfo("ru-RU");
var work = Path.Combine(Path.GetTempPath(), "ms-cockpit-" + Guid.NewGuid().ToString("N"));
Directory.CreateDirectory(work);
int passed = 0;
void Check(bool result, string name)
{
    if (!result) throw new Exception(name);
    Console.WriteLine("PASS " + name); passed++;
}
TelemetryFrame Sample(DateTime stamp, double rpm) =>
    new(rpm, 2.34, 9.1, 14.65, 14.7, 78, 2, 13.9, 0, 0, "MODEL", stamp);
try
{
    var logger = new SessionLogger();
    logger.Record(Sample(DateTime.UtcNow, 500));
    Check(logger.Count == 0, "before start no data");
    logger.Start();
    var t0 = DateTime.UtcNow.AddMilliseconds(10);
    logger.Record(Sample(t0, 660));
    logger.Record(Sample(t0.AddMilliseconds(110), 710));
    logger.Record(Sample(t0.AddMilliseconds(220), 900));
    Check(logger.IsRecording && logger.Count == 3, "capture only requested session");
    logger.Stop();
    logger.Record(Sample(t0.AddMilliseconds(330), 4400));
    Check(!logger.IsRecording && logger.Count == 3 && logger.Recorded.Last().Rpm == 900, "stop freezes data");
    string csv = Path.Combine(work, "sample.csv");
    string msl = Path.Combine(work, "sample.msl");
    logger.SaveCsv(csv); logger.SaveMsl(msl);
    var csvLines = File.ReadAllLines(csv); var mslLines = File.ReadAllLines(msl);
    Check(csvLines.Length == 4 && csvLines[0].EndsWith(",Source") && csvLines.Skip(1).All(l => l.EndsWith(",MODEL")), "csv model origin");
    Check(csvLines[1].Contains(",2.340,"), "culture-independent csv decimals");
    Check(mslLines.Length == 6 && mslLines[0].Contains("[source=MODEL]"), "msl model origin");
    var a = SessionLogger.LoadCsvOrMsl(csv); var b = SessionLogger.LoadCsvOrMsl(msl);
    Check(a.Count == 3 && b.Count == 3, "both formats roundtrip");
    Check(a.All(f => f.SourceTag == "IMPORTED_MODEL") && b.All(f => f.SourceTag == "IMPORTED_MODEL"), "import is separately marked");
    Check(a[2].Rpm == 900 && b[0].Rpm == 660, "actual sample values survive");
    Check(Math.Abs((a[2].TimestampUtc - a[0].TimestampUtc).TotalSeconds - 0.220) < 0.002, "sample times survive");
    string corrupt = Path.Combine(work, "bad.csv");
    File.WriteAllLines(corrupt, new[] {
        csvLines[0],
        "0,660,2.34,9.1,14.65,14.7,78,2,13.9,MODEL",
        "0.11,NaN,2.34,9.1,14.65,14.7,78,2,13.9,LIVE",
        "0.22,900,2.34,9.1,14.65,14.7,78,2,13.9,LIVE",
        "0.22,4400,2.34,9.1,14.65,14.7,78,2,13.9,MODEL",
        "0.13,4400,2.34,9.1,14.65,14.7,78,2,13.9,MODEL",
        "0.33,INVALID,2.34,9.1,14.65,14.7,78,2,13.9,MODEL",
        "1e300,4400,2.34,9.1,14.65,14.7,78,2,13.9,MODEL"
    });
    var clean = SessionLogger.LoadCsvOrMsl(corrupt);
    Check(clean.Count == 2 && clean[0].Rpm == 660 && clean[1].Rpm == 900, "reject malformed, duplicate, reversed and overflowing times");
    Check(clean[1].SourceTag == "IMPORTED", "imported LIVE tag never becomes live");
    logger.Start();
    Check(logger.Count == 0 && logger.IsRecording, "new session clears earlier capture");
    Console.WriteLine($"TOTAL {passed} passed");
}
finally
{
    CultureInfo.CurrentCulture = originalCulture;
    Directory.Delete(work, recursive: true);
}
