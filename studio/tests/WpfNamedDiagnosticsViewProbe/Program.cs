using MotronicStudio.Wpf.Models;

int checks = 0;
void Check(bool condition, string name) { if (!condition) throw new Exception(name); checks++; }
void Empty(NamedDiagnosticPresentation display, string name)
{
    Check(display.DisplayedCount == 0 && display.Identity is null && display.Rows.Count == 8 &&
        display.Rows.All(r => !r.HasValue && r.ValueText == "—") &&
        display.StatusText.StartsWith("UNAVAILABLE", StringComparison.Ordinal), name);
}

var owner = new NamedSessionOwner("neutral-owner", NamedSampleOrigin.Virtual);
var other = new NamedSessionOwner("neutral-owner", NamedSampleOrigin.Virtual);
var now = new DateTimeOffset(2026, 1, 1, 0, 0, 0, TimeSpan.Zero);
var fixture = new NeutralPublication();
var gate = new QualifiedReadOnlySessionView(owner, fixture, TimeSpan.FromSeconds(2), () => now);
NamedDiagnosticPresentation Read() => QualifiedNamedDiagnosticsPresentation.Build(true, gate.Read());
NamedObservationFrame Frame(NamedSessionOwner token, long seq, params NamedDisplayObservation[] values) =>
    new(token, NamedSampleOrigin.Virtual, seq, now, values);
void Publish(NamedSessionOwner token, NamedObservationFrame? frame) => fixture.Publication = new(token, frame);

Empty(QualifiedNamedDiagnosticsPresentation.Build(true, null), "default WPF has no injected view");
Empty(Read(), "missing already-produced publication");
var observations = new[]
{
    new NamedDisplayObservation("STATUS_MOTORDREHZAHL", 1.25, "1/min"),
    new NamedDisplayObservation("STATUS_MOTORTEMPERATUR", 2.5, "Grad C"),
    new NamedDisplayObservation("STATUS_AN_LUFTTEMPERATUR", 3.75, "Grad C"),
    new NamedDisplayObservation("STATUS_LMM_VOLT", 4, "V"),
    new NamedDisplayObservation("STATUS_DKP_VOLT", 5, "V"),
    new NamedDisplayObservation("STATUS_ZUENDWINKEL", 6, "Grad KW"),
    new NamedDisplayObservation("STATUS_UBATT", 7, "V"),
    new NamedDisplayObservation("STATUS_L_SONDE", 8, "V")
};
var first = Frame(owner, 1, observations);
Publish(owner, first);
var eight = Read();
Check(eight.DisplayedCount == 8 && eight.Rows.All(r => r.HasValue), "eight named neutral numeric values");
Check(eight.Rows.Single(r => r.Name == "STATUS_MOTORDREHZAHL").ValueText == "1.25 об/мин", "exact number and declared unit");
Check(eight.Rows.Single(r => r.Name == "STATUS_MOTORTEMPERATUR").ValueText == "2.5 °C", "temperature number unconverted");
Check(eight.Rows.Single(r => r.Name == "STATUS_LMM_VOLT").ValueText == "4 В", "voltage not flow");
Check(eight.Rows.Single(r => r.Name == "STATUS_ZUENDWINKEL").ValueText == "6 ° коленвала", "declared diagnostic angle");
Check(eight.StatusText.Contains("neutral-owner") && eight.StatusText.Contains("последовательность 1") &&
    eight.StatusText.Contains("UTC") && eight.StatusText.Contains("Принят новый снимок"), "owner label/sequence/time and new snapshot");
Check(eight.Identity is { Sequence: 1 } && ReferenceEquals(eight.Identity.Owner, owner) &&
    eight.Identity.ObservedUtc == first.ObservedUtc, "typed identity identifies accepted session frame");
var same = Read();
Check(same.StatusText.Contains("не новый результат"), "unchanged object not new sample");
Check(same.Identity == eight.Identity, "unchanged presentation refers to the same session frame");
Empty(QualifiedNamedDiagnosticsPresentation.Build(false, new NamedSessionView(NamedSessionViewStatus.AcceptedNew, first)), "other selected source clears even valid input");

now = now.AddSeconds(.2);
Publish(owner, Frame(owner, 2,
    new NamedDisplayObservation("STATUS_MOTORDREHZAHL", 99, "rpm"), // not the declared unit
    new NamedDisplayObservation("STATUS_MOTORTEMPERATUR", 2.25, "Grad C"),
    new NamedDisplayObservation("STATUS_LMM_VOLT", 123, "v"), // case mismatch
    new NamedDisplayObservation("IDENT", 123, ""),
    new NamedDisplayObservation("FS_LESEN", 0, ""),
    new NamedDisplayObservation("UNKNOWN", 42, "V")));
