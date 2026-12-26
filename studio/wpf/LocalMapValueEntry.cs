using System.Windows.Controls;

namespace MotronicStudio.Wpf;

// Editor presentation only. This action never changes map data or applies an edit.
internal static class LocalMapValueEntry
{
    internal static bool TryOpen(Expander panel, TextBox editor, bool canEdit, string text)
    {
        if (!canEdit || !panel.IsEnabled || !editor.IsEnabled) return false;
        panel.IsExpanded = true;
        // Place the existing TextBox in the arranged visual tree before asking
        // WPF to scroll it into view and give it keyboard focus.
        panel.UpdateLayout();
        editor.Text = text;
        editor.BringIntoView();
        editor.Focus();
        editor.SelectAll();
        return true;
    }
}
