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
Console.WriteLine($"PASS WPF qualified named diagnostics presentation: {checks} neutral checks. NOT_RUN: provider qualification, native session, WPF visible interaction, IDENT/DTC.");

sealed class NeutralPublication : IQualifiedNamedSnapshotProvider
{
    internal NamedObservationPublication? Publication { get; set; }
    internal int Reads { get; private set; }
    public NamedObservationPublication? LatestPublication { get { Reads++; return Publication; } }
}
