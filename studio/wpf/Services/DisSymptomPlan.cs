using System;
using System.Collections.Generic;
using System.Text;

namespace MotronicStudio.Wpf.Services;

/// <summary>
/// Symptom-guided BMW DIS diagnostic test plans for M50B25 / Bosch M3.1 (0 261 200 405, SW 7951).
/// Maps real engine symptoms to exact DME31 KW71 job IDs.
/// Ported concept from dot/dis-test-plan-final.
/// </summary>
public static class DisSymptomPlan
{
    public sealed record Plan(string Title, string Symptom, string[] JobIds, string Checks);

    public static readonly IReadOnlyList<Plan> Plans = new[]
    {
        new Plan(
            "Трудный холодный пуск",
            "Долгая прокрутка, нестабильный запуск на холодную",
            new[] { "23", "24", "25", "18", "22" },
            "Сверить ДТОЖ (ECT) и ДТВ (IAT) с температурой улицы, просадку UBATT на стартере, ДМРВ и обороты."),
        new Plan(
            "Нестабильный холостой ход",
            "Плавают обороты 600..1100, глохнет при сбросе газа",
            new[] { "22", "27", "19", "18", "20", "21" },
            "Проверить признак S_LL=1 в STATUS_DIGITAL (27), ДКП (19), подсос по ДМРВ (18), УОЗ (20) и лямбду (21)."),
        new Plan(
            "Провал на разгоне / тупит",
            "Задержка отклика при нажатии газа, слабая тяга",
            new[] { "18", "19", "20", "21", "22", "25" },
            "Проверить рост напряжения ДМРВ (18) и ДКП (19), отскок УОЗ (20), уход смеси в бедную (21) и UBATT (25)."),
        new Plan(
            "Богатая / бедная смесь",
            "Запах топлива, большой расход или белая свеча",
            new[] { "21", "18", "23", "24", "07" },
            "Проверить напряжение узкополосной лямбды (21), показания ДМРВ (18), завышенный/заниженный ДТОЖ (23) и ошибки FS_LESEN (07).")
    };

    public static string FormatAllPlans()
    {
        var sb = new StringBuilder();
        sb.AppendLine("BMW DIS · СПРАВОЧНЫЕ ПЛАНЫ ПО СИМПТОМАМ (M50B25 / 405)");
        sb.AppendLine("Статические рекомендации. Задания не запускались; результаты диагностики отсутствуют.");
        sb.AppendLine("------------------------------------------------------------");
        foreach (var p in Plans)
        {
            sb.AppendLine($"• {p.Title} [KW71: {string.Join(", ", p.JobIds)}]");
            sb.AppendLine($"  {p.Checks}");
        }
        return sb.ToString().TrimEnd();
    }
}