var partial = Read();
Check(partial.DisplayedCount == 1, "only strictly named and exact-unit observations accepted");
Check(partial.Rows.Single(r => r.Name == "STATUS_MOTORDREHZAHL").ValueText == "—", "wrong-unit field not displayed");
Check(partial.Rows.Single(r => r.Name == "STATUS_LMM_VOLT").ValueText == "—", "case-changed unit not accepted");
Check(partial.Rows.Single(r => r.Name == "STATUS_AN_LUFTTEMPERATUR").ValueText == "—", "missing field does not inherit previous observation");
Check(partial.Rows.All(r => r.Name != "IDENT" && r.Name != "FS_LESEN" && r.Name != "UNKNOWN"), "no identity, DTC or arbitrary numeric field projection");
Check(partial.StatusText.Contains("1/8"), "partial coverage explicit");

now = now.AddSeconds(.2);
Publish(owner, Frame(owner, 3, new NamedDisplayObservation("STATUS_MOTORDREHZAHL", 123, "invalid")));
Empty(Read(), "zero exact-unit channels unavailable");
Publish(other, Frame(other, 4, observations));
Empty(Read(), "wrong owner cleared");
Publish(owner, Frame(owner, 5, observations));
Check(Read().DisplayedCount == 8, "new accepted result resumes");
now = now.AddSeconds(3);
Empty(Read(), "stale result clears");
Publish(owner, Frame(owner, 6, observations));
Check(Read().DisplayedCount == 8, "fresh later snapshot accepted");
Publish(owner, null);
Empty(Read(), "off/unavailable publication clears");
var retained = Frame(owner, 7, observations);
Publish(owner, retained);
Check(Read().DisplayedCount == 8, "new same-run result admitted");
gate.SetPresentationEnabled(false);
int readsBefore = fixture.Reads;
Empty(Read(), "disabled gate clears");
Check(fixture.Reads == readsBefore, "disabled gate does not read publication");
gate.SetPresentationEnabled(true);
Empty(Read(), "source reselect cannot restore cleared result");
Publish(owner, Frame(owner, 8, observations));
Check(Read().DisplayedCount == 8, "fresh result after source change");
gate.Close();
Empty(Read(), "closed view clears");
var modelFrame = new NamedObservationFrame(owner, NamedSampleOrigin.Model, 9, now, observations);
Empty(QualifiedNamedDiagnosticsPresentation.Build(true, new NamedSessionView(NamedSessionViewStatus.AcceptedNew, modelFrame)), "nonvirtual provenance rejected defensively");
// Passive UI fixture only: no backend, serial port, command, or DTC result is exercised.
var statusSource = new NeutralPublication();
var statusGate = new QualifiedReadOnlySessionView(owner, statusSource, TimeSpan.FromSeconds(2), () => now);
JobStatusDisplay Statuses(bool selected = true) =>
    QualifiedNamedDiagnosticsPresentation.BuildJobStatuses(selected, selected ? statusGate.Read() : null);
var none = Statuses();
Check(none.ReportedCount == 0 && none.Rows.Count == 34 &&
    none.Rows.Select(row => row.Name).Distinct(StringComparer.Ordinal).Count() == 34 &&
    none.Rows.All(row => row.Status == "UNAVAILABLE" && !row.Reported), "34 catalog positions, no fabricated responses");
string[] codes = { "OK", "READ", "ACK", "REPLY", "NAK_0x0A", "UNAVAILABLE" };
NamedJobStatusObservation Receipt(int index, string status, long seq) =>
    new(none.Rows[index].Name, status, owner, seq, now);
NamedObservationFrame StatusFrame(long seq, params NamedJobStatusObservation[] receipts) =>
    new(owner, NamedSampleOrigin.Virtual, seq, now, Array.Empty<NamedDisplayObservation>(), receipts);
var allReceipts = Enumerable.Range(0, 34).Select(i => Receipt(i, codes[i % codes.Length], 1)).ToArray();
var allFrame = StatusFrame(1, allReceipts);
allReceipts[0] = Receipt(0, "NAK_0x0A", 1);
statusSource.Publication = new(owner, allFrame);
var every = Statuses();
Check(every.ReportedCount == 34 && every.Rows.All(row => row.Reported) &&
    every.Rows.Select(row => row.Status).SequenceEqual(Enumerable.Range(0, 34).Select(i => codes[i % 6])),
    "all six literal source statuses survive in all 34 rows, independent of mutable input");
