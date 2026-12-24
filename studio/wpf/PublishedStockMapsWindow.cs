using System;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Data;
using MotronicStudio.Wpf.Models;

namespace MotronicStudio.Wpf;

// Static proof-catalog viewer, independent of editor, model and sessions.
internal sealed class PublishedStockMapsWindow : Window
{
    private sealed record Choice(ReferenceCatalogEntry Label, PublishedStockMapTable Table)
    {
        public string Caption => Label.Id + " · " + Label.ReferenceName + " (" + Table.Shape + ")";
    }
    private sealed record MatrixRow(string Axis, byte[] Values);

    private readonly TextBox _search = new() { Margin = new Thickness(0, 4, 0, 6) };
    private readonly ListBox _list = new() { HorizontalContentAlignment = HorizontalAlignment.Stretch };
    private readonly DataGrid _matrix = new()
    {
        IsReadOnly = true, AutoGenerateColumns = false, CanUserAddRows = false,
        CanUserDeleteRows = false, CanUserSortColumns = false, CanUserReorderColumns = false,
        HeadersVisibility = DataGridHeadersVisibility.Column,
        HorizontalScrollBarVisibility = ScrollBarVisibility.Auto,
        VerticalScrollBarVisibility = ScrollBarVisibility.Auto
    };
    private readonly TextBlock _heading = new() { FontSize = 17, FontWeight = FontWeights.SemiBold, TextWrapping = TextWrapping.Wrap };
    private readonly TextBlock _note = new() { TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 4, 0, 8) };
    private readonly TextBlock _count = new() { TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 5, 0, 0) };

    internal PublishedStockMapsWindow(int initialOrdinal)
    {
        Title = "Motronic Studio · Сток B25 — справочные таблицы RAW";
        Width = 1180; Height = 720; MinWidth = 800; MinHeight = 490;
        ShowInTaskbar = false; WindowStartupLocation = WindowStartupLocation.CenterOwner;
        UseLayoutRounding = true;
        SetResourceReference(BackgroundProperty, "BgBrush");
        SetResourceReference(ForegroundProperty, "TextBrush");
        var root = new DockPanel();
        var intro = new StackPanel { Margin = new Thickness(0, 0, 0, 10) };
        intro.Children.Add(new TextBlock
        {
            Text = "Сток B25 / 7951 · 99 таблиц: 1 565 ячеек, 125 осей / 699 узлов",
            FontSize = 19, FontWeight = FontWeights.SemiBold, TextWrapping = TextWrapping.Wrap
        });
        intro.Children.Add(new TextBlock
        {
            Text = "Опубликованный статический RAW-справочник. Не открытый BIN, не текущий сеанс и не редактируемая карта. " +
                "RAW-числа в таблице и на осях не означают физические единицы. Названия и их доказательность берутся отдельно из справочника KB44.",
            TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 4, 0, 0)
        });
        DockPanel.SetDock(intro, Dock.Top); root.Children.Add(intro);
        var source = new TextBlock
        {
            Text = "Источник: " + PublishedStockMapCatalog.Source + " · " + PublishedStockMapCatalog.SourcePath +
                " · " + PublishedStockMapCatalog.Scope,
            TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 8, 0, 0)
        };
        DockPanel.SetDock(source, Dock.Bottom); root.Children.Add(source);
        var workspace = new Grid();
        workspace.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(310), MinWidth = 220 });
        workspace.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(8) });
        workspace.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star), MinWidth = 390 });
        root.Children.Add(workspace);
        var catalog = new DockPanel { Margin = new Thickness(0, 0, 6, 0) };
        var filters = new StackPanel();
        filters.Children.Add(new TextBlock { Text = "Поиск по названию или номеру карты" });
        AutomationProperties.SetName(_search, "Поиск штатной справочной таблицы");
        _search.ToolTip = "Например: #87, холостой ход";
        filters.Children.Add(_search);
        var clear = new Button { Content = "Сбросить поиск", Margin = new Thickness(0, 0, 0, 5) };
        clear.Click += (_, _) => { _search.Clear(); _search.Focus(); };
        filters.Children.Add(clear);
        DockPanel.SetDock(filters, Dock.Top); catalog.Children.Add(filters);
        DockPanel.SetDock(_count, Dock.Bottom); catalog.Children.Add(_count);
        var captionTemplate = new DataTemplate();
        var text = new FrameworkElementFactory(typeof(TextBlock));
        text.SetBinding(TextBlock.TextProperty, new Binding(nameof(Choice.Caption)));
        text.SetValue(TextBlock.TextWrappingProperty, TextWrapping.Wrap);
        text.SetValue(TextBlock.MarginProperty, new Thickness(3));
        captionTemplate.VisualTree = text;
        _list.ItemTemplate = captionTemplate;
        ScrollViewer.SetHorizontalScrollBarVisibility(_list, ScrollBarVisibility.Disabled);
        _list.SetResourceReference(BackgroundProperty, "PanelBrush");
        _list.SetResourceReference(ForegroundProperty, "TextBrush");
        AutomationProperties.SetName(_list, "99 штатных справочных таблиц");
        catalog.Children.Add(_list); workspace.Children.Add(catalog);
        var resize = new GridSplitter { Width = 8, HorizontalAlignment = HorizontalAlignment.Stretch,
            VerticalAlignment = VerticalAlignment.Stretch, ResizeDirection = GridResizeDirection.Columns };
        Grid.SetColumn(resize, 1); workspace.Children.Add(resize);
        var right = new DockPanel { Margin = new Thickness(6, 0, 0, 0) };
        var selected = new StackPanel();
        selected.Children.Add(_heading); selected.Children.Add(_note);
        DockPanel.SetDock(selected, Dock.Top); right.Children.Add(selected);
        _matrix.SetResourceReference(BackgroundProperty, "PanelBrush");
        _matrix.SetResourceReference(ForegroundProperty, "TextBrush");
        _matrix.SetResourceReference(DataGrid.RowBackgroundProperty, "PanelBrush");
        _matrix.SetResourceReference(DataGrid.AlternatingRowBackgroundProperty, "Panel2Brush");
        AutomationProperties.SetName(_matrix, "Матрица опубликованных значений RAW только для чтения");
        right.Children.Add(_matrix);
        Grid.SetColumn(right, 2); workspace.Children.Add(right);
        var border = new Border { Padding = new Thickness(12), Child = root };
        border.SetResourceReference(Border.BackgroundProperty, "BgBrush");
        Content = border;
        _list.SelectionChanged += (_, _) => Present();
        _search.TextChanged += (_, _) => Refresh((_list.SelectedItem as Choice)?.Table.Ordinal);
        Refresh(initialOrdinal);
    }

    private void Refresh(int? preferred)
    {
        var labels = ReferenceCatalog.Filter(_search.Text, ReferenceKind.StructuralMap);
        var rows = labels.Select(label => new Choice(label,
            PublishedStockMapCatalog.All.Single(t => t.Ordinal == label.Ordinal))).ToArray();
        _list.ItemsSource = rows;
        _list.SelectedItem = rows.FirstOrDefault(x => x.Table.Ordinal == preferred) ?? rows.FirstOrDefault();
        _count.Text = $"Показано {rows.Length} / 99 таблиц";
        Present();
    }

    private void Present()
    {
        _matrix.ItemsSource = null;
        _matrix.Columns.Clear();
        if (_list.SelectedItem is not Choice choice)
        {
            _heading.Text = "Нет совпадений";
            _note.Text = "Измените запрос или нажмите «Сбросить поиск».";
            return;
        }
        var table = choice.Table;
        _heading.Text = choice.Caption;
        _note.Text = $"Название: {choice.Label.NameBasisLabel}. Роль: {choice.Label.RoleLabel}. " +
            "Ось 1 — строки; " + (table.IsCurve ? "" : "ось 2 — столбцы; ") + "значения и узлы показаны в RAW." +
            (choice.Label.RpmCells is { } rpm ? $"\nОтдельная опубликованная серия XDF: {rpm.Values} об/мин ({rpm.Basis}). " +
                "В таблице ниже исходные RAW, не пересчитанная серия." : "");
        _matrix.Columns.Add(new DataGridTextColumn
        {
            Header = "Узел · ось 1 RAW", Binding = new Binding(nameof(MatrixRow.Axis)),
            IsReadOnly = true, Width = new DataGridLength(145)
        });
        for (int col = 0; col < table.Columns; ++col)
        {
            _matrix.Columns.Add(new DataGridTextColumn
            {
                Header = table.IsCurve ? "Ячейка RAW" : $"{col + 1} · RAW {table.ColumnNodes[col]}",
                Binding = new Binding($"Values[{col}]"), IsReadOnly = true,
                Width = new DataGridLength(table.IsCurve ? 150 : 86)
            });
        }
        var rows = Enumerable.Range(0, table.Rows).Select(row => new MatrixRow(
            $"{row + 1} · RAW {table.RowNodes[row]}",
            Enumerable.Range(0, table.Columns).Select(col => table.Cell(row, col)).ToArray())).ToArray();
        _matrix.ItemsSource = rows;
    }
}
