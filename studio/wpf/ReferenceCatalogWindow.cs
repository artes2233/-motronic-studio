using System;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Data;
using System.Windows.Media;
using MotronicStudio.Wpf.Models;

namespace MotronicStudio.Wpf;

// A read-only reference catalog, intentionally independent of the map editor.
internal sealed class ReferenceCatalogWindow : Window
{
    private readonly TextBox _search = new() { MinWidth = 230, Margin = new Thickness(0, 0, 8, 5) };
    private readonly ComboBox _kind = new() { MinWidth = 160, Margin = new Thickness(0, 0, 8, 5) };
    private readonly ComboBox _confidence = new() { MinWidth = 240, Margin = new Thickness(0, 0, 8, 5) };
    private bool _resetting;
    private readonly DataGrid _grid = new()
    {
        IsReadOnly = true, AutoGenerateColumns = false, CanUserAddRows = false,
        CanUserDeleteRows = false, SelectionMode = DataGridSelectionMode.Single,
        HeadersVisibility = DataGridHeadersVisibility.Column,
        HorizontalScrollBarVisibility = ScrollBarVisibility.Auto,
        VerticalScrollBarVisibility = ScrollBarVisibility.Auto
    };
    private readonly TextBlock _count = new() { TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 6, 0, 0) };

    private static readonly ReferenceKind?[] Kinds =
        { null, ReferenceKind.StructuralMap, ReferenceKind.MafCurve, ReferenceKind.Constant };
    private readonly TextBlock _detail = new() { TextWrapping = TextWrapping.Wrap, Margin = new Thickness(3) };
    private static readonly (string Label, ReferenceConfidenceFilter Filter)[] ConfidenceOptions =
    {
        ("Все уровни доказательности", ReferenceConfidenceFilter.All),
        ("Структура / форма известна", ReferenceConfidenceFilter.GeometryKnown),
        ("Роль: ограниченно подтверждена", ReferenceConfidenceFilter.RoleLimited),
        ("Роль: не установлена", ReferenceConfidenceFilter.RoleUnresolved),
        ("Название: только кандидат XDF", ReferenceConfidenceFilter.NameXdfOnly),
        ("Название: неизвестно", ReferenceConfidenceFilter.NameUnknown),
        ("Кандидаты XDF: есть", ReferenceConfidenceFilter.XdfCandidatePresent),
        ("Кандидаты XDF: нет", ReferenceConfidenceFilter.XdfCandidateAbsent),
        ("Без независимой проверки единиц", ReferenceConfidenceFilter.UnitsUnresolved),
        ("Название: из исследования", ReferenceConfidenceFilter.NameResearch),
        ("Название: описание структуры", ReferenceConfidenceFilter.NameStructure),
        ("Сток B25: ячейки в об/мин по XDF", ReferenceConfidenceFilter.PublishedRpmCells),
        ("Сток B25: уточнён механизм поля", ReferenceConfidenceFilter.TechnicalFieldNote),
        ("Ось: об/мин по исторической сверке", ReferenceConfidenceFilter.HistoricalRpmAxis),
        ("Ось: температура-кандидат, без шкалы °C", ReferenceConfidenceFilter.TemperatureAxisCandidate),
        ("Поля: есть исходное значение RAW", ReferenceConfidenceFilter.PublishedRawField),
        ("Нет опубликованных значений ячеек или полей", ReferenceConfidenceFilter.NoPublishedCellValue)
    };

    internal ReferenceCatalogWindow()
    {
        Title = "Motronic Studio · Справочник KB44";
        Width = 1200; Height = 760; MinWidth = 820; MinHeight = 490;
        ShowInTaskbar = false; WindowStartupLocation = WindowStartupLocation.CenterOwner;
        UseLayoutRounding = true;
        SetResourceReference(BackgroundProperty, "BgBrush");
        SetResourceReference(ForegroundProperty, "TextBrush");

        var root = new Grid { Margin = new Thickness(12) };
        root.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        root.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        root.RowDefinitions.Add(new RowDefinition { Height = new GridLength(1, GridUnitType.Star) });
        root.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        root.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        var heading = new StackPanel { Margin = new Thickness(0, 0, 0, 10) };
        heading.Children.Add(new TextBlock { Text = "B25 / 7951 · 100 карт и характеристик + 51 константа",
            FontSize = 20, FontWeight = FontWeights.SemiBold, TextWrapping = TextWrapping.Wrap });
        heading.Children.Add(new TextBlock {
            Text = "Справочные данные штатного B25 / 7951: 99 карт, отдельная характеристика ДМРВ и 51 поле. Значения взяты из опубликованной сверки, а не из открытого BIN или сеанса ЭБУ. Выберите строку, чтобы увидеть источник, статус шкалы и ограничения.",
            Margin = new Thickness(0, 5, 0, 0), TextWrapping = TextWrapping.Wrap });
        root.Children.Add(heading);

        var tools = new WrapPanel { Margin = new Thickness(0, 0, 0, 8) };
        _search.ToolTip = "Точный номер: №87 или #87. Допишите название или единицы, например: №87 об/мин. Для совпадающих номеров карт и констант выберите раздел.";
        System.Windows.Automation.AutomationProperties.SetName(_search, "Поиск в справочнике KB44");
        _kind.ItemsSource = new[] { "Все разделы", "Карты (99)", "ДМРВ (1)", "Константы (51)" };
        _confidence.ItemsSource = ConfidenceOptions.Select(x => x.Label).ToArray();
        _kind.SelectedIndex = 0; _confidence.SelectedIndex = 0;
        System.Windows.Automation.AutomationProperties.SetName(_kind, "Раздел справочника");
        System.Windows.Automation.AutomationProperties.SetName(_confidence, "Доказательность справочника");
        tools.Children.Add(new TextBlock { Text = "Поиск:", Margin = new Thickness(0, 5, 6, 5) });
        tools.Children.Add(_search); tools.Children.Add(_kind); tools.Children.Add(_confidence);
        var reset = new Button { Content = "Сбросить фильтры", Margin = new Thickness(0, 0, 0, 5),
            Padding = new Thickness(8, 3, 8, 3), ToolTip = "Показать все 151 запись" };
        System.Windows.Automation.AutomationProperties.SetName(reset, "Сбросить поиск и фильтры справочника");
        reset.Click += (_, _) =>
        {
            _resetting = true;
            try { _search.Clear(); _kind.SelectedIndex = 0; _confidence.SelectedIndex = 0; }
            finally { _resetting = false; }
            Refresh(); _search.Focus();
        };
        tools.Children.Add(reset);
        var published = new Button { Content = "Сток B25 · таблицы (справочно)",
            Margin = new Thickness(8, 0, 0, 5), Padding = new Thickness(8, 3, 8, 3),
            ToolTip = "99 опубликованных таблиц RAW; без редактора, модели и сеанса ЭБУ" };
        System.Windows.Automation.AutomationProperties.SetName(published, "Открыть справочные таблицы стока B25");
        published.Click += (_, _) =>
        {
            int ordinal = _grid.SelectedItem is ReferenceCatalogEntry { Kind: ReferenceKind.StructuralMap } entry
                ? entry.Ordinal : 1;
            new PublishedStockMapsWindow(ordinal) { Owner = this }.ShowDialog();
        };
        tools.Children.Add(published);
        Grid.SetRow(tools, 1); root.Children.Add(tools);

        var wrap = new Style(typeof(TextBlock));
        wrap.Setters.Add(new Setter(TextBlock.TextWrappingProperty, TextWrapping.Wrap));
        wrap.Setters.Add(new Setter(TextBlock.MarginProperty, new Thickness(3, 2, 3, 2)));
        void Column(string title, string property, double width)
        {
            _grid.Columns.Add(new DataGridTextColumn
            {
                Header = title, Binding = new Binding(property), IsReadOnly = true,
                Width = new DataGridLength(width), ElementStyle = wrap
            });
        }
        Column("№", nameof(ReferenceCatalogEntry.Id), 100);
        Column("Название / кандидат", nameof(ReferenceCatalogEntry.ReferenceName), 220);
        Column("Сток B25 (справочно)", nameof(ReferenceCatalogEntry.StockDisplay), 205);
        Column("Форма", nameof(ReferenceCatalogEntry.Shape), 65);
        Column("Структура", nameof(ReferenceCatalogEntry.GeometryLabel), 100);
        Column("Роль", nameof(ReferenceCatalogEntry.RoleLabel), 132);
        Column("Основание названия", nameof(ReferenceCatalogEntry.NameBasisLabel), 135);
        Column("XDF?", nameof(ReferenceCatalogEntry.CandidateLabel), 60);

        Column("Единицы ячеек", nameof(ReferenceCatalogEntry.Units), 130);
        Column("Единицы осей", nameof(ReferenceCatalogEntry.AxisUnitsLabel), 170);
        Column("Группы осей (кандидаты)", nameof(ReferenceCatalogEntry.AxisGroupsLabel), 235);
        Column("Источник", nameof(ReferenceCatalogEntry.Source), 180);

        System.Windows.Automation.AutomationProperties.SetName(_grid, "Справочник только для просмотра");
        _grid.SetResourceReference(BackgroundProperty, "PanelBrush");
        _grid.SetResourceReference(ForegroundProperty, "TextBrush");
        _grid.SetResourceReference(DataGrid.RowBackgroundProperty, "PanelBrush");
        _grid.SetResourceReference(DataGrid.AlternatingRowBackgroundProperty, "Panel2Brush");
        Grid.SetRow(_grid, 2); root.Children.Add(_grid);
        var detailScroll = new ScrollViewer { Content = _detail, MaxHeight = 125,
            VerticalScrollBarVisibility = ScrollBarVisibility.Auto, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled };
        System.Windows.Automation.AutomationProperties.SetName(_detail, "Источник и ограничения выбранной строки");
        Grid.SetRow(detailScroll, 3); root.Children.Add(detailScroll);
        Grid.SetRow(_count, 4); root.Children.Add(_count);
        Content = root;

        _search.TextChanged += (_, _) => Refresh();
        _kind.SelectionChanged += (_, _) => Refresh();
        _confidence.SelectionChanged += (_, _) => Refresh();
        _grid.SelectionChanged += (_, _) => RefreshDetail();
        Refresh();
    }

    private void Refresh()
    {
        if (_resetting || _kind.SelectedIndex < 0 || _confidence.SelectedIndex < 0) return;
        var previous = _grid.SelectedItem as ReferenceCatalogEntry;
        var filtered = ReferenceCatalog.Filter(_search.Text, Kinds[_kind.SelectedIndex],
            confidence: ConfidenceOptions[_confidence.SelectedIndex].Filter);
        _grid.ItemsSource = filtered;
        _grid.SelectedItem = previous != null && filtered.Contains(previous) ? previous : filtered.FirstOrDefault();
        RefreshDetail();
        var stats = ReferenceCatalog.Summarize(filtered);
        var total = ReferenceCatalog.Summarize(ReferenceCatalog.All);
        _count.Text = $"Показано {stats.Total} / {ReferenceCatalog.All.Count}: " +
            $"формы карт / описание полей {stats.GeometryKnown}; роли: {stats.RolesLimited} ограниченно, {stats.RolesUnresolved} неизвестны; " +
            $"названия: {stats.ResearchNames} исследовательских, {stats.XdfOnlyNames} только XDF, " +
            $"{stats.StructureNames} структурных, {stats.UnknownNames} неизвестных; " +
            $"кандидаты XDF есть у {stats.XdfCandidatePresent}; независимой проверки единиц нет у {stats.UnitsUnresolved}." +
            $"\nВсего: 99 структурных карт + 1 ДМРВ + 51 константа; 4 ряда ячеек в об/мин по XDF, 51 значение RAW. Без детальной роли: {total.RolesUnresolved}." +
            "\nИсторическая сверка осей 99 структурных карт: 49 / 125 осей оборотов (306 / 699 узлов); " +
            "у остальных 76 осей физические единицы не подтверждены. Группы осей: кандидаты, без назначения X/Y. Это не текущий сеанс ЭБУ.";
    }

    private void RefreshDetail()
    {
        if (_grid.SelectedItem is not ReferenceCatalogEntry row)
        {
            _detail.Text = _grid.Items.Count == 0 ? "Совпадений нет. Измените запрос или нажмите «Сбросить фильтры»." : "Нет выбранной строки.";
            return;
        }
        _detail.Text = $"{row.Id} · {row.ReferenceName} · {row.Category}\n" +
            $"Сток B25: {row.StockDisplay}. {row.StockDetail}\n" +
            $"Источник: {row.Source}\nОграничения: {row.Evidence}\n" +
            $"Кандидаты XDF: {row.CandidateDisplay}" +
            (row.Kind == ReferenceKind.Constant ? $"\nКак читать: {row.ConstantReadingHint}" : "");
    }
}
