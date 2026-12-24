using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;

namespace MotronicStudio.Wpf.Models;

internal sealed record NamedDiagnosticRow(string Name, string Label, string ValueText, string Detail, bool HasValue);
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
            else
                rows.Add(new NamedDiagnosticRow(channel.Name, channel.Label,
                    observation.Value.ToString("R", CultureInfo.InvariantCulture) + " " + channel.DisplayUnit,
                    "Именованный результат · единица источника: " + channel.Unit, true));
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
