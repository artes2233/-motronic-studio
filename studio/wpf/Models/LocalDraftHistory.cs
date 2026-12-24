using System;
using System.Collections.Generic;
using System.Linq;

namespace MotronicStudio.Wpf.Models;

// History of local editor maps only; exact object identity binds every snapshot
// to its catalog. A grouped reset is one edit, with no cross-catalog restore.
internal sealed class LocalDraftHistory
{
    private sealed record Entry(CalibrationMap Map, double[,] Values);
    private readonly Stack<Entry[]> _undo = new();
    private readonly Stack<Entry[]> _redo = new();

    public bool CanUndo => _undo.Count > 0;
    public bool CanRedo => _redo.Count > 0;

    public void Clear()
    {
        _undo.Clear();
        _redo.Clear();
    }

    public void Push(CalibrationMap map) => Remember(new[] { map });

    // A click or drag that rounds/clamps to the existing value is not an edit.
    // One flag per gesture ensures a real rectangle/drag still undoes in one step.
    public bool TryEditCell(CalibrationMap map, int row, int col, double value, ref bool savedThisGesture)
    {
        if (map.Values[row, col].Equals(value)) return false;
        if (!savedThisGesture)
        {
            Push(map);
            savedThisGesture = true;
        }
        map.Values[row, col] = value;
        return true;
    }

    private void Remember(IEnumerable<CalibrationMap> maps)
    {
        Entry[] group = maps.Distinct().Select(m => new Entry(m, m.CloneValues())).ToArray();
        if (group.Length == 0) return;
        _undo.Push(group);
        _redo.Clear();
    }

    // No display rounding here: even a smaller local change needs to survive undo.
    public static bool HasDifferences(CalibrationMap map)
    {
        if (!SameShape(map.Stock, map.Values)) return true;
        for (int r = 0; r < map.Rows; r++)
            for (int c = 0; c < map.Cols; c++)
                if (!map.Values[r, c].Equals(map.Stock[r, c])) return true;
        return false;
    }

    public bool TryResetToStock(IEnumerable<CalibrationMap> maps)
    {
        var targets = maps.Distinct().ToArray();
        if (targets.Any(m => !SameShape(m.Stock, m.Values))) return false;
        var changed = targets.Where(HasDifferences).ToArray();
        if (changed.Length == 0) return false;
        Remember(changed);
        foreach (var map in changed) map.ResetToStock();
        return true;
    }

    public bool TryUndo(IEnumerable<CalibrationMap> catalog) => Transfer(_undo, _redo, catalog);
    public bool TryRedo(IEnumerable<CalibrationMap> catalog) => Transfer(_redo, _undo, catalog);

    private static bool SameShape(double[,] a, double[,] b) =>
        a.GetLength(0) == b.GetLength(0) && a.GetLength(1) == b.GetLength(1);

    private static bool Transfer(Stack<Entry[]> from, Stack<Entry[]> to, IEnumerable<CalibrationMap> catalog)
    {
        if (from.Count == 0) return false;
        var group = from.Peek();
        var current = new HashSet<CalibrationMap>(catalog);
        // Validate the entire group before touching any value. A removed map or
        // an incompatible shape cannot restore even part of a previous reset.
        if (group.Any(e => !current.Contains(e.Map) || !SameShape(e.Map.Values, e.Values))) return false;
        var inverse = group.Select(e => new Entry(e.Map, e.Map.CloneValues())).ToArray();
        from.Pop();
        foreach (Entry e in group) e.Map.Values = e.Values;
        to.Push(inverse);
        return true;
    }
}
