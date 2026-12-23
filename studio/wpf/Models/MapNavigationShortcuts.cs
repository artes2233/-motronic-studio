namespace MotronicStudio.Wpf.Models;

// Presentation-only intent routing. The caller supplies current WPF focus and
// visibility; this policy never performs an editor operation itself.
internal enum MapNavigationKey { Other, SearchSlash, Enter }
internal enum MapNavigationFocus { Other, MapTable, MapCatalog, MapGroup, SearchInput }
internal enum MapNavigationAction { None, FocusSearch, OpenSoleResult }

internal static class MapNavigationShortcuts
{
    internal static MapNavigationAction Decide(bool mapsView, bool searchAvailable, bool unmodified,
        MapNavigationKey key, MapNavigationFocus focus, int resultCount)
    {
        if (!mapsView || !searchAvailable || !unmodified) return MapNavigationAction.None;
        if (key == MapNavigationKey.SearchSlash &&
            focus is MapNavigationFocus.MapTable or MapNavigationFocus.MapCatalog or MapNavigationFocus.MapGroup)
            return MapNavigationAction.FocusSearch;
        if (key == MapNavigationKey.Enter && focus == MapNavigationFocus.SearchInput && resultCount == 1)
            return MapNavigationAction.OpenSoleResult;
        return MapNavigationAction.None;
    }
}
