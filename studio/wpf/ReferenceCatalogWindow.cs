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
    private readonly ComboBox _status = new() { MinWidth = 220, Margin = new Thickness(0, 0, 8, 5) };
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
    private static readonly ReferenceStatus?[] Statuses =
        { null, ReferenceStatus.LimitedRole, ReferenceStatus.GeometryOnly, ReferenceStatus.Candidate, ReferenceStatus.Unknown };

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
        var heading = new StackPanel { Margin = new Thickness(0, 0, 0, 10) };
        heading.Children.Add(new TextBlock { Text = "B25 / 7951 · 100 карт и характеристик + 51 константа",
            FontSize = 20, FontWeight = FontWeights.SemiBold, TextWrapping = TextWrapping.Wrap });
        heading.Children.Add(new TextBlock {
            Text = "99 структурных карт, отдельная характеристика ДМРВ и 51 поле. Только справочник: здесь нет фактических значений, связи с открытой картой редактора, правок, экспорта или данных ЭБУ. Названия XDF — кандидаты, а не подтверждённые физические единицы. Технические идентификаторы и подсказки шкал в названиях опущены.",
            Margin = new Thickness(0, 5, 0, 0), TextWrapping = TextWrapping.Wrap });
        root.Children.Add(heading);

        var tools = new WrapPanel { Margin = new Thickness(0, 0, 0, 8) };
        _search.ToolTip = "Поиск по номеру, названию, категории и источнику";
        System.Windows.Automation.AutomationProperties.SetName(_search, "Поиск в справочнике KB44");
        _kind.ItemsSource = new[] { "Все разделы", "Карты (99)", "ДМРВ (1)", "Константы (51)" };
        _status.ItemsSource = new[] { "Все статусы", "Ограниченная роль подтверждена",
            "Только геометрия / описание", "Название-кандидат XDF", "Назначение неизвестно" };
        _kind.SelectedIndex = 0; _status.SelectedIndex = 0;
        System.Windows.Automation.AutomationProperties.SetName(_kind, "Раздел справочника");
        System.Windows.Automation.AutomationProperties.SetName(_status, "Статус справочника");
        tools.Children.Add(new TextBlock { Text = "Поиск:", Margin = new Thickness(0, 5, 6, 5) });
        tools.Children.Add(_search); tools.Children.Add(_kind); tools.Children.Add(_status);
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
        Column("№", nameof(ReferenceCatalogEntry.Id), 115);
        Column("Название из источника", nameof(ReferenceCatalogEntry.Name), 260);
        Column("Форма", nameof(ReferenceCatalogEntry.Shape), 75);
        Column("Категория", nameof(ReferenceCatalogEntry.Category), 150);
        Column("Статус", nameof(ReferenceCatalogEntry.StatusLabel), 185);
        Column("Единицы", nameof(ReferenceCatalogEntry.Units), 115);
        Column("Ограничения", nameof(ReferenceCatalogEntry.Evidence), 250);
        Column("Источник", nameof(ReferenceCatalogEntry.Source), 195);
        Column("Кандидаты XDF", nameof(ReferenceCatalogEntry.CandidateDisplay), 300);

        System.Windows.Automation.AutomationProperties.SetName(_grid, "Справочник только для просмотра");
        _grid.SetResourceReference(BackgroundProperty, "PanelBrush");
        _grid.SetResourceReference(ForegroundProperty, "TextBrush");
        _grid.SetResourceReference(DataGrid.RowBackgroundProperty, "PanelBrush");
        _grid.SetResourceReference(DataGrid.AlternatingRowBackgroundProperty, "Panel2Brush");
        Grid.SetRow(_grid, 2); root.Children.Add(_grid);
        Grid.SetRow(_count, 3); root.Children.Add(_count);
        Content = root;

        _search.TextChanged += (_, _) => Refresh();
        _kind.SelectionChanged += (_, _) => Refresh();
        _status.SelectionChanged += (_, _) => Refresh();
        Refresh();
    }

    private void Refresh()
    {
        if (_kind.SelectedIndex < 0 || _status.SelectedIndex < 0) return;
        var filtered = ReferenceCatalog.Filter(_search.Text, Kinds[_kind.SelectedIndex], Statuses[_status.SelectedIndex]);
        _grid.ItemsSource = filtered;
        _count.Text = $"Показано {filtered.Count} / {ReferenceCatalog.All.Count} позиций. " +
            "Карты: 4 ограниченные роли, 1 геометрия, 93 кандидата, 1 неизвестная; ДМРВ отдельно. " +
            "Константы: 20 ограниченных ролей, 31 неизвестная. Физические единицы этой выборкой не подтверждены.";
    }
}
