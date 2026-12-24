using System.Collections.Generic;
using System.IO;

namespace MotronicStudio.Wpf.Models;

// Two saved JSON documents for one exact local catalog. No restore, conversion,
// default reference fallback, current-project substitution or live data.
internal static class LocalSavedDraftCompare
{
    internal static List<DiffRow> Compare(LocalDraftDocument.Prepared a, LocalDraftDocument.Prepared b,
        IReadOnlyList<CalibrationMap> catalog, string kind, string? sourceSha)
    {
        if (!a.TryCopyForReview(catalog, kind, sourceSha, out var left) ||
            !b.TryCopyForReview(catalog, kind, sourceSha, out var right))
            throw new InvalidDataException("Текущий локальный каталог изменился; сравнение отменено.");
        var rows = new List<DiffRow>();
        for (int i = 0; i < catalog.Count; i++)
            LocalDiffView.AppendPair(rows, catalog[i], left[i].Values, right[i].Values);
        return rows;
    }
}
