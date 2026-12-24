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
    internal static readonly string[] GaugeLabels = { "RPM", "НАГРУЗКА", "УОЗ", "AFR (MODEL)", "ЦЕЛЬ AFR", "Δ СМЕСЬ", "ДТОЖ", "ДПДЗ", "БОРТСЕТЬ" };
    private const int GaugeCount = 9, AllGauges = (1 << GaugeCount) - 1;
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
        internal int[] GaugeOrder = Enumerable.Range(0, GaugeCount).ToArray();
        internal int GaugeMask = AllGauges;
        internal Layout Copy() => new Layout
        {
            Show = (bool[])Show.Clone(), Width = (double[])Width.Clone(),
            TableZoom = TableZoom, ChartRatio = ChartRatio, LastTab = LastTab,
            MapSidesSwapped = MapSidesSwapped, LogOptionsLeft = LogOptionsLeft,
            GaugeOrder = (int[])GaugeOrder.Clone(), GaugeMask = GaugeMask
        };
        internal static Layout Default(int i) => i == 1 ? new Layout { Show = new[] { false, true, true }, Width = new[] { 220d, 410d, 320d } } : new Layout();
    }
    private const int MaxNamedProfiles = 12;
    private const int MaxLayoutFileBytes = 32768;
    private const string PortableSchema = "motronic.studio.wpf-layout";
    private sealed record LayoutBook(IReadOnlyList<Layout> Items, IReadOnlyList<string> Names, int Selected);
    private readonly List<Layout> pages = new() { Layout.Default(0), Layout.Default(1), Layout.Default(2) };
    private readonly List<string> names = new(Profiles);
    private readonly Window window;
    private bool autoHidden, preserveUnreadable, saveFailed;
    private string? portableNotice;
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
    private readonly UniformGrid gaugeStrip;
    private readonly UIElement[] gaugeCards;
    private readonly MenuItem[] gaugeVisibility = new MenuItem[GaugeCount], gaugeLeft = new MenuItem[GaugeCount], gaugeRight = new MenuItem[GaugeCount];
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
    private readonly List<(MenuItem Item, int Module)> headerVisibility = new();
    private readonly List<(MenuItem Item, double Ratio)> headerRatios = new();
    private readonly List<MenuItem> headerFloat = new();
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
        gaugeStrip = Find<UniformGrid>("GaugeStrip");
        // Capture the existing presentation objects; their original TextBlock references remain the value targets.
        gaugeCards = gaugeStrip.Children.Cast<UIElement>().ToArray();
        if (gaugeCards.Length != GaugeCount || GaugeLabels.Length != GaugeCount)
            throw new InvalidOperationException("Gauge strip must contain the nine original instruments.");
        navButtons = TabNames.Select(n => Find<Button>(n)).ToArray();
        for (int j = 0; j < navButtons.Length; j++)
        {
            int i = j;
            navButtons[i].Click += (_, _) => RememberNavigation(i);
            navButtons[i].ToolTip = $"Рабочая область: Ctrl+{i + 1} (вне полей ввода)";
        }
        window.PreviewKeyDown += (_, e) =>
        {
            if (!e.Handled && TryNavigateShortcut(e.Key, Keyboard.Modifiers, e.OriginalSource as DependencyObject))
                e.Handled = true;
        };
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
            checks[i].Click += (_, _) => SetModuleVisibility(i, checks[i].IsChecked);
            menu.Items.Add(checks[i]);
            grips[i].DragCompleted += (_, _) => CommitSize(i);
            grips[i].KeyUp += (_, e) => { if (e.Key == Key.Left || e.Key == Key.Right) CommitSize(i); };
            grips[i].LostKeyboardFocus += (_, _) => CommitSize(i);
        }
        menu.Items.Add(new Separator());
        var compactMap = new MenuItem { Header = "Карта (профиль Карты)" };
        compactMap.Click += (_, _) => SelectProfile(0, 0);
        menu.Items.Add(compactMap);
        var logger = new MenuItem { Header = "Логгер (профиль Графики)",
            ToolTip = "Открыть рабочую область логгера и явно показать панель его инструментов." };
        logger.Click += (_, _) =>
        {
            // Unlike selection of the saved preset, this explicit route opens
            // recording/export controls, even when hidden in the saved layout.
            pages[1].Show[2] = true;
            SelectProfile(1, 1);
        };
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
        var reference = new MenuItem { Header = "Широкая карта · график логгера справа",
            ToolTip = "Только в текущей раскладке: каталог и параметры слева, компактные графики карты справа. Масштаб, приборы и источник не меняются." };
        reference.Click += (_, _) =>
        {
            var p = pages[current];
            p.Show[0] = p.Show[1] = p.Show[2] = true;
            p.MapSidesSwapped = false;
            p.LogOptionsLeft = true;
            p.Width[0] = 224; p.Width[1] = 224; p.Width[2] = 320;
            Apply(); Save();
        };
        menu.Items.Add(reference);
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
        var gauges = new MenuItem { Header = "Приборы", ToolTip = "Порядок и видимость сохраняются в текущей раскладке." };
        for (int j = 0; j < GaugeCount; j++)
        {
            int i = j;
            var item = new MenuItem { Header = GaugeLabels[i] };
            gaugeVisibility[i] = new MenuItem { Header = "Показывать", IsCheckable = true, StaysOpenOnClick = true };
            gaugeVisibility[i].Click += (_, _) =>
            {
                int next = pages[current].GaugeMask ^ (1 << i);
                if (next == 0) { Apply(); return; }
                pages[current].GaugeMask = next; Apply(); Save();
            };
            gaugeLeft[i] = new MenuItem { Header = "Переместить влево", StaysOpenOnClick = true,
                ToolTip = "Поменять местами с ближайшим видимым прибором слева." };
            gaugeRight[i] = new MenuItem { Header = "Переместить вправо", StaysOpenOnClick = true,
                ToolTip = "Поменять местами с ближайшим видимым прибором справа." };
            gaugeLeft[i].Click += (_, _) => MoveGauge(i, -1);
            gaugeRight[i].Click += (_, _) => MoveGauge(i, 1);
            item.Items.Add(gaugeVisibility[i]);
            item.Items.Add(gaugeLeft[i]);
            item.Items.Add(gaugeRight[i]);
            gauges.Items.Add(item);
        }
        gauges.Items.Add(new Separator());
        var resetGauges = new MenuItem { Header = "Исходные приборы" };
        resetGauges.Click += (_, _) =>
        {
            pages[current].GaugeOrder = Enumerable.Range(0, GaugeCount).ToArray();
            pages[current].GaugeMask = AllGauges;
            Apply(); Save();
        };
        gauges.Items.Add(resetGauges);
        menu.Items.Add(gauges);
        floatChart.ToolTip = "Перенести существующие 2D и 3D графики в обычное отдельное окно без второй сессии. Закрытие возвращает их на место.";
        floatChart.Click += (_, _) => ToggleChartWindow();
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
        menu.Items.Add(new Separator());
        var export = new MenuItem { Header = "Экспорт раскладок…", ToolTip = "Только вид, размеры, порядок и названия панелей; без проекта и данных." };
        export.Click += (_, _) =>
        {
            var dialog = new Microsoft.Win32.SaveFileDialog
            {
                Title = "Экспорт раскладок WPF", Filter = "Раскладки Motronic Studio (*.xml)|*.xml", DefaultExt = ".xml",
                AddExtension = true, OverwritePrompt = true, FileName = "Motronic_Studio_Workspaces.xml"
            };
            if (dialog.ShowDialog(window) == true) ExportLayoutFile(dialog.FileName);
        };
        var import = new MenuItem { Header = "Импорт раскладок…", ToolTip = "Проверяет файл и заменяет только сохранённые раскладки после подтверждения." };
        import.Click += (_, _) =>
        {
            var dialog = new Microsoft.Win32.OpenFileDialog
            {
                Title = "Импорт раскладок WPF", Filter = "Раскладки Motronic Studio (*.xml)|*.xml", CheckFileExists = true
            };
            if (dialog.ShowDialog(window) == true)
                ImportLayoutFile(dialog.FileName, () => MessageBox.Show(window,
                    "Заменить все текущие раскладки содержимым выбранного файла? Карты, настройки источника и записи не изменяются. Отдельное окно графиков закроется, если новая раскладка скрывает графики.",
                    "Импорт раскладок", MessageBoxButton.YesNo, MessageBoxImage.Question, MessageBoxResult.No) == MessageBoxResult.Yes);
        };
        menu.Items.Add(export);
        menu.Items.Add(import);
        button.ContextMenu = menu;
        button.Click += (_, _) => { menu.PlacementTarget = button; menu.Placement = PlacementMode.Top; menu.IsOpen = true; };
        foreach (string n in new[] { "CatalogPanelMenuBtn", "Chart3DPanelMenuBtn", "Chart2DPanelMenuBtn" })
            BindHeaderMenu(Find<Button>(n), map: true);
        foreach (string n in new[] { "LogChartPanelMenuBtn", "LogOptionsPanelMenuBtn" })
            BindHeaderMenu(Find<Button>(n), map: false);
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

    // Header shortcuts operate on the same current profile and same existing visual modules
    // as the always-reachable footer menu. They store no separate layout or other values.
    private void SetModuleVisibility(int module, bool shown)
    {
        pages[current].Show[module] = shown;
        Apply(); Save();
    }

    private void ToggleChartWindow()
    {
        if (detachedChart is Window popup) popup.Close();
        else OpenChartWindow();
    }

    private void BindHeaderMenu(Button anchor, bool map)
    {
        var popupMenu = new ContextMenu();
        MenuItem ActionItem(string label, Action action)
        {
            var item = new MenuItem { Header = label };
            item.Click += (_, _) =>
            {
                // Close before possible panel collapse or chart reparenting.
                popupMenu.IsOpen = false;
                action();
            };
            popupMenu.Items.Add(item);
            return item;
        }
        foreach (int module in map ? new[] { 0, 1 } : new[] { 2 })
        {
            int i = module;
            var item = ActionItem(Labels[i], () => SetModuleVisibility(i, !pages[current].Show[i]));
            item.ToolTip = "Видимость в сохранённой раскладке; узкое окно может временно скрыть панель.";
            headerVisibility.Add((item, i));
        }
        if (map)
        {
            ActionItem("Поменять стороны каталога и графиков", () => SetPlacement(mapSwapped: !pages[current].MapSidesSwapped));
            var open = ActionItem("Открыть графики в отдельном окне", ToggleChartWindow);
            headerFloat.Add(open);
            var ratioMenu = new MenuItem { Header = "Высота графиков" };
            for (int j = 0; j < ChartRatios.Length; j++)
            {
                double ratio = ChartRatios[j];
                var choice = new MenuItem { Header = ChartRatioLabels[j], IsCheckable = true };
                choice.Click += (_, _) =>
                {
                    popupMenu.IsOpen = false;
                    pages[current].ChartRatio = ratio;
                    Apply(); Save();
                };
                ratioMenu.Items.Add(choice);
                headerRatios.Add((choice, ratio));
            }
            popupMenu.Items.Add(ratioMenu);
        }
        else ActionItem("Поменять сторону параметров логгера", () => SetPlacement(logLeft: !pages[current].LogOptionsLeft));
        anchor.ContextMenu = popupMenu;
        anchor.Click += (_, _) =>
        {
            popupMenu.PlacementTarget = anchor;
            popupMenu.Placement = PlacementMode.Bottom;
            popupMenu.IsOpen = true;
        };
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
        // A normal profile choice restores its saved module visibility.
        // The separate logger shortcut explicitly exposes its tools if needed.
        if (tab is int explicitTab) pages[i].LastTab = explicitTab;
        Apply();
        RestoreNavigation();
        Save();
    }

    // No shortcuts inside controls with their own keyboard semantics. A valid
    // origin must belong to this Window (no popup or foreign window navigation).
    internal bool TryNavigateShortcut(Key key, ModifierKeys modifiers, DependencyObject? origin)
    {
        if (modifiers != ModifierKeys.Control || ownerClosed) return false;
        int index = key switch
        {
            Key.D1 or Key.NumPad1 => 0, Key.D2 or Key.NumPad2 => 1,
            Key.D3 or Key.NumPad3 => 2, Key.D4 or Key.NumPad4 => 3, _ => -1
        };
        if (index < 0 || !navButtons[index].IsEnabled || navButtons[index].Visibility != Visibility.Visible) return false;
        bool owned = false;
        for (var node = origin; node is not null;)
        {
            if (node is TextBoxBase or PasswordBox or ComboBox or Slider or DataGrid or ContextMenu or MenuItem)
                return false;
            if (ReferenceEquals(node, window)) { owned = true; break; }
            node = LogicalTreeHelper.GetParent(node) ??
                (node is Visual or System.Windows.Media.Media3D.Visual3D ? VisualTreeHelper.GetParent(node) : null);
        }
        if (!owned) return false;
        var nav = navButtons[index];
        nav.RaiseEvent(new RoutedEventArgs(Button.ClickEvent, nav));
        return true;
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
        // Prioritize the editable cells over secondary plots at laptop widths.
        // This is a temporary presentation decision, not a change to the saved profile.
        const double editorBudget = 520;
        double TuneWidth() => editorBudget + (visible[0] ? pages[current].Width[0] + 6 : 0)
                                  + (visible[1] ? pages[current].Width[1] + 6 : 0);
        if (TuneWidth() > available) visible[1] = false;
        if (TuneWidth() > available) visible[0] = false;
        if (320 + pages[current].Width[2] + 6 > available) visible[2] = false;
        return visible;
    }

    private void MoveGauge(int id, int direction)
    {
        var layout = pages[current];
        if (!WorkspaceGaugeOrder.TryMove(layout.GaugeOrder, layout.GaugeMask, id, direction)) return;
        Apply(); Save();
    }

    private void ApplyGaugeLayout()
    {
        var layout = pages[current];
        // Reorder only the already-owned visuals. Hidden cards continue to receive the same display updates.
        var desired = layout.GaugeOrder.Select(i => gaugeCards[i]).ToArray();
        if (!gaugeStrip.Children.Cast<UIElement>().SequenceEqual(desired))
        {
            gaugeStrip.Children.Clear();
            foreach (var card in desired) gaugeStrip.Children.Add(card);
        }
        int shown = 0;
        for (int i = 0; i < GaugeCount; i++)
        {
            bool visible = (layout.GaugeMask & (1 << i)) != 0;
            if (visible) shown++;
            gaugeCards[i].Visibility = visible ? Visibility.Visible : Visibility.Collapsed;
            gaugeVisibility[i].IsChecked = visible;
            gaugeVisibility[i].IsEnabled = !visible || layout.GaugeMask != (1 << i);
            gaugeLeft[i].IsEnabled = WorkspaceGaugeOrder.CanMove(layout.GaugeOrder, layout.GaugeMask, i, -1);
            gaugeRight[i].IsEnabled = WorkspaceGaugeOrder.CanMove(layout.GaugeOrder, layout.GaugeMask, i, 1);
        }
        gaugeStrip.Columns = Math.Max(1, shown);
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
            foreach (var (item, module) in headerVisibility)
                item.Header = (pages[current].Show[module] ? "Скрыть: " : "Показать: ") + Labels[module];
            foreach (var item in headerFloat)
            {
                item.Header = floatChart.Header;
                item.IsEnabled = floatChart.IsEnabled;
            }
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
            foreach (var (item, value) in headerRatios) item.IsChecked = value == ratio;
            ApplyGaugeLayout();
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
        (saveFailed ? " · не сохранено на диск" : "") +
        (portableNotice == null ? "" : " · " + portableNotice);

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
        if (x.Attribute("gaugeOrder") is XAttribute orderAttr)
        {
            var tokens = orderAttr.Value.Split(',');
            if (tokens.Length != GaugeCount) return null;
            var order = new int[GaugeCount];
            for (int i = 0; i < order.Length; i++)
                if (!int.TryParse(tokens[i], NumberStyles.None, CultureInfo.InvariantCulture, out order[i]) ||
                    order[i] < 0 || order[i] >= GaugeCount) return null;
            if (order.Distinct().Count() != GaugeCount) return null;
            v.GaugeOrder = order;
        }
        if (x.Attribute("gaugeMask") is XAttribute maskAttr &&
            (!int.TryParse(maskAttr.Value, NumberStyles.None, CultureInfo.InvariantCulture, out v.GaugeMask) ||
             v.GaugeMask < 1 || v.GaugeMask > AllGauges)) return null;
        return v;
    }

    // Portable data deliberately accepts only the layout vocabulary; project, source, session
    // and unrelated XML are not part of the format. Old local v1 preferences remain compatible.
    private static bool OnlyAttributes(XElement element, params string[] allowed) =>
        element.Attributes().All(a => !a.IsNamespaceDeclaration && a.Name.Namespace == XNamespace.None &&
            allowed.Contains(a.Name.LocalName, StringComparer.Ordinal));

    private static bool LayoutChildrenOnly(XElement element, params string[] allowed) =>
        element.Nodes().All(n => n is XElement child
            ? child.Name.Namespace == XNamespace.None && allowed.Contains(child.Name.LocalName, StringComparer.Ordinal)
            : n is XText text && n.NodeType == XmlNodeType.Text && string.IsNullOrWhiteSpace(text.Value));

    private static bool PortableStructure(XElement root)
    {
        if ((string?)root.Attribute("schema") != PortableSchema ||
            !OnlyAttributes(root, "schema", "version", "selected", "selectedNamed") ||
            !LayoutChildrenOnly(root, "profile", "named")) return false;
        foreach (var item in root.Elements())
        {
            string key = item.Name == "profile" ? "id" : "name";
            if (!OnlyAttributes(item, key, "zoom", "chartRatio", "lastTab", "mapSidesSwapped", "logOptionsLeft", "gaugeOrder", "gaugeMask") ||
                !LayoutChildrenOnly(item, "panel")) return false;
            foreach (var panel in item.Elements())
                if (!OnlyAttributes(panel, "id", "show", "width") || !LayoutChildrenOnly(panel)) return false;
        }
        return true;
    }

    private static LayoutBook? ParseBook(XElement root, bool portable)
    {
        if (root.Name != "workspaces" || (string?)root.Attribute("version") != "1" ||
            (portable && !PortableStructure(root))) return null;
        var loaded = new Layout?[3];
        var selected = (int?)root.Attribute("selected");
        if (selected is not (>= 0 and <= 2)) return null;
        foreach (var x in root.Elements("profile"))
        {
            int id = (int?)x.Attribute("id") ?? -1;
            if (id < 0 || id > 2 || loaded[id] != null) return null;
            var v = ReadLayout(x, Layout.Default(id));
            if (v == null) return null;
            loaded[id] = v;
        }
        if (loaded.Any(x => x == null)) return null;
        var items = loaded.Select(x => x!).ToList();
        var allNames = new List<string>(Profiles);
        foreach (var x in root.Elements("named"))
        {
            string name = (string?)x.Attribute("name") ?? "";
            if (allNames.Count >= Profiles.Length + MaxNamedProfiles || !ValidName(name) ||
                allNames.Any(n => StringComparer.OrdinalIgnoreCase.Equals(n, name))) return null;
            var v = ReadLayout(x, Layout.Default(2));
            if (v == null) return null;
            items.Add(v);
            allNames.Add(name);
        }
        int chosen = selected.Value;
        if (root.Attribute("selectedNamed") is XAttribute active)
        {
            if (portable && selected != 2) return null;
            chosen = allNames.FindIndex(Profiles.Length, n => StringComparer.OrdinalIgnoreCase.Equals(n, active.Value));
            if (chosen < Profiles.Length) return null;
        }
        return new LayoutBook(items, allNames, chosen);
    }

    private void ReplaceBook(LayoutBook book)
    {
        // Copy complete validated state before replacing any currently selected layout.
        var next = book.Items.Select(x => x.Copy()).ToArray();
        var nextNames = book.Names.ToArray();
        pages.Clear(); pages.AddRange(next);
        names.Clear(); names.AddRange(nextNames);
        current = book.Selected;
    }

    private LayoutBook CurrentBook() => new(pages, names, current);

    private static XmlReaderSettings LayoutReaderSettings() =>
        new() { DtdProcessing = DtdProcessing.Prohibit, XmlResolver = null, MaxCharactersInDocument = MaxLayoutFileBytes };

    private bool Load()
    {
        if (!File.Exists(path)) return true;
        try
        {
            using var xr = XmlReader.Create(path, LayoutReaderSettings());
            var book = ParseBook(XElement.Load(xr), portable: false);
            if (book == null) return false;
            ReplaceBook(book);
            return true;
        }
        catch (Exception e) when (IsLayoutFileError(e)) { return false; }
    }

    private static LayoutBook? ReadPortableFile(string source)
    {
        using var input = File.Open(source, FileMode.Open, FileAccess.Read, FileShare.Read);
        if (input.Length <= 0 || input.Length > MaxLayoutFileBytes) return null;
        using var xr = XmlReader.Create(input, LayoutReaderSettings());
        var doc = XDocument.Load(xr, LoadOptions.PreserveWhitespace);
        if (doc.Root is not XElement root || doc.Nodes().Any(n => !ReferenceEquals(n, root) &&
            !(n is XText text && n.NodeType == XmlNodeType.Text && string.IsNullOrWhiteSpace(text.Value)))) return null;
        return ParseBook(root, portable: true);
    }

    private static XElement WriteBook(LayoutBook book, bool portable)
    {
        // Keep the original local v1 structure. A portable file has an explicit independent schema marker.
        var root = new XElement("workspaces", new XAttribute("version", 1),
            new XAttribute("selected", book.Selected < Profiles.Length ? book.Selected : 2));
        if (portable) root.Add(new XAttribute("schema", PortableSchema));
        if (book.Selected >= Profiles.Length) root.Add(new XAttribute("selectedNamed", book.Names[book.Selected]));
        for (int id = 0; id < book.Items.Count; id++)
        {
            var x = book.Items[id];
            root.Add(new XElement(id < Profiles.Length ? "profile" : "named",
                id < Profiles.Length ? new XAttribute("id", id) : new XAttribute("name", book.Names[id]),
                new XAttribute("zoom", x.TableZoom), new XAttribute("chartRatio", x.ChartRatio),
                new XAttribute("lastTab", x.LastTab),
                new XAttribute("mapSidesSwapped", x.MapSidesSwapped), new XAttribute("logOptionsLeft", x.LogOptionsLeft),
                new XAttribute("gaugeOrder", string.Join(",", x.GaugeOrder)), new XAttribute("gaugeMask", x.GaugeMask),
                x.Width.Select((v, i) => new XElement("panel", new XAttribute("id", i),
                    new XAttribute("show", x.Show[i]), new XAttribute("width", v)))));
        }
        return root;
    }

    private static void WriteBookAtomic(string destination, LayoutBook book, bool portable, bool backupUnreadable)
    {
        destination = Path.GetFullPath(destination);
        string temp = destination + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try
        {
            Directory.CreateDirectory(Path.GetDirectoryName(destination)!);
            using (var writer = XmlWriter.Create(temp, new XmlWriterSettings { Indent = true })) WriteBook(book, portable).WriteTo(writer);
            // Never silently destroy an unreadable or newer local preference file.
            if (backupUnreadable && File.Exists(destination))
                File.Copy(destination, destination + ".unreadable-" + Guid.NewGuid().ToString("N") + ".xml");
            File.Move(temp, destination, true);
        }
        finally { try { File.Delete(temp); } catch (IOException) { } catch (UnauthorizedAccessException) { } }
    }

    private static bool IsLayoutFileError(Exception e) =>
        e is IOException or UnauthorizedAccessException or XmlException or FormatException or OverflowException or ArgumentException or NotSupportedException;

    private bool PortableResult(bool success, string notice)
    {
        portableNotice = notice;
        status.Text = LayoutStatusText();
        return success;
    }

    internal bool ExportLayoutFile(string destination)
    {
        try
        {
            if (StringComparer.OrdinalIgnoreCase.Equals(Path.GetFullPath(destination), Path.GetFullPath(path)))
                return PortableResult(false, "экспорт отклонён: выберите другой файл");
            WriteBookAtomic(destination, CurrentBook(), portable: true, backupUnreadable: false);
            return PortableResult(true, "раскладки экспортированы");
        }
        catch (Exception e) when (IsLayoutFileError(e))
        { return PortableResult(false, "не удалось экспортировать раскладки"); }
    }

    internal bool ImportLayoutFile(string source, Func<bool> confirm)
    {
        LayoutBook? book;
        try { book = ReadPortableFile(source); }
        catch (Exception e) when (IsLayoutFileError(e))
        { return PortableResult(false, "импорт отклонён: файл не прочитан"); }
        if (book == null) return PortableResult(false, "импорт отклонён: неверный формат или размер файла");
        // No confirmation, disk change or visible state mutation for invalid data.
        if (!confirm()) return PortableResult(false, "импорт отменён");
        try { WriteBookAtomic(path, book, portable: false, backupUnreadable: preserveUnreadable); }
        catch (Exception e) when (IsLayoutFileError(e))
        { return PortableResult(false, "импорт не применён: не удалось сохранить настройки"); }

        // Only a successfully persisted, completely validated book may replace the active layouts.
        ReplaceBook(book);
        preserveUnreadable = false;
        saveFailed = false;
        portableNotice = "раскладки импортированы";
        RebuildProfileMenu();
        Apply();
        RestoreNavigation();
        status.Text = LayoutStatusText();
        return true;
    }

    private void Save()
    {
        portableNotice = null;
        try
        {
            WriteBookAtomic(path, CurrentBook(), portable: false, backupUnreadable: preserveUnreadable);
            preserveUnreadable = false;
            saveFailed = false;
            status.Text = LayoutStatusText() + " · сохранено";
        }
        catch (Exception e) when (IsLayoutFileError(e))
        {
            saveFailed = true;
            status.Text = LayoutStatusText();
        }
    }
}
