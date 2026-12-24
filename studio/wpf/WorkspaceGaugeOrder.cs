using System;

namespace MotronicStudio.Wpf;

// Pure presentation order. Collapsed cards keep their stored slots and do not
// count as adjacent visible instruments.
internal static class WorkspaceGaugeOrder
{
    private static bool Shown(int id, int mask) => id >= 0 && id < 31 && (mask & (1 << id)) != 0;

    private static int Neighbor(int[] order, int mask, int id, int direction)
    {
        if (!Shown(id, mask) || (direction != -1 && direction != 1)) return -1;
        int index = Array.IndexOf(order, id);
        if (index < 0) return -1;
        for (int i = index + direction; i >= 0 && i < order.Length; i += direction)
            if (Shown(order[i], mask)) return i;
        return -1;
    }

    internal static bool CanMove(int[] order, int mask, int id, int direction) =>
        Neighbor(order, mask, id, direction) >= 0;

    internal static bool TryMove(int[] order, int mask, int id, int direction)
    {
        int target = Neighbor(order, mask, id, direction);
        if (target < 0) return false;
        int index = Array.IndexOf(order, id);
        (order[index], order[target]) = (order[target], order[index]);
        return true;
    }
}
