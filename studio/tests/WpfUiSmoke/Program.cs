using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Automation.Peers;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Threading;
using System.Xml;
using System.Xml.Linq;
using MotronicStudio.Wpf;

internal static class Program
{
    private static readonly XNamespace P = "http://schemas.microsoft.com/winfx/2006/xaml/presentation";
    private static readonly XNamespace X = "http://schemas.microsoft.com/winfx/2006/xaml";
    private static readonly XNamespace C = "clr-namespace:MotronicStudio.Wpf.Controls";
    private static readonly HashSet<string> Events = new(StringComparer.Ordinal) {
        "Click", "PreviewKeyDown", "PreviewKeyUp", "KeyDown", "SelectionChanged", "TextChanged",
        "ValueChanged", "PreviewMouseLeftButtonDown", "PreviewMouseLeftButtonUp"
    };
    private static readonly HashSet<string> PlotControls = new(StringComparer.Ordinal) {
        "Surface3DControl", "Curve2DControl", "LogViewerControl", "LogIntervalPanel", "EngineTrendControl"
    };

    private static readonly HashSet<string> Visuals = new(StringComparer.Ordinal) {
        "Window", "Grid", "RowDefinition", "ColumnDefinition", "Border", "DockPanel", "StackPanel",
        "Ellipse", "TextBlock", "Button", "ComboBox", "ComboBoxItem", "TextBox", "ListBox", "GridSplitter",
        "ItemsPanelTemplate", "Style", "Setter", "ControlTemplate", "ContentPresenter", "Trigger", "WrapPanel",
        "ScrollViewer", "Separator", "UniformGrid", "DataGrid", "DataGridTextColumn", "Slider", "Color",
        "ResourceDictionary", "SolidColorBrush", "FontFamily", "Rectangle", "MultiDataTrigger", "Condition",
        "Path", "Canvas", "TextBlock", "Run", "Line", "Polygon", "Polyline", "Label", "ToolTip",
        "GradientStop", "LinearGradientBrush", "DropShadowEffect", "PathGeometry", "GeometryGroup", "PathFigure", "LineSegment"
    };

