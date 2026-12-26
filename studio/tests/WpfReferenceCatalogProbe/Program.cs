using System.Text.RegularExpressions;
using MotronicStudio.Wpf.Models;

int checks = 0;
void Check(bool value, string name) { if (!value) throw new Exception(name); checks++; }
var all = ReferenceCatalog.All;
var maps = ReferenceCatalog.Filter("", ReferenceKind.StructuralMap);
var maf = ReferenceCatalog.Filter("", ReferenceKind.MafCurve);
var fields = ReferenceCatalog.Filter("", ReferenceKind.Constant);
Check(all.Count == 151, "100 reference tables/characteristic plus 51 fields");
Check(maps.Count == 99 && maf.Count == 1 && fields.Count == 51, "separate MAF, structural and scalar counts");
Check(maps.Select(x => x.Ordinal).SequenceEqual(Enumerable.Range(1, 99)), "stable structural ordinals");
Check(fields.Select(x => x.Ordinal).SequenceEqual(Enumerable.Range(1, 51)), "stable scalar ordinals");
Check(maf.Single().Ordinal == 100 && maf.Single().Shape == "256×1", "separate MAF metadata");
Check(all.Select(x => x.Id).Distinct().Count() == 151, "distinct display IDs");
Check(maps.Count(x => x.Status == ReferenceStatus.LimitedRole) == 4, "four limited confirmed roles");
Check(maps.Count(x => x.Status == ReferenceStatus.GeometryOnly) == 1, "one geometry-only structure");
Check(maps.Count(x => x.Status == ReferenceStatus.Candidate) == 93, "candidate labels not confirmed");
Check(maps.Count(x => x.Status == ReferenceStatus.Unknown) == 1, "missing matching definition retained");
Check(fields.Count(x => x.Status == ReferenceStatus.LimitedRole) == 20, "twenty scalar roles only");
Check(fields.Count(x => x.Status == ReferenceStatus.Unknown) == 31, "unconfirmed scalars retained");
Check(all.All(x => x.Units == (x.RpmCells != null ? "об/мин · по XDF" : "Не подтверждены")),
    "only published body rows carry an explicitly XDF-sourced RPM label");
Check(all.All(x => !string.IsNullOrWhiteSpace(x.Name) && !string.IsNullOrWhiteSpace(x.Source) && !string.IsNullOrWhiteSpace(x.Evidence)), "all names have provenance");
Check(all.Where(x => x.Status == ReferenceStatus.Candidate).All(x => x.Candidates.Length > 0 && x.StatusLabel.Contains("кандидат")), "candidate status explicit");
Check(maps.Single(x => x.Ordinal == 99).Status == ReferenceStatus.Unknown, "unknown map retained");
Check(ReferenceCatalog.Filter("дмрв", ReferenceKind.MafCurve).Single().Id == "ДМРВ 100", "case-insensitive MAF search");
Check(ReferenceCatalog.Filter("карта 27", ReferenceKind.StructuralMap, ReferenceStatus.LimitedRole).Any(x => x.Ordinal == 27), "id and status search");
Check(ReferenceCatalog.Filter("КОНСТАНТА 51", ReferenceKind.Constant).Single().Ordinal == 51, "ordinal search");
Check(ReferenceCatalog.Filter("совершенно отсутствующий запрос").Count == 0, "empty results");
Check(ReferenceCatalog.Filter(null, ReferenceKind.MafCurve, ReferenceStatus.LimitedRole).Count == 0, "combined mismatch");
Check(ReferenceCatalog.Filter("KB44", ReferenceKind.Constant).Count == 51, "source search");
Check(all.Where(x => x.Status == ReferenceStatus.Unknown).All(x => x.Name == "Назначение не установлено"), "no invented names for unknown rows");
Check(all.All(x => !Regex.IsMatch(x.Name + " " + x.Candidates, @"\b0x[0-9A-Fa-f]+\b|\b(?=[A-F0-9]{4,}\b)(?=[A-F0-9]*[0-9])[A-F0-9]+\b|\(\s*[x×]\s*\d+\s*\)")), "no technical addresses or scale hints in names");
var summary = ReferenceCatalog.Summarize(all);
Check(summary.Total == 151 && summary.GeometryKnown == 151, "descriptive extent, not full scale qualification");
Check(summary.RolesLimited == 24 && summary.RolesUnresolved == 127, "independent role counts");
Check(summary.ResearchNames == 24 && summary.XdfOnlyNames == 93 && summary.StructureNames == 2 &&
      summary.UnknownNames == 32, "independent name basis counts");
