using System;
using System.Collections.Generic;

namespace MotronicStudio.Wpf.Models;

// Editor-only presentation state. Object identity intentionally distinguishes
// same-named entries and prevents selection carrying over a catalog replacement.
internal readonly record struct LocalMapSelection(int Row, int Col, int R0, int C0, int R1, int C1)
{
    // Editor Home/End move the active cell, not just the ScrollViewer. For a
    // block selection R0/C0 remain the anchor, including reverse selections.
    internal LocalMapSelection MoveToEdge(int rows, int cols, bool end, bool wholeTable, bool extend)
    {
        if (rows <= 0 || cols <= 0) return this;
        var prior = Clamp(rows, cols);
        int row = wholeTable ? (end ? rows - 1 : 0) : prior.Row;
        int col = end ? cols - 1 : 0;
        return new(row, col, extend ? prior.R0 : row, extend ? prior.C0 : col, row, col);
    }

    internal LocalMapSelection Clamp(int rows, int cols)
    {
        int R(int v) => Math.Clamp(v, 0, Math.Max(0, rows - 1));
        int C(int v) => Math.Clamp(v, 0, Math.Max(0, cols - 1));
        return new(R(Row), C(Col), R(R0), C(C0), R(R1), C(C1));
    }
}

internal sealed class OpenMapTabs<T> where T : class
{
    private readonly List<T> _items = new();
    private readonly Dictionary<T, LocalMapSelection> _selection = new(ReferenceEqualityComparer.Instance);
    internal IReadOnlyList<T> Items => _items;

    internal LocalMapSelection Open(T map)
    {
        if (!_selection.TryGetValue(map, out var state))
        {
            _items.Add(map);
            _selection.Add(map, state);
        }
        return state;
    }

    internal void Remember(T map, LocalMapSelection state)
    {
        if (_selection.ContainsKey(map)) _selection[map] = state;
    }

    // Keep one working editor tab available; closing an active tab selects
    // its nearest surviving neighbor. Closing never changes values.
    internal T Close(T map, T active)
    {
        int i = _items.FindIndex(x => ReferenceEquals(x, map));
        if (i < 0 || _items.Count <= 1) return active;
        _items.RemoveAt(i);
        _selection.Remove(map);
        return ReferenceEquals(map, active) ? _items[Math.Min(i, _items.Count - 1)] : active;
    }

    internal void Clear()
    {
        _items.Clear();
        _selection.Clear();
    }
}