Check(every.Header.Contains("neutral-owner") && every.Header.Contains("снимок 1") && every.Header.Contains("UTC"),
    "table identifies owner, sequence and observation time");
Check(ReferenceEquals(every.Rows, Statuses().Rows), "same accepted frame keeps current view and scroll state");
Empty(QualifiedNamedDiagnosticsPresentation.Build(true, statusGate.Read()), "job receipts alone never fabricate numeric/DTC data");
statusSource.Publication = new(owner, StatusFrame(2, Receipt(4, "NAK_0x0A", 2), Receipt(6, "UNAVAILABLE", 2),
    Receipt(8, "NEW_STATUS", 2)));
var few = Statuses();
Check(few.ReportedCount == 3 && few.Rows[4].Status == "NAK_0x0A" && few.Rows[4].Reported &&
    few.Rows[6].Status == "UNAVAILABLE" && few.Rows[6].Reported &&
    few.Rows[0].Status == "UNAVAILABLE" && !few.Rows[0].Reported &&
    few.Rows[8].Status == "NEW_STATUS" && few.Rows[8].Detail.Contains("Неизвестный"),
    "fresh receipts only; negative, explicit absence, missing, unknown distinguished");
Check(Statuses(false).Rows.All(row => !row.Reported), "switching source clears all receipts");
now = now.AddSeconds(3);
Check(Statuses().ReportedCount == 0, "stale status cannot survive in table");
statusSource.Publication = new(other, StatusFrame(3, Receipt(0, "OK", 3)));
Check(Statuses().ReportedCount == 0, "wrong publication owner rejected");
void RejectReceipts(params NamedJobStatusObservation[] receipts) {
    bool rejected = false;
    try { _ = StatusFrame(4, receipts); } catch (ArgumentException) { rejected = true; }
    Check(rejected, "malformed, foreign or carried-forward status receipt rejected");
}
RejectReceipts(Receipt(1, "OK", 3));
RejectReceipts(Receipt(1, "OK", 4) with { Owner = other });
RejectReceipts(Receipt(1, "OK", 4) with { ObservedUtc = now.AddSeconds(-1) });
RejectReceipts(Receipt(1, "OK", 4), Receipt(1, "READ", 4));
RejectReceipts(Receipt(1, "OK\n", 4));
statusGate.Close();
Check(Statuses().ReportedCount == 0, "closing clears table");
// Qualified workspace: one read, immutable fan-out and a bounded, single-owner history.
// These are synthetic contract inputs; they do not qualify a source.
var historySource = new NeutralPublication();
var historyGate = new QualifiedReadOnlySessionView(owner, historySource, TimeSpan.FromSeconds(2), () => now);
var workspace = new QualifiedNamedWorkspace(historyGate, capacity: 2);
NamedObservationFrame HistFrame(long seq, double rpm) => new(owner, NamedSampleOrigin.Virtual, seq, now,
    new[] { new NamedDisplayObservation("STATUS_MOTORDREHZAHL", rpm, "1/min"),
        new NamedDisplayObservation("STATUS_LMM_VOLT", 12, "bad-unit") },
    new[] { new NamedJobStatusObservation("IDENT", "NAK_0x0A", owner, seq, now) });
void SetHist(NamedObservationFrame frame) => historySource.Publication = new(frame.Owner, frame);
Check(workspace.Refresh().History.Count == 0 && historySource.Reads == 0, "inactive workspace never polls");
workspace.Select(true);
SetHist(HistFrame(1, 2));
int readsBeforeFanout = historySource.Reads;
var snapshotA = workspace.Refresh();
var diagnosticConsumer = snapshotA.Diagnostics;
var statusConsumer = snapshotA.Jobs;
var chartConsumer = snapshotA.History;
Check(historySource.Reads == readsBeforeFanout + 1 && diagnosticConsumer.DisplayedCount == 1 &&
    statusConsumer.Rows.Single(r => r.Name == "IDENT").Status == "NAK_0x0A" && chartConsumer.Count == 1,
    "three passive consumers see one publication after one read");
Check(chartConsumer[0].Identity == diagnosticConsumer.Identity && ReferenceEquals(chartConsumer[0].Identity.Owner, owner) &&
    chartConsumer[0].Values.Count == 1 && chartConsumer[0].Values[0] == new NamedDisplayObservation("STATUS_MOTORDREHZAHL", 2, "1/min"),
    "stable identity/time, exact numeric value/unit; rejected unit not copied to history");
