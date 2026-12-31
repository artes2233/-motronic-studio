using System.Linq;

namespace MotronicApp;

/// <summary>
/// Immobiliser (EWS) delete. A paired DME will not give fuel and spark until it has
/// exchanged its secret with the car's EWS module and key; this is a small patch to the
/// program code so the DME always takes the "authorised" branch and runs without the module
/// or the key. For an engine swap or a track car the owner has.
///
/// File edit only: the program makes a patched file to flash with a programmer; nothing here is
/// written to a real ECU. The patch is guarded by the expected original bytes, so a wrong
/// program (or an already-deleted file) is refused, not written blindly. Checksums are
/// recomputed by Block.Fix on save, like any other edit.
///
/// The bytes come from the open, MIT-licensed GT-Drones/ECUuntoucher project (which cross-checks
/// the public ayyo42069/MS43EWSPATCHER and MS42EWSPATCHER against many stock reads). They are
/// NOT bench-tested or road-tested here, so a delete is only offered behind an explicit
/// "I understand it is unverified, for my own car" acknowledgement.
/// </summary>
public static class Ews
{
    public sealed record Edit(int At, byte[] Was, byte[] Now, string Note);
    public sealed record Patch(string Program, string How, string[] Warn, Edit[] Edits);

    private static byte[] H(string s) => Convert.FromHexString(s.Replace(" ", ""));
    private static Edit E(int at, string was, string now, string note) => new(at, H(was), H(now), note);

    // Verified-original on many stock reads of exactly these programs (430069 / 0110C6);
    // not started on a car in this project. Source: GT-Drones/ECUuntoucher (MIT), docs/blocks/LICENSE-ECUuntoucher.txt.
    private static readonly Dictionary<string, Patch> Known = new()
    {
        ["ms43"] = new(
            "430069 (M54)",
            "Вызов проверки EWS в программе ЭБУ перенаправляется на короткую вставку, которая сразу возвращает «разрешено». ЭБУ заводится без модуля EWS и с любым ключом. Заодно снимается запись ошибки иммобилайзера.",
            new[] { "Не проверено на машине. Только для вашей машины или замены двигателя.", "В блок ничего не пишется: программа делает файл, его записывают программатором." },
            new[]
            {
                E(0x600D8, "DA 0A 6C DD", "DA 0D F8 3B", "перенаправление вызова проверки EWS на вставку"),
                E(0x53BF8, "00 00 FF FF FF FF FF FF", "DA 0A E4 FC 0E 1A DB 00", "вставка в свободном месте: проходит проверку и возвращает «разрешено»"),
                E(0x70A6E, "02", "00", "не записывать ошибку иммобилайзера"),
            }),
        ["ms42"] = new(
            "0110C6 (M52TU)",
            "Проверка EWS в программе ЭБУ заменяется на месте переходом, который возвращает «разрешено». ЭБУ заводится без модуля EWS и с любым ключом.",
            new[] { "Не проверено на машине. Только для вашей машины или замены двигателя.", "В блок ничего не пишется: программа делает файл, его записывают программатором." },
            new[]
            {
                E(0x283BA, "88 90 88 60 8A 0E 02 F0 EA 00", "DA 07 C8 59 FE 0E 2E 0F DB 00", "проверка EWS заменена на «разрешено»"),
            }),
    };

    private static int Match(byte[] d, Edit e) =>
        d.AsSpan(e.At, e.Was.Length).SequenceEqual(e.Was) ? 0 : d.AsSpan(e.At, e.Now.Length).SequenceEqual(e.Now) ? 1 : -1;

    /// <summary>What the program shows on the EWS page for the open block.</summary>
    public static object Info(Block k, byte[] d)
    {
        if (!Known.TryGetValue(k.Id, out var p))
            return new
            {
                known = false,
                // Honest default: do not assert whether EWS is present unless it is sure.
                message = "Проверенного отключения EWS для этой программы в открытом доступе нет. Разбираю саму прошивку; без проверки на машине включать не буду.",
            };

        var states = p.Edits.Select(e => Match(d, e)).ToArray();
        bool applied = states.All(s => s == 1);
        bool stock = states.All(s => s == 0);
        return new
        {
            known = true,
            program = p.Program,
            how = p.How,
            warn = p.Warn,
            applied,
            canApply = stock || applied,
            source = "Байты из открытого проекта GT-Drones/ECUuntoucher (MIT), сверены с заводскими чтениями. На машине не проверялись.",
            mismatch = !stock && !applied ? "Файл не совпадает с известной программой: часть мест уже изменена или это другая версия. Отключение не применяю." : null,
            edits = p.Edits.Select((e, i) => new
            {
                at = $"0x{e.At:X}",
                was = Convert.ToHexString(e.Was),
                now = Convert.ToHexString(e.Now),
                note = e.Note,
                state = states[i] == 1 ? "уже отключено" : states[i] == 0 ? "сток" : "не совпадает",
            }).ToArray(),
        };
    }

    public static bool CanApply(Block k, byte[] d) =>
        Known.TryGetValue(k.Id, out var p) && p.Edits.All(e => Match(d, e) == 0);

    /// <summary>Returns a copy of the whole file with the EWS delete applied; caller runs Block.Fix to redo the checksums. Refuses a file that does not match the known program.</summary>
    public static byte[] Apply(Block k, byte[] d)
    {
        if (!Known.TryGetValue(k.Id, out var p))
            throw new InvalidOperationException("Отключение EWS для этого блока ещё не сделано.");
        foreach (var e in p.Edits)
        {
            int m = Match(d, e);
            if (m < 0) throw new InvalidOperationException("Файл не совпадает с известной программой — часть мест уже изменена или это другая версия. Отключение не применено.");
            if (m == 0) e.Now.CopyTo(d, e.At);
        }
        return d;
    }
}
