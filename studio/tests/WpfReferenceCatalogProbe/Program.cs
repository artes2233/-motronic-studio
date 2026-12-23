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
Check(all.All(x => x.Units == "Не подтверждены"), "no guessed physical units");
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
Check(ReferenceCatalog.Filter("неизвестно", ReferenceKind.Constant, confidence: ReferenceConfidenceFilter.NameUnknown).Count == 31,
      "text searches name basis within kind and confidence");
Check(ReferenceCatalog.Filter("поле описано", ReferenceKind.StructuralMap).Count == 0, "geometry text avoids scalar/map conflation");
Check(ReferenceCatalog.Filter("4×4", ReferenceKind.StructuralMap, confidence: ReferenceConfidenceFilter.XdfCandidatePresent).Any(x => x.Ordinal == 13),
      "shape search with XDF provenance");
Check(ReferenceCatalog.Filter("не подтверждены", ReferenceKind.Constant, confidence: ReferenceConfidenceFilter.UnitsUnresolved).Count == 51,
      "unit label search");
Check(ReferenceCatalog.Summarize(Array.Empty<ReferenceCatalogEntry>()) is { Total: 0, RolesUnresolved: 0, UnitsUnresolved: 0 },
      "no stale counts on empty result");
Console.WriteLine($"PASS WPF reference catalog: {checks} descriptive metadata checks; no map values or device access.");
