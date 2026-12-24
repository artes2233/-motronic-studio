using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;

namespace MotronicStudio.Wpf.Models;

internal sealed record NamedDiagnosticRow(string Name, string Label, string ValueText, string Detail, bool HasValue)
{
    // Present only after the same strict name/unit checks used for the formatted row.
    internal NamedDisplayObservation? Observation { get; init; }
}
// UI-only rows. Reported UNAVAILABLE must remain distinct from no receipt.
internal sealed record JobStatusDisplayRow(string Name, string Label, string Status, string Detail, bool Reported);
internal sealed record JobStatusDisplay(string Header, IReadOnlyList<JobStatusDisplayRow> Rows, int ReportedCount);
// The existing owner token identifies the session generation by reference, not a reused label.
internal sealed record NamedPresentationIdentity(NamedSessionOwner Owner, long Sequence, DateTimeOffset ObservedUtc);
internal sealed record NamedDiagnosticPresentation(string StatusText, IReadOnlyList<NamedDiagnosticRow> Rows, int DisplayedCount)
{
    internal NamedPresentationIdentity? Identity { get; init; }
}

// Read-only projection of an already accepted immutable application frame.
// It does not discover, acquire, qualify, decode, convert, or act on a source.
internal static class QualifiedNamedDiagnosticsPresentation
{
    private sealed record Channel(string Name, string Label, string Unit, string DisplayUnit);

    // Names and exact declared units from studio/v2/editor/src/dme31Data.ts.
    // Unit spelling is checked, not interpreted as permission to convert a number.
    // IDENT, DTC, load and all other fields have no numeric contract in this view.
    private static readonly Channel[] Channels =
    {
        new("STATUS_MOTORDREHZAHL", "Обороты двигателя", "1/min", "об/мин"),
        new("STATUS_MOTORTEMPERATUR", "Температура ОЖ", "Grad C", "°C"),
        new("STATUS_AN_LUFTTEMPERATUR", "Температура впуска", "Grad C", "°C"),
        new("STATUS_LMM_VOLT", "ДМРВ · напряжение", "V", "В"),
        new("STATUS_DKP_VOLT", "ДПДЗ · напряжение", "V", "В"),
        new("STATUS_ZUENDWINKEL", "Диагностический угол · не измерение искры", "Grad KW", "° коленвала"),
        new("STATUS_UBATT", "Напряжение питания", "V", "В"),
        new("STATUS_L_SONDE", "Лямбда-зонд · напряжение", "V", "В")
    };

    // Names and descriptions only from studio/v2/data/dme31-jobs.json, in catalog order.
    // The catalog creates display rows; it contains no executable targets or response defaults.
    private static readonly (string Name, string Label)[] JobLabels =
    {
        ("INITIALISIERUNG", "Входная стадия сеанса по описанию PRG"),
        ("INFO", "Сведения о диагностическом профиле, не параметр двигателя"),
        ("RAM_LESEN", "Нецелевое обобщённое чтение, вне именованной телеметрии"),
        ("ROM_LESEN", "Нецелевое обобщённое чтение, вне именованной телеметрии"),
        ("ADC_LESEN", "Нецелевое обобщённое чтение, вне именованной телеметрии"),
        ("IDENT", "Идентификация блока по описанию PRG"),
        ("FS_LESEN", "Чтение памяти неисправностей; не обычный параметр"),
        ("FS_LOESCHEN", "Очистка памяти неисправностей"),
        ("STEUERN_EV_1", "Тест форсунки цилиндра 1"),
        ("STEUERN_EV_2", "Тест форсунки цилиндра 2"),
        ("STEUERN_EV_3", "Тест форсунки цилиндра 3"),
        ("STEUERN_EV_4", "Тест форсунки цилиндра 4"),
        ("STEUERN_EV_5", "Тест форсунки цилиндра 5"),
        ("STEUERN_EV_6", "Тест форсунки цилиндра 6"),
        ("STEUERN_TEV", "Тест клапана вентиляции бака"),
        ("STEUERN_LL_STELLER", "Тест регулятора холостого хода"),
        ("STEUERN_LSH", "Тест обогрева лямбда-зонда"),
        ("STATUS_LMM_VOLT", "Показание измерителя воздуха, диагностическое напряжение"),
        ("STATUS_DKP_VOLT", "Показание потенциометра дросселя, диагностическое напряжение"),
        ("STATUS_ZUENDWINKEL", "Угол зажигания по диагностической шкале"),
        ("STATUS_L_SONDE", "Показание лямбда-зонда до катализатора, диагностическое напряжение"),
        ("STATUS_MOTORDREHZAHL", "Частота вращения двигателя по диагностической шкале"),
        ("STATUS_MOTORTEMPERATUR", "Температура двигателя по диагностической шкале"),
        ("STATUS_AN_LUFTTEMPERATUR", "Температура воздуха на впуске по диагностической шкале"),
        ("STATUS_UBATT", "Напряжение питания по диагностической шкале"),
        ("STATUS_GESCHWINDIGKEIT", "Скорость автомобиля по диагностической шкале"),
        ("STATUS_DIGITAL", "Статусы входов по описанию PRG; не единая синхронная проба"),
        ("UPROG_EIN", "Служебное переключение состояния"),
        ("UPROG_AUS", "Служебное переключение состояния"),
        ("CO_ABGLEICH_LESEN", "Сервисное чтение CO; не обычный параметр"),
        ("CO_ABGLEICH_VERSTELLEN", "Изменяющая сервисная операция CO"),
        ("CO_ABGLEICH_PROGRAMMIEREN", "Изменяющая сервисная операция CO"),
        ("DIAGNOSE_ENDE", "Служебное завершение; нейтральность для состояния не установлена"),
        ("STATUS_LAST", "Диагностический сигнал нагрузки, не длительность впрыска")
    };