    [STAThread]
    public static int Main()
    {
        string directory = Path.Combine(Path.GetTempPath(), "MotronicWpfUiSmoke-" + Guid.NewGuid().ToString("N"));
        string preferences = Path.Combine(directory, "layout.xml");
        var app = new Application { ShutdownMode = ShutdownMode.OnExplicitShutdown };
        Window? window = null;
        try
        {
            Directory.CreateDirectory(directory);
            app.Resources.MergedDictionaries.Add((ResourceDictionary)LoadPresentation("InstrumentPaper.source.xaml", false));
            window = Open(preferences);
            VerifyDefault(window);
            Resize(window, 1024, 640);
            Resize(window, 1500, 880);
            VerifyFocus(window);
            var mapScroll = Find<ScrollViewer>(window, "CalTableScroll");
            Check(mapScroll.Focusable && mapScroll.IsTabStop && !string.IsNullOrWhiteSpace(AutomationProperties.GetName(mapScroll)), "table has explicit keyboard focus target");
            Check(Find<Border>(window, "LogOptionsPane").Child is ScrollViewer, "logger actions remain scrollable at compact height");
            VerifyEnginePreview(window);
            SelectPreset(window, "Графики");
            Check(Find<FrameworkElement>(window, "CatalogPane").Visibility == Visibility.Collapsed, "plots preset hides catalog");
            Check(Find<FrameworkElement>(window, "ChartPane").Visibility == Visibility.Visible, "plots preset preserves charts");
            Check(Find<FrameworkElement>(window, "LogOptionsPane").Visibility == Visibility.Visible, "plots preset preserves logger actions");
            Check(Find<TextBlock>(window, "LayoutStatus").Text.Contains("Графики"), "plots preset caption");
            InvokeMenu(window, "Масштаб таблицы", "150%");
            CheckScale(window, 1.5);
            InvokeMenu(window, "Высота графиков", "Только 2D");
            CheckChartRows(window, false, true);
            var chartCol = Find<ColumnDefinition>(window, "ChartColumn");
            chartCol.Width = new GridLength(350);
            Find<GridSplitter>(window, "ChartGrip").RaiseEvent(new DragCompletedEventArgs(0, 0, false) { RoutedEvent = Thumb.DragCompletedEvent });
            Check(File.Exists(preferences), "layout file saved");
            Close(window); window = null;
            WorkspaceLayout? layout = null;
            window = Open(preferences, value => layout = value);
            Check(Find<TextBlock>(window, "LayoutStatus").Text.Contains("Графики"), "reopen restores selected preset");
            CheckScale(window, 1.5);
            CheckChartRows(window, false, true);
            Check(Math.Abs(Find<ColumnDefinition>(window, "ChartColumn").Width.Value - 350) < .01, "reopen restores splitter width");
            int tuneClick = 0;
            Find<Button>(window, "TabTuneBtn").Click += (_, _) => tuneClick++;
            InvokeMenu(window, "Крупная карта (Своя)");
            Check(tuneClick == 1, "large map routes navigation through tab click");
            Check(Find<FrameworkElement>(window, "CatalogPane").Visibility == Visibility.Collapsed &&
                  Find<FrameworkElement>(window, "ChartPane").Visibility == Visibility.Collapsed, "large map hides side panels");
            Check(Find<FrameworkElement>(window, "CalTableGrid").IsVisible &&
                  Find<FrameworkElement>(window, "GaugeStrip").IsVisible, "large map retains table and gauges");
            InvokeMenu(window, "Сбросить эту раскладку");
            Check(Find<FrameworkElement>(window, "CatalogPane").Visibility == Visibility.Visible &&
                  Find<FrameworkElement>(window, "ChartPane").Visibility == Visibility.Visible, "reset restores custom default");
            int logClick = 0;
            Find<Button>(window, "TabLogBtn").Click += (_, _) => logClick++;
            InvokeMenu(window, "Логгер (профиль Графики)");
            Check(logClick == 1 && Find<FrameworkElement>(window, "LogOptionsPane").Visibility == Visibility.Visible,
                "quick logger requests navigation while retaining its actions");
            var controller = layout ?? throw new InvalidOperationException("layout controller missing");
            Check(controller.CreateProfile("Проверка удаления"), "create temporary named profile");
            Check(!controller.DeleteProfile(0) && !controller.DeleteProfile(2), "built-in profiles protected");
            Check(controller.DeleteProfile(3) && Find<TextBlock>(window, "LayoutStatus").Text.Contains("Своя"), "delete selected named profile falls back safely");
            Check(XElement.Load(preferences).Elements("named").Count() == 0 && controller.CreateProfile("Проверка удаления"), "delete persists and releases the profile name/slot");
            Close(window); window = null;
            File.WriteAllText(preferences, "<workspaces><bad");
            window = Open(preferences);
            VerifyDefault(window);
            Check(Find<TextBlock>(window, "LayoutStatus").Text.Contains("не прочитан"), "invalid settings fallback is visible");
            Close(window); window = null;
            Console.WriteLine("PASS: ISOLATED_NATIVE_WPF_LAYOUT (not full Studio, no engine or diagnostic provider)");
            return 0;
        }
        catch (Exception e)
        {
            Console.Error.WriteLine("FAIL: " + e.GetType().Name + " " + e.Message);
            return 1;
        }
        finally
        {
            if (window != null) try { Close(window); } catch { }
            app.Shutdown();
            try { Directory.Delete(directory, true); } catch (IOException) { } catch (UnauthorizedAccessException) { }
        }
    }

