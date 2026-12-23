using System;
using System.Globalization;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Media;
using System.Xml;
using System.Xml.Linq;

namespace MotronicStudio.Wpf;

// WPF presentation state only. No project, calibration or session values are stored.
internal sealed class WorkspaceLayout
{
    internal static readonly string[] Profiles = { "Карты", "Графики", "Своя" };
    private static readonly string[] Labels = { "Каталог карт", "3D и 2D", "Параметры логгера" };
    private static readonly string[] TabNames = { "TabTuneBtn", "TabLogBtn", "TabDiagBtn", "TabDiffBtn" };
    private static readonly int[] Min = { 160, 180, 205 }, Max = { 320, 420, 540 };
    private static readonly double[] ZoomLevels = { .75, .90, 1.0, 1.25, 1.50, 1.75 };
    private static readonly double[] ChartRatios = { 0, .30, .50, .575, .70, 1.0 };
    private static readonly string[] ChartRatioLabels = {
        "Только 2D", "3D 30% / 2D 70%", "3D 50% / 2D 50%",
        "Исходное соотношение", "3D 70% / 2D 30%", "Только 3D"
    };
    private sealed class Layout
    {
        internal bool[] Show = { true, true, true };
        internal double[] Width = { 260, 380, 320 };
        internal double TableZoom = 1.0;
        internal double ChartRatio = .575;
        internal int LastTab;
        internal bool MapSidesSwapped, LogOptionsLeft;
        internal Layout Copy() => new Layout
        {
            Show = (bool[])Show.Clone(), Width = (double[])Width.Clone(),
            TableZoom = TableZoom, ChartRatio = ChartRatio, LastTab = LastTab,
            MapSidesSwapped = MapSidesSwapped, LogOptionsLeft = LogOptionsLeft
        };
        internal static Layout Default(int i) => i == 1 ? new Layout { Show = new[] { false, true, true }, Width = new[] { 220d, 410d, 320d } } : new Layout();
    }
    private const int MaxNamedProfiles = 12;
    private readonly List<Layout> pages = new() { Layout.Default(0), Layout.Default(1), Layout.Default(2) };
    private readonly List<string> names = new(Profiles);
    private readonly Window window;
    private bool autoHidden, preserveUnreadable, saveFailed;
    private readonly FrameworkElement[] panels;
    // These are physical slots in the original XAML; persisted widths belong to modules, not slots.
    private readonly ColumnDefinition[] widths, margins;
    private readonly ColumnDefinition logPlotColumn;
    private readonly FrameworkElement logPlot;
    private readonly GridSplitter[] grips;
    private readonly string path;
    private readonly Button button;
    private readonly Button[] navButtons;
    private readonly TextBlock status;
    private readonly MenuItem[] checks = new MenuItem[3];
    private readonly List<MenuItem> presets = new();
    private readonly MenuItem profileMenu = new() { Header = "Выбрать раскладку" };
    private readonly MenuItem renameProfileMenu = new() { Header = "Переименовать свою раскладку" };
    private readonly MenuItem deleteProfileMenu = new() { Header = "Удалить свою раскладку…" };
    private readonly ContextMenu menu = new();
    private readonly ScaleTransform tableScale = new(1, 1);
    private readonly Grid chartPane, mapHost;
    private readonly int chartDockIndex;
    private readonly FrameworkElement chartTop, chartBottom;
    private readonly MenuItem floatChart = new() { Header = "Открыть графики в отдельном окне", IsCheckable = true };
    private Window? detachedChart;
    private Size detachedChartSize = new(680, 620);
    private bool ownerClosed, chartWindowFailed;
    internal Window? FloatingChartWindow => detachedChart;
    private readonly MenuItem[] zoomItems = new MenuItem[ZoomLevels.Length];
    private readonly MenuItem[] chartItems = new MenuItem[ChartRatios.Length];
    private readonly MenuItem[] mapPlacementItems = new MenuItem[2], logPlacementItems = new MenuItem[2];
    private bool applying, restoringNavigation;
    private int current;