Check(summary.XdfCandidatePresent == 98 && summary.XdfCandidateAbsent == 53, "separate XDF availability counts");
Check(summary.UnitsUnresolved == 151 && all.All(x => !x.UnitsConfirmed), "no physical unit proof implied");
Check(fields.All(x => !string.IsNullOrWhiteSpace(x.ConstantReadingHint)), "all scalar hints explicit");
Check(fields.Where(x => !x.RoleLimited).All(x => x.ConstantReadingHint.StartsWith("Нет доказанного назначения")),
      "unresolved fields never receive plausible values");
Check(fields.Single(x => x.Ordinal == 2).ConstantReadingHint.Contains("единица скорости"), "speed threshold interpretation");
Check(fields.Single(x => x.Ordinal == 4).ConstantReadingHint.Contains("нельзя считать числом процентов"), "neutral correction is not percent");
Check(fields.Single(x => x.Ordinal == 41).ConstantReadingHint.Contains("не означает обороты"), "idle substitution is not an rpm target");
Check(fields.Single(x => x.Ordinal == 42).ConstantReadingHint.Contains("не означает напрямую"), "air check is not a measured air signal");
Check(fields.Where(x => !x.RoleLimited).All(x => !x.HasXdfCandidate && !x.UnitsConfirmed),
      "all 31 unresolved scalar fields retain absent XDF candidate and unresolved units");
Check(fields.Count(x => x.ConstantReadingHint.Contains("технически упакованная запись")) == 1,
      "only the source-identified packed record carries the special hint");
Check(ReferenceCatalog.Filter("упакованная запись", ReferenceKind.Constant).Single().Ordinal == 45,
      "packed record found through qualitative hint without claiming a role");
Check(fields.Single(x => x.Ordinal == 45) is { RoleLimited: false, UnitsConfirmed: false, NameBasis: ReferenceNameBasis.Unknown },
      "packed classification is structural and not a semantic promotion");
Check(maps.Concat(maf).All(x => x.ConstantReadingHint == ""), "no scalar guide on other entries");
Check(fields.All(x => x.GeometryLabel == "Поле описано") && maps.Concat(maf).All(x => x.GeometryLabel == "Форма известна"),
      "scalar structure distinguished from map geometry");
Check(maps.Single(x => x.Ordinal == 13) is { GeometryKnown: true, RoleLimited: false,
      NameBasis: ReferenceNameBasis.StructureDescription, HasXdfCandidate: true, UnitsConfirmed: false },
      "known geometry with candidate and unresolved role/units");
Check(maf.Single() is { GeometryKnown: true, RoleLimited: false, HasXdfCandidate: false, UnitsConfirmed: false },
      "MAF extent alone cannot establish physical units");
