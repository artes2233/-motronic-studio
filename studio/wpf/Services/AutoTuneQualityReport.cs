using System;
using System.Text;
using MotronicStudio.Wpf.Models;

namespace MotronicStudio.Wpf.Services;

/// <summary>Read-only quality report of accepted samples from one local MODEL run.</summary>
internal static class AutoTuneQualityReport
{
    internal static string BuildHtml(
        LocalModelAutoTuneScope evidence, Guid runId, bool modelSelected,
        int[,] hits, double[,] errSumPct, double[,] currentModelValues,
        string? hitText, string? gainText)
    {
        if (!modelSelected || runId == Guid.Empty || evidence.RunId != runId || !evidence.HasSamples)
            throw new InvalidOperationException("Нет принятых отсчётов текущего сеанса PLANT_ONLY.");
        if (!LocalModelAutoTuneScope.TryParseApplyInputs(hitText, gainText, out int minHits, out double gainPct))
            throw new ArgumentException("Нужны целое N ≥ 1 и шаг 5–100 %.");
        int rows = hits.GetLength(0);
        int cols = hits.GetLength(1);
        if (rows == 0 || cols == 0 ||
            errSumPct.GetLength(0) != rows || errSumPct.GetLength(1) != cols ||
            currentModelValues.GetLength(0) != rows || currentModelValues.GetLength(1) != cols)
            throw new ArgumentException("Размеры локальной статистики не совпадают с модельной картой.");

        // A report may describe a paused model run, but never unaccepted samples.
        var readiness = evidence.Readiness(runId, true, false, false, hitText, gainText, hits);
        if (readiness.State != LocalAutoTuneReadyState.NoCurrentCombustion)
            throw new InvalidOperationException("Неполная статистика текущего сеанса; отчёт не создан.");

        long totalHits = 0;
        int eligible = 0;
        var sb = new StringBuilder();
        sb.AppendLine("<!DOCTYPE html><html lang='ru'><head><meta charset='utf-8'>");
        sb.AppendLine("<title>Motronic Studio — AutoTune Report</title>");
        sb.AppendLine("<style>body{background:#0B0D11;color:#E2E8F0;font-family:Consolas,monospace;padding:20px;}table{border-collapse:collapse;font-size:12px;}td,th{border:1px solid #282F3A;padding:5px 7px;text-align:center;}th{background:#14181F;color:#F59E0B;}.ok{background:#14532D;color:#DCFCE7;}.skip{color:#94A3B8;}</style>");
        sb.AppendLine("</head><body>");
        sb.AppendLine("<h2>AutoTune Quality Report · PLANT_ONLY · локальная модель</h2>");
        sb.AppendLine(FormattableString.Invariant($"<p>Сеанс: {runId:D} · Создано UTC: {DateTime.UtcNow:yyyy-MM-dd HH:mm:ss} · Мин. попаданий: {minHits} · Настройка шага: {gainPct:G}%</p>"));
        sb.AppendLine("<p>Только фактически принятые наблюдения локальной модели. AFR: минимум / среднее / максимум. Не измерения ЭБУ или ШДК; не прогноз поправок.</p>");
        sb.AppendLine("<table><tr><th>R/C</th>");
        for (int c = 0; c < cols; c++) sb.Append($"<th>C{c + 1}</th>");
        sb.AppendLine("</tr>");

        for (int r = 0; r < rows; r++)
        {
            sb.Append($"<tr><th>R{r + 1}</th>");
            for (int c = 0; c < cols; c++)
            {
                int n = hits[r, c];
                var observed = evidence.Cell(r, c);
                if (n < 0 || !double.IsFinite(errSumPct[r, c]) ||
                    (observed?.Count ?? 0) != n ||
                    (observed is not null && (!double.IsFinite(observed.Min) ||
                        !double.IsFinite(observed.Mean) || !double.IsFinite(observed.Max) ||
                        observed.Min <= 0 || observed.Mean < observed.Min || observed.Mean > observed.Max)))
                    throw new InvalidOperationException("Некорректные наблюдения локальной модели; отчёт не создан.");
                totalHits += n;
                if (observed is null)
                {
                    sb.Append("<td class='skip'>— (n=0)</td>");
                    continue;
                }
                bool adequate = n >= minHits;
                if (adequate) eligible++;
                string css = adequate ? "ok" : "skip";
                sb.Append(FormattableString.Invariant($"<td class='{css}'>{observed.Min:F2} / {observed.Mean:F2} / {observed.Max:F2}<br><small>n={n}</small></td>"));
            }
            sb.AppendLine("</tr>");
        }
        sb.AppendLine("</table>");
        sb.AppendLine($"<p>Всего принятых отсчётов: <b>{totalHits}</b> · Ячеек по порогу N: <b>{eligible}</b> / {rows * cols}</p>");
        sb.AppendLine("</body></html>");
        return sb.ToString();
    }
}