// Passive preview time is UI receipt only; never a named publication or a freeze-frame source.
var preview = new UnverifiedVirtualPreview(0, -20, 0, 0, -5, double.NaN, now, 1000);
string previewText = preview.Describe(1100)!;
Check(previewText.Contains("UNVERIFIED") && previewText.Contains("не показания ЭБУ") &&
    previewText.Contains("Получено UI:") && previewText.Contains("не подтверждены") && previewText.Contains("0 об/мин") &&
    previewText.Contains("-20.0 °C") && previewText.Contains("AFR —"), "passive unverified preview has explicit receipt scope and finite values");
Check(preview.Describe(999) is null && preview.Describe(2001) is null, "invalid or expired UI preview is cleared");
Check(ObservationFreezePresentation.Named(null, now) == ObservationFreezePresentation.Unavailable,
    "missing qualified snapshot cannot create freeze");
string frozen = ObservationFreezePresentation.Named(snapshotA, now);
Check(frozen.Contains("VIRTUAL_NAMED") && frozen.Contains("снимка #1") && frozen.Contains("не новый ответ") &&
    frozen.Contains("Наблюдение:") && frozen.Contains("время отдельно не передано") && frozen.Contains("копия:"),
    "qualified freeze preserves observation identity and separates capture time");
Check(ObservationFreezePresentation.Named(snapshotA with { Status = NamedSessionViewStatus.Stale }, now) ==
    ObservationFreezePresentation.Unavailable && ObservationFreezePresentation.Named(snapshotA, now.AddSeconds(-1)) ==
    ObservationFreezePresentation.Unavailable, "stale and future named freeze rejected");
string ModelFreeze(bool current, long receipt, long at) => ObservationFreezePresentation.Model(current, 1,
    now.UtcDateTime, receipt, at, 0, -20, 0, 12, null, now);
Check(ModelFreeze(true, 1000, 1100).Contains("PLANT_ONLY") && ModelFreeze(true, 1000, 1100).Contains("не показания ЭБУ") &&
    ModelFreeze(true, 1000, 1100).Contains("100 мс") && ModelFreeze(true, 1000, 1100).Contains("AFR —"),
    "model freeze identifies local source and retains actual receipt age, unavailable combustion");
Check(ModelFreeze(false, 1000, 1100) == ObservationFreezePresentation.Unavailable &&
    ModelFreeze(true, 1000, 2100) == ObservationFreezePresentation.Unavailable,
    "unavailable and stale local model cannot freeze");
var repeatA = workspace.Refresh();
Check(repeatA.Status == NamedSessionViewStatus.CurrentUnchanged && ReferenceEquals(chartConsumer, repeatA.History),
    "unchanged poll does not append or allocate a history copy");
SetHist(HistFrame(2, 5));
workspace.Refresh();
SetHist(HistFrame(3, 0));
var capped = workspace.Refresh();
Check(capped.History.Select(x => x.Identity.Sequence).SequenceEqual(new long[] { 2, 3 }) &&
    chartConsumer.Count == 1 && chartConsumer[0].Values[0].Value == 2, "bounded capture and stable old snapshot");
SetHist(StatusFrame(4, Receipt(0, "READ", 4)));
var statusOnly = workspace.Refresh();
Check(statusOnly.Diagnostics.DisplayedCount == 0 && statusOnly.Jobs.ReportedCount == 1 && statusOnly.History.Count == 2,
    "history is not a fallback for a missing current channel");
historySource.Publication = new(other, HistFrame(5, 8));
var foreign = workspace.Refresh();
Check(foreign.Status == NamedSessionViewStatus.WrongOwner && foreign.History.Count == 0 &&
    foreign.Diagnostics.DisplayedCount == 0 && foreign.Jobs.ReportedCount == 0, "mixed-owner publication invalidates all current views");
SetHist(HistFrame(4, 9));
Check(workspace.Refresh().Status == NamedSessionViewStatus.Replay, "loss does not allow old sequence to repopulate history");
SetHist(HistFrame(5, 7));
Check(workspace.Refresh().History.Count == 1, "new valid sequence starts a clean visible history");
now = now.AddSeconds(3);
var stale = workspace.Refresh();
Check(stale.Status == NamedSessionViewStatus.Stale && stale.History.Count == 0 &&
    stale.Diagnostics.DisplayedCount == 0 && stale.Jobs.ReportedCount == 0, "stale publication clears display and trails together");
SetHist(HistFrame(6, 6));
workspace.Refresh();
int readsAtDisconnect = historySource.Reads;
workspace.Select(false);
var disconnected = workspace.Refresh();
Check(disconnected.Status == NamedSessionViewStatus.Unavailable && disconnected.History.Count == 0 &&
    disconnected.Diagnostics.DisplayedCount == 0 && disconnected.Jobs.ReportedCount == 0 &&
    historySource.Reads == readsAtDisconnect, "source switch clears synchronously; no poll while disconnected");
