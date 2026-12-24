using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;

namespace MotronicStudio.Wpf.Models;

internal enum ReferenceKind { StructuralMap, MafCurve, Constant }
internal enum ReferenceStatus { LimitedRole, GeometryOnly, Candidate, Unknown }

// These dimensions are independent: known structure does not establish a role,
// and even a research description is not a verified OEM title or physical scale.
internal enum ReferenceNameBasis { ResearchDescription, XdfCandidate, StructureDescription, Unknown }
internal enum ReferenceConfidenceFilter
{
    All, GeometryKnown, RoleLimited, RoleUnresolved, NameXdfOnly, NameUnknown,
    XdfCandidatePresent, XdfCandidateAbsent, UnitsUnresolved, NameResearch, NameStructure, PublishedRpmCells, TechnicalFieldNote,
    HistoricalRpmAxis, TemperatureAxisCandidate, PublishedRawField, NoPublishedCellValue
}

internal sealed record ReferenceEvidenceSummary(
    int Total, int GeometryKnown, int RolesLimited, int RolesUnresolved,
    int ResearchNames, int XdfOnlyNames, int StructureNames, int UnknownNames,
    int XdfCandidatePresent, int XdfCandidateAbsent, int UnitsUnresolved);

// Detached stock B25 reference. Published observations describe one stock image,
// never the open file, a live session or the editable calibration.
internal sealed record ReferenceCatalogEntry(
    int Ordinal, ReferenceKind Kind, string Name, string Shape, string Category,
    ReferenceStatus Status, string Evidence, string Source, string Candidates)
{
    public string Id => (Kind == ReferenceKind.Constant ? "Константа " : Kind == ReferenceKind.MafCurve ? "ДМРВ " : "Карта ") +
        Ordinal.ToString("D2", CultureInfo.InvariantCulture);
    public string KindLabel => Kind switch
    {
        ReferenceKind.StructuralMap => "Карта",
        ReferenceKind.MafCurve => "ДМРВ",
        _ => "Константа"
    };
    public string StatusLabel => Status switch
    {
        ReferenceStatus.LimitedRole => "Ограниченная роль подтверждена",
        ReferenceStatus.GeometryOnly => "Только геометрия / описание",
        ReferenceStatus.Candidate => "Название-кандидат XDF",
        _ => "Назначение неизвестно"
    };
    public bool GeometryKnown => !string.IsNullOrWhiteSpace(Shape); // Only descriptive structure is retained.
    public bool RoleLimited => Status == ReferenceStatus.LimitedRole;
    public ReferenceNameBasis NameBasis => Status switch
    {
        ReferenceStatus.LimitedRole => ReferenceNameBasis.ResearchDescription,
        ReferenceStatus.Candidate => ReferenceNameBasis.XdfCandidate,
        ReferenceStatus.GeometryOnly => ReferenceNameBasis.StructureDescription,
        _ => ReferenceNameBasis.Unknown
    };
    public bool HasXdfCandidate => !string.IsNullOrWhiteSpace(Candidates);
    public bool UnitsConfirmed => false;
    public string GeometryLabel => !GeometryKnown ? "Не установлена" :
        Kind == ReferenceKind.Constant ? "Поле описано" : "Форма известна";
    public string RoleLabel => RoleLimited ? "Ограниченно подтверждена" : "Не установлена";
    public string NameBasisLabel => NameBasis switch
    {
        ReferenceNameBasis.ResearchDescription => "Описание исследования",
        ReferenceNameBasis.XdfCandidate => "Кандидат XDF",
        ReferenceNameBasis.StructureDescription => "Описание структуры",
        _ => "Неизвестно"
    };
    public string CandidateLabel => HasXdfCandidate ? "Есть" : "Нет";
    // UnitsConfirmed refers to independent physical qualification, not XDF agreement.
    public string Units => RpmCells == null ? "Не подтверждены" : "об/мин · по XDF";
    public StockRpmCells? RpmCells => Kind == ReferenceKind.StructuralMap && Shape == "4×1"
        ? StockB25Reference.RpmCells(Ordinal) : null;
    public int? StockRaw => Kind == ReferenceKind.Constant ? StockB25Reference.FieldRaw(Ordinal) : null;
    public string TechnicalNote => Kind == ReferenceKind.Constant ? StockB25Reference.FieldNote(Ordinal) : "";
    public string ReferenceName => RpmCells?.Title ?? Name;
    public string StockDisplay => RpmCells is { } rpm ? rpm.Values + " об/мин"
        : StockRaw is int raw ? raw.ToString(CultureInfo.InvariantCulture) + " RAW" : "—";
    public string StockDetail => RpmCells is { } cells ? cells.Basis + ". " + cells.Note +
        " Источник: docs/verification/KB44-XDF-951.csv, карта №" + Ordinal + "."
        : StockRaw.HasValue ? "Сохранённое значение стока; физическая шкала неизвестна. " +
            (TechnicalNote.Length == 0 ? "" : TechnicalNote + " ") +
            "Источник: docs/verification/b25_7951_constants.csv, поле №" + Ordinal + "."
        : "Справочных значений ячеек в физических единицах нет.";
    // Axis groups are detached descriptive evidence, not physical map-cell units.
    public IReadOnlyList<ReferenceAxisGroup> AxisGroups => Kind == ReferenceKind.StructuralMap
        ? ReferenceAxisEvidence.For(Ordinal, Shape) : Array.Empty<ReferenceAxisGroup>();
    public bool HasRpmAxisEvidence => AxisGroups.Contains(ReferenceAxisGroup.Rpm);
    public string AxisGroupsLabel => Kind switch
    {
        ReferenceKind.Constant => "—",
        ReferenceKind.MafCurve => "Отдельная характеристика",
        _ => ReferenceAxisEvidence.Describe(AxisGroups)
    };
    public string AxisUnitsLabel => Kind switch
    {
        ReferenceKind.Constant => "—",
        ReferenceKind.MafCurve => "Отдельная характеристика",
        _ when HasRpmAxisEvidence && Shape.EndsWith("×1", StringComparison.Ordinal)
            => "об/мин · истор. VM",
        _ when HasRpmAxisEvidence => "об/мин · истор. VM; другая ось неизвестна",
        _ => "Физ. единицы осей неизвестны"
    };
    // Vocabulary for discovery, not alternate OEM names or new unit evidence.
    public string SearchAliases
    {
        get
        {
            if (Kind == ReferenceKind.MafCurve) return "ДМРВ MAF LMM расходомер";
            var groups = AxisGroups;
            return string.Join(" ", new[]
            {
                groups.Contains(ReferenceAxisGroup.Rpm) ? "ось RPM обороты двигателя об/мин" : "",
                groups.Contains(ReferenceAxisGroup.IntakeTemperatureCandidate) ? "ось кандидат IAT температура воздуха на впуске" : "",
                groups.Contains(ReferenceAxisGroup.CoolantTemperatureCandidate) ? "ось кандидат ECT температура охлаждающей жидкости ОЖ" : ""
            });
        }
    }
    public string CandidateDisplay => string.IsNullOrEmpty(Candidates) ? "—" : Candidates;

    // Qualitative reading guide for the existing limited scalar roles.
    // This never establishes a physical scale or supplies a calibration number.
    public string ConstantReadingHint => Kind != ReferenceKind.Constant ? "" :
        !RoleLimited ? (Ordinal == 45
            ? "Нет доказанного назначения: технически упакованная запись, не одна физическая константа. Раздельное назначение компонентов не установлено."
            : "Нет доказанного назначения: значение RAW известно, физический смысл и единица не установлены.") :
        Ordinal switch
        {
            1 => "Коэффициент расчёта: численный масштаб и размерность не установлены.",
            2 => "Порог, связанный со скоростью: единица скорости и коэффициент пересчёта не подтверждены.",
            3 => "Минимум внутреннего расчётного результата; физическая величина не доказана.",
            4 => "Нейтральное значение коррекции; нельзя считать числом процентов без доказанной шкалы.",
            7 or 8 => "Граница накопленной коррекции; нельзя считать числом процентов без доказанной шкалы.",
            20 or 21 or 23 => "Условие краткой коррекции; величина порога и единица не установлены.",
            22 => "Добавка коррекции при разрешении; величина и единица не установлены.",
            24 or 25 => "Граница окна допуска; физическая шкала контролируемой величины неизвестна.",
            37 or 38 => "Допуск долговременной коррекции; величина и единица не установлены.",
            41 => "Подставляемое значение для холостого хода; само по себе не означает обороты.",
            42 or 43 => "Порог внутреннего контроля воздуха; не означает напрямую В или г/с.",
            47 or 48 or 49 => "Ограничение коррекции; физическая шкала не установлена.",
            _ => "Ограниченная роль известна, численная шкала не установлена."
        };
}