Check(ReferenceCatalog.Filter(null, confidence: ReferenceConfidenceFilter.RoleLimited).Count == 24, "limited-role filter");
Check(ReferenceCatalog.Filter(null, confidence: ReferenceConfidenceFilter.RoleUnresolved).Count == 127, "unresolved-role filter");
Check(ReferenceCatalog.Filter(null, confidence: ReferenceConfidenceFilter.NameXdfOnly).Count == 93, "XDF-only title filter");
Check(ReferenceCatalog.Filter(null, confidence: ReferenceConfidenceFilter.NameUnknown).Count == 32, "unknown title filter");
Check(ReferenceCatalog.Filter(null, confidence: ReferenceConfidenceFilter.NameResearch).Count == 24, "research description title filter");
Check(ReferenceCatalog.Filter(null, confidence: ReferenceConfidenceFilter.NameStructure).Count == 2, "structure description title filter");
Check(ReferenceCatalog.Filter(null, confidence: ReferenceConfidenceFilter.XdfCandidatePresent).Count == 98, "XDF provenance filter");
Check(ReferenceCatalog.Filter(null, confidence: ReferenceConfidenceFilter.XdfCandidateAbsent).Count == 53, "no XDF candidate filter");
Check(ReferenceCatalog.Filter(null, confidence: ReferenceConfidenceFilter.UnitsUnresolved).Count == 151, "units unresolved filter");
Check(ReferenceCatalog.Filter(null, confidence: ReferenceConfidenceFilter.GeometryKnown).Count == 151, "known structure filter");
Check(maps.Count(x => x.HasRpmAxisEvidence) == 49, "49 structural map ordinals have historical RPM axis evidence");
Check(maps.Count(x => x.HasRpmAxisEvidence && x.Shape.EndsWith("×1", StringComparison.Ordinal)) == 26,
      "26 one-axis maps have historical RPM axis evidence");
Check(maps.Count(x => x.HasRpmAxisEvidence && !x.Shape.EndsWith("×1", StringComparison.Ordinal)) == 23,
      "23 two-axis maps have historical RPM evidence for one axis only");
Check(maps.Where(x => x.HasRpmAxisEvidence && !x.Shape.EndsWith("×1", StringComparison.Ordinal))
      .All(x => x.AxisUnitsLabel.Contains("другая ось неизвестна")), "second axis remains unknown");
Check(maps.Where(x => !x.HasRpmAxisEvidence).All(x => x.AxisUnitsLabel == "Физ. единицы осей неизвестны"),
      "other structural axes remain unknown");
Check(fields.All(x => !x.HasRpmAxisEvidence && x.AxisUnitsLabel == "—") &&
      !maf.Single().HasRpmAxisEvidence && maf.Single().AxisUnitsLabel == "Отдельная характеристика",
      "constant and MAF ordinals do not inherit RPM scale");
Check(maps.Where(x => x.HasRpmAxisEvidence).All(x => !x.UnitsConfirmed),
      "RPM axis evidence never qualifies map-cell units");
Check(ReferenceCatalog.Filter("об/мин · истор. VM", ReferenceKind.StructuralMap).Count == 49,
      "historical axis evidence searchable");
Check(maps.All(x => x.AxisGroups.Count == (x.Shape.EndsWith("×1", StringComparison.Ordinal) ? 1 : 2)),
      "all 99 structural maps retain all descriptive axis groups");
Check(maps.SelectMany(x => x.AxisGroups).Count() == 125, "all 125 axes represented without values");
var groupCounts = maps.SelectMany(x => x.AxisGroups).GroupBy(x => x).ToDictionary(x => x.Key, x => x.Count());
Check(groupCounts.Count == 10 && groupCounts[ReferenceAxisGroup.Rpm] == 49 &&
      groupCounts[ReferenceAxisGroup.IntakeTemperatureCandidate] == 6 &&
      groupCounts[ReferenceAxisGroup.CoolantTemperatureCandidate] == 38 &&
      groupCounts[ReferenceAxisGroup.FilteredLoad] == 13 && groupCounts[ReferenceAxisGroup.CurrentLoad] == 4 &&
      groupCounts[ReferenceAxisGroup.BatteryVoltageCandidate] == 2 && groupCounts[ReferenceAxisGroup.ThrottleCandidate] == 2 &&
      groupCounts[ReferenceAxisGroup.CounterCandidate] == 1 && groupCounts[ReferenceAxisGroup.ServiceCandidate] == 2 &&
      groupCounts[ReferenceAxisGroup.Unknown] == 8, "axis group evidence totals");
Check(maps.Single(x => x.Ordinal == 29).AxisGroups.SequenceEqual(new[] { ReferenceAxisGroup.CounterCandidate }) &&
      new[] { 41, 69 }.All(n => maps.Single(x => x.Ordinal == n).AxisGroups.SequenceEqual(new[] { ReferenceAxisGroup.ServiceCandidate })),
      "XDF explicit counter and service intent remain candidates");
