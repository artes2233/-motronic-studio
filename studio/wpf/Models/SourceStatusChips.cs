using System;
using System.Globalization;

namespace MotronicStudio.Wpf.Models;

// Compact labels for presentation only. Source selection is never evidence
// of a frame. No device/source acquisition or qualification exists here.
internal readonly record struct SourceStatusChip(
    string Text, string Detail, bool HasAcceptedDisplay, bool Fresh, bool Visible);

internal static class SourceStatusChips
{
    // Local UI receipt-age policy only; not a physics, device or native cadence.
    internal const long MaximumLocalDisplayAgeMs = 1000;

    internal static SourceStatusChip Target(string? category)
    {
        string target = category switch
        {
            "PLANT_ONLY" => "PLANT_ONLY",
            "VIRTUAL_7951_12MHZ" => "VIRTUAL_7951_12MHZ",
            "HW_KW71" => "HW_KW71",
            "ZERO_CAL_UI" => "ZERO_CAL_UI",
            _ => "UNKNOWN"
        };
        return new("Цель · " + target,
            "Выбранный режим: " + target + ". Выбор не подтверждает кадр, сеанс или подключение ЭБУ.",
            false, false, true);
    }

    internal static bool IsRecentLocalReceipt(long? receiptMs, long nowMs) =>
        receiptMs is long receipt && receipt >= 0 && nowMs >= receipt &&
        nowMs - receipt <= MaximumLocalDisplayAgeMs;

    internal static SourceStatusChip Instrument(string? category, bool acceptedLocalFrame,
        bool advancing, long? receiptMs, long nowMs, double? modelSeconds)
    {
        bool modelSelected = category == "PLANT_ONLY";
        if (!modelSelected)
            return MissingInstrument("Нет подтверждённого текущего кадра приборов от выбранного внешнего режима.");
        if (!acceptedLocalFrame)
            return MissingInstrument(advancing ? "Ожидание нового локального кадра." : "Модель на паузе; последнего кадра нет.",
                advancing ? "ожидание" : "нет кадра");
        if (receiptMs is not long receipt || receipt < 0 || nowMs < receipt)
            return MissingInstrument("Нет допустимого времени принятия кадра локальной модели.");
        long age = nowMs - receipt;
        string time = modelSeconds is double t && double.IsFinite(t) && t >= 0
            ? t.ToString("0.000", CultureInfo.InvariantCulture) + " с" : "—";
        string detail = $"Источник: PLANT_ONLY. Время модели: {time}. Возраст принятия интерфейсом: {age} мс. " +
            "Это локальный расчёт, не показания ЭБУ.";
        if (!advancing)
            return new("Приборы · PLANT_ONLY · пауза",
                "Последний принятый кадр, не свежий результат. " + detail, true, false, true);
        if (!IsRecentLocalReceipt(receiptMs, nowMs))
            return MissingInstrument($"Кадр старше локального предела показа {MaximumLocalDisplayAgeMs} мс; значения очищены. " + detail,
                "устарел");
        return new("Приборы · PLANT_ONLY · текущий", detail, true, true, true);
    }

    private static SourceStatusChip MissingInstrument(string reason, string? state = null) =>
        new("Приборы · UNAVAILABLE" + (state is null ? "" : " · " + state),
            reason, false, false, true);

    internal static SourceStatusChip Named(string? category, int displayedCount,
        NamedSessionViewStatus? status, string presentationDetail)
    {
        const string scope = "Только именованные числовые показания, не подтверждает работу двигателя, IDENT или DTC.";
        if (category != "VIRTUAL_7951_12MHZ")
            return new("Именованные · UNAVAILABLE", "Выбран другой режим; представление очищено. " + scope,
                false, false, false);
        if (displayedCount is < 1 or > 8 ||
            status is not (NamedSessionViewStatus.AcceptedNew or NamedSessionViewStatus.CurrentUnchanged))
            return new("Именованные · UNAVAILABLE", presentationDetail + "\n" + scope,
                false, false, true);
        string state = status == NamedSessionViewStatus.AcceptedNew ? "новый" : "тот же";
        return new($"Именованные · {displayedCount}/8 · {state}", presentationDetail + "\n" + scope,
            true, true, true);
    }
}