workspace.Select(true);
Check(workspace.Refresh().Status == NamedSessionViewStatus.Replay, "reselecting source does not replay previous sequence");
SetHist(HistFrame(7, 8));
workspace.Refresh();
workspace.Close();
Check(workspace.Refresh() is { Status: NamedSessionViewStatus.Closed, History.Count: 0 }, "close invalidates every consumer");
var startup = new QualifiedNamedWorkspace(null);
startup.Select(true);
Check(startup.Refresh() is { Status: NamedSessionViewStatus.Unavailable, History.Count: 0, Diagnostics.DisplayedCount: 0, Jobs.ReportedCount: 0 },
    "ordinary startup has no source, no history and no implicit model");

// Main strip and diagnostics use the same accepted workspace snapshot; rendering
// must not consume the publication twice or substitute a different kind of value.
var stripProvider = new NeutralPublication();
var stripGate = new QualifiedReadOnlySessionView(owner, stripProvider, TimeSpan.FromSeconds(2), () => now);
var stripWorkspace = new QualifiedNamedWorkspace(stripGate);
stripWorkspace.Select(true);
stripProvider.Publication = new(owner, Frame(owner, 10, observations));
var stripShot = stripWorkspace.Refresh();
int stripReads = stripProvider.Reads;
var namedStrip = NamedStripReadout.Project(stripShot);
Check(namedStrip.Count == 3 && namedStrip.ValueAt(0) == "1.25" && namedStrip.ValueAt(6) == "2.5 °C" &&
      namedStrip.ValueAt(8) == "7 В", "top gauges use exact qualified RPM, coolant and battery values");
Check(new[] { 1, 2, 3, 4, 5, 7 }.All(slot => namedStrip.ValueAt(slot) == "—") && stripProvider.Reads == stripReads,
    "diagnostic angle, volts and other named values never turn into model channels; no extra read");
Check(NamedStripReadout.Project(stripWorkspace.Refresh()) == namedStrip, "unchanged current frame holds same valid strip values");
stripProvider.Publication = new(owner, Frame(owner, 11, new NamedDisplayObservation("STATUS_UBATT", 12.3, "mV"),
    new NamedDisplayObservation("STATUS_MOTORDREHZAHL", 0.0, "1/min")));
var partialStrip = NamedStripReadout.Project(stripWorkspace.Refresh());
Check(partialStrip.Count == 1 && partialStrip.ValueAt(0) == "0" &&
    partialStrip.ValueAt(6) == "—" && partialStrip.ValueAt(8) == "—", "real zero persists; absent and wrong-unit gauges clear");
stripProvider.Publication = new(owner, Frame(owner, 12, new NamedDisplayObservation("STATUS_MOTORDREHZAHL", -1, "1/min"),
    new NamedDisplayObservation("STATUS_MOTORTEMPERATUR", -20, "Grad C"), new NamedDisplayObservation("STATUS_UBATT", -1, "V")));
var coldShot = stripWorkspace.Refresh();
var coldStrip = NamedStripReadout.Project(coldShot);
Check(coldStrip.Count == 1 && coldStrip.ValueAt(0) == "—" && coldStrip.ValueAt(6) == "-20 °C" && coldStrip.ValueAt(8) == "—",
    "negative coolant is valid; impossible negative RPM and battery are not gauges");
Check(coldShot.Diagnostics.DisplayedCount == 1 && coldShot.Diagnostics.Rows.Single(r => r.HasValue).Name == "STATUS_MOTORTEMPERATUR" &&
    coldShot.Diagnostics.Rows.Where(r => r.Name is "STATUS_MOTORDREHZAHL" or "STATUS_UBATT")
        .All(r => !r.HasValue && r.Observation is null && r.ValueText == "—"),
    "diagnostics rejects exactly the same impossible values as the shared strip");
Check(coldShot.History[^1].Identity == coldShot.Diagnostics.Identity &&
    coldShot.History[^1].Values.Count == 1 && coldShot.History[^1].Values[0].Name == "STATUS_MOTORTEMPERATUR",
    "same accepted history excludes rejected observations");
