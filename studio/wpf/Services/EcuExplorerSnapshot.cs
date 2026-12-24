using System;
using System.Text;

namespace MotronicStudio.Wpf.Services;

/// <summary>
/// Read-only passport and verified memory map summary for Bosch Motronic M3.1
/// (0 261 200 405, SW 1267357951 / 7951.bin, E34 M50B25 non-VANOS).
/// Ported concept from dot/roadmap-ecu-explorer.
/// </summary>
public static class EcuExplorerSnapshot
{
    public static string BuildPassportText(int loadedMapsCount, string? loadedBinPath, string activeMode)
    {
        var sb = new StringBuilder();
        sb.AppendLine("ECU PASSPORT · справочный профиль Bosch Motronic M3.1");
        sb.AppendLine("Справочная модель: HW 0 261 200 405 · SW 1267357951 (E34 M50B25 non-VANOS)");
        sb.AppendLine("Фактическая идентичность ЭБУ/прошивки: UNAVAILABLE (не проверена этим окном).");
        sb.AppendLine($"Выбранный режим: {activeMode} · Загружено карт: {loadedMapsCount}");
        sb.AppendLine($"Выбранный BIN: {(string.IsNullOrWhiteSpace(loadedBinPath) ? "не выбран" : System.IO.Path.GetFileName(loadedBinPath))}");
        sb.AppendLine("Ниже — справочные сведения профиля, не текущие параметры сеанса.");
        sb.AppendLine("------------------------------------------------------------");
        sb.AppendLine("CAL ROM (банк 2):        0x6A00..0x799B (4000 Б)");
        sb.AppendLine("MODE_1 RAM (запись):     0x5000..0x5ECD (3790 Б, Backup/Restore)");
        sb.AppendLine("MODE_1 RAM (LOCKED RO):  0x5ECE..0x5F9B (только чтение)");
        sb.AppendLine("0x6040 (5 Б поток):      cmd=b[2], cyl=b[2]&7 (0..5), ram44d8=b[3..4] LE");
        sb.AppendLine("KW71 DME31:              34 задания · 5-baud 0x10 · keepalive 900 мс");
        sb.AppendLine("ШДК:                     AEM 30-0300 (9600 8N1 ASCII AFR, отд. COM)");
        return sb.ToString().TrimEnd();
    }
}