    private static object LoadPresentation(string file, bool stripMainWindow)
    {
        using var xml = XmlReader.Create(Path.Combine(AppContext.BaseDirectory, file),
            new XmlReaderSettings { DtdProcessing = DtdProcessing.Prohibit, XmlResolver = null, MaxCharactersInDocument = 2_000_000 });
        var doc = XDocument.Load(xml);
        var root = doc.Root ?? throw new InvalidOperationException("missing XAML root");
        if (stripMainWindow)
        {
            Check(root.Name == P + "Window", "base view is a WPF Window");
            root.Attribute(X + "Class")?.Remove();
            foreach (var el in root.DescendantsAndSelf().ToArray())
            {
                foreach (var attr in el.Attributes().Where(a => !a.IsNamespaceDeclaration && a.Name.Namespace == XNamespace.None && Events.Contains(a.Name.LocalName)).ToArray())
                    attr.Remove();
                if (el.Name.Namespace == C)
                {
                    Check(PlotControls.Contains(el.Name.LocalName), "known visual-only control replaced: " + el.Name.LocalName);
                    if (el.Name.LocalName == "LogIntervalPanel")
                    {
                        // The linked chart belongs to the production UI. The isolated layout smoke
                        // neither instantiates that control nor executes its interval code.
                        Check(el.Attribute("Chart")?.Value == "{Binding ElementName=LogViewer}", "known chart-only reference");
                        el.Attribute("Chart")?.Remove();
                    }
                    el.Name = P + "Border";
                }
            }
            foreach (var attr in root.Attributes().Where(a => a.IsNamespaceDeclaration && a.Value == C.NamespaceName).ToArray())
                attr.Remove();
        }
        // Fail closed on unexpected namespace, embedded code, model/control or external dictionary.
        foreach (var el in root.DescendantsAndSelf())
        {
            Check(el.Name.Namespace == P && Visuals.Contains(el.Name.LocalName.Split('.')[0]), "presentation-only element " + el.Name);
            foreach (var a in el.Attributes())
            {
                if (a.IsNamespaceDeclaration)
                {
                    Check(a.Value == P.NamespaceName || a.Value == X.NamespaceName, "known XAML namespace");
                    continue;
                }
                Check(a.Name.Namespace == XNamespace.None || a.Name.Namespace == X, "known attribute namespace");
                Check(a.Name.Namespace != X || a.Name.LocalName is "Name" or "Key", "no executable x: attribute");
                Check(a.Name.LocalName != "Source" && !a.Value.Contains("ObjectDataProvider", StringComparison.Ordinal) && !a.Value.Contains("{x:Static", StringComparison.Ordinal), "no imported source/data provider");
                // Static resource, binding and other known presentation extensions are used by these pinned visual sources.
            }
        }
        using var reader = doc.CreateReader();
        return XamlReader.Load(reader);
    }

    private static Window Open(string preferences, Action<WorkspaceLayout>? onLayout = null)
    {
        var w = (Window)LoadPresentation("MainWindow.source.xaml", true);
        try
        {
            var layout = new WorkspaceLayout(w, preferences); // Exact production layout controller, isolated settings.
            onLayout?.Invoke(layout);
            bool rendered = false, loaded = false;
            w.Loaded += (_, _) => loaded = true;
            w.ContentRendered += (_, _) => rendered = true;
            w.Show();
            PumpUntil(() => loaded && rendered, TimeSpan.FromSeconds(8));
            Check(w.IsLoaded && w.IsVisible && PresentationSource.FromVisual(w) != null, "native window loaded/rendered");
            Check(Find<FrameworkElement>(w, "GaugeStrip").IsVisible, "gauges strip visible");
            Check(Find<TextBlock>(w, "DtcStatusText").Text.Contains("UNAVAILABLE"), "no diagnostic result is fabricated by isolated view");
            return w;
        }
        catch { w.Close(); throw; }
    }

    private static void VerifyEnginePreview(Window owner)
    {
        var preview = (Window)LoadPresentation("EngineWindow.source.xaml", true);
        try
        {
            preview.Owner = owner;
            bool loaded = false, rendered = false;
            preview.Loaded += (_, _) => loaded = true;
            preview.ContentRendered += (_, _) => rendered = true;
            preview.Show();
            PumpUntil(() => loaded && rendered, TimeSpan.FromSeconds(8));
            Check(preview.IsLoaded && PresentationSource.FromVisual(preview) != null, "isolated engine view loaded/rendered");
            Check(Find<TextBlock>(preview, "RpmText").Text == "—", "no synthetic RPM");
            Check(Find<TextBlock>(preview, "CoolantText").Text == "—", "no synthetic coolant");
            Check(!Find<FrameworkElement>(preview, "ModelActionsPanel").IsEnabled, "standalone preview has no model owner");
            Check(Find<FrameworkElement>(preview, "Trend").IsVisible, "placeholder trend area measured");
        }
        finally
        {
            preview.Close();
            owner.Activate();
        }
    }

    private static T Find<T>(Window w, string name) where T : class =>
        w.FindName(name) as T ?? throw new InvalidOperationException("Missing view element " + name);

    private static void VerifyDefault(Window w)
    {
        Check(Find<TextBlock>(w, "LayoutStatus").Text.Contains("Карты"), "default maps profile");
        foreach (string name in new[] { "CatalogPane", "ChartPane", "LogOptionsPane" })
            Check(Find<FrameworkElement>(w, name).Visibility == Visibility.Visible, "default " + name);
        CheckScale(w, 1.0);
        CheckChartRows(w, true, true);
    }

