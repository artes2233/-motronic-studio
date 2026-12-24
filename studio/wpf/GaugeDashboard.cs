using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Data;
using System.Windows.Input;

namespace MotronicStudio.Wpf;

// View of the existing strip only. No provider, sample clock, engine or history.
// The collapsed state of main-window cards is a personal layout choice; the
// dashboard intentionally includes every card, with the exact existing text.
internal sealed class GaugeDashboard
{
    private readonly Window owner;
    private readonly string[] labels;
    private readonly TextBlock[] sources;
    private readonly TextBlock target, evidence;
    private bool ownerClosed;
    internal GaugeDashboardWindow? Current { get; private set; }

    internal GaugeDashboard(Window owner, Button opener, IReadOnlyList<string> labels,
        IReadOnlyList<TextBlock> sources, TextBlock target, TextBlock evidence)
    {
        if (labels.Count != 9 || sources.Count != labels.Count)
            throw new ArgumentException("Dashboard requires nine existing gauge readouts.");
        this.owner = owner;
        this.labels = labels.ToArray();
        this.sources = sources.ToArray();
        this.target = target;
        this.evidence = evidence;
        opener.Click += (_, _) => Open();
        owner.Closed += (_, _) =>
        {
            ownerClosed = true;
            if (Current is not GaugeDashboardWindow child) return;
            try { child.Close(); }
            catch (InvalidOperationException) { Current = null; } // WPF may already be closing the owned window.
        };
    }

    private void Open()
    {
        if (ownerClosed) return;
        if (Current is GaugeDashboardWindow existing)
        {
            if (existing.WindowState == WindowState.Minimized) existing.WindowState = WindowState.Maximized;
            if (existing.IsVisible) existing.Activate();
            return;
        }

        var child = new GaugeDashboardWindow(labels, sources, target, evidence);
        Current = child;
        child.Closed += (_, _) =>
        {
            if (ReferenceEquals(Current, child)) Current = null;
        };
        // The isolated layout harness opens the same logical window unshown.
        // A normal visible owner gets a native, non-modal owned window.
        if (owner.IsVisible)
        {
            child.Owner = owner;
            child.WindowStartupLocation = WindowStartupLocation.CenterOwner;
            child.Show();
        }
    }
}

internal sealed class GaugeDashboardWindow : Window
{
    internal IReadOnlyList<TextBlock> Readouts { get; }
    internal TextBlock TargetReadout { get; }
    internal TextBlock EvidenceReadout { get; }
    internal Button CloseButton { get; }

    private static void BindText(TextBlock destination, TextBlock source)
    {
        // One-way DP binding also follows unavailable/held states, and never
        // retains a value after the original presentation has cleared it.
        destination.SetBinding(TextBlock.TextProperty, new Binding(nameof(TextBlock.Text))
        {
            Source = source, Mode = BindingMode.OneWay
        });
        destination.SetBinding(TextBlock.ForegroundProperty, new Binding(nameof(TextBlock.Foreground))
        {
            Source = source, Mode = BindingMode.OneWay
        });
        destination.SetBinding(FrameworkElement.ToolTipProperty, new Binding(nameof(FrameworkElement.ToolTip))
        {
            Source = source, Mode = BindingMode.OneWay
        });
    }

