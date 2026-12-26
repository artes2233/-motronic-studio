using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace MotronicStudio.Wpf.Models;

// Versioned local editor backup only. No executable payload, transport, device,
// image conversion, project acquisition or external file discovery.
internal static class LocalDraftDocument
{
    private const string Format = "MotronicStudio.LocalDraft";
    private const int Version = 1;
    public const string DemoKind = "LOCAL_DEMO_CATALOG";
    public const string XdfKind = "LOCAL_XDF_CATALOG";
    public const int MaxDocumentBytes = 16 * 1024 * 1024;

    public static string Serialize(IReadOnlyList<CalibrationMap> catalog, string kind, string? sourceSha)
    {
        string? source = NormalizeSource(kind, sourceSha);
        string identity = CatalogIdentity(catalog, kind, source);
        var maps = catalog.Select(map =>
        {
            var values = new double[map.Rows][];
            for (int r = 0; r < map.Rows; r++)
            {
                values[r] = new double[map.Cols];
                for (int c = 0; c < map.Cols; c++)
                {
                    double v = map.Values[r, c];
                    if (!double.IsFinite(v)) throw Invalid("Локальный черновик содержит нечисловые значения.");
                    values[r][c] = v;
                }
            }
            return new { id = map.Id, rows = map.Rows, cols = map.Cols, values };
        }).ToArray();

        string result = JsonSerializer.Serialize(new
        {
            format = Format, version = Version, datasetKind = kind,
            sourceSha256 = source, catalogSha256 = identity, maps
        }, new JsonSerializerOptions { WriteIndented = true });
        if (Encoding.UTF8.GetByteCount(result) > MaxDocumentBytes)
            throw Invalid("Локальный черновик превышает допустимый размер.");
        return result;
    }

    public static Prepared Open(string path, IReadOnlyList<CalibrationMap> catalog, string kind, string? sourceSha)
    {
        using var stream = File.OpenRead(path);
        return Read(stream, catalog, kind, sourceSha);
    }

    internal static Prepared Read(Stream stream, IReadOnlyList<CalibrationMap> catalog, string kind, string? sourceSha)
    {
        if (!stream.CanSeek || stream.Position != 0 || stream.Length == 0 || stream.Length > MaxDocumentBytes)
            throw Invalid("Размер файла локального черновика недопустим.");
        string? source = NormalizeSource(kind, sourceSha);
        string identity = CatalogIdentity(catalog, kind, source);
        using var json = JsonDocument.Parse(stream, new JsonDocumentOptions { MaxDepth = 16 });
        var root = json.RootElement;
        RequireProperties(root, "format", "version", "datasetKind", "sourceSha256", "catalogSha256", "maps");
        if (String(root, "format") != Format)
            throw Invalid("Неизвестный формат локального черновика.");
        if (Integer(root, "version") != Version)
            throw Invalid("Эта версия локального черновика не поддерживается.");
        if (String(root, "datasetKind") != kind ||
            OptionalString(root, "sourceSha256") != source || String(root, "catalogSha256") != identity)
            throw Invalid("Черновик принадлежит другому каталогу. Сначала открой его исходный локальный набор.");

        var maps = root.GetProperty("maps");
        RequireArrayLength(maps, catalog.Count);
        var prepared = new (CalibrationMap Map, double[,] Values)[catalog.Count];
        for (int i = 0; i < catalog.Count; i++)
        {
            var entry = maps[i];
            var map = catalog[i];
            RequireProperties(entry, "id", "rows", "cols", "values");
            if (String(entry, "id") != map.Id || Integer(entry, "rows") != map.Rows ||
                Integer(entry, "cols") != map.Cols)
                throw Invalid("Идентификатор или форма карты не совпадает с текущим каталогом.");
            var matrix = entry.GetProperty("values");
            RequireArrayLength(matrix, map.Rows);
            var values = new double[map.Rows, map.Cols];
            for (int r = 0; r < map.Rows; r++)
            {
                RequireArrayLength(matrix[r], map.Cols);
                for (int c = 0; c < map.Cols; c++)
                {
                    var cell = matrix[r][c];
                    if (cell.ValueKind != JsonValueKind.Number || !cell.TryGetDouble(out double v) ||
                        !double.IsFinite(v))
                        throw Invalid("В локальном черновике допустимы только конечные числовые значения.");
                    values[r, c] = v;
                }
            }
            prepared[i] = (map, values);
        }
        return new Prepared(prepared, identity, kind, source);
    }

    internal sealed class Prepared
    {
        private readonly (CalibrationMap Map, double[,] Values)[] _entries;
        private readonly string _identity;
        private readonly string _kind;
        private readonly string? _source;
        private bool _consumed;

        internal Prepared((CalibrationMap Map, double[,] Values)[] entries, string identity, string kind, string? source)
        {
            _entries = entries;
            _identity = identity;
            _kind = kind;
            _source = source;
        }

        // Read-only copies for comparing two saved local documents. Recheck the
        // exact current catalog and object references; no values are applied and
        // the one-shot apply token is neither consumed nor reset.
        internal bool TryCopyForReview(IReadOnlyList<CalibrationMap> catalog, string kind, string? sourceSha,
            out List<(CalibrationMap Map, double[,] Values)> copies)
        {
            copies = new();
            if (_consumed || kind != _kind || NormalizeSource(kind, sourceSha) != _source ||
                catalog.Count != _entries.Length || CatalogIdentity(catalog, kind, _source) != _identity)
                return false;
            for (int i = 0; i < _entries.Length; i++)
                if (!ReferenceEquals(catalog[i], _entries[i].Map)) return false;
            copies = _entries.Select(e => (Map: e.Map, Values: (double[,])e.Values.Clone())).ToList();
            return true;
        }

