using System.Collections.Generic;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Data;
using MotronicStudio.Wpf.Models;

namespace MotronicStudio.Wpf;

// Separate, passive A/B of saved local drafts. The window cannot apply or save anything.
internal sealed class LocalSavedDraftCompareWindow : Window
{
    internal LocalSavedDraftCompareWindow(string nameA, string nameB, IReadOnlyList<DiffRow> rows)
    {
        Title = "Motronic Studio · Сохранённые черновики A/B";
        Width = 1120; Height = 680; MinWidth = 680; MinHeight = 400;
        WindowStartupLocation = WindowStartupLocation.CenterOwner; ShowInTaskbar = false;
        SetResourceReference(BackgroundProperty, "BgBrush");
        SetResourceReference(ForegroundProperty, "TextBrush");

        var root = new DockPanel { Margin = new Thickness(12) };
        var heading = new StackPanel { Margin = new Thickness(0, 0, 0, 8) };
        DockPanel.SetDock(heading, Dock.Top); root.Children.Add(heading);
        heading.Children.Add(new TextBlock { Text = "Сохранённые локальные черновики A/B", FontSize = 19,
            FontWeight = FontWeights.SemiBold, TextWrapping = TextWrapping.Wrap });
        heading.Children.Add(new TextBlock { Text = "A: " + nameA + "\nB: " + nameB, TextWrapping = TextWrapping.Wrap,
            Margin = new Thickness(0, 5, 0, 5) });
        heading.Children.Add(new TextBlock { Text = "Показаны только отличия двух сохранённых JSON одного локального каталога. Δ = B − A. Единицы XDF не подтверждены; текущий проект не изменяется.", TextWrapping = TextWrapping.Wrap });
        var filter = new TextBox { Margin = new Thickness(0, 7, 0, 3),
            ToolTip = "Название или ID карты, единицы, #номер ячейки" };
        System.Windows.Automation.AutomationProperties.SetName(filter, "Фильтр сохранённых отличий");
        heading.Children.Add(new TextBlock { Text = "Фильтр отличий:" }); heading.Children.Add(filter);
        var summary = new TextBlock { Margin = new Thickness(0, 4, 0, 2) };
        System.Windows.Automation.AutomationProperties.SetName(summary, "Итог сравнения A/B");
        heading.Children.Add(summary);

        var grid = new DataGrid { IsReadOnly = true, AutoGenerateColumns = false,
            CanUserAddRows = false, CanUserDeleteRows = false, HeadersVisibility = DataGridHeadersVisibility.Column,
            HorizontalScrollBarVisibility = ScrollBarVisibility.Auto, VerticalScrollBarVisibility = ScrollBarVisibility.Auto };
        grid.SetResourceReference(BackgroundProperty, "PanelBrush");
        grid.SetResourceReference(ForegroundProperty, "TextBrush");
        grid.SetResourceReference(DataGrid.RowBackgroundProperty, "PanelBrush");
        grid.SetResourceReference(DataGrid.AlternatingRowBackgroundProperty, "Panel2Brush");
        System.Windows.Automation.AutomationProperties.SetName(grid, "Отличия двух сохранённых черновиков");
        void Column(string title, string member, double width) => grid.Columns.Add(new DataGridTextColumn
        { Header = title, Binding = new Binding(member), Width = new DataGridLength(width), IsReadOnly = true });
        Column("Карта", nameof(DiffRow.MapName), 210);
        Column("Строка / столбец", nameof(DiffRow.CellLabel), 128);
        Column("Метки осей", nameof(DiffRow.Point), 100);
        Column("A", nameof(DiffRow.StockDisplay), 120);
        Column("B", nameof(DiffRow.CurrentDisplay), 120);
        Column("Δ B−A", nameof(DiffRow.DeltaDisplay), 100);
        Column("Единицы / основание", nameof(DiffRow.UnitCaption), 230);
        Column("Δ к A, %", nameof(DiffRow.PctDisplay), 100);
        root.Children.Add(grid);
        Content = root;
        new LocalDiffPresentation(grid, filter, summary).ShowRows(rows);
    }
}