Check(maps.Single(x => x.Ordinal == 99).AxisGroups.SequenceEqual(new[] { ReferenceAxisGroup.Unknown }),
      "unresolved final map does not get a guessed axis scale");
Check(fields.Concat(maf).All(x => x.AxisGroups.Count == 0), "not applied to nonstructural records");
Check(ReferenceAxisEvidence.For(1, "1×1").Count == 0 && ReferenceAxisEvidence.For(1000, "1×1").Count == 0,
      "wrong shape or ordinal rejected");
Check(maps.All(x => !x.UnitsConfirmed) && maps.Where(x => !x.HasRpmAxisEvidence)
      .All(x => x.AxisUnitsLabel == "Физ. единицы осей неизвестны"), "groups do not qualify physical scales");
Check(maps.Where(x => x.AxisGroups.Contains(ReferenceAxisGroup.IntakeTemperatureCandidate))
      .All(x => x.AxisGroupsLabel.Contains("температура впуска (°C? без шкалы)") && !x.UnitsConfirmed) &&
      maps.Where(x => x.AxisGroups.Contains(ReferenceAxisGroup.CoolantTemperatureCandidate))
      .All(x => x.AxisGroupsLabel.Contains("температура ОЖ (°C? без шкалы)") && !x.UnitsConfirmed),
      "temperature intent clearly flagged without scale");
Check(ReferenceCatalog.Filter("счётчик", ReferenceKind.StructuralMap).Any(x => x.Ordinal == 29),
      "search matches descriptive axis group");
Check(ReferenceCatalog.Filter("неизвестно", ReferenceKind.Constant, confidence: ReferenceConfidenceFilter.NameUnknown).Count == 31,
      "text searches name basis within kind and confidence");
Check(ReferenceCatalog.Filter("поле описано", ReferenceKind.StructuralMap).Count == 0, "geometry text avoids scalar/map conflation");
Check(ReferenceCatalog.Filter("4×4", ReferenceKind.StructuralMap, confidence: ReferenceConfidenceFilter.XdfCandidatePresent).Any(x => x.Ordinal == 13),
      "shape search with XDF provenance");
Check(ReferenceCatalog.Filter("не подтверждены", ReferenceKind.Constant, confidence: ReferenceConfidenceFilter.UnitsUnresolved).Count == 51,
      "unit label search");
Check(ReferenceCatalog.Summarize(Array.Empty<ReferenceCatalogEntry>()) is { Total: 0, RolesUnresolved: 0, UnitsUnresolved: 0 },
      "no stale counts on empty result");
var expectedBodies = new Dictionary<int, string> {
    [3] = "920 / 800 / 640 / 640", [87] = "960 / 840 / 680 / 660",
    [88] = "1040 / 820 / 820 / 680", [89] = "1040 / 840 / 840 / 720" };
var bodies = ReferenceCatalog.Filter(null, confidence: ReferenceConfidenceFilter.PublishedRpmCells);
Check(bodies.Select(x => x.Ordinal).SequenceEqual(expectedBodies.Keys), "four existing IDs, no duplicate definitions");
foreach (var row in bodies)
{
    Check(row.RpmCells!.Values == expectedBodies[row.Ordinal] && !row.UnitsConfirmed &&
          !row.RoleLimited && row.StockDetail.Contains("KB44-XDF-951.csv"), "stock cells with named source, no promotion");
    Check((row.Ordinal == 3) == row.RpmCells.Basis.Contains("одного XDF"), "one XDF vs agreement of two");
}
Check(maps.Single(x => x.Ordinal == 88).StockDetail.Contains("Условие выбора не подтверждено") &&
      !maps.Single(x => x.Ordinal == 88).ReferenceName.Contains("A/C"), "AC not presented as confirmed");
Check(maps.Single(x => x.Ordinal == 89).StockDetail.Contains("Условие выбора не подтверждено") &&
      !maps.Single(x => x.Ordinal == 89).ReferenceName.Contains("D"), "drive mode not presented as confirmed");