using (var rejectedValueReport = System.Text.Json.JsonDocument.Parse(NamedDiagnosticReport.Create(coldShot, now)))
{
    var fields = rejectedValueReport.RootElement.GetProperty("measurements").EnumerateArray().ToArray();
    Check(fields.Count(r => r.GetProperty("available").GetBoolean()) == 1 &&
        fields.Where(r => r.GetProperty("name").GetString() is "STATUS_MOTORDREHZAHL" or "STATUS_UBATT")
            .All(r => r.GetProperty("value").ValueKind == System.Text.Json.JsonValueKind.Null),
        "report uses the same missing values as diagnostics and history");
}
// A signed diagnostic angle must not be rejected by the nonnegative-channel rule.
var signedFrame = Frame(owner, 99, new NamedDisplayObservation("STATUS_ZUENDWINKEL", -6, "Grad KW"));
var signedDisplay = QualifiedNamedDiagnosticsPresentation.Build(true,
    new NamedSessionView(NamedSessionViewStatus.AcceptedNew, signedFrame));
Check(signedDisplay.DisplayedCount == 1 && signedDisplay.Rows.Single(r => r.HasValue).ValueText == "-6 ° коленвала",
    "signed diagnostic angle is preserved independently of nonnegative RPM and supply voltage");
foreach (double invalid in new[] { double.NaN, double.PositiveInfinity, double.NegativeInfinity })
{
    bool refused = false;
    try { _ = Frame(owner, 13, new NamedDisplayObservation("STATUS_UBATT", invalid, "V")); }
    catch (ArgumentException) { refused = true; }
    Check(refused, "non-finite observation cannot enter a gauge publication");
}
stripProvider.Publication = new(owner, StatusFrame(13, Receipt(0, "READ", 13)));
var statusesOnly = stripWorkspace.Refresh();
Check(statusesOnly.Jobs.ReportedCount == 1 && statusesOnly.History.Count > 0 && NamedStripReadout.Project(statusesOnly).Count == 0,
    "no numeric strip fallback from status-only frame or non-empty history");
stripProvider.Publication = new(owner, Frame(owner, 14, observations));
stripWorkspace.Refresh();
now = now.AddSeconds(3);
Check(NamedStripReadout.Project(stripWorkspace.Refresh()).Count == 0, "stale numeric evidence clears all gauges");
stripProvider.Publication = new(other, Frame(other, 15, observations));
Check(NamedStripReadout.Project(stripWorkspace.Refresh()).Count == 0, "lookalike owner cannot populate a gauge");
stripWorkspace.Select(false);
Check(NamedStripReadout.Project(stripWorkspace.Refresh()).Count == 0 && NamedStripReadout.Project(startup.Refresh()).Count == 0,
    "unselected or absent provider cannot populate the strip");

// Report consumes one fresh accepted snapshot; status-only receipts have their
// own identity and are never mistaken for an empty fault-memory payload.
var reportProvider = new NeutralPublication();
var reportGate = new QualifiedReadOnlySessionView(owner, reportProvider, TimeSpan.FromSeconds(2), () => now);
var reportWorkspace = new QualifiedNamedWorkspace(reportGate);
reportWorkspace.Select(true);
var reportReceipts = new[] { Receipt(4, "NAK_0x0A", 20), Receipt(6, "UNAVAILABLE", 20), Receipt(8, "NEW_STATUS", 20), Receipt(0, "OK", 20) };
reportProvider.Publication = new(owner, new NamedObservationFrame(owner, NamedSampleOrigin.Virtual, 20, now,
    new[] { new NamedDisplayObservation("STATUS_MOTORDREHZAHL", 0, "1/min"),
        new NamedDisplayObservation("STATUS_LMM_VOLT", 1, "wrong"), new NamedDisplayObservation("STATUS_MOTORTEMPERATUR", -20, "Grad C") },
    reportReceipts));
var reportShot = reportWorkspace.Refresh();
var receiptSummary = NamedJobReceiptSummary.Build(reportShot.Jobs);
Check(receiptSummary is { Total: 34, Reported: 4, Missing: 30, ReportedUnavailable: 1, Negative: 1, Unknown: 1 },
    "separate missing, explicit UNAVAILABLE, negative, unknown counts");