    private static readonly IReadOnlyList<JobStatusDisplayRow> MissingJobRows = Array.AsReadOnly(
        JobLabels.Select(job => new JobStatusDisplayRow(job.Name, job.Label, "UNAVAILABLE",
            "Нет результата в текущем снимке.", false)).ToArray());
    private static readonly System.Runtime.CompilerServices.ConditionalWeakTable<NamedObservationFrame, JobStatusDisplay> JobViews = new();

    internal static JobStatusDisplay BuildJobStatuses(bool selectedVirtual, NamedSessionView? view)
    {
        if (!selectedVirtual)
            return new("UNAVAILABLE · выбран другой источник.", MissingJobRows, 0);
        if (view is not NamedSessionView result)
            return new("UNAVAILABLE · источник результатов не подключён.", MissingJobRows, 0);
        if (!result.HasCurrentPresentation || result.Frame is not { } frame ||
            frame.Origin != NamedSampleOrigin.Virtual || frame.Owner.Origin != NamedSampleOrigin.Virtual)
            return new("UNAVAILABLE · " + Reason(result.Status), MissingJobRows, 0);
        return JobViews.GetValue(frame, ProjectJobStatuses);
    }

    private static JobStatusDisplay ProjectJobStatuses(NamedObservationFrame frame)
    {
        var receipts = frame.JobStatuses.ToDictionary(item => item.Name, StringComparer.Ordinal);
        int count = 0;
        var rows = new JobStatusDisplayRow[JobLabels.Length];
        for (int i = 0; i < rows.Length; i++)
        {
            var job = JobLabels[i];
            if (!receipts.TryGetValue(job.Name, out var receipt)) { rows[i] = MissingJobRows[i]; continue; }
            ++count;
            bool known = receipt.Status is "OK" or "READ" or "ACK" or "REPLY" or "NAK_0x0A" or "UNAVAILABLE";
            rows[i] = new(job.Name, job.Label, receipt.Status,
                known ? "Ответ источника." : "Неизвестный статус источника; показан без замены.", true);
        }
        string label = new string(frame.Owner.Label.Select(c => char.IsControl(c) ? ' ' : c).ToArray());
        string utc = frame.ObservedUtc.ToString("yyyy-MM-dd HH:mm:ss.fff 'UTC'", CultureInfo.InvariantCulture);
        return new($"Получено статусов: {count}/{rows.Length} · VIRTUAL · {label} · снимок {frame.Sequence} · {utc}",
            count == 0 ? MissingJobRows : Array.AsReadOnly(rows), count);
    }