    internal GaugeDashboardWindow(IReadOnlyList<string> labels, IReadOnlyList<TextBlock> values,
        TextBlock target, TextBlock evidence)
    {
        Title = "Motronic Studio · Приборы текущего источника";
        Width = 1080; Height = 700; MinWidth = 560; MinHeight = 420;
        WindowState = WindowState.Maximized;
        WindowStartupLocation = WindowStartupLocation.CenterScreen;
        ShowInTaskbar = false;
        SetResourceReference(BackgroundProperty, "BgBrush");
        SetResourceReference(ForegroundProperty, "TextBrush");
        // Padding belongs inside the root visual: an outer Margin reduces
        // ActualWidth/Height but leaves a content offset in offscreen renders.
        // The on-screen inset is unchanged, and the full viewport now has a background.
        var root = new Border { Padding = new Thickness(14) };
        root.SetResourceReference(Border.BackgroundProperty, "BgBrush");
        var body = new DockPanel { LastChildFill = true };
        root.Child = body;
        var header = new DockPanel { LastChildFill = true, Margin = new Thickness(0, 0, 0, 10) };
        DockPanel.SetDock(header, Dock.Top);
        CloseButton = new Button { Content = "Закрыть (Esc)", Padding = new Thickness(10, 6, 10, 6),
            VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(12,0,0,0) };
        AutomationProperties.SetName(CloseButton, "Закрыть приборную панель");
        CloseButton.SetResourceReference(StyleProperty, "DarkBtn");
        DockPanel.SetDock(CloseButton, Dock.Right);
        header.Children.Add(CloseButton);
        var status = new StackPanel();
        status.Children.Add(new TextBlock { Text = "ПАНЕЛЬ ПРИБОРОВ", FontSize = 18, FontWeight = FontWeights.SemiBold });
        TargetReadout = new TextBlock { FontSize = 13, TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0,4,0,0) };
        EvidenceReadout = new TextBlock { FontSize = 17, FontWeight = FontWeights.SemiBold, TextWrapping = TextWrapping.Wrap };
        BindText(TargetReadout, target);
        BindText(EvidenceReadout, evidence);
        status.Children.Add(TargetReadout);
        status.Children.Add(EvidenceReadout);
        var detail = new TextBlock
        {
            Text = "Те же девять показаний из основной панели. Цель и доступность показаний указаны отдельно.",
            TextWrapping = TextWrapping.Wrap, FontSize = 11.5
        };
        detail.SetResourceReference(TextBlock.ForegroundProperty, "MutedBrush");
        status.Children.Add(detail);
        header.Children.Add(status);
        body.Children.Add(header);
        var grid = new UniformGrid { Rows = 3, Columns = 3 };
        var readouts = new List<TextBlock>(labels.Count);
        for (int i = 0; i < labels.Count; i++)
        {
            var card = new Border { Margin = new Thickness(4), Padding = new Thickness(12), CornerRadius = new CornerRadius(6),
                BorderThickness = new Thickness(1) };
            card.SetResourceReference(Border.BackgroundProperty, "PanelBrush");
            card.SetResourceReference(Border.BorderBrushProperty, "BorderBrush");
            var layout = new Grid();
            layout.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
            layout.RowDefinitions.Add(new RowDefinition { Height = new GridLength(1, GridUnitType.Star) });
            var label = new TextBlock { Text = labels[i], FontSize = 13, FontWeight = FontWeights.SemiBold,
                TextWrapping = TextWrapping.Wrap };
            label.SetResourceReference(TextBlock.ForegroundProperty, "MutedBrush");
            layout.Children.Add(label);
            var value = new TextBlock { FontSize = 56, FontWeight = FontWeights.Bold, HorizontalAlignment = HorizontalAlignment.Center,
                VerticalAlignment = VerticalAlignment.Center };
            value.SetResourceReference(TextBlock.FontFamilyProperty, "NumericFace");
            AutomationProperties.SetName(value, labels[i] + " — текущее показание основной панели");
            BindText(value, values[i]);
            readouts.Add(value);
            var fit = new Viewbox { Stretch = System.Windows.Media.Stretch.Uniform,
                StretchDirection = StretchDirection.DownOnly, Child = value, Margin = new Thickness(0, 6, 0, 0) };
            Grid.SetRow(fit, 1);
            layout.Children.Add(fit);
            card.Child = layout;
            grid.Children.Add(card);
        }
        Readouts = readouts;
        body.Children.Add(grid);
        Content = root;
        CloseButton.Click += (_, _) => Close();
        PreviewKeyDown += (_, e) =>
        {
            if (e.Key == Key.Escape) { e.Handled = true; Close(); }
        };
        Closed += (_, _) =>
        {
            // Dispose all view bindings, especially references to the owner.
            foreach (var block in Readouts.Append(TargetReadout).Append(EvidenceReadout))
                BindingOperations.ClearAllBindings(block);
        };
    }
}
