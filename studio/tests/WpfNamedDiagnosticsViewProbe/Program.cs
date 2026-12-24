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
Console.WriteLine($"PASS WPF qualified named diagnostics presentation: {checks} neutral checks. NOT_RUN: provider qualification, native session, WPF visible interaction, IDENT/DTC.");

sealed class NeutralPublication : IQualifiedNamedSnapshotProvider
{
    internal NamedObservationPublication? Publication { get; set; }
    internal int Reads { get; private set; }
    public NamedObservationPublication? LatestPublication { get { Reads++; return Publication; } }
}