// Published values only: no conversion, memory access, address mapping or fallback.
internal sealed record StockRpmCells(string Title, string Values, string Basis, string Note);

internal static class StockB25Reference
{
    internal static StockRpmCells? RpmCells(int ordinal) => ordinal switch
    {
        3 => new("Порог оборотов (не цель ХХ)", "920 / 800 / 640 / 640", "Шкала одного XDF",
            "Порог, а не целевые или измеренные обороты. Температура отдельных точек не установлена."),
        87 => new("Обороты ХХ: таблица сравнения", "960 / 840 / 680 / 660", "Шкала совпадает в двух XDF",
            "Участвует в сравнении; это не безусловная уставка и не текущие обороты. См. B25_WARM_IDLE_FINDINGS_RU.md."),
        88 => new("Обороты ХХ: вариант №88", "1040 / 820 / 820 / 680", "Шкала совпадает в двух XDF",
            "Условие выбора не подтверждено. Подпись A/C приведена только среди кандидатов XDF."),
        89 => new("Обороты ХХ: вариант №89", "1040 / 840 / 840 / 720", "Шкала совпадает в двух XDF",
            "Условие выбора не подтверждено. Подпись D приведена только среди кандидатов XDF."),
        _ => null
    };

    // Published RAW column of docs/verification/b25_7951_constants.csv, in ID order.
    private static readonly int[] Raw = {
        43478, 26000, 500, 32768, 24000, 300, 8192, 54067, 120, 140,
        120, 75, 100, 52, 12, 6, 30, 74, 16, 134,
        121, 8, 92, 126, 70, 75, 10, 10, 33, 33,
        6, 32, 2, 2, 22, 200, 168, 164, 144, 114,
        0, 3000, 20, 11796, 15380, 6000, 45875, 24576, 40960, 200,
        50
    };
    internal static int? FieldRaw(int id) => id > 0 && id <= Raw.Length ? Raw[id - 1] : null;
    internal static string FieldNote(int id) => id switch
    {
        27 => "С начального значения 10 идёт обратный отсчёт по входам в подпрограмму. Не секунды.",
        31 => "Обратный отсчёт по 6 подходящим входам; это не период времени.",
        46 => "Порог счётчика: действие при превышении 6000 подходящих приращений, не при равенстве.",
        50 => "Счётчик сохраняет до 200 подходящих приращений включительно; это не время.",
        29 => "Коэффициент первой из двух расчётных ветвей. RAW 33 не означает 33 % или множитель ×33.",
        30 => "Коэффициент второй из двух расчётных ветвей. RAW 33 не означает 33 % или множитель ×33.",
        _ => ""
    };
}

internal enum ReferenceAxisGroup
{
    Rpm, IntakeTemperatureCandidate, CoolantTemperatureCandidate, FilteredLoad, CurrentLoad, BatteryVoltageCandidate, ThrottleCandidate, CounterCandidate, ServiceCandidate, Unknown
}

// Ordinal + shape projection only; sorted group labels deliberately carry no X/Y
// position, raw values, address, scale formula, or acquisition method.
internal static class ReferenceAxisEvidence
{
    private static (string Shape, IReadOnlyList<ReferenceAxisGroup> Groups)
        Entry(string shape, params ReferenceAxisGroup[] groups) => (shape, Array.AsReadOnly(groups));