Check(maf.Single().StockDisplay == "—" && maf.Single().RpmCells == null && maf.Single().StockRaw == null &&
      maps.Where(x => x.RpmCells == null).All(x => x.StockDisplay == "—"), "unknown stock bodies show no estimate");
Check(fields.All(x => x.StockRaw.HasValue && x.StockDisplay.EndsWith(" RAW") && !x.UnitsConfirmed),
      "raw is published for all 51 fields, never a physical conversion");
Check(ReferenceCatalog.Filter(null, confidence: ReferenceConfidenceFilter.TechnicalFieldNote)
      .Select(x => x.Ordinal).SequenceEqual(new[] { 27, 29, 30, 31, 46, 50 }), "only six added static notes");
Check(fields.Single(x => x.Ordinal == 46).TechnicalNote.Contains("при превышении") &&
      fields.Single(x => x.Ordinal == 50).TechnicalNote.Contains("включительно"), "boundary directions differ");
Check(fields.Single(x => x.Ordinal == 29).StockRaw == 33 && fields.Single(x => x.Ordinal == 30).StockRaw == 33 &&
      fields.Single(x => x.Ordinal == 29).TechnicalNote != fields.Single(x => x.Ordinal == 30).TechnicalNote,
      "separate calculation branches, equal stored RAW");
Check((maps.Single(x => x.Ordinal == 87) with { Shape = "1×1" }).RpmCells == null &&
      StockB25Reference.FieldRaw(0) == null && StockB25Reference.FieldRaw(52) == null,
      "unexpected shape or field ID cannot silently map to a known value");
var rpmAxes = ReferenceCatalog.Filter(null, confidence: ReferenceConfidenceFilter.HistoricalRpmAxis);
Check(rpmAxes.Count == 49 && rpmAxes.SequenceEqual(maps.Where(x => x.HasRpmAxisEvidence)),
      "RPM axis filter uses axis evidence, not candidate title or cell units");
var temp = ReferenceCatalog.Filter(null, confidence: ReferenceConfidenceFilter.TemperatureAxisCandidate);
Check(temp.All(x => x.Kind == ReferenceKind.StructuralMap && !x.UnitsConfirmed) &&
      temp.SelectMany(x => x.AxisGroups).Count(g => g is ReferenceAxisGroup.IntakeTemperatureCandidate or ReferenceAxisGroup.CoolantTemperatureCandidate) == 44,
      "44 temperature candidate axes, rows not doubled and degrees not asserted");
Check(ReferenceCatalog.Filter(null, confidence: ReferenceConfidenceFilter.PublishedRawField).SequenceEqual(fields),
      "published RAW values only, no unit inference");
var missing = ReferenceCatalog.Filter(null, confidence: ReferenceConfidenceFilter.NoPublishedCellValue);
Check(missing.Count == 96 && missing.All(x => x.StockDisplay == "—") && missing.Contains(maf.Single()),
      "without published cell/field value includes separate MAF without inventing units");
Check(ReferenceCatalog.Filter("расходомер LMM", ReferenceKind.MafCurve).Single() == maf.Single() &&
      !maf.Single().UnitsConfirmed, "Russian/German MAF aliases do not imply a physical unit");
Check(ReferenceCatalog.Filter("температура воздуха впуск", confidence: ReferenceConfidenceFilter.TemperatureAxisCandidate)
      .Any(x => x.AxisGroups.Contains(ReferenceAxisGroup.IntakeTemperatureCandidate)), "Russian intake vocabulary finds candidate axis");
Check(ReferenceCatalog.Filter("охлаждающей жидкости", confidence: ReferenceConfidenceFilter.TemperatureAxisCandidate)
      .All(x => !x.UnitsConfirmed) && ReferenceCatalog.Filter("охлаждающей жидкости", confidence: ReferenceConfidenceFilter.TemperatureAxisCandidate).Count > 0,
      "Russian coolant query retains explicit uncertainty");