    internal static void Attach(Window w)
    {
        var path = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "MotronicStudio", "Wpf", "workspace-layout-v1.xml");
        _ = new WorkspaceLayout(w, path);
    }

    internal WorkspaceLayout(Window w, string path)
    {
        this.path = path;
        window = w;
        // Optional companion theme. The layout patch remains compatible with the pinned branch's resources.
        if (w.TryFindResource("NavButtonStyle") is Style)
            foreach (string n in TabNames)
                if (w.FindName(n) is Button nav) nav.SetResourceReference(FrameworkElement.StyleProperty, "NavButtonStyle");
        if (w.TryFindResource("TitleBandBrush") is System.Windows.Media.Brush && w.FindName("LayoutTitleBand") is Border bar)
            bar.SetResourceReference(Border.BackgroundProperty, "TitleBandBrush");
        T Find<T>(string n) where T : class => w.FindName(n) as T ?? throw new InvalidOperationException(n);
        panels = new[] { Find<FrameworkElement>("CatalogPane"), Find<FrameworkElement>("ChartPane"), Find<FrameworkElement>("LogOptionsPane") };
        widths = new[] { Find<ColumnDefinition>("CatalogColumn"), Find<ColumnDefinition>("ChartColumn"), Find<ColumnDefinition>("LogPanelColumn") };
        margins = new[] { Find<ColumnDefinition>("CatalogGripColumn"), Find<ColumnDefinition>("ChartGripColumn"), Find<ColumnDefinition>("LogGripColumn") };
        grips = new[] { Find<GridSplitter>("CatalogGrip"), Find<GridSplitter>("ChartGrip"), Find<GridSplitter>("LogGrip") };
        logPlotColumn = Find<ColumnDefinition>("LogContentColumn");
        logPlot = Find<FrameworkElement>("LogChartPane");
        button = Find<Button>("LayoutButton"); status = Find<TextBlock>("LayoutStatus");
        navButtons = TabNames.Select(n => Find<Button>(n)).ToArray();
        for (int j = 0; j < navButtons.Length; j++)
        {
            int i = j;
            navButtons[i].Click += (_, _) => RememberNavigation(i);
        }
        // Scale the scrollable table only: no change to gauge strip, toolbars or plot controls.
        Find<FrameworkElement>("CalTableGrid").LayoutTransform = tableScale;
        chartPane = Find<Grid>("ChartPane");
        mapHost = Find<Grid>("ViewTune");
        chartDockIndex = mapHost.Children.IndexOf(chartPane);
        if (chartDockIndex < 0) throw new InvalidOperationException("ChartPane must be an existing map dock child.");
        if (chartPane.RowDefinitions.Count != 2)
            throw new InvalidOperationException("ChartPane must contain two graph rows.");
        chartTop = chartPane.Children.OfType<FrameworkElement>().Single(e => Grid.GetRow(e) == 0);
        chartBottom = chartPane.Children.OfType<FrameworkElement>().Single(e => Grid.GetRow(e) == 1);
        menu.Items.Add(profileMenu);
        var createProfileMenu = new MenuItem { Header = "Сохранить как новую…" };
        createProfileMenu.Click += (_, _) =>
        {
            if (pages.Count >= Profiles.Length + MaxNamedProfiles)
            {
                MessageBox.Show(window, "Достигнут лимит сохранённых раскладок.", "Раскладки");
                return;
            }
            string? name = AskName("Новая раскладка", "");
            if (name != null && !CreateProfile(name))
                MessageBox.Show(window, "Введите уникальное имя (1–38 символов).", "Раскладки");
        };
        renameProfileMenu.Click += (_, _) =>
        {
            if (current < Profiles.Length) return;
            string? name = AskName("Переименовать раскладку", names[current]);
            if (name != null && !RenameProfile(name))
                MessageBox.Show(window, "Введите уникальное имя (1–38 символов).", "Раскладки");
        };
        deleteProfileMenu.Click += (_, _) =>
        {
            if (current < Profiles.Length) return;
            if (MessageBox.Show(window, $"Удалить раскладку «{names[current]}»? Встроенные раскладки не изменятся.",
                    "Раскладки", MessageBoxButton.YesNo, MessageBoxImage.Question, MessageBoxResult.No) == MessageBoxResult.Yes)
                DeleteProfile(current);
        };
        menu.Items.Add(createProfileMenu);
        menu.Items.Add(renameProfileMenu);
        menu.Items.Add(deleteProfileMenu);
        menu.Items.Add(new Separator());
        for (int j = 0; j < panels.Length; j++)
        {
            int i = j;
            checks[i] = new MenuItem { Header = Labels[i], IsCheckable = true, StaysOpenOnClick = true };
            checks[i].Click += (_, _) => { pages[current].Show[i] = checks[i].IsChecked; Apply(); Save(); };
            menu.Items.Add(checks[i]);
            grips[i].DragCompleted += (_, _) => CommitSize(i);
            grips[i].KeyUp += (_, e) => { if (e.Key == Key.Left || e.Key == Key.Right) CommitSize(i); };
            grips[i].LostKeyboardFocus += (_, _) => CommitSize(i);
        }
        menu.Items.Add(new Separator());
        var compactMap = new MenuItem { Header = "Карта (профиль Карты)" };
        compactMap.Click += (_, _) => SelectProfile(0, 0);
        menu.Items.Add(compactMap);
        var logger = new MenuItem { Header = "Логгер (профиль Графики)" };
        logger.Click += (_, _) => SelectProfile(1, 1);
        menu.Items.Add(logger);
        var bigMap = new MenuItem { Header = "Крупная карта (Своя)" };
        bigMap.Click += (_, _) =>
        {
            current = 2;
            pages[current].Show[0] = pages[current].Show[1] = false;
            pages[current].LastTab = 0;
            Apply(); RestoreNavigation(); Save();
        };
        menu.Items.Add(bigMap);
        var zoom = new MenuItem { Header = "Масштаб таблицы" };
        for (int j = 0; j < ZoomLevels.Length; j++)
        {
            int i = j;
            zoomItems[i] = new MenuItem { Header = $"{ZoomLevels[i] * 100:0}%", IsCheckable = true };
            zoomItems[i].Click += (_, _) => { pages[current].TableZoom = ZoomLevels[i]; Apply(); Save(); };
            zoom.Items.Add(zoomItems[i]);
        }
        menu.Items.Add(zoom);
        var split = new MenuItem { Header = "Высота графиков" };
        for (int j = 0; j < ChartRatios.Length; j++)
        {
            int i = j;
            chartItems[i] = new MenuItem { Header = ChartRatioLabels[i], IsCheckable = true };
            chartItems[i].Click += (_, _) => { pages[current].ChartRatio = ChartRatios[i]; Apply(); Save(); };
            split.Items.Add(chartItems[i]);
        }
        menu.Items.Add(split);
        var placement = new MenuItem { Header = "Расположение модулей" };
        MenuItem PlacementChoice(string label, Action select)
        {
            var item = new MenuItem { Header = label, IsCheckable = true, StaysOpenOnClick = true };
            item.Click += (_, _) => select();
            placement.Items.Add(item);
            return item;
        }
        mapPlacementItems[0] = PlacementChoice("Каталог слева / графики справа", () => SetPlacement(mapSwapped: false));
        mapPlacementItems[1] = PlacementChoice("Графики слева / каталог справа", () => SetPlacement(mapSwapped: true));
        placement.Items.Add(new Separator());
        logPlacementItems[0] = PlacementChoice("Параметры логгера справа", () => SetPlacement(logLeft: false));
        logPlacementItems[1] = PlacementChoice("Параметры логгера слева", () => SetPlacement(logLeft: true));
        menu.Items.Add(placement);
        floatChart.ToolTip = "Перенести существующие 2D и 3D графики в обычное отдельное окно без второй сессии. Закрытие возвращает их на место.";
        floatChart.Click += (_, _) =>
        {
            if (detachedChart is Window popup) popup.Close();
            else OpenChartWindow();
        };
        menu.Items.Add(floatChart);
        menu.Items.Add(new Separator());
        var reset = new MenuItem { Header = "Сбросить эту раскладку" };
        reset.Click += (_, _) =>
        {
            int tab = pages[current].LastTab;
            pages[current] = Layout.Default(current);
            pages[current].LastTab = tab;
            Apply(); Save();
        };
        menu.Items.Add(reset);
        button.ContextMenu = menu;
        button.Click += (_, _) => { menu.PlacementTarget = button; menu.Placement = PlacementMode.Top; menu.IsOpen = true; };
        bool loaded = Load();
        preserveUnreadable = !loaded;
        RebuildProfileMenu();
        Apply();
        window.SizeChanged += (_, e) => AdaptForWidth(e.NewSize.Width);
        // Closing can be canceled by the main application's unsaved-draft prompt. Only actual closure ends this owner.
        window.Closed += (_, _) =>
        {
            ownerClosed = true;
            if (detachedChart is Window popup)
            {
                try { popup.Close(); }
                catch (InvalidOperationException)
                {
                    // An owned child may already be closing as part of owner shutdown.
                    if (popup.Content is DockPanel body) ReturnChartWindow(popup, body);
                }
            }
        };
        // Restore only after MainWindow initialization; its normal tab Click handlers remain authoritative.
        if (window.IsLoaded) RestoreNavigation();
        else
        {
            void OnLoaded(object sender, RoutedEventArgs e)
            {
                window.Loaded -= OnLoaded;
                RestoreNavigation();
            }
            window.Loaded += OnLoaded;
        }
    }

    private void RebuildProfileMenu()
    {
        profileMenu.Items.Clear();
        presets.Clear();
        for (int j = 0; j < names.Count; j++)
        {
            int i = j;
            var item = new MenuItem { Header = names[i], IsCheckable = true };
            item.Click += (_, _) => SelectProfile(i);
            presets.Add(item);
            profileMenu.Items.Add(item);
        }
    }

    private void SelectProfile(int i, int? tab = null)
    {
        current = i;
        // The built-in logger profile must expose recording and export controls.
        // This also repairs the old saved preset that hid its own action pane.
        if (i == 1) pages[i].Show[2] = true;
        if (tab is int explicitTab) pages[i].LastTab = explicitTab;
        Apply();
        RestoreNavigation();
        Save();
    }

    private void RememberNavigation(int tab)
    {
        if (restoringNavigation || pages[current].LastTab == tab) return;
        pages[current].LastTab = tab;
        Save();
    }

    // Layout-only smoke can exercise the same route without displaying a native window.
    internal void RestoreNavigation()
    {
        if (restoringNavigation) return;
        restoringNavigation = true;
        try
        {
            var nav = navButtons[pages[current].LastTab];
            nav.RaiseEvent(new RoutedEventArgs(Button.ClickEvent, nav));
        }
        finally { restoringNavigation = false; }
    }

    private static bool ValidName(string name)
    {
        if (name.Length is < 1 or > 38 || name.Any(char.IsControl) || name != name.Trim()) return false;
        try { XmlConvert.VerifyXmlChars(name); return true; }
        catch (XmlException) { return false; }
    }

    private bool NameTaken(string name, int except = -1) =>
        names.Where((_, i) => i != except).Any(x => StringComparer.OrdinalIgnoreCase.Equals(x, name));

    // Also exercised through the isolated real WPF layout tests.
    internal bool CreateProfile(string name)
    {
        name = name.Trim();
        if (pages.Count >= Profiles.Length + MaxNamedProfiles || !ValidName(name) || NameTaken(name)) return false;
        pages.Add(pages[current].Copy());
        names.Add(name);
        current = pages.Count - 1;
        RebuildProfileMenu();
        Apply(); Save();
        return true;
    }

    internal bool RenameProfile(string name)
    {
        name = name.Trim();
        if (current < Profiles.Length || !ValidName(name) || NameTaken(name, current)) return false;
        names[current] = name;
        RebuildProfileMenu();
        Apply(); Save();
        return true;
    }

    internal bool DeleteProfile(int index)
    {
        if (index < Profiles.Length || index >= pages.Count) return false;
        bool wasCurrent = current == index;
        pages.RemoveAt(index);
        names.RemoveAt(index);
        current = wasCurrent ? 2 : current > index ? current - 1 : current;
        RebuildProfileMenu();
        Apply();
        if (wasCurrent) RestoreNavigation();
        Save();
        return true;
    }

    private string? AskName(string title, string initial)
    {
        var input = new TextBox { Text = initial, MaxLength = 38, Margin = new Thickness(0, 8, 0, 12), MinWidth = 230 };
        var dialog = new Window
        {
            Title = title, SizeToContent = SizeToContent.WidthAndHeight, ResizeMode = ResizeMode.NoResize,
            ShowInTaskbar = false, WindowStartupLocation = WindowStartupLocation.CenterScreen
        };
        if (window.IsVisible)
        {
            dialog.Owner = window;
            dialog.WindowStartupLocation = WindowStartupLocation.CenterOwner;
        }
        var body = new StackPanel { Margin = new Thickness(16) };
        body.Children.Add(new TextBlock { Text = "Название раскладки" });
        body.Children.Add(input);
        var actions = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right };
        var ok = new Button { Content = "Сохранить", IsDefault = true, Padding = new Thickness(12, 6, 12, 6) };
        var cancel = new Button { Content = "Отмена", IsCancel = true, Padding = new Thickness(12, 6, 12, 6), Margin = new Thickness(8, 0, 0, 0) };
        ok.Click += (_, _) => dialog.DialogResult = true;
        actions.Children.Add(ok);
        actions.Children.Add(cancel);
        body.Children.Add(actions);
        dialog.Content = body;
        dialog.Loaded += (_, _) => { input.Focus(); input.SelectAll(); };
        return dialog.ShowDialog() == true ? input.Text : null;
    }

    private void OpenChartWindow()
    {
        if (detachedChart != null || ownerClosed || !pages[current].Show[1]) return;
        // This is presentation reparenting. The original graph pair and its existing subscriptions stay intact.
        var popup = new Window
        {
            Title = "Motronic Studio · Графики текущей карты", Width = detachedChartSize.Width, Height = detachedChartSize.Height,
            MinWidth = 320, MinHeight = 260, ShowInTaskbar = false,
            WindowStartupLocation = window.IsVisible ? WindowStartupLocation.CenterOwner : WindowStartupLocation.CenterScreen,
            Background = window.Background, Foreground = window.Foreground, FontFamily = window.FontFamily
        };
        var body = new DockPanel { LastChildFill = true };
        var toolbar = new DockPanel { LastChildFill = true, Margin = new Thickness(8, 5, 8, 5) };
        DockPanel.SetDock(toolbar, Dock.Top);
        var redock = new Button { Content = "Вернуть в Studio", Margin = new Thickness(8, 0, 0, 0), Padding = new Thickness(8, 4, 8, 4) };
        redock.SetResourceReference(FrameworkElement.StyleProperty, "DarkBtn");
        System.Windows.Automation.AutomationProperties.SetName(redock, "Вернуть графики в рабочую область");
        DockPanel.SetDock(redock, Dock.Right);
        toolbar.Children.Add(redock);
        toolbar.Children.Add(new TextBlock { Text = "Графики текущей карты", VerticalAlignment = VerticalAlignment.Center, TextTrimming = TextTrimming.CharacterEllipsis });
        body.Children.Add(toolbar);
        popup.Content = body;
        redock.Click += (_, _) => popup.Close();
        popup.Closed += (_, _) => ReturnChartWindow(popup, body);
        detachedChart = popup;
        try
        {
            // Only an actually shown owner creates an owned visible window. The isolated layout smoke exercises the same menu unshown.
            if (window.IsVisible) popup.Owner = window;
            if (chartPane.IsMouseCaptureWithin) Mouse.Capture(null);
            mapHost.Children.Remove(chartPane);
            body.Children.Add(chartPane);
            chartWindowFailed = false;
            Apply();
            if (window.IsVisible) popup.Show(); // Non-modal; the main working table remains usable.
        }
        catch (Exception ex) when (ex is InvalidOperationException or System.ComponentModel.Win32Exception)
        {
            chartWindowFailed = true;
            ReturnChartWindow(popup, body);
            try { popup.Close(); } catch (InvalidOperationException) { }
        }
    }

    private void ReturnChartWindow(Window popup, DockPanel body)
    {
        if (!ReferenceEquals(popup, detachedChart)) return;
        detachedChart = null; // Clear before reparenting, so callbacks cannot try to close this window again.
        if (double.IsFinite(popup.Width) && double.IsFinite(popup.Height))
            detachedChartSize = new Size(Math.Clamp(popup.Width, 320, 4096), Math.Clamp(popup.Height, 260, 4096));
        if (chartPane.IsMouseCaptureWithin) Mouse.Capture(null);
        body.Children.Remove(chartPane); // Remove both logical and visual parent before adding the same element back.
        if (!ownerClosed && !mapHost.Children.Contains(chartPane))
            mapHost.Children.Insert(Math.Min(chartDockIndex, mapHost.Children.Count), chartPane);
        if (!ownerClosed && !applying) Apply(); // No preference rewrite on detachment or return.
    }

    private void SetPlacement(bool? mapSwapped = null, bool? logLeft = null)
    {
        Layout p = pages[current];
        bool map = mapSwapped ?? p.MapSidesSwapped, log = logLeft ?? p.LogOptionsLeft;
        bool changed = map != p.MapSidesSwapped || log != p.LogOptionsLeft;
        p.MapSidesSwapped = map;
        p.LogOptionsLeft = log;
        Apply(); // Keep choices mutually exclusive even when the checked item is clicked again.
        if (changed) Save();
    }

    // Module identity stays the same when the containing Grid changes physical slots.
    private int MapSlot(int module) => pages[current].MapSidesSwapped ? 1 - module : module;
    private ColumnDefinition WidthFor(int module) => module < 2 ? widths[MapSlot(module)] :
        pages[current].LogOptionsLeft ? logPlotColumn : widths[2];
    private ColumnDefinition GripFor(int module) => margins[module < 2 ? MapSlot(module) : 2];

    private void ApplyPlacement()
    {
        bool swapped = pages[current].MapSidesSwapped, logLeft = pages[current].LogOptionsLeft;
        for (int i = 0; i < 2; i++)
        {
            int slot = MapSlot(i);
            Grid.SetColumn(panels[i], slot == 0 ? 0 : 4);
            Grid.SetColumn(grips[i], slot == 0 ? 1 : 3);
        }
        Grid.SetColumn(panels[2], logLeft ? 0 : 2);
        Grid.SetColumn(logPlot, logLeft ? 2 : 0);
        // The plot must always receive the remaining space, not the old options column's limits.
        ColumnDefinition plotSlot = logLeft ? widths[2] : logPlotColumn;
        plotSlot.MinWidth = 0;
        plotSlot.MaxWidth = double.PositiveInfinity;
        plotSlot.Width = new GridLength(1, GridUnitType.Star);
        if (panels[0] is Border catalog) catalog.BorderThickness = InnerEdge(!swapped);
        if (chartTop is Border top) top.BorderThickness = detachedChart == null ? InnerEdge(swapped, 1) : new Thickness(0, 0, 0, 1);
        if (chartBottom is Border bottom) bottom.BorderThickness = detachedChart == null ? InnerEdge(swapped) : new Thickness(0);
        if (panels[2] is Border options) options.BorderThickness = InnerEdge(logLeft);
        mapPlacementItems[0].IsChecked = !swapped;
        mapPlacementItems[1].IsChecked = swapped;
        logPlacementItems[0].IsChecked = !logLeft;
        logPlacementItems[1].IsChecked = logLeft;
    }

    private static Thickness InnerEdge(bool left, double bottom = 0) =>
        left ? new Thickness(0, 0, 1, bottom) : new Thickness(1, 0, 0, bottom);

    // Adapt presentation to available DIP width, without rewriting a saved profile.
    internal void AdaptForWidth(double width) => Apply(width);

    private bool[] DesiredDockPanels()
    {
        var visible = (bool[])pages[current].Show.Clone();
        if (detachedChart != null) visible[1] = false; // The floating chart remains visible, but consumes no main dock slot.
        return visible;
    }

    private bool[] VisiblePanels(double width)
    {
        var visible = DesiredDockPanels();
        if (!double.IsFinite(width) || width <= 0) return visible;
        double available = Math.Max(0, width - 16);
        double TuneWidth() => 320 + (visible[0] ? pages[current].Width[0] + 6 : 0)
                                  + (visible[1] ? pages[current].Width[1] + 6 : 0);
        if (TuneWidth() > available) visible[1] = false;
        if (TuneWidth() > available) visible[0] = false;
        if (320 + pages[current].Width[2] + 6 > available) visible[2] = false;
        return visible;
    }

    private void Apply(double? width = null)
    {
        if (ownerClosed) return;
        applying = true;
        try
        {
            // A profile that explicitly hides the graph pair also closes an existing floating graph window.
            if (!pages[current].Show[1] && detachedChart is Window popup) popup.Close();
            var effective = VisiblePanels(width ?? (window.ActualWidth > 0 ? window.ActualWidth : window.Width));
            autoHidden = !effective.SequenceEqual(DesiredDockPanels());
            ApplyPlacement();
            for (int i = 0; i < 3; i++)
            {
                bool v = effective[i];
                panels[i].Visibility = (v || (i == 1 && detachedChart != null)) ? Visibility.Visible : Visibility.Collapsed;
                grips[i].Visibility = v ? Visibility.Visible : Visibility.Collapsed;
                ColumnDefinition slot = WidthFor(i);
                // A previously hidden or differently sized slot must release its old constraints first.
                slot.MinWidth = 0;
                slot.MaxWidth = v ? Max[i] : 0;
                slot.Width = new GridLength(v ? pages[current].Width[i] : 0);
                slot.MinWidth = v ? Min[i] : 0;
                GripFor(i).Width = new GridLength(v ? 6 : 0);
                checks[i].IsChecked = pages[current].Show[i];
            }
            floatChart.Header = detachedChart == null ? "Открыть графики в отдельном окне" : "Вернуть графики в Studio";
            floatChart.IsChecked = detachedChart != null;
            floatChart.IsEnabled = pages[current].Show[1] || detachedChart != null;
            for (int i = 0; i < presets.Count; i++) presets[i].IsChecked = i == current;
            renameProfileMenu.IsEnabled = current >= Profiles.Length;
            deleteProfileMenu.IsEnabled = current >= Profiles.Length;
            double zoom = pages[current].TableZoom;
            tableScale.ScaleX = tableScale.ScaleY = zoom;
            for (int i = 0; i < zoomItems.Length; i++) zoomItems[i].IsChecked = ZoomLevels[i] == zoom;
            double ratio = pages[current].ChartRatio;
            chartPane.RowDefinitions[0].Height = ratio == 0 ? new GridLength(0) : new GridLength(ratio, GridUnitType.Star);
            chartPane.RowDefinitions[1].Height = ratio == 1 ? new GridLength(0) : new GridLength(1 - ratio, GridUnitType.Star);
            chartTop.Visibility = ratio == 0 ? Visibility.Collapsed : Visibility.Visible;
            chartBottom.Visibility = ratio == 1 ? Visibility.Collapsed : Visibility.Visible;
            for (int i = 0; i < chartItems.Length; i++) chartItems[i].IsChecked = ChartRatios[i] == ratio;
            status.Text = LayoutStatusText();
        }
        finally { applying = false; }
    }
    private void CommitSize(int i)
    {
        ColumnDefinition slot = WidthFor(i);
        if (applying || (i == 1 && detachedChart != null) || panels[i].Visibility != Visibility.Visible || !slot.Width.IsAbsolute) return;
        double v = Math.Clamp(slot.Width.Value, Min[i], Max[i]);
        if (!double.IsFinite(v) || Math.Abs(v - pages[current].Width[i]) < .01) return;
        pages[current].Width[i] = v; Save();
    }

    private string LayoutStatusText() => "Раскладка: " + names[current] +
        $" · таблица {pages[current].TableZoom * 100:0}%" +
        (pages[current].MapSidesSwapped ? " · каталог справа" : "") +
        (pages[current].LogOptionsLeft ? " · логгер слева" : "") +
        (detachedChart != null ? " · графики отдельно" : "") +
        (chartWindowFailed ? " · окно графиков не открыто" : "") +
        (autoHidden ? " · часть панелей временно скрыта" : "") +
        (preserveUnreadable ? " · файл настроек не прочитан, использованы исходные размеры" : "") +
        (saveFailed ? " · не сохранено на диск" : "");

    private static Layout? ReadLayout(XElement x, Layout v)
    {
        var nodes = x.Elements("panel").ToArray();
        if (nodes.Length != 3) return null;
        for (int i = 0; i < 3; i++)
        {
            var n = nodes[i];
            if ((int?)n.Attribute("id") != i || !bool.TryParse((string?)n.Attribute("show"), out v.Show[i]) ||
                !double.TryParse((string?)n.Attribute("width"), NumberStyles.Float, CultureInfo.InvariantCulture, out var size) ||
                !double.IsFinite(size) || size < Min[i] || size > Max[i]) return null;
            v.Width[i] = size;
        }
        if (x.Attribute("zoom") is XAttribute zoomAttr)
        {
            if (!double.TryParse(zoomAttr.Value, NumberStyles.Float, CultureInfo.InvariantCulture, out var zoom) ||
                !ZoomLevels.Contains(zoom)) return null;
            v.TableZoom = zoom;
        }
        if (x.Attribute("chartRatio") is XAttribute ratioAttr)
        {
            if (!double.TryParse(ratioAttr.Value, NumberStyles.Float, CultureInfo.InvariantCulture, out var ratio) ||
                !ChartRatios.Contains(ratio)) return null;
            v.ChartRatio = ratio;
        }
        if (x.Attribute("lastTab") is XAttribute tabAttr)
        {
            if (!int.TryParse(tabAttr.Value, NumberStyles.None, CultureInfo.InvariantCulture, out var tab) ||
                tab < 0 || tab >= TabNames.Length) return null;
            v.LastTab = tab;
        }
        if (x.Attribute("mapSidesSwapped") is XAttribute mapAttr && !bool.TryParse(mapAttr.Value, out v.MapSidesSwapped)) return null;
        if (x.Attribute("logOptionsLeft") is XAttribute logAttr && !bool.TryParse(logAttr.Value, out v.LogOptionsLeft)) return null;
        return v;
    }

    private bool Load()
    {
        if (!File.Exists(path)) return true;
        try
        {
            using var xr = XmlReader.Create(path, new XmlReaderSettings { DtdProcessing = DtdProcessing.Prohibit, XmlResolver = null, MaxCharactersInDocument = 32768 });
            var root = XElement.Load(xr);
            if (root.Name != "workspaces" || (string?)root.Attribute("version") != "1") return false;
            var loaded = new Layout[3]; var selected = (int?)root.Attribute("selected");
            if (selected is not (>= 0 and <= 2)) return false;
            foreach (var x in root.Elements("profile"))
            {
                int id = (int?)x.Attribute("id") ?? -1; if (id < 0 || id > 2 || loaded[id] != null) return false;
                var v = ReadLayout(x, Layout.Default(id));
                if (v == null) return false;
                loaded[id] = v;
            }
            if (loaded.Any(x => x == null)) return false;
            var extraPages = new List<Layout>();
            var extraNames = new List<string>();
            foreach (var x in root.Elements("named"))
            {
                string name = (string?)x.Attribute("name") ?? "";
                if (extraNames.Count >= MaxNamedProfiles || !ValidName(name) ||
                    Profiles.Concat(extraNames).Any(n => StringComparer.OrdinalIgnoreCase.Equals(n, name))) return false;
                var v = ReadLayout(x, Layout.Default(2));
                if (v == null) return false;
                extraNames.Add(name);
                extraPages.Add(v);
            }
            int chosen = selected.Value;
            if (root.Attribute("selectedNamed") is XAttribute active)
            {
                int index = extraNames.FindIndex(x => StringComparer.OrdinalIgnoreCase.Equals(x, active.Value));
                if (index < 0) return false;
                chosen = Profiles.Length + index;
            }
            for (int i = 0; i < Profiles.Length; i++) pages[i] = loaded[i];
            pages.AddRange(extraPages);
            names.AddRange(extraNames);
            current = chosen;
            return true;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or XmlException or FormatException or OverflowException) { return false; }
    }

    private void Save()
    {
        string temp = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try
        {
            // Keep the original v1 built-in profile format; additional named states are optional.
            var root = new XElement("workspaces", new XAttribute("version", 1),
                new XAttribute("selected", current < Profiles.Length ? current : 2));
            if (current >= Profiles.Length) root.Add(new XAttribute("selectedNamed", names[current]));
            for (int id = 0; id < pages.Count; id++)
            {
                var x = pages[id];
                root.Add(new XElement(id < Profiles.Length ? "profile" : "named",
                    id < Profiles.Length ? new XAttribute("id", id) : new XAttribute("name", names[id]),
                    new XAttribute("zoom", x.TableZoom), new XAttribute("chartRatio", x.ChartRatio),
                    new XAttribute("lastTab", x.LastTab),
                    new XAttribute("mapSidesSwapped", x.MapSidesSwapped), new XAttribute("logOptionsLeft", x.LogOptionsLeft),
                    x.Width.Select((v, i) => new XElement("panel", new XAttribute("id", i),
                        new XAttribute("show", x.Show[i]), new XAttribute("width", v)))));
            }
            Directory.CreateDirectory(Path.GetDirectoryName(path)!);
            using (var writer = XmlWriter.Create(temp, new XmlWriterSettings { Indent = true })) root.WriteTo(writer);
            // Never silently destroy an unreadable or newer preference file.
            if (preserveUnreadable && File.Exists(path))
            {
                File.Copy(path, path + ".unreadable-" + Guid.NewGuid().ToString("N") + ".xml");
            }
            File.Move(temp, path, true);
            preserveUnreadable = false;
            saveFailed = false;
            status.Text = LayoutStatusText() + " · сохранено";
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or XmlException)
        {
            saveFailed = true;
            status.Text = LayoutStatusText();
        }
        finally { try { File.Delete(temp); } catch (IOException) { } catch (UnauthorizedAccessException) { } }
    }
}