        // Recheck the whole current catalog, including object references, before
        // touching values. Allocate both replacement values and the saved baseline
        // before committing so an error cannot apply a partially validated draft.
        public bool TryApply(IReadOnlyList<CalibrationMap> catalog, string kind, string? sourceSha,
            out List<(CalibrationMap Map, double[,] Values)> savedBaseline)
        {
            savedBaseline = new();
            if (_consumed || kind != _kind || NormalizeSource(kind, sourceSha) != _source ||
                catalog.Count != _entries.Length || CatalogIdentity(catalog, kind, _source) != _identity)
                return false;
            for (int i = 0; i < _entries.Length; i++)
                if (!ReferenceEquals(catalog[i], _entries[i].Map)) return false;

            var next = _entries.Select(e => (Map: e.Map, Values: (double[,])e.Values.Clone())).ToArray();
            var baseline = next.Select(e => (Map: e.Map, Values: (double[,])e.Values.Clone())).ToList();
            foreach (var entry in next) entry.Map.Values = entry.Values;
            _consumed = true;
            savedBaseline = baseline;
            return true;
        }
    }

    // Equality token for the loaded local catalog, not authentication of a file
    // or proof of profile qualification. Include metadata, axis labels, shape
    // and exact original display values; exclude editable draft values.
    private static string CatalogIdentity(IReadOnlyList<CalibrationMap> catalog, string kind, string? source)
    {
        if (catalog.Count == 0) throw Invalid("Локальный каталог пуст.");
        using var buffer = new MemoryStream();
        using (var writer = new BinaryWriter(buffer, Encoding.UTF8, leaveOpen: true))
        {
            writer.Write(Format); writer.Write(Version); writer.Write(kind);
            writer.Write(source is not null);
            if (source is not null) writer.Write(source);
            writer.Write(catalog.Count);
            var ids = new HashSet<string>(StringComparer.Ordinal);
            foreach (var m in catalog)
            {
                if (string.IsNullOrWhiteSpace(m.Id) || !ids.Add(m.Id) || m.Rows <= 0 || m.Cols <= 0 ||
                    m.Stock.GetLength(0) != m.Rows || m.Stock.GetLength(1) != m.Cols)
                    throw Invalid("Локальный каталог имеет неоднозначные идентификаторы или несовместимые формы.");
                writer.Write(m.Id); writer.Write(m.Group); writer.Write(m.Name); writer.Write(m.Description);
                writer.Write(m.Unit); writer.Write(m.Step); writer.Write(m.Min); writer.Write(m.Max); writer.Write(m.Decimals);
                writer.Write(m.Is1D); writer.Write(m.XLabel); writer.Write(m.YLabel);
                writer.Write(m.XAxisLabelsComplete); writer.Write(m.YAxisLabelsComplete);
                WriteAxis(writer, m.XAxis); WriteAxis(writer, m.YAxis);
                writer.Write(m.IsBinaryBacked);
                if (m.BinOffset.HasValue) writer.Write(m.BinOffset.Value);
                writer.Write(m.Bits); writer.Write(m.IsSigned); writer.Write(m.IsLittleEndian); writer.Write(m.Equation);
                writer.Write(m.Rows); writer.Write(m.Cols);
                for (int r = 0; r < m.Rows; r++)
                    for (int c = 0; c < m.Cols; c++) writer.Write(m.Stock[r, c]);
            }
        }
        return Convert.ToHexString(SHA256.HashData(buffer.ToArray())).ToLowerInvariant();
    }

    private static void WriteAxis(BinaryWriter writer, double[] labels)
    {
        writer.Write(labels.Length);
        foreach (double label in labels) writer.Write(label);
    }

    private static string? NormalizeSource(string kind, string? source)
    {
        if (kind == DemoKind && source is null) return null;
        if (kind == XdfKind && source is not null && source.Length == 64 && source.All(Uri.IsHexDigit))
            return source.ToLowerInvariant();
        throw Invalid("Неизвестный или неполный источник локального каталога.");
    }

    private static void RequireProperties(JsonElement element, params string[] names)
    {
        if (element.ValueKind != JsonValueKind.Object) throw Invalid("Ожидался объект локального черновика.");
        var expected = new HashSet<string>(names, StringComparer.Ordinal);
        foreach (var property in element.EnumerateObject())
            if (!expected.Remove(property.Name)) throw Invalid("Неизвестное или повторное поле локального черновика.");
        if (expected.Count != 0) throw Invalid("В локальном черновике отсутствуют обязательные поля.");
    }

    private static void RequireArrayLength(JsonElement element, int count)
    {
        if (element.ValueKind != JsonValueKind.Array || element.GetArrayLength() != count)
            throw Invalid("Размер локального черновика не совпадает с текущим каталогом.");
    }

    private static string String(JsonElement element, string name) =>
        OptionalString(element, name) ?? throw Invalid("Ожидалось текстовое поле локального черновика.");

    private static string? OptionalString(JsonElement element, string name)
    {
        var value = element.GetProperty(name);
        if (value.ValueKind == JsonValueKind.Null) return null;
        if (value.ValueKind != JsonValueKind.String) throw Invalid("Ожидалось текстовое поле локального черновика.");
        return value.GetString();
    }

    private static int Integer(JsonElement element, string name)
    {
        var value = element.GetProperty(name);
        if (value.ValueKind != JsonValueKind.Number || !value.TryGetInt32(out int result))
            throw Invalid("Ожидалось целое число локального черновика.");
        return result;
    }

    private static InvalidDataException Invalid(string reason) => new(reason);
}