    private static void Resize(Window w, double width, double height)
    {
        w.Width = width; w.Height = height;
        w.UpdateLayout();
        PumpUntil(() => Math.Abs(w.ActualWidth - width) < 2 && Math.Abs(w.ActualHeight - height) < 2, TimeSpan.FromSeconds(3));
        Check(Find<FrameworkElement>(w, "CalTableGrid").IsVisible, "table visible after resize");
        Check(Find<FrameworkElement>(w, "GaugeStrip").ActualWidth > 0, "gauges measured after resize");
    }

    private static void VerifyFocus(Window w)
    {
        var button = Find<Button>(w, "LayoutButton");
        var search = Find<TextBox>(w, "SearchBox");
        Check(button.Focusable && search.Focusable, "layout and search are focusable");
        Check(button.FocusVisualStyle != null && search.FocusVisualStyle != null, "visible focus cue configured");
        var peer = new ButtonAutomationPeer(button);
        Check(!string.IsNullOrWhiteSpace(peer.GetName()) && !string.IsNullOrWhiteSpace(AutomationProperties.GetName(button)),
            "layout control has accessible automation name");
        FocusManager.SetFocusedElement(w, search);
        Check(ReferenceEquals(FocusManager.GetFocusedElement(w), search), "logical focus reaches search");
        w.Activate();
        if (w.IsActive)
        {
            Check(ReferenceEquals(Keyboard.Focus(search), search), "keyboard focus search");
            Check(ReferenceEquals(Keyboard.Focus(button), button), "keyboard focus layout");
        }
        else Console.WriteLine("NOT_RUN: keyboard focus (window not active); logical focus checked");
    }

    private static void SelectPreset(Window w, string header) => InvokeMenu(w, "Выбрать раскладку", header);

    private static void InvokeMenu(Window w, params string[] headers)
    {
        var button = Find<Button>(w, "LayoutButton");
        button.RaiseEvent(new RoutedEventArgs(Button.ClickEvent, button));
        var menu = button.ContextMenu ?? throw new InvalidOperationException("missing menu");
        PumpUntil(() => menu.IsOpen, TimeSpan.FromSeconds(2));
        ItemsControl items = menu;
        MenuItem? selected = null;
        foreach (string header in headers)
        {
            selected = items.Items.OfType<MenuItem>().Single(x => string.Equals(x.Header?.ToString(), header, StringComparison.Ordinal));
            items = selected;
        }
        // Routed Click exercises the actual layout handler, not physical pointer/OS input.
        selected!.RaiseEvent(new RoutedEventArgs(MenuItem.ClickEvent, selected));
        menu.IsOpen = false;
        w.UpdateLayout();
    }

    private static void CheckScale(Window w, double scale)
    {
        Check(Find<FrameworkElement>(w, "CalTableGrid").LayoutTransform is ScaleTransform t &&
              Math.Abs(t.ScaleX - scale) < .001 && Math.Abs(t.ScaleY - scale) < .001, "table zoom " + scale);
    }

    private static void CheckChartRows(Window w, bool topVisible, bool bottomVisible)
    {
        var chart = Find<Grid>(w, "ChartPane");
        foreach (var e in chart.Children.OfType<FrameworkElement>())
            Check(e.Visibility == ((Grid.GetRow(e) == 0 ? topVisible : bottomVisible) ? Visibility.Visible : Visibility.Collapsed),
                "chart row " + Grid.GetRow(e) + " visibility");
    }

    private static void Close(Window w)
    {
        bool closed = false;
        w.Closed += (_, _) => closed = true;
        w.Close();
        PumpUntil(() => closed && !w.IsVisible, TimeSpan.FromSeconds(2));
    }

    private static void PumpUntil(Func<bool> ready, TimeSpan timeout)
    {
        if (ready()) return;
        var frame = new DispatcherFrame();
        var timer = new DispatcherTimer(DispatcherPriority.Background) { Interval = TimeSpan.FromMilliseconds(25) };
        var watch = Stopwatch.StartNew();
        timer.Tick += (_, _) => { if (ready() || watch.Elapsed >= timeout) frame.Continue = false; };
        timer.Start();
        try { Dispatcher.PushFrame(frame); }
        finally { timer.Stop(); }
        if (!ready()) throw new TimeoutException("WPF readiness timeout.");
    }

    private static void Check(bool ok, string label)
    {
        if (!ok) throw new InvalidOperationException(label);
        // Avoid thousands of scanner logs: the final PASS identifies the complete run.
    }
}