int reportReads = reportProvider.Reads;
using (var doc = System.Text.Json.JsonDocument.Parse(NamedDiagnosticReport.Create(reportShot, now)))
{
    var root = doc.RootElement;
    var jobs = root.GetProperty("jobs");
    var values = root.GetProperty("measurements").EnumerateArray().ToArray();
    Check(root.GetProperty("source").GetString() == "VIRTUAL_NAMED" &&
        root.GetProperty("sequence").GetInt64() == 20 && root.GetProperty("ownerLabel").GetString() == owner.Label &&
        root.GetProperty("observedUtc").GetDateTimeOffset() == now &&
        root.GetProperty("exportedUtc").GetDateTimeOffset() == now, "exact source, owner, sequence and dates reported");
    Check(jobs.GetProperty("rows").GetArrayLength() == 34 && jobs.GetProperty("missing").GetInt32() == 30 &&
        jobs.GetProperty("reportedUnavailable").GetInt32() == 1 && jobs.GetProperty("unknown").GetInt32() == 1,
        "all 34 display rows retained in report without counting absent as an explicit status");
    var rows = jobs.GetProperty("rows").EnumerateArray().ToArray();
    Check(rows[4].GetProperty("status").GetString() == "NAK_0x0A" && rows[4].GetProperty("reported").GetBoolean() &&
        rows[6].GetProperty("status").GetString() == "UNAVAILABLE" && rows[6].GetProperty("reported").GetBoolean() &&
        rows[8].GetProperty("status").GetString() == "NEW_STATUS" && rows[8].GetProperty("reported").GetBoolean() &&
        rows[1].GetProperty("status").GetString() == "UNAVAILABLE" && !rows[1].GetProperty("reported").GetBoolean(),
        "literal status and receipt indication survive JSON serialization");
    Check(values.Length == 8 && values.Single(r => r.GetProperty("name").GetString() == "STATUS_MOTORDREHZAHL").GetProperty("value").GetDouble() == 0 &&
        values.Single(r => r.GetProperty("name").GetString() == "STATUS_MOTORTEMPERATUR").GetProperty("value").GetDouble() == -20 &&
        values.Single(r => r.GetProperty("name").GetString() == "STATUS_LMM_VOLT").GetProperty("value").ValueKind == System.Text.Json.JsonValueKind.Null,
        "report preserves valid zero and cold temperature; rejected unit represented as missing");
    Check(root.GetProperty("dtc").GetProperty("status").GetString() == "UNAVAILABLE" &&
        !root.GetProperty("dtc").TryGetProperty("faultCount", out _), "status receipt never proves an empty fault memory");
    Check(reportProvider.Reads == reportReads && !root.TryGetProperty("history", out _),
        "report does not poll a second time or substitute history");
}
now = now.AddMilliseconds(100);
reportProvider.Publication = new(owner, StatusFrame(21, Receipt(6, "READ", 21)));
var statusReportOnly = reportWorkspace.Refresh();
Check(statusReportOnly.Diagnostics.Identity is null && statusReportOnly.ReportIdentity is { Sequence: 21 } &&
    ReferenceEquals(statusReportOnly.ReportIdentity.Owner, owner) && statusReportOnly.History.Count == 1,
    "status-only frame retains identity without creating or copying measurements");
using (var doc = System.Text.Json.JsonDocument.Parse(NamedDiagnosticReport.Create(statusReportOnly, now)))
{
    var root = doc.RootElement;
    Check(root.GetProperty("sequence").GetInt64() == 21 &&
        root.GetProperty("measurements").EnumerateArray().All(r => !r.GetProperty("available").GetBoolean()) &&
        root.GetProperty("jobs").GetProperty("reported").GetInt32() == 1 &&
        root.GetProperty("dtc").GetProperty("status").GetString() == "UNAVAILABLE",
        "status-only report excludes previous valid numeric readings, retains current receipt and unknown DTC");
}
// Model a user waiting in the local Save dialog: rebuild from the publication
// after it expires rather than serializing the earlier reportShot.
now = now.AddSeconds(3);
void AssertEmptyReport(NamedWorkspaceSnapshot shot, string label)
{
    using var parsed = System.Text.Json.JsonDocument.Parse(NamedDiagnosticReport.Create(shot, now));
    var root = parsed.RootElement;
    Check(root.GetProperty("source").GetString() == "UNAVAILABLE" &&
        root.GetProperty("sequence").ValueKind == System.Text.Json.JsonValueKind.Null &&
        root.GetProperty("ownerLabel").ValueKind == System.Text.Json.JsonValueKind.Null &&
        root.GetProperty("observedUtc").ValueKind == System.Text.Json.JsonValueKind.Null &&
        root.GetProperty("jobs").GetProperty("missing").GetInt32() == 34 &&
        root.GetProperty("measurements").EnumerateArray().All(r => r.GetProperty("value").ValueKind == System.Text.Json.JsonValueKind.Null) &&
        root.GetProperty("dtc").GetProperty("status").GetString() == "UNAVAILABLE", label);
}
AssertEmptyReport(reportWorkspace.Refresh(), "stale during dialog cannot export old receipt or values");
reportProvider.Publication = new(other, Frame(other, 22, observations));
AssertEmptyReport(reportWorkspace.Refresh(), "foreign publication cannot appear in report");
reportWorkspace.Select(false);
AssertEmptyReport(reportWorkspace.Refresh(), "deselected session report unavailable without retained history");
reportWorkspace.Close();
AssertEmptyReport(reportWorkspace.Refresh(), "closed session report unavailable");
AssertEmptyReport(startup.Refresh(), "ordinary startup report explicitly unavailable");