    private static readonly Dictionary<int, (string Shape, IReadOnlyList<ReferenceAxisGroup> Groups)> ByOrdinal = new()
    {
        [1] = Entry("15×1", ReferenceAxisGroup.Unknown),
        [2] = Entry("3×1", ReferenceAxisGroup.IntakeTemperatureCandidate),
        [3] = Entry("4×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [4] = Entry("2×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [5] = Entry("8×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [6] = Entry("8×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [7] = Entry("3×1", ReferenceAxisGroup.Unknown),
        [8] = Entry("4×1", ReferenceAxisGroup.Rpm),
        [9] = Entry("5×1", ReferenceAxisGroup.BatteryVoltageCandidate),
        [10] = Entry("4×6", ReferenceAxisGroup.Rpm, ReferenceAxisGroup.CurrentLoad),
        [11] = Entry("6×1", ReferenceAxisGroup.Rpm),
        [12] = Entry("6×1", ReferenceAxisGroup.Rpm),
        [13] = Entry("4×4", ReferenceAxisGroup.IntakeTemperatureCandidate, ReferenceAxisGroup.CoolantTemperatureCandidate),
        [14] = Entry("8×5", ReferenceAxisGroup.IntakeTemperatureCandidate, ReferenceAxisGroup.Unknown),
        [15] = Entry("6×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [16] = Entry("5×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [17] = Entry("4×4", ReferenceAxisGroup.Rpm, ReferenceAxisGroup.FilteredLoad),
        [18] = Entry("6×6", ReferenceAxisGroup.Rpm, ReferenceAxisGroup.CurrentLoad),
        [19] = Entry("6×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [20] = Entry("4×1", ReferenceAxisGroup.Unknown),
        [21] = Entry("4×1", ReferenceAxisGroup.Unknown),
        [22] = Entry("6×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [23] = Entry("4×1", ReferenceAxisGroup.IntakeTemperatureCandidate),
        [24] = Entry("4×1", ReferenceAxisGroup.Unknown),
        [25] = Entry("6×3", ReferenceAxisGroup.Rpm, ReferenceAxisGroup.FilteredLoad),
        [26] = Entry("16×1", ReferenceAxisGroup.Rpm),
        [27] = Entry("16×12", ReferenceAxisGroup.Rpm, ReferenceAxisGroup.FilteredLoad),
        [28] = Entry("4×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [29] = Entry("3×1", ReferenceAxisGroup.CounterCandidate),
        [30] = Entry("3×1", ReferenceAxisGroup.Rpm),
        [31] = Entry("4×1", ReferenceAxisGroup.IntakeTemperatureCandidate),
        [32] = Entry("4×1", ReferenceAxisGroup.Unknown),
        [33] = Entry("6×7", ReferenceAxisGroup.Rpm, ReferenceAxisGroup.ThrottleCandidate),
        [34] = Entry("4×4", ReferenceAxisGroup.Rpm, ReferenceAxisGroup.CurrentLoad),
        [35] = Entry("5×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [36] = Entry("4×4", ReferenceAxisGroup.Rpm, ReferenceAxisGroup.FilteredLoad),
        [37] = Entry("4×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [38] = Entry("4×4", ReferenceAxisGroup.Rpm, ReferenceAxisGroup.CoolantTemperatureCandidate),
        [39] = Entry("4×4", ReferenceAxisGroup.Rpm, ReferenceAxisGroup.CoolantTemperatureCandidate),
        [40] = Entry("4×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [41] = Entry("4×1", ReferenceAxisGroup.ServiceCandidate),
        [42] = Entry("4×1", ReferenceAxisGroup.Rpm),
        [43] = Entry("4×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [44] = Entry("4×1", ReferenceAxisGroup.Rpm),
        [45] = Entry("4×1", ReferenceAxisGroup.Rpm),
        [46] = Entry("4×1", ReferenceAxisGroup.Rpm),
        [47] = Entry("3×1", ReferenceAxisGroup.Rpm),
        [48] = Entry("3×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [49] = Entry("4×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [50] = Entry("5×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [51] = Entry("6×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [52] = Entry("5×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [53] = Entry("4×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [54] = Entry("6×6", ReferenceAxisGroup.Rpm, ReferenceAxisGroup.FilteredLoad),
        [55] = Entry("8×1", ReferenceAxisGroup.Rpm),
        [56] = Entry("4×1", ReferenceAxisGroup.Rpm),
        [57] = Entry("16×6", ReferenceAxisGroup.Rpm, ReferenceAxisGroup.FilteredLoad),
        [58] = Entry("16×12", ReferenceAxisGroup.Rpm, ReferenceAxisGroup.FilteredLoad),
        [59] = Entry("3×4", ReferenceAxisGroup.IntakeTemperatureCandidate, ReferenceAxisGroup.CoolantTemperatureCandidate),
        [60] = Entry("12×5", ReferenceAxisGroup.Rpm, ReferenceAxisGroup.FilteredLoad),
        [61] = Entry("16×1", ReferenceAxisGroup.Rpm),
        [62] = Entry("12×7", ReferenceAxisGroup.Rpm, ReferenceAxisGroup.BatteryVoltageCandidate),
        [63] = Entry("6×1", ReferenceAxisGroup.Rpm),
        [64] = Entry("6×6", ReferenceAxisGroup.Rpm, ReferenceAxisGroup.CurrentLoad),
        [65] = Entry("6×1", ReferenceAxisGroup.Rpm),
        [66] = Entry("6×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [67] = Entry("4×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [68] = Entry("5×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [69] = Entry("5×1", ReferenceAxisGroup.ServiceCandidate),
        [70] = Entry("6×6", ReferenceAxisGroup.Rpm, ReferenceAxisGroup.FilteredLoad),
        [71] = Entry("4×6", ReferenceAxisGroup.Rpm, ReferenceAxisGroup.FilteredLoad),
        [72] = Entry("4×6", ReferenceAxisGroup.Rpm, ReferenceAxisGroup.FilteredLoad),
        [73] = Entry("4×6", ReferenceAxisGroup.Rpm, ReferenceAxisGroup.FilteredLoad),
        [74] = Entry("6×1", ReferenceAxisGroup.Rpm),
        [75] = Entry("4×1", ReferenceAxisGroup.Rpm),
        [76] = Entry("4×1", ReferenceAxisGroup.Rpm),
        [77] = Entry("4×1", ReferenceAxisGroup.Rpm),
        [78] = Entry("4×1", ReferenceAxisGroup.Rpm),
        [79] = Entry("6×6", ReferenceAxisGroup.Rpm, ReferenceAxisGroup.CoolantTemperatureCandidate),
        [80] = Entry("4×6", ReferenceAxisGroup.Rpm, ReferenceAxisGroup.CoolantTemperatureCandidate),
        [81] = Entry("4×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [82] = Entry("4×1", ReferenceAxisGroup.Rpm),
        [83] = Entry("4×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [84] = Entry("6×1", ReferenceAxisGroup.Rpm),
        [85] = Entry("10×1", ReferenceAxisGroup.ThrottleCandidate),
        [86] = Entry("4×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [87] = Entry("4×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [88] = Entry("4×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [89] = Entry("4×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [90] = Entry("4×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [91] = Entry("4×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [92] = Entry("4×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [93] = Entry("8×8", ReferenceAxisGroup.Rpm, ReferenceAxisGroup.FilteredLoad),
        [94] = Entry("6×1", ReferenceAxisGroup.Rpm),
        [95] = Entry("4×1", ReferenceAxisGroup.Rpm),
        [96] = Entry("4×1", ReferenceAxisGroup.Rpm),
        [97] = Entry("4×1", ReferenceAxisGroup.Rpm),
        [98] = Entry("5×1", ReferenceAxisGroup.CoolantTemperatureCandidate),
        [99] = Entry("4×1", ReferenceAxisGroup.Unknown),
    };

    internal static IReadOnlyList<ReferenceAxisGroup> For(int ordinal, string shape) =>
        ByOrdinal.TryGetValue(ordinal, out var entry) && string.Equals(entry.Shape, shape, StringComparison.Ordinal)
            ? entry.Groups : Array.Empty<ReferenceAxisGroup>();

    private static string GroupLabel(ReferenceAxisGroup group) => group switch
    {
        ReferenceAxisGroup.Rpm => "Обороты (об/мин, истор. VM)",
        ReferenceAxisGroup.IntakeTemperatureCandidate => "Канд. температура впуска (°C? без шкалы)",
        ReferenceAxisGroup.CoolantTemperatureCandidate => "Канд. температура ОЖ (°C? без шкалы)",
        ReferenceAxisGroup.FilteredLoad => "Нагрузка, фильтрованный цифровой код (не мс)",
        ReferenceAxisGroup.CurrentLoad => "Нагрузка, текущий цифровой код (не мс)",
        ReferenceAxisGroup.BatteryVoltageCandidate => "Канд. напряжение (В? без шкалы)",
        ReferenceAxisGroup.ThrottleCandidate => "Канд. положение дросселя (%? без шкалы)",
        ReferenceAxisGroup.CounterCandidate => "Канд. счётчик (XDF; без шкалы)",
        ReferenceAxisGroup.ServiceCandidate => "Канд. служебный параметр (XDF; без шкалы)",
        _ => "Группа неизвестна; шкала неизвестна"
    };

    internal static string Describe(IReadOnlyList<ReferenceAxisGroup> groups) =>
        groups.Count == 0 ? "Форма не сопоставлена" : string.Join(" + ", groups.Select(GroupLabel));
}

internal static class ReferenceCatalog
{
    // Explicit descriptive projection of repository references:
    // docs/verification/b25_7951_maps.csv (ordinal, shape only)
    // docs/verification/KB44-XDF-951.csv (ordinal and title candidates only)
    // docs/imported/Motronic_405_Studio_Verified_Map_Labels_B25_v1.json (5 limited labels)
    // studio/windows/v1.3.6/tests/fixtures/data/stock-scalars.json (51 ordinal/role labels)
    // studio/v2/ALPHA6_CATALOG_ACCEPTANCE_RU.md (separate MAF characteristic).
    // XDF titles are candidates unless explicitly verified in the limited overlay.
    // Technical identifiers and scale hints are omitted; no editable values copied.
    internal static IReadOnlyList<ReferenceCatalogEntry> All { get; } = Array.AsReadOnly(new ReferenceCatalogEntry[]
    {
        new(1, ReferenceKind.StructuralMap, "Engine Temp sensor transfer map", "15×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "MORE TABLES (XDF): Engine Temp sensor transfer map • Все из ЭБУ (XDF): Engine Temp Sensor (ECT) Transfer"),
        new(2, ReferenceKind.StructuralMap, "Correction vs IAT (3x1)", "3×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs IAT (3x1)"),
        new(3, ReferenceKind.StructuralMap, "Idle RPM Threshold vs ECT", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Сверка шкалы XDF не подтверждает назначение.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Idle RPM Threshold vs ECT"),
        new(4, ReferenceKind.StructuralMap, "Correction vs ECT (2x1)", "2×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs ECT (2x1)"),
        new(5, ReferenceKind.StructuralMap, "Correction vs ECT (8x1)", "8×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs ECT (8x1)"),
        new(6, ReferenceKind.StructuralMap, "Correction vs ECT (8x1) #2", "8×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs ECT (8x1) #2"),
        new(7, ReferenceKind.StructuralMap, "Trim Correction vs var [идентификатор]", "3×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Trim Correction vs var [идентификатор]"),
        new(8, ReferenceKind.StructuralMap, "Max Load Clamp vs RPM", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Max Load Clamp vs RPM"),
        new(9, ReferenceKind.StructuralMap, "Форсунки — Лаг по напряжению (Dead Time / Voltage Comp) 5x1", "5×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "RU decoded (XDF): Форсунки — Лаг по напряжению (Dead Time / Voltage Comp) 5x1 • Все из ЭБУ (XDF): Injector Dead Time vs Voltage"),
        new(10, ReferenceKind.StructuralMap, "Accel Enrich Damper (RPM x RawLoad)", "4×6", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Accel Enrich Damper (RPM x RawLoad)"),
        new(11, ReferenceKind.StructuralMap, "Correction vs RPM (6x1)", "6×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs RPM (6x1)"),
        new(12, ReferenceKind.StructuralMap, "Correction vs RPM (6x1) #2", "6×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs RPM (6x1) #2"),
        new(13, ReferenceKind.StructuralMap, "Таблица по кодам [код опущен] и [код опущен]", "4×4", "Структурная карта", ReferenceStatus.GeometryOnly, "Подтверждены поиск и геометрия; назначение результата не установлено.", "KB44 · проверенные названия B25 v1; сверка XDF", "Все из ЭБУ (XDF): Map IAT x ECT (4x4)"),
        new(14, ReferenceKind.StructuralMap, "Injector pulse time correction related", "8×5", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "MORE TABLES (XDF): Injector pulse time correction related • Все из ЭБУ (XDF): Injector Pulse Time Correction ([идентификатор] x IAT)"),
        new(15, ReferenceKind.StructuralMap, "Прогрев / Послепусковое обогащение 1 (ECT) 6x1", "6×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "RU decoded (XDF): Прогрев / Послепусковое обогащение 1 (ECT) 6x1 • MORE TABLES (XDF): Engine temperature enrichment (A/T in P or N) • Все из ЭБУ (XDF): Warmup Fuel Enrichment (A/T in P/N or MT)"),
        new(16, ReferenceKind.StructuralMap, "Fuel Correction vs ECT (5x1)", "5×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Fuel Correction vs ECT (5x1)"),
        new(17, ReferenceKind.StructuralMap, "Warmup / Cold Load Enrichment (4x4)", "4×4", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Warmup / Cold Load Enrichment (4x4)"),
        new(18, ReferenceKind.StructuralMap, "Accel / Transition Map (RPM x RawLoad 6x6)", "6×6", "Структурная карта", ReferenceStatus.Candidate, "Имеется архивное наблюдение; название XDF не подтверждено.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Accel / Transition Map (RPM x RawLoad 6x6)"),
        new(19, ReferenceKind.StructuralMap, "Прогрев / Послепусковое обогащение 2 (ECT) 6x1", "6×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "RU decoded (XDF): Прогрев / Послепусковое обогащение 2 (ECT) 6x1 • MORE TABLES (XDF): Engine temperature enrichment (A/T in D or R) • Все из ЭБУ (XDF): Warmup Fuel Enrichment (A/T in D/R)"),
        new(20, ReferenceKind.StructuralMap, "Correction vs var1C (4x1)", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs var1C (4x1)"),
        new(21, ReferenceKind.StructuralMap, "Correction vs var1C (4x1) #2", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs var1C (4x1) #2"),
        new(22, ReferenceKind.StructuralMap, "Прогрев / Послепусковое обогащение 3 (ECT) 6x1", "6×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "RU decoded (XDF): Прогрев / Послепусковое обогащение 3 (ECT) 6x1 • Все из ЭБУ (XDF): Warmup Fuel Enrichment #3 (ECT 6x1)"),
        new(23, ReferenceKind.StructuralMap, "Hot Start Enrichment vs IAT (4x1)", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Hot Start Enrichment vs IAT (4x1)"),
        new(24, ReferenceKind.StructuralMap, "Hot Start Enrichment vs var [идентификатор] (4x1)", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Hot Start Enrichment vs var [идентификатор] (4x1)"),
        new(25, ReferenceKind.StructuralMap, "Idle Fuel Map", "6×3", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "MORE TABLES (XDF): Idle Fuel Map • MORE TABLES (XDF): Idle Fuel (afr) • Все из ЭБУ (XDF): Idle Fuel Map"),
        new(26, ReferenceKind.StructuralMap, "Топливо — Полная нагрузка (WOT Enrichment) 16x1", "16×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "RU decoded (XDF): Топливо — Полная нагрузка (WOT Enrichment) 16x1 • MORE TABLES (XDF): Fuel wide open throttle(WOT) • Все из ЭБУ (XDF): WOT Fuel Map"),
        new(27, ReferenceKind.StructuralMap, "Множитель топливного расчёта", "16×12", "Структурная карта", ReferenceStatus.LimitedRole, "Подтверждена ограниченная расчётная роль в историческом исследовании; не заводское название и не физическая шкала.", "KB44 · проверенные названия B25 v1; сверка XDF", "RU decoded (XDF): Топливо — Основная карта (Part-Throttle VE) 16x12 • MORE TABLES (XDF): Fuel Part Throttle map • MORE TABLES (XDF): FUEL - pt - ret (afr) • Все из ЭБУ (XDF): Part Throttle Fuel Map"),
        new(28, ReferenceKind.StructuralMap, "Cold Start / Warmup Fuel vs ECT (4x1)", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Cold Start / Warmup Fuel vs ECT (4x1)"),
        new(29, ReferenceKind.StructuralMap, "Post-Start Enrichment vs Counter", "3×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Post-Start Enrichment vs Counter"),
        new(30, ReferenceKind.StructuralMap, "Cranking Fuel", "3×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Cranking Fuel"),
        new(31, ReferenceKind.StructuralMap, "Hot Start Correction vs IAT (4x1) #2", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Hot Start Correction vs IAT (4x1) #2"),
        new(32, ReferenceKind.StructuralMap, "Hot Start Correction vs var [идентификатор] (4x1) #2", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Hot Start Correction vs var [идентификатор] (4x1) #2"),
        new(33, ReferenceKind.StructuralMap, "Коэффициент расчётной нагрузки по оборотам и дросселю", "6×7", "Структурная карта", ReferenceStatus.LimitedRole, "Подтверждена ограниченная расчётная роль в историческом исследовании; не заводское название и не физическая шкала.", "KB44 · проверенные названия B25 v1; сверка XDF", "RU decoded (XDF): Alpha-N — Аварийная карта расчёта (RPM x TPS) 6x7 • MORE TABLES (XDF): Deceleration injection after cut-off • MORE TABLES (XDF): maf error ALPHA N • Все из ЭБУ (XDF): Decel Injection After Cut-Off / Alpha-N (RPM x TPS)"),
        new(34, ReferenceKind.StructuralMap, "Accel Map (RPM x RawLoad 4x4)", "4×4", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Accel Map (RPM x RawLoad 4x4)"),
        new(35, ReferenceKind.StructuralMap, "Пусковое топливо / обогащение 4 (ECT) 5x1", "5×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "RU decoded (XDF): Пусковое топливо / обогащение 4 (ECT) 5x1 • Все из ЭБУ (XDF): Accel / Cold Correction vs ECT (5x1)"),
        new(36, ReferenceKind.StructuralMap, "Accel Enrichment (RPM x Load 4x4)", "4×4", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Accel Enrichment (RPM x Load 4x4)"),
        new(37, ReferenceKind.StructuralMap, "Пусковое топливо / обогащение 5 (ECT) 4x1", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "RU decoded (XDF): Пусковое топливо / обогащение 5 (ECT) 4x1 • Все из ЭБУ (XDF): Accel Enrichment ECT Correction"),
        new(38, ReferenceKind.StructuralMap, "Accel Enrich Fade-Out Rate", "4×4", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Accel Enrich Fade-Out Rate"),
        new(39, ReferenceKind.StructuralMap, "Accel Enrich Delta Load Sensitivity", "4×4", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Accel Enrich Delta Load Sensitivity"),
        new(40, ReferenceKind.StructuralMap, "FUEL RESTORE", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "MORE TABLES (XDF): FUEL RESTORE • Все из ЭБУ (XDF): Fuel Restore / Decel Cut Resume RPM"),
        new(41, ReferenceKind.StructuralMap, "Correction vs служебный код (4x1)", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs служебный код (4x1)"),
        new(42, ReferenceKind.StructuralMap, "Correction vs RPM (4x1)", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs RPM (4x1)"),
        new(43, ReferenceKind.StructuralMap, "Correction vs ECT (4x1)", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs ECT (4x1)"),
        new(44, ReferenceKind.StructuralMap, "Correction vs RPM (4x1) #2", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs RPM (4x1) #2"),
        new(45, ReferenceKind.StructuralMap, "Correction vs RPM (4x1) #3", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs RPM (4x1) #3"),
        new(46, ReferenceKind.StructuralMap, "Correction vs RPM (4x1) #4", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs RPM (4x1) #4"),
        new(47, ReferenceKind.StructuralMap, "УОЗ — Пуск двигателя (Cranking) 3x1", "3×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "RU decoded (XDF): УОЗ — Пуск двигателя (Cranking) 3x1 • Все из ЭБУ (XDF): Cranking Ignition"),
        new(48, ReferenceKind.StructuralMap, "Cranking Ignition Add (ECT)", "3×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Cranking Ignition Add (ECT)"),
        new(49, ReferenceKind.StructuralMap, "Warmup Ignition Idle Add (ECT)", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Warmup Ignition Idle Add (ECT)"),
        new(50, ReferenceKind.StructuralMap, "Ignition Warmup Correction vs ECT (5x1) #1", "5×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Ignition Warmup Correction vs ECT (5x1) #1"),
        new(51, ReferenceKind.StructuralMap, "Дополнительная поправка к цели зажигания по [код опущен]", "6×1", "Структурная карта", ReferenceStatus.LimitedRole, "Подтверждена ограниченная расчётная роль в историческом исследовании; не заводское название и не физическая шкала.", "KB44 · проверенные названия B25 v1; сверка XDF", "Все из ЭБУ (XDF): Warmup Ignition Add PT & WOT (ECT)"),
        new(52, ReferenceKind.StructuralMap, "Ignition Warmup Correction vs ECT (5x1) #2", "5×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Ignition Warmup Correction vs ECT (5x1) #2"),
        new(53, ReferenceKind.StructuralMap, "Overheat Ignition Subtraction (ECT)", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Overheat Ignition Subtraction (ECT)"),
        new(54, ReferenceKind.StructuralMap, "Зажигание — Поправка УОЗ (Ignition Corr) 6x6", "6×6", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "RU decoded (XDF): Зажигание — Поправка УОЗ (Ignition Corr) 6x6 • Все из ЭБУ (XDF): Alpha-N / Limp Load Map (RPM x Load 6x6)"),
        new(55, ReferenceKind.StructuralMap, "УОЗ — Холостой ход (Idle Ignition) 8x1", "8×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "RU decoded (XDF): УОЗ — Холостой ход (Idle Ignition) 8x1 • MORE TABLES (XDF): Idle ignition in BTDC • Все из ЭБУ (XDF): Idle Ignition (BTDC)"),
        new(56, ReferenceKind.StructuralMap, "Idle Ignition 2 (BTDC)", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Idle Ignition 2 (BTDC)"),
        new(57, ReferenceKind.StructuralMap, "УОЗ — Полная нагрузка (WOT) 16x6", "16×6", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "RU decoded (XDF): УОЗ — Полная нагрузка (WOT) 16x6 • MORE TABLES (XDF): WOT Ignition map in BTDC • Все из ЭБУ (XDF): WOT Ignition (BTDC)"),
        new(58, ReferenceKind.StructuralMap, "Поправка к расчётной цели зажигания", "16×12", "Структурная карта", ReferenceStatus.LimitedRole, "Подтверждена ограниченная расчётная роль в историческом исследовании; не заводское название и не физическая шкала.", "KB44 · проверенные названия B25 v1; сверка XDF", "RU decoded (XDF): УОЗ — Основная карта (Part-Throttle / Overrun) 16x12 • MORE TABLES (XDF): Part Throttle Ignition in BTDC • Все из ЭБУ (XDF): Part Throttle Ignition (BTDC)"),
        new(59, ReferenceKind.StructuralMap, "Ignition Retard vs ECT x IAT (3x4)", "3×4", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Ignition Retard vs ECT x IAT (3x4)"),
        new(60, ReferenceKind.StructuralMap, "Ignition / Load Correction Factor (12x5)", "12×5", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Ignition / Load Correction Factor (12x5)"),
        new(61, ReferenceKind.StructuralMap, "Ignition / Load Limit vs RPM (16x1)", "16×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Ignition / Load Limit vs RPM (16x1)"),
        new(62, ReferenceKind.StructuralMap, "Катушки — Время накопления (Dwell) 12x7", "12×7", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "RU decoded (XDF): Катушки — Время накопления (Dwell) 12x7 • MORE TABLES (XDF): Ignition Dwell • Все из ЭБУ (XDF): Ignition Dwell (RPM x Voltage)"),
        new(63, ReferenceKind.StructuralMap, "Correction vs RPM (6x1) #3", "6×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs RPM (6x1) #3"),
        new(64, ReferenceKind.StructuralMap, "Map RPM x RawLoad (6x6)", "6×6", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Map RPM x RawLoad (6x6)"),
        new(65, ReferenceKind.StructuralMap, "Correction vs RPM (6x1) #4", "6×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs RPM (6x1) #4"),
        new(66, ReferenceKind.StructuralMap, "Correction vs ECT (6x1)", "6×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs ECT (6x1)"),
        new(67, ReferenceKind.StructuralMap, "Correction vs ECT (4x1) #2", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs ECT (4x1) #2"),
        new(68, ReferenceKind.StructuralMap, "Correction vs ECT (5x1)", "5×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs ECT (5x1)"),
        new(69, ReferenceKind.StructuralMap, "Correction vs служебный код (5x1)", "5×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs служебный код (5x1)"),
        new(70, ReferenceKind.StructuralMap, "Closed Loop / Lambda Map (6x6)", "6×6", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Closed Loop / Lambda Map (6x6)"),
        new(71, ReferenceKind.StructuralMap, "Map RPM x Load (4x6)", "4×6", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Map RPM x Load (4x6)"),
        new(72, ReferenceKind.StructuralMap, "Map RPM x Load (4x6) #2", "4×6", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Map RPM x Load (4x6) #2"),
        new(73, ReferenceKind.StructuralMap, "Map RPM x Load (4x6) #3", "4×6", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Map RPM x Load (4x6) #3"),
        new(74, ReferenceKind.StructuralMap, "Lambda 1 (6x1)", "6×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Lambda 1 (6x1)"),
        new(75, ReferenceKind.StructuralMap, "Lambda 2 (4x1)", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Lambda 2 (4x1)"),
        new(76, ReferenceKind.StructuralMap, "Lambda 3 (4x1)", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Lambda 3 (4x1)"),
        new(77, ReferenceKind.StructuralMap, "Lambda 4 (4x1)", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Lambda 4 (4x1)"),
        new(78, ReferenceKind.StructuralMap, "Lambda 5 (4x1)", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Lambda 5 (4x1)"),
        new(79, ReferenceKind.StructuralMap, "IAC Duty Cycle (Normal)", "6×6", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): IAC Duty Cycle (Normal)"),
        new(80, ReferenceKind.StructuralMap, "IAC Duty Cycle on Overrun", "4×6", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): IAC Duty Cycle on Overrun"),
        new(81, ReferenceKind.StructuralMap, "Correction vs ECT (4x1) #3", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs ECT (4x1) #3"),
        new(82, ReferenceKind.StructuralMap, "Correction vs RPM (4x1) #5", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs RPM (4x1) #5"),
        new(83, ReferenceKind.StructuralMap, "Correction vs ECT (4x1) #4", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs ECT (4x1) #4"),
        new(84, ReferenceKind.StructuralMap, "Correction vs RPM (6x1) #5", "6×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs RPM (6x1) #5"),
        new(85, ReferenceKind.StructuralMap, "Correction vs TPS (10x1)", "10×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs TPS (10x1)"),
        new(86, ReferenceKind.StructuralMap, "Correction vs ECT (4x1) #5", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs ECT (4x1) #5"),
        new(87, ReferenceKind.StructuralMap, "Idle RPM speed vs. engine temp (base, A/T in P position)", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Сверка определения XDF не подтверждает физическое назначение.", "KB44-XDF-951 · названия из XDF", "MORE TABLES (XDF): Idle RPM speed vs. engine temp (base, A/T in P position) • Все из ЭБУ (XDF): Target Idle RPM (Base / Alt)"),
        new(88, ReferenceKind.StructuralMap, "Idle RPM speed vs. engine temp (A/C on)", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Сверка определения XDF не подтверждает физическое назначение.", "KB44-XDF-951 · названия из XDF", "MORE TABLES (XDF): Idle RPM speed vs. engine temp (A/C on) • Все из ЭБУ (XDF): Target Idle RPM (A/C On)"),
        new(89, ReferenceKind.StructuralMap, "Idle RPM speed vs. engine temp (A/T in D position)", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Сверка определения XDF не подтверждает физическое назначение.", "KB44-XDF-951 · названия из XDF", "MORE TABLES (XDF): Idle RPM speed vs. engine temp (A/T in D position) • Все из ЭБУ (XDF): Target Idle RPM (Drive / A/T in D)"),
        new(90, ReferenceKind.StructuralMap, "Correction vs ECT (4x1) #6", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs ECT (4x1) #6"),
        new(91, ReferenceKind.StructuralMap, "Target Idle RPM (Fast Idle / Afterstart)", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Target Idle RPM (Fast Idle / Afterstart)"),
        new(92, ReferenceKind.StructuralMap, "Correction vs ECT (4x1) #7", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs ECT (4x1) #7"),
        new(93, ReferenceKind.StructuralMap, "Canister / EVAP Purge Valve Duty Cycle (8x8)", "8×8", "Структурная карта", ReferenceStatus.Candidate, "Имеется архивное наблюдение; название XDF не подтверждено.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Canister / EVAP Purge Valve Duty Cycle (8x8)"),
        new(94, ReferenceKind.StructuralMap, "KAT / Overrun RPM Curve (6x1)", "6×1", "Структурная карта", ReferenceStatus.Candidate, "Имеется архивный просмотр; название XDF не подтверждено.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): KAT / Overrun RPM Curve (6x1)"),
        new(95, ReferenceKind.StructuralMap, "Correction vs RPM (4x1) #6", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs RPM (4x1) #6"),
        new(96, ReferenceKind.StructuralMap, "Correction vs RPM (4x1) #7", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs RPM (4x1) #7"),
        new(97, ReferenceKind.StructuralMap, "Correction vs RPM (4x1) #8", "4×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs RPM (4x1) #8"),
        new(98, ReferenceKind.StructuralMap, "Correction vs ECT (5x1) #2", "5×1", "Структурная карта", ReferenceStatus.Candidate, "Совпадение геометрии; название XDF остаётся кандидатом.", "KB44-XDF-951 · названия из XDF", "Все из ЭБУ (XDF): Correction vs ECT (5x1) #2"),
        new(99, ReferenceKind.StructuralMap, "Назначение не установлено", "4×1", "Структурная карта", ReferenceStatus.Unknown, "Точное сопоставление с XDF отсутствует.", "KB44-XDF-951 · нет точного совпадения", ""),
        new(100, ReferenceKind.MafCurve, "Характеристика ДМРВ", "256×1", "ДМРВ (отдельная характеристика)", ReferenceStatus.GeometryOnly, "Отдельная от 99 структурных карт. Подтверждена геометрия; физическая шкала выходного значения не установлена.", "Alpha 6 · приёмка каталога, отдельная ДМРВ", ""),
        new(1, ReferenceKind.Constant, "Коэффициент расчёта нагрузки K_ti", "1 поле", "Топливо", ReferenceStatus.LimitedRole, "Роль подтверждена отдельным архивным исследованием точного B25.", "KB44 · stock-scalars, каталог B25", ""),
        new(2, ReferenceKind.Constant, "Порог отсечки по слову скорости", "1 поле", "Топливо", ReferenceStatus.LimitedRole, "Роль подтверждена отдельным архивным исследованием точного B25.", "KB44 · stock-scalars, каталог B25", ""),
        new(3, ReferenceKind.Constant, "Минимальный RAW результата [идентификатор опущен]", "1 поле", "Топливо", ReferenceStatus.LimitedRole, "Роль подтверждена отдельным архивным исследованием точного B25.", "KB44 · stock-scalars, каталог B25", ""),
        new(4, ReferenceKind.Constant, "Нейтральный RAW краткой коррекции", "1 поле", "Коррекция смеси", ReferenceStatus.LimitedRole, "Роль подтверждена отдельным архивным исследованием точного B25.", "KB44 · stock-scalars, каталог B25", ""),
        new(5, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(6, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(7, ReferenceKind.Constant, "Верхний предел накопленной коррекции", "1 поле", "Коррекция смеси", ReferenceStatus.LimitedRole, "Роль подтверждена статической сверкой и архивным контекстом.", "KB44 · stock-scalars, каталог B25", ""),
        new(8, ReferenceKind.Constant, "Нижний предел накопленной коррекции", "1 поле", "Коррекция смеси", ReferenceStatus.LimitedRole, "Роль подтверждена статической сверкой и архивным контекстом.", "KB44 · stock-scalars, каталог B25", ""),
        new(9, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(10, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(11, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(12, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(13, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(14, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(15, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(16, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(17, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(18, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(19, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(20, ReferenceKind.Constant, "Порог [код опущен] для краткой коррекции при [код опущен]", "1 поле", "Коррекция смеси", ReferenceStatus.LimitedRole, "Роль подтверждена статической сверкой и архивным контекстом.", "KB44 · stock-scalars, каталог B25", ""),
        new(21, ReferenceKind.Constant, "Порог [код опущен] для краткой коррекции при [код опущен]", "1 поле", "Коррекция смеси", ReferenceStatus.LimitedRole, "Роль подтверждена статической сверкой и архивным контекстом.", "KB44 · stock-scalars, каталог B25", ""),
        new(22, ReferenceKind.Constant, "Добавка [код опущен] при первичном разрешении", "1 поле", "Коррекция смеси", ReferenceStatus.LimitedRole, "Роль подтверждена статической сверкой и архивным контекстом.", "KB44 · stock-scalars, каталог B25", ""),
        new(23, ReferenceKind.Constant, "Порог знака краткой коррекции", "1 поле", "Коррекция смеси", ReferenceStatus.LimitedRole, "Роль подтверждена статической сверкой и архивным контекстом.", "KB44 · stock-scalars, каталог B25", ""),
        new(24, ReferenceKind.Constant, "Верхняя граница окна входа в [идентификатор опущен]", "1 поле", "Коррекция смеси", ReferenceStatus.LimitedRole, "Роль подтверждена отдельным архивным исследованием точного B25.", "KB44 · stock-scalars, каталог B25", ""),
        new(25, ReferenceKind.Constant, "Нижняя граница окна входа в [идентификатор опущен]", "1 поле", "Коррекция смеси", ReferenceStatus.LimitedRole, "Роль подтверждена отдельным архивным исследованием точного B25.", "KB44 · stock-scalars, каталог B25", ""),
        new(26, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(27, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(28, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(29, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(30, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(31, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(32, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(33, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(34, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(35, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(36, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(37, ReferenceKind.Constant, "Нижний допуск [код опущен] для долговременной коррекции", "1 поле", "Коррекция смеси", ReferenceStatus.LimitedRole, "Роль подтверждена отдельным архивным исследованием точного B25.", "KB44 · stock-scalars, каталог B25", ""),
        new(38, ReferenceKind.Constant, "Верхний допуск [код опущен] для долговременной коррекции", "1 поле", "Коррекция смеси", ReferenceStatus.LimitedRole, "Роль подтверждена отдельным архивным исследованием точного B25.", "KB44 · stock-scalars, каталог B25", ""),
        new(39, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(40, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(41, ReferenceKind.Constant, "Подставляемое значение [идентификатор опущен]", "1 поле", "Холостой ход", ReferenceStatus.LimitedRole, "Роль подтверждена в отдельном историческом исследовании.", "KB44 · stock-scalars, каталог B25", ""),
        new(42, ReferenceKind.Constant, "Верхний порог проверки RAW [идентификатор опущен]", "1 поле", "Контроль воздуха", ReferenceStatus.LimitedRole, "Роль подтверждена отдельным архивным исследованием точного B25.", "KB44 · stock-scalars, каталог B25", ""),
        new(43, ReferenceKind.Constant, "Нижний порог проверки RAW [идентификатор опущен]", "1 поле", "Контроль воздуха", ReferenceStatus.LimitedRole, "Роль подтверждена отдельным архивным исследованием точного B25.", "KB44 · stock-scalars, каталог B25", ""),
        new(44, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(45, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Технически упакованная запись по классификации stock-scalars; не установлено назначение компонентов. Не одна физическая константа.", "KB44 · stock-scalars, каталог B25", ""),
        new(46, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(47, ReferenceKind.Constant, "Альтернативный верхний предел [идентификатор опущен]", "1 поле", "Коррекция смеси", ReferenceStatus.LimitedRole, "Роль подтверждена в отдельном историческом исследовании.", "KB44 · stock-scalars, каталог B25", ""),
        new(48, ReferenceKind.Constant, "Нижнее ограничение RAW [идентификатор опущен]", "1 поле", "Коррекция смеси", ReferenceStatus.LimitedRole, "Роль подтверждена статической сверкой и архивным контекстом.", "KB44 · stock-scalars, каталог B25", ""),
        new(49, ReferenceKind.Constant, "Базовый верхний предел [идентификатор опущен]", "1 поле", "Коррекция смеси", ReferenceStatus.LimitedRole, "Роль подтверждена в отдельном историческом исследовании.", "KB44 · stock-scalars, каталог B25", ""),
        new(50, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
        new(51, ReferenceKind.Constant, "Назначение не установлено", "1 поле", "Назначение не установлено", ReferenceStatus.Unknown, "Структура известна, назначение и физические единицы не подтверждены.", "KB44 · stock-scalars, каталог B25", ""),
    });

    internal static IReadOnlyList<ReferenceCatalogEntry> Filter(string? search,
        ReferenceKind? kind = null, ReferenceStatus? status = null,
        ReferenceConfidenceFilter confidence = ReferenceConfidenceFilter.All)
    {
        // #87 / №87 identifies an entry, never an unrelated number in a cell or name.
        // Ordinals overlap between maps and fields; the existing section filter disambiguates.
        string[] tokens = (search ?? "").Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
        var words = new List<string>();
        int? exactId = null;
        for (int i = 0; i < tokens.Length; i++)
        {
            string token = tokens[i];
            if (token[0] != '№' && token[0] != '#') { words.Add(token); continue; }
            string digits = token.Length > 1 ? token.Substring(1)
                : ++i < tokens.Length ? tokens[i] : "";
            if (!int.TryParse(digits, NumberStyles.None, CultureInfo.InvariantCulture, out int id) ||
                id <= 0 || (exactId.HasValue && exactId.Value != id))
                return Array.Empty<ReferenceCatalogEntry>();
            exactId = id;
        }
        return All.Where(row => (!exactId.HasValue || row.Ordinal == exactId.Value) &&
            (!kind.HasValue || row.Kind == kind.Value) &&
            (!status.HasValue || row.Status == status.Value) && MeetsConfidence(row, confidence) && words.All(word =>
                row.Id.Contains(word, StringComparison.OrdinalIgnoreCase) ||
                row.Name.Contains(word, StringComparison.OrdinalIgnoreCase) ||
                row.ReferenceName.Contains(word, StringComparison.OrdinalIgnoreCase) ||
                row.StockDisplay.Contains(word, StringComparison.OrdinalIgnoreCase) ||
                row.TechnicalNote.Contains(word, StringComparison.OrdinalIgnoreCase) ||
                row.ConstantReadingHint.Contains(word, StringComparison.OrdinalIgnoreCase) ||
                row.Category.Contains(word, StringComparison.OrdinalIgnoreCase) ||
                row.KindLabel.Contains(word, StringComparison.OrdinalIgnoreCase) ||
                row.StatusLabel.Contains(word, StringComparison.OrdinalIgnoreCase) ||
                row.Shape.Contains(word, StringComparison.OrdinalIgnoreCase) ||
                row.GeometryLabel.Contains(word, StringComparison.OrdinalIgnoreCase) ||
                row.RoleLabel.Contains(word, StringComparison.OrdinalIgnoreCase) ||
                row.NameBasisLabel.Contains(word, StringComparison.OrdinalIgnoreCase) ||
                row.Units.Contains(word, StringComparison.OrdinalIgnoreCase) ||
                row.AxisUnitsLabel.Contains(word, StringComparison.OrdinalIgnoreCase) ||
                row.AxisGroupsLabel.Contains(word, StringComparison.OrdinalIgnoreCase) ||
                row.SearchAliases.Contains(word, StringComparison.OrdinalIgnoreCase) ||
                row.Source.Contains(word, StringComparison.OrdinalIgnoreCase) ||
                row.Candidates.Contains(word, StringComparison.OrdinalIgnoreCase))).ToArray();
    }

    private static bool MeetsConfidence(ReferenceCatalogEntry row, ReferenceConfidenceFilter confidence) =>
        confidence switch
        {
            ReferenceConfidenceFilter.All => true,
            ReferenceConfidenceFilter.HistoricalRpmAxis => row.HasRpmAxisEvidence,
            ReferenceConfidenceFilter.TemperatureAxisCandidate => row.AxisGroups.Any(g =>
                g == ReferenceAxisGroup.IntakeTemperatureCandidate || g == ReferenceAxisGroup.CoolantTemperatureCandidate),
            ReferenceConfidenceFilter.PublishedRawField => row.Kind == ReferenceKind.Constant && row.StockRaw.HasValue,
            ReferenceConfidenceFilter.NoPublishedCellValue => row.RpmCells == null && !row.StockRaw.HasValue,
            ReferenceConfidenceFilter.PublishedRpmCells => row.RpmCells != null,
            ReferenceConfidenceFilter.TechnicalFieldNote => row.TechnicalNote.Length != 0,
            ReferenceConfidenceFilter.GeometryKnown => row.GeometryKnown,
            ReferenceConfidenceFilter.RoleLimited => row.RoleLimited,
            ReferenceConfidenceFilter.RoleUnresolved => !row.RoleLimited,
            ReferenceConfidenceFilter.NameXdfOnly => row.NameBasis == ReferenceNameBasis.XdfCandidate,
            ReferenceConfidenceFilter.NameUnknown => row.NameBasis == ReferenceNameBasis.Unknown,
            ReferenceConfidenceFilter.NameResearch => row.NameBasis == ReferenceNameBasis.ResearchDescription,
            ReferenceConfidenceFilter.NameStructure => row.NameBasis == ReferenceNameBasis.StructureDescription,
            ReferenceConfidenceFilter.XdfCandidatePresent => row.HasXdfCandidate,
            ReferenceConfidenceFilter.XdfCandidateAbsent => !row.HasXdfCandidate,
            ReferenceConfidenceFilter.UnitsUnresolved => !row.UnitsConfirmed,
            _ => false
        };

    internal static ReferenceEvidenceSummary Summarize(IEnumerable<ReferenceCatalogEntry> rows)
    {
        var list = rows.ToArray();
        return new(list.Length, list.Count(x => x.GeometryKnown), list.Count(x => x.RoleLimited),
            list.Count(x => !x.RoleLimited), list.Count(x => x.NameBasis == ReferenceNameBasis.ResearchDescription),
            list.Count(x => x.NameBasis == ReferenceNameBasis.XdfCandidate),
            list.Count(x => x.NameBasis == ReferenceNameBasis.StructureDescription),
            list.Count(x => x.NameBasis == ReferenceNameBasis.Unknown),
            list.Count(x => x.HasXdfCandidate), list.Count(x => !x.HasXdfCandidate),
            list.Count(x => !x.UnitsConfirmed));
    }
}