    internal static NamedDiagnosticPresentation Build(bool selectedVirtual, NamedSessionView? view)
    {
        if (!selectedVirtual) return Empty("Выбран другой режим; текущие именованные значения очищены.");
        if (view is not NamedSessionView result)
            return Empty("Квалифицированный источник не передан приложению.");
        if (!result.HasCurrentPresentation || result.Frame is not { } frame ||
            (frame.Origin != NamedSampleOrigin.Virtual || frame.Owner.Origin != NamedSampleOrigin.Virtual))
            return Empty(Reason(result.Status));

        var supplied = frame.Observations.ToDictionary(row => row.Name, StringComparer.Ordinal);
        var rows = new List<NamedDiagnosticRow>(Channels.Length);
        foreach (var channel in Channels)
        {
            if (!supplied.TryGetValue(channel.Name, out var observation))
                rows.Add(Missing(channel, "Нет показания в текущем снимке."));
            else if (!string.Equals(observation.Unit, channel.Unit, StringComparison.Ordinal) ||
                !double.IsFinite(observation.Value))
                rows.Add(Missing(channel, "Единица или значение не соответствует контракту."));
            // RPM and supply voltage are non-negative in the existing strip.
            // Apply that constraint once, before *any* consumer sees the value;
            // temperatures and the diagnostic angle remain signed.
            else if (observation.Value < 0 &&
                channel.Name is ("STATUS_MOTORDREHZAHL" or "STATUS_UBATT"))
                rows.Add(Missing(channel, "Отрицательное значение не соответствует контракту канала."));
            else
                rows.Add(new NamedDiagnosticRow(channel.Name, channel.Label,
                    observation.Value.ToString("R", CultureInfo.InvariantCulture) + " " + channel.DisplayUnit,
                    "Именованный результат · единица источника: " + channel.Unit, true) { Observation = observation });
        }
        int count = rows.Count(row => row.HasValue);
        if (count == 0)
            return new NamedDiagnosticPresentation("UNAVAILABLE · нет подходящих именованных значений текущего снимка.",
                rows.AsReadOnly(), 0);

        string ownerLabel = new string(frame.Owner.Label.Select(c => char.IsControl(c) ? ' ' : c).ToArray());
        string frameStatus = result.Status == NamedSessionViewStatus.AcceptedNew
            ? "Принят новый снимок" : "Тот же снимок (не новый результат)";
        string stamp = frame.ObservedUtc.ToString("yyyy-MM-dd HH:mm:ss.fff 'UTC'", CultureInfo.InvariantCulture);
        string text = $"{frameStatus} · VIRTUAL · представление {count}/{Channels.Length}\n" +
            $"Метка владельца: {ownerLabel} · последовательность {frame.Sequence} · {stamp}\n" +
            "Только именованные числа; не подтверждает подключение двигателя, IDENT или память ошибок.";
        return new NamedDiagnosticPresentation(text, rows.AsReadOnly(), count)
        {
            Identity = new NamedPresentationIdentity(frame.Owner, frame.Sequence, frame.ObservedUtc)
        };
    }

    private static NamedDiagnosticRow Missing(Channel channel, string reason) =>
        new(channel.Name, channel.Label, "—", reason + " Ожидаемая единица: " + channel.Unit, false);

    private static NamedDiagnosticPresentation Empty(string reason) =>
        new("UNAVAILABLE · " + reason,
            Array.AsReadOnly(Channels.Select(channel => Missing(channel, "Текущее показание отсутствует.")).ToArray()), 0);

    private static string Reason(NamedSessionViewStatus status) => status switch
    {
        NamedSessionViewStatus.Unavailable => "Нет текущей публикации.",
        NamedSessionViewStatus.WrongOwner => "Чужой владелец снимка.",
        NamedSessionViewStatus.WrongOrigin => "Несоответствие происхождения.",
        NamedSessionViewStatus.Stale => "Снимок устарел.",
        NamedSessionViewStatus.FutureTimestamp => "Время снимка позже текущего.",
        NamedSessionViewStatus.OutOfOrder => "Нарушен порядок снимков.",
        NamedSessionViewStatus.Replay => "Повтор ранее очищенного снимка отклонён.",
        NamedSessionViewStatus.NonMonotonicTime => "Нарушен порядок времени наблюдения.",
        NamedSessionViewStatus.ProviderFault => "Нет доступного результата публикации.",
        NamedSessionViewStatus.Closed => "Представление закрыто.",
        _ => "Нет принятого именованного снимка."
    };
}