// Production RefreshAndPresent is shared by the regular timer and the report
// save. A new frame arriving while the file picker is open must replace every
// current named consumer together; the exported object must be that same one.
var atomicProvider = new NeutralPublication();
var atomicGate = new QualifiedReadOnlySessionView(owner, atomicProvider, TimeSpan.FromSeconds(2), () => now);
var atomicWorkspace = new QualifiedNamedWorkspace(atomicGate);
atomicWorkspace.Select(true);
NamedWorkspaceSnapshot? rendered = null;
NamedStripReadout? renderedStrip = null;
NamedDiagnosticPresentation? engineCard = null;
JobStatusDisplay? diagnosticTable = null;
int renderedCount = 0;
void Render(NamedWorkspaceSnapshot shot)
{
    renderedCount++;
    rendered = shot;
    renderedStrip = NamedStripReadout.Project(shot);
    engineCard = shot.Diagnostics;
    diagnosticTable = shot.Jobs;
}
atomicProvider.Publication = new(owner, new NamedObservationFrame(owner, NamedSampleOrigin.Virtual, 30, now,
    new[] { new NamedDisplayObservation("STATUS_MOTORDREHZAHL", 2, "1/min") },
    new[] { Receipt(0, "ACK", 30) }));
var beforeDialog = atomicWorkspace.RefreshAndPresent(Render);
Check(ReferenceEquals(rendered, beforeDialog) && renderedCount == 1 &&
    atomicProvider.Reads == 1 && renderedStrip?.ValueAt(0) == "2", "ordinary refresh renders one frame and returns the same object");
now = now.AddMilliseconds(50);
atomicProvider.Publication = new(owner, new NamedObservationFrame(owner, NamedSampleOrigin.Virtual, 31, now,
    new[] { new NamedDisplayObservation("STATUS_MOTORDREHZAHL", 5, "1/min") },
    new[] { Receipt(0, "READ", 31) }));
var atSave = atomicWorkspace.RefreshAndPresent(Render);
using (var doc = System.Text.Json.JsonDocument.Parse(NamedDiagnosticReport.Create(atSave, now)))
{
    var report = doc.RootElement;
    Check(atomicProvider.Reads == 2 && renderedCount == 2 && ReferenceEquals(rendered, atSave) &&
        ReferenceEquals(engineCard, atSave.Diagnostics) && ReferenceEquals(diagnosticTable, atSave.Jobs),
        "save refresh fans out one exact snapshot and serialization never reads again");
    Check(report.GetProperty("sequence").GetInt64() == 31 && engineCard?.Identity?.Sequence == 31 &&
        renderedStrip?.ValueAt(0) == "5" && diagnosticTable?.Rows[0].Status == "READ" &&
        report.GetProperty("jobs").GetProperty("rows")[0].GetProperty("status").GetString() == "READ" &&
        report.GetProperty("measurements").EnumerateArray().Single(r => r.GetProperty("name").GetString() == "STATUS_MOTORDREHZAHL").GetProperty("value").GetDouble() == 5,
        "instruments, engine named card, diagnostics and report agree on the new publication");
    Check(beforeDialog.Diagnostics.Identity?.Sequence == 30 && NamedStripReadout.Project(beforeDialog).ValueAt(0) == "2" &&
        beforeDialog.Jobs.Rows[0].Status == "ACK" && atSave.History.Count == 2,
        "older immutable result stays old and historical; never a fallback for current data");
}
now = now.AddSeconds(3);
var expiredSave = atomicWorkspace.RefreshAndPresent(Render);
Check(ReferenceEquals(rendered, expiredSave) && renderedCount == 3 && atomicProvider.Reads == 3 &&
    renderedStrip?.Count == 0 && engineCard?.DisplayedCount == 0 && diagnosticTable?.ReportedCount == 0 &&
    expiredSave.History.Count == 0, "expired save simultaneously clears all named consumers");
AssertEmptyReport(expiredSave, "export of the cleared presentation has no stale values");
atomicWorkspace.Close();

Console.WriteLine($"PASS WPF qualified named diagnostics presentation: {checks} neutral checks. NOT_RUN: provider qualification, native session, WPF visible interaction, IDENT/DTC.");

sealed class NeutralPublication : IQualifiedNamedSnapshotProvider
{
    internal NamedObservationPublication? Publication { get; set; }
    internal int Reads { get; private set; }
    public NamedObservationPublication? LatestPublication { get { Reads++; return Publication; } }
}