Check(ReferenceCatalog.Filter("№87 об/мин").Single().Ordinal == 87, "advertised exact ordinal and unit search");
Check(ReferenceCatalog.Filter("карта #3").Single().Id == "Карта 03", "exact map ID never aliases 13/30/33");
Check(ReferenceCatalog.Filter("№ 003").Count == 2 && ReferenceCatalog.Filter("#03", ReferenceKind.Constant).Single().Ordinal == 3,
      "shared zero-padded ordinal, with and without section filter");
Check(ReferenceCatalog.Filter("#87", confidence: ReferenceConfidenceFilter.PublishedRawField).Count == 0 &&
      ReferenceCatalog.Filter("№87", confidence: ReferenceConfidenceFilter.NoPublishedCellValue).Count == 0,
      "exact ID intersects with evidence and cannot surface an excluded row");
Check(new[] { "#", "№", "#-3", "#0", "#151", "#03 №07" }.All(q => ReferenceCatalog.Filter(q).Count == 0),
      "invalid and conflicting IDs never silently display everything");
Check(ReferenceCatalog.Filter("").SequenceEqual(all), "clear both filters and ID restores all rows in original order");
// Numeric integrity of the published high-level display fixture. Do not
// open the firmware, interpret a scale, or use the data in the editor/model.
var published = PublishedStockMapCatalog.All;
Check(published.Count == 99 && published.Select(x => x.Ordinal).SequenceEqual(Enumerable.Range(1, 99)),
      "99 published RAW tables in stable reference order");
Check(published.Count(x => x.IsCurve) == 73 && published.Count(x => !x.IsCurve) == 26,
      "published 73 curves + 26 matrices");
Check(published.Sum(x => x.IsCurve ? 1 : 2) == 125 &&
      published.Sum(x => x.RowNodes.Count + x.ColumnNodes.Count) == 699,
      "125 axes / all 699 published RAW nodes");
Check(published.Sum(x => x.Cells.Count) == 1565 &&
      published.All(x => x.Rows * x.Columns == x.Cells.Count &&
          x.RowNodes.Count == x.Rows && (x.IsCurve ? x.Columns == 1 : x.ColumnNodes.Count == x.Columns)),
      "all 1,565 cells and axis lengths agree with the tables");
Check(published.All(x => maps.Single(m => m.Ordinal == x.Ordinal).Shape == x.Shape),
      "descriptive and numeric catalogue dimensions match");
Check(published.All(t => Enumerable.Range(0, t.Rows).SelectMany(r =>
          Enumerable.Range(0, t.Columns).Select(c => t.Cell(r,c))).SequenceEqual(t.Cells)),
      "read-only row/column indexing preserves published cell order");
Check(published.All(t => t.Cells is IList<byte> cv && cv.IsReadOnly &&
          t.RowNodes is IList<byte> ry && ry.IsReadOnly && t.ColumnNodes is IList<byte> cx && cx.IsReadOnly),
      "numeric values and nodes are immutable views");
Check(PublishedStockMapCatalog.Scope == "PINNED_ROM_RAW_ONLY" &&
      PublishedStockMapCatalog.Source.Contains("09e54beb97aa6cb7101d3b993f726fd199db87d8"),
      "pinned reference origin and RAW status explicit");
string Raw(string[] fields) => string.Join("|", fields) + "\n";
string Values(IEnumerable<byte> xs) => string.Join(",",xs.Select(v => v.ToString(System.Globalization.CultureInfo.InvariantCulture)));
var canonical = string.Concat(published.Select(t => Raw(new[] { t.Ordinal.ToString(System.Globalization.CultureInfo.InvariantCulture),
    t.Rows.ToString(System.Globalization.CultureInfo.InvariantCulture), t.Columns.ToString(System.Globalization.CultureInfo.InvariantCulture),
    Values(t.RowNodes), Values(t.ColumnNodes), Values(t.Cells) })));
var digest = Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(
    System.Text.Encoding.UTF8.GetBytes(canonical))).ToLowerInvariant();
Check(digest == "73e5142b05048d8fca9d7fe3f6441d457007dcb203d7128b5ade15355b2e6476",
      "sanitized displayed numeric fixture exact digest");
Console.WriteLine($"PASS WPF reference catalog: {checks} checks; fixed stock reference only, no device or editor access.");
