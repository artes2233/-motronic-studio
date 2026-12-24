using MotronicStudio.Wpf;

int passed = 0;
void Check(bool ok, string name)
{
    if (!ok) throw new InvalidOperationException(name);
    passed++;
    Console.WriteLine("PASS " + name);
}

int[] order = Enumerable.Range(0, 9).ToArray();
const int all = 511, hidden12 = all & ~((1 << 1) | (1 << 2));
Check(WorkspaceGaugeOrder.CanMove(order, all, 1, -1), "visible adjacent neighbor");
Check(WorkspaceGaugeOrder.TryMove(order, all, 1, -1) &&
    order.SequenceEqual(new[] { 1, 0, 2, 3, 4, 5, 6, 7, 8 }), "all-visible one-step move");
order = Enumerable.Range(0, 9).ToArray();
Check(WorkspaceGaugeOrder.CanMove(order, hidden12, 3, -1) &&
    WorkspaceGaugeOrder.TryMove(order, hidden12, 3, -1) &&
    order.SequenceEqual(new[] { 3, 1, 2, 0, 4, 5, 6, 7, 8 }), "one visible left move skips two hidden positions");
Check(WorkspaceGaugeOrder.TryMove(order, hidden12, 3, 1) &&
    order.SequenceEqual(Enumerable.Range(0, 9)), "right move reverses visible order exactly");
int[] stable = (int[])order.Clone();
Check(!WorkspaceGaugeOrder.CanMove(order, hidden12, 1, 1) &&
    !WorkspaceGaugeOrder.TryMove(order, hidden12, 1, 1) &&
    order.SequenceEqual(stable), "hidden instrument cannot reorder");
Check(!WorkspaceGaugeOrder.CanMove(order, hidden12, 0, -1) &&
    !WorkspaceGaugeOrder.TryMove(order, hidden12, 8, 1) &&
    order.SequenceEqual(stable), "visible boundaries leave positions untouched");
Check(!WorkspaceGaugeOrder.CanMove(order, 1 << 3, 3, -1) &&
    !WorkspaceGaugeOrder.TryMove(order, 1 << 3, 3, 1) &&
    order.SequenceEqual(stable), "sole visible instrument cannot move into hidden slots");
Check(!WorkspaceGaugeOrder.TryMove(order, hidden12, 15, 1) &&
    !WorkspaceGaugeOrder.TryMove(order, hidden12, 3, 0) &&
    order.SequenceEqual(stable), "invalid instrument or direction leaves order intact");
Console.WriteLine($"PASS {passed} presentation-only gauge order checks");
