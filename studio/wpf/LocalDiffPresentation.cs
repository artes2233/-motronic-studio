using System.Collections.Generic;
using System.Windows.Controls;
using MotronicStudio.Wpf.Models;

namespace MotronicStudio.Wpf;

// UI-only comparison of the already loaded local project. A filter cannot
// alter the source project, the total changed count or the scope of its undo.
internal sealed class LocalDiffPresentation
{
    private readonly DataGrid _grid;
    private readonly TextBox _filter;
    private readonly TextBlock _summary;
    private List<DiffRow> _rows = new();

    internal LocalDiffPresentation(DataGrid grid, TextBox filter, TextBlock summary)
    {
        _grid = grid; _filter = filter; _summary = summary;
        _filter.TextChanged += (_, _) => Refresh();
        Refresh();
    }

    internal int Show(IEnumerable<CalibrationMap> maps) => ShowRows(LocalDiffView.FromMaps(maps));

    internal int ShowRows(IEnumerable<DiffRow> rows)
    {
        _rows = new List<DiffRow>(rows);
        Refresh();
        return _rows.Count;
    }

    private void Refresh()
    {
        var visible = LocalDiffView.Filter(_rows, _filter.Text);
        _grid.ItemsSource = visible;
        _summary.Text = string.IsNullOrWhiteSpace(_filter.Text)
            ? $"{_rows.Count} изменённых ячеек"
            : (visible.Count == 0 ? "Нет совпадений. " : "") + $"Показано {visible.Count} из {_rows.Count} изменённых ячеек";
    }
}
