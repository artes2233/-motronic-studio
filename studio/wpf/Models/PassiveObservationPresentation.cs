using System;
using System.Globalization;
using System.Linq;

namespace MotronicStudio.Wpf.Models;

// Recent UI arrival is not evidence of observation freshness, source identity or
// an ECU run. This immutable preview is never a gauge, map, logger or command input.
internal sealed record UnverifiedVirtualPreview(double Rpm, double EctC, double TpsPct,
    double BatteryV, double TorqueNm, double Afr, DateTimeOffset ReceivedUtc, long ReceivedMs)
{
    internal string? Describe(long nowMs)
    {
        if (ReceivedMs < 0 || nowMs < ReceivedMs || nowMs - ReceivedMs > 1000) return null;
        return "UNVERIFIED · сводка сообщения, не показания ЭБУ. " +
            "Получено UI: " + ReceivedUtc.ToUniversalTime().ToString("O", CultureInfo.InvariantCulture) +
            " · время наблюдения и принадлежность сеансу не подтверждены.\n" +
            $"RPM {ObservationFreezePresentation.Number(Rpm, "0", " об/мин", Rpm >= 0)} · " +
            $"ОЖ {ObservationFreezePresentation.Number(EctC, "0.0", " °C")} · " +
            $"TPS {ObservationFreezePresentation.Number(TpsPct, "0.0", " %", TpsPct >= 0 && TpsPct <= 100)} · " +
            $"питание {ObservationFreezePresentation.Number(BatteryV, "0.00", " В", BatteryV >= 0)} · " +
            $"момент {ObservationFreezePresentation.Number(TorqueNm, "0.0", " Н·м")} · " +
            $"AFR {ObservationFreezePresentation.Number(Afr, "0.00", "", Afr > 0)}";
    }
}

internal static class ObservationFreezePresentation
{
    internal const string Unavailable = "UNAVAILABLE · нет подтверждённого текущего наблюдения для стоп-кадра.";

    internal static string Number(double? val, string format, string unit, bool permitted = true) =>
        permitted && val is double n && double.IsFinite(n) ? n.ToString(format, CultureInfo.InvariantCulture) + unit : "—";

    // Only an already admitted immutable snapshot returned by the gate. A UI
    // capture of that object is a historical copy, not a newer measurement.
    internal static string Named(NamedWorkspaceSnapshot? shot, DateTimeOffset capturedUtc)
    {
        if (shot is null || shot.Status is not (NamedSessionViewStatus.AcceptedNew or NamedSessionViewStatus.CurrentUnchanged) ||
            shot.Diagnostics.Identity is not { } identity || shot.Diagnostics.DisplayedCount <= 0 ||
            shot.ReportIdentity != identity || identity.ObservedUtc > capturedUtc)
            return Unavailable;
        string ownerLabel = new string(identity.Owner.Label.Select(c => char.IsControl(c) ? ' ' : c).ToArray());
        return $"FREEZE · VIRTUAL_NAMED · локальная копия снимка #{identity.Sequence}, не новый ответ и не DTC.\n" +
            "Владелец: " + ownerLabel + " · " +
            "Наблюдение: " + identity.ObservedUtc.ToUniversalTime().ToString("O", CultureInfo.InvariantCulture) +
            " · получено UI: время отдельно не передано · копия: " + capturedUtc.ToUniversalTime().ToString("O", CultureInfo.InvariantCulture) + "\n" +
            string.Join(" · ", shot.Diagnostics.Rows.Select(r => r.Label + ": " + r.ValueText));
    }

    // The caller additionally checks the current local MODEL owner and active
    // completed sample. Receipt age is monotonic UI age, not native freshness.
    internal static string Model(bool currentModel, double? modelSeconds, DateTime observationUtc,
        long? receiptMs, long nowMs, double rpm, double ect, double tps, double battery, double? afr,
        DateTimeOffset capturedUtc)
    {
        if (!currentModel || modelSeconds is not double sec || !double.IsFinite(sec) || sec < 0 ||
            observationUtc.Kind != DateTimeKind.Utc || observationUtc > capturedUtc.UtcDateTime ||
            receiptMs is not long receipt || receipt < 0 || nowMs < receipt || nowMs - receipt > 1000 ||
            !double.IsFinite(rpm) || rpm < 0)
            return Unavailable;
        return "FREEZE · PLANT_ONLY · локальная копия, не показания ЭБУ и не DTC.\n" +
            "Наблюдение: " + observationUtc.ToString("O", CultureInfo.InvariantCulture) +
            " · время модели " + sec.ToString("0.000", CultureInfo.InvariantCulture) + " с" +
            $" · получено UI за {nowMs - receipt} мс до копии · копия: " +
            capturedUtc.ToUniversalTime().ToString("O", CultureInfo.InvariantCulture) + "\n" +
            $"RPM {Number(rpm, "0", " об/мин")} · ОЖ {Number(ect, "0.0", " °C")} · " +
            $"TPS {Number(tps, "0.0", " %", tps >= 0 && tps <= 100)} · питание {Number(battery, "0.00", " В", battery >= 0)} · " +
            $"AFR {Number(afr, "0.00", "", afr > 0)}";
    }
}
