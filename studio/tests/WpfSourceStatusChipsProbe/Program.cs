using MotronicStudio.Wpf.Models;

int checks = 0;
void Check(bool ok, string name) { if (!ok) throw new Exception(name); checks++; }
const long acceptedAt = 1000;
foreach (string mode in new[] { "PLANT_ONLY", "VIRTUAL_7951_12MHZ", "HW_KW71", "ZERO_CAL_UI" })
{
    var target = SourceStatusChips.Target(mode);
    Check(target.Text == "Цель · " + mode && target.Visible && !target.HasAcceptedDisplay && !target.Fresh,
        "selection alone never proves frame: " + mode);
}
Check(SourceStatusChips.Target(null).Text == "Цель · UNKNOWN", "unknown target");
var current = SourceStatusChips.Instrument("PLANT_ONLY", true, true, acceptedAt, 1110, .110);
Check(current.Text == "Приборы · PLANT_ONLY · текущий" && current.HasAcceptedDisplay && current.Fresh && current.Visible,
    "fresh local receipt");
Check(current.Detail.Contains("0.110 с") && current.Detail.Contains("110 мс"), "model time separate from UI receipt age");
Check(SourceStatusChips.IsRecentLocalReceipt(acceptedAt, 2000), "age boundary inclusive");
var stale = SourceStatusChips.Instrument("PLANT_ONLY", true, true, acceptedAt, 2001, .110);
Check(stale.Text == "Приборы · UNAVAILABLE · устарел" && !stale.HasAcceptedDisplay && !stale.Fresh,
    "stale local receipt cleared");
var paused = SourceStatusChips.Instrument("PLANT_ONLY", true, false, acceptedAt, 5000, .110);
Check(paused.Text == "Приборы · PLANT_ONLY · пауза" && paused.HasAcceptedDisplay && !paused.Fresh &&
    paused.Detail.Contains("не свежий"), "intentional pause retains labelled last frame");
var resume = SourceStatusChips.Instrument("PLANT_ONLY", false, true, null, 5010, null);
Check(resume.Text == "Приборы · UNAVAILABLE · ожидание" && !resume.HasAcceptedDisplay,
    "resume waits for new accepted frame");
var emptyPause = SourceStatusChips.Instrument("PLANT_ONLY", false, false, null, 5010, null);
Check(emptyPause.Text == "Приборы · UNAVAILABLE · нет кадра" && !emptyPause.HasAcceptedDisplay, "pause without frame");
Check(!SourceStatusChips.Instrument("PLANT_ONLY", true, true, null, 1110, .110).HasAcceptedDisplay, "receipt required");
Check(!SourceStatusChips.Instrument("PLANT_ONLY", true, true, 1200, 1110, .110).HasAcceptedDisplay, "future receipt rejected");
foreach (string external in new[] { "VIRTUAL_7951_12MHZ", "HW_KW71", "ZERO_CAL_UI", "UNKNOWN" })
{
    var instrument = SourceStatusChips.Instrument(external, true, true, acceptedAt, 1100, .110);
    Check(instrument.Text == "Приборы · UNAVAILABLE" && !instrument.HasAcceptedDisplay && !instrument.Fresh,
        "no local fallback into " + external);
}

var namedOff = SourceStatusChips.Named("PLANT_ONLY", 8, NamedSessionViewStatus.AcceptedNew, "neutral");
Check(!namedOff.Visible && !namedOff.HasAcceptedDisplay && namedOff.Text == "Именованные · UNAVAILABLE",
    "named chip hidden and cleared outside virtual selection");
var namedAbsent = SourceStatusChips.Named("VIRTUAL_7951_12MHZ", 0, null, "neutral absent");
Check(namedAbsent.Visible && !namedAbsent.HasAcceptedDisplay && !namedAbsent.Fresh &&
    namedAbsent.Text == "Именованные · UNAVAILABLE", "virtual selection without publication");
var namedNew = SourceStatusChips.Named("VIRTUAL_7951_12MHZ", 3, NamedSessionViewStatus.AcceptedNew, "neutral new");
Check(namedNew.Text == "Именованные · 3/8 · новый" && namedNew.HasAcceptedDisplay && namedNew.Fresh, "partial named snapshot label");
Check(namedNew.Detail.Contains("Только именованные числовые показания") &&
    namedNew.Detail.Contains("не подтверждает работу двигателя, IDENT или DTC"),
    "named display boundary in tooltip");
var namedSame = SourceStatusChips.Named("VIRTUAL_7951_12MHZ", 8, NamedSessionViewStatus.CurrentUnchanged, "neutral same");
Check(namedSame.Text == "Именованные · 8/8 · тот же" && namedSame.HasAcceptedDisplay && namedSame.Fresh,
    "unchanged qualified frame not new");
foreach (var status in new[] { NamedSessionViewStatus.Stale, NamedSessionViewStatus.WrongOwner,
    NamedSessionViewStatus.Unavailable, NamedSessionViewStatus.Closed })
{
    var named = SourceStatusChips.Named("VIRTUAL_7951_12MHZ", 8, status, "neutral unavailable");
    Check(named.Text == "Именованные · UNAVAILABLE" && !named.HasAcceptedDisplay && !named.Fresh,
        "named clears for " + status);
}
Check(!SourceStatusChips.Named("VIRTUAL_7951_12MHZ", 9, NamedSessionViewStatus.AcceptedNew, "neutral").HasAcceptedDisplay,
    "invalid named count not accepted");
Console.WriteLine($"PASS WPF source status chips: {checks} neutral presentation checks. NOT_RUN: real provider, native session, visible WPF.");
