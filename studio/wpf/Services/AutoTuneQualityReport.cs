using System;
using System.Globalization;
using System.Text;

namespace MotronicStudio.Wpf.Services;

/// <summary>
/// Read-only AutoTune quality gates and standalone dark HTML report generator
/// (ported concept from dot/roadmap-autotune).
/// Never modifies ECU memory; proposes bounded corrections only for cells meeting minHits.
/// </summary>
public static class AutoTuneQualityReport
{
    public static string BuildHtml(
        int[,] hits,
        double[,] errSumPct,
        int minHits,
        double gainPct,
        string sourceLabel)
    {
        int rows = hits.GetLength(0);
        int cols = hits.GetLength(1);
        double gain = Math.Clamp(gainPct, 5.0, 100.0) / 100.0;
        int accepted = 0;
        int totalHits = 0;

        var sb = new StringBuilder();
        sb.AppendLine("<!DOCTYPE html><html lang='ru'><head><meta charset='utf-8'>");
        sb.AppendLine("<title>Motronic Studio — AutoTune Report</title>");
        sb.AppendLine("<style>body{background:#0B0D11;color:#E2E8F0;font-family:Consolas,monospace;padding:20px;}table{border-collapse:collapse;font-size:12px;}td,th{border:1px solid #282F3A;padding:5px 7px;text-align:center;}th{background:#14181F;color:#F59E0B;}.ok{background:#14532D;color:#DCFCE7;}.rich{background:#1E3A8A;color:#DBEAFE;}.lean{background:#7C2D12;color:#FFEDD5;}.skip{color:#64748B;}</style>");
        sb.AppendLine("</head><body>");
        sb.AppendLine($"<h2>AutoTune Quality Report · {System.Net.WebUtility.HtmlEncode(sourceLabel)}</h2>");
        sb.AppendLine($"<p>Создано: {DateTime.Now:yyyy-MM-dd HH:mm:ss} · Мин. попаданий: {minHits} · Коэфф. шага: {gainPct:0}%</p>");
        sb.AppendLine("<table><tr><th>R/C</th>");
        for (int c = 0; c < cols; c++) sb.Append($"<th>C{c}</th>");
        sb.AppendLine("</tr>");

        for (int r = 0; r < rows; r++)
        {
            sb.Append($"<tr><th>R{r}</th>");
            for (int c = 0; c < cols; c++)
            {
                int n = hits[r, c];
                totalHits += n;
                if (n < minHits || n <= 0)
                {
                    sb.Append($"<td class='skip'>· ({n})</td>");
                    continue;
                }
                double avgErr = errSumPct[r, c] / n;
                double corr = Math.Clamp(avgErr * gain, -15.0, 15.0);
                accepted++;
                string cls = Math.Abs(corr) < 1.5 ? "ok" : (corr > 0 ? "lean" : "rich");
                sb.Append($"<td class='{cls}'>{(corr >= 0 ? "+" : "")}{corr.ToString("F1", CultureInfo.InvariantCulture)}%<br><small>n={n}</small></td>");
            }
            sb.AppendLine("</tr>");
        }
        sb.AppendLine("</table>");
        sb.AppendLine($"<p>Всего попаданий: <b>{totalHits}</b> · Принято ячеек: <b>{accepted}</b> / {rows * cols}</p>");
        sb.AppendLine("</body></html>");
        return sb.ToString();
    }
}
