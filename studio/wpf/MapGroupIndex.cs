using System;
using System.Collections.Generic;
using System.Linq;
namespace MotronicStudio.Wpf;

// Only catalog names, groups and item references. No coordinates, values or data-source access.
internal sealed record MapChoice<T>(T Item, string Title, string Group) where T : class;
internal sealed class MapGroupIndex<T> where T : class
{
    internal IReadOnlyList<MapChoice<T>> Rows { get; private set; } = Array.Empty<MapChoice<T>>();
    internal string? Group { get; private set; } // null means all groups; "" is an ungrouped source entry.
    internal static readonly StringComparer Names = StringComparer.OrdinalIgnoreCase;
    internal string[] Groups => Rows.Select(x => x.Group).Distinct(Names).ToArray();
    internal IEnumerable<MapChoice<T>> Choices => Rows.Where(x => Group == null || Names.Equals(x.Group, Group));
    internal void Replace(IEnumerable<MapChoice<T>> rows)
    {
        Rows = rows.ToArray();
        if (Group != null && !Rows.Any(x => Names.Equals(x.Group, Group))) Group = null;
    }
    internal void PickGroup(string? key)
    {
        if (key == null || Rows.Any(x => Names.Equals(x.Group, key))) Group = key;
    }
    internal void Follow(T? item)
    {
        var x = Rows.FirstOrDefault(v => ReferenceEquals(v.Item, item));
        if (x != null && Group != null && !Names.Equals(x.Group, Group)) Group = x.Group;
    }
    internal static bool SameRow(MapChoice<T> a, MapChoice<T> b) => ReferenceEquals(a.Item, b.Item) && a.Title == b.Title && a.Group == b.Group;
    internal MapChoice<T>? FindChoice(T? item) => Choices.FirstOrDefault(v => ReferenceEquals(v.Item, item));
}
