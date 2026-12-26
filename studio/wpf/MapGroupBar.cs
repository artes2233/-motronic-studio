using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
namespace MotronicStudio.Wpf;

internal sealed class MapGroupBar<T> where T : class
{
    private sealed record Tab(string? Key, string Title);
    private readonly MapGroupIndex<T> state = new();
    private readonly ListBox tabs;
    private readonly ComboBox picker;
    private readonly TextBlock note;
    private readonly Action<T> activate;
    private T? active;
    private bool updating;

    internal MapGroupBar(ListBox tabs, ComboBox picker, TextBlock note, Action<T> activate)
    {
        this.tabs = tabs; this.picker = picker; this.note = note; this.activate = activate;
        tabs.DisplayMemberPath = "Title"; picker.DisplayMemberPath = "Title"; TextSearch.SetTextPath(picker, "Title");
        tabs.SelectionChanged += (_, _) => {
            if (updating || tabs.SelectedItem is not Tab t) return;
            state.PickGroup(t.Key);
            var pick = state.FindChoice(active) ?? state.Choices.FirstOrDefault();
            Sync(false, pick?.Item);
            if (pick != null && !ReferenceEquals(pick.Item, active)) activate(pick.Item);
        };
        picker.SelectionChanged += (_, _) => {
            if (!updating && picker.SelectedItem is MapChoice<T> pick && !ReferenceEquals(pick.Item, active))
                activate(pick.Item);
        };
    }

    internal void Refresh(bool hasXdf, IEnumerable<MapChoice<T>> matches, T? current)
    {
        active = current;
        // The side catalogue already applies its text search; this bar consumes exactly its surviving entries.
        state.Replace(hasXdf ? matches : Array.Empty<MapChoice<T>>());
        state.Follow(current);
        bool any = state.Rows.Count != 0;
        tabs.Visibility = any ? Visibility.Visible : Visibility.Collapsed;
        picker.IsEnabled = any;
        note.Text = hasXdf ? "Поиск: карт не найдено" : "Группы появятся после загрузки XDF";
        note.Visibility = any ? Visibility.Collapsed : Visibility.Visible;
        Sync(true, current);
    }
    internal void Highlight(T? current)
    {
        active = current; state.Follow(current); Sync(false, current);
    }
    private void Sync(bool replaceTabs, T? current)
    {
        updating = true;
        try
        {
            if (replaceTabs)
            {
                var wanted = new[] { new Tab(null, "Все группы") }.Concat(state.Groups.Select(
                    g => new Tab(g, string.IsNullOrWhiteSpace(g) ? "(без группы)" : g))).ToArray();
                if (!tabs.Items.OfType<Tab>().SequenceEqual(wanted)) tabs.ItemsSource = wanted;
            }
            tabs.SelectedItem = tabs.Items.OfType<Tab>().FirstOrDefault(x => MapGroupIndex<T>.Names.Equals(x.Key, state.Group));
            var choices = state.Choices.ToArray();
            // Ordinary table repaints also refresh the catalogue. Preserve actual containers and keyboard focus.
            if (picker.Items.Count != choices.Length || !picker.Items.OfType<MapChoice<T>>().Zip(choices, MapGroupIndex<T>.SameRow).All(same => same))
                picker.ItemsSource = choices;
            picker.SelectedItem = picker.Items.OfType<MapChoice<T>>().FirstOrDefault(v => ReferenceEquals(v.Item, current));
            if (tabs.SelectedItem != null) tabs.ScrollIntoView(tabs.SelectedItem);
        }
        finally { updating = false; }
    }
}
