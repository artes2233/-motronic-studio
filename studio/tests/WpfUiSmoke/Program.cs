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
using System.Windows.Media.Imaging;
using System.Windows.Threading;
using System.Xml;
using System.Xml.Linq;
using MotronicStudio.Wpf;
using MotronicStudio.Wpf.Models;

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
        "GradientStop", "LinearGradientBrush", "DropShadowEffect", "PathGeometry", "GeometryGroup", "PathFigure", "LineSegment", "ToggleButton", "Popup", "Thumb", "Track"
    };

    private static bool _layoutOnly;
    private static string? _previewDirectory;
    private static readonly Dictionary<Window, WorkspaceLayout> Layouts = new();
    private static readonly Dictionary<Window, int> LastNavigation = new();
    private static readonly string[] NavNames = { "TabTuneBtn", "TabLogBtn", "TabDiagBtn", "TabDiffBtn" };

    [STAThread]
    public static int Main(string[] args)
    {
        bool preview = args.Length == 3 && args[0] == "--layout-only" && args[1] == "--preview-dir" && !string.IsNullOrWhiteSpace(args[2]);
        _layoutOnly = args.SequenceEqual(new[] { "--layout-only" }) || preview;
        if (args.Length != 0 && !_layoutOnly) { Console.Error.WriteLine("Expected no arguments, --layout-only, or --layout-only --preview-dir PATH"); return 2; }
        Console.WriteLine(_layoutOnly ? "MODE: WPF_LAYOUT_ONLY (no visible windows)" : "MODE: NATIVE_WINDOW (strict readiness)");
        string directory = Path.Combine(Path.GetTempPath(), "MotronicWpfUiSmoke-" + Guid.NewGuid().ToString("N"));
        string preferences = Path.Combine(directory, "layout.xml");
        var app = new Application { ShutdownMode = ShutdownMode.OnExplicitShutdown };
        Window? window = null;
        try
        {
            Directory.CreateDirectory(directory);
            if (preview)
            {
                _previewDirectory = Path.GetFullPath(args[2]);
                Directory.CreateDirectory(_previewDirectory);
            }
            app.Resources.MergedDictionaries.Add((ResourceDictionary)LoadPresentation("InstrumentPaper.source.xaml", false));
            window = Open(preferences);
            VerifyDefault(window);
            Check(Find<DockPanel>(window, "ViewModelMap").Visibility == Visibility.Collapsed &&
                Find<Border>(window, "ModelMapInlineHost").Child == null,
                "MODEL workspace starts absent, without fake data or replacement editor");
            Check(Find<Button>(window, "OpenModelMapTrackingBtn").Content?.ToString() == "Карта MODEL",
                "explicit MODEL route outside the project catalog");
            var toolbar = Find<WrapPanel>(window, "MapActionsToolbar");
            var editPanel = LogicalTreeHelper.GetParent(toolbar) as Expander
                ?? throw new InvalidOperationException("map tools expander missing");
            var undoControl = Find<Button>(window, "UndoBtn");
            Check(!editPanel.IsExpanded && ReferenceEquals(editPanel.Content, toolbar), "map tools start collapsed with original controls");
            editPanel.IsExpanded = true;
            Check(editPanel.IsExpanded && ReferenceEquals(Find<Button>(window, "UndoBtn"), undoControl), "opening map tools preserves the original Undo control");
            editPanel.IsExpanded = false;
            Check(!editPanel.IsExpanded && ReferenceEquals(editPanel.Content, toolbar), "closing map tools preserves toolbar");
            var entry = Find<TextBox>(window, "SetValueBox");
            entry.Text = "previous";
            Check(!LocalMapValueEntry.TryOpen(editPanel, entry, false, "660") &&
                !editPanel.IsExpanded && entry.Text == "previous", "read-only entry cannot open or replace field text");
            Check(LocalMapValueEntry.TryOpen(editPanel, entry, true, "660") &&
                editPanel.IsExpanded && entry.Text == "660" && entry.SelectedText == "660",
                "local edit opens collapsed instruments and selects the requested value");
            Check(LocalMapValueEntry.TryOpen(editPanel, entry, true, "") && entry.Text.Length == 0,
                "missing local value leaves entry blank, not zero or the preceding cell");
            editPanel.IsExpanded = false;
            Check(LastNavigation[window] == 0 && !File.Exists(preferences), "first startup routes to maps without rewriting preferences");
            Resize(window, 1024, 640);
            Check(Find<FrameworkElement>(window, "CatalogPane").Visibility == Visibility.Visible &&
                  Find<FrameworkElement>(window, "ChartPane").Visibility == Visibility.Collapsed &&
                  Find<ScrollViewer>(window, "CalTableScroll").ActualWidth >= 520,
                  "compact default reserves a readable primary map before optional plots");
            Resize(window, 1500, 880);
            Check(Find<FrameworkElement>(window, "ChartPane").Visibility == Visibility.Visible &&
                  !File.Exists(preferences), "widening restores default plots without changing the saved layout");
            CaptureMainPreview(window, "01-maps-default-isolated-no-data.png");
            VerifyFocus(window);
            var mapScroll = Find<ScrollViewer>(window, "CalTableScroll");
            Check(mapScroll.Focusable && mapScroll.IsTabStop && !string.IsNullOrWhiteSpace(AutomationProperties.GetName(mapScroll)), "table has explicit keyboard focus target");
            Check(Find<Border>(window, "LogOptionsPane").Child is ScrollViewer, "logger actions remain scrollable at compact height");
            VerifyEnginePreview(window);
            VerifyModulePlacement(window, preferences);
            VerifyDetachedCharts(window, preferences);
            SelectPreset(window, "Графики");
            CheckPlacement(window, false, false);
            Check(Find<FrameworkElement>(window, "CatalogPane").Visibility == Visibility.Collapsed, "plots preset hides catalog");
            Check(Find<FrameworkElement>(window, "ChartPane").Visibility == Visibility.Visible, "plots preset preserves charts");
            Check(Find<FrameworkElement>(window, "LogOptionsPane").Visibility == Visibility.Visible, "plots preset preserves logger actions");
            Check(Find<TextBlock>(window, "LayoutStatus").Text.Contains("Графики"), "plots preset caption");
            RaiseTabClick(window, 2);
            Check((int?)SavedProfile(preferences, 1).Attribute("lastTab") == 2, "selected diagnostic tab is remembered by its current profile");
            SelectPreset(window, "Карты");
            CheckPlacement(window, true, true);
            Check(LastNavigation[window] == 0, "other preset restores its own maps tab");
            RaiseTabClick(window, 3);
            SelectPreset(window, "Графики");
            Check(LastNavigation[window] == 2 && (int?)SavedProfile(preferences, 0).Attribute("lastTab") == 3,
                "profile switching dispatches saved navigation without overwriting another profile");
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
            CheckPlacement(window, false, false);
            Check(LastNavigation[window] == 2, "reopen dispatches saved diagnostic-tab navigation");
            CheckScale(window, 1.5);
            CheckChartRows(window, false, true);
            Check(Math.Abs(Find<ColumnDefinition>(window, "ChartColumn").Width.Value - 350) < .01, "reopen restores splitter width");
            int tuneClick = 0;
            Find<Button>(window, "TabTuneBtn").Click += (_, _) => tuneClick++;
            InvokeMenu(window, "Крупная карта (Своя)");
            Check(tuneClick == 1 && LastNavigation[window] == 0 && (int?)SavedProfile(preferences, 2).Attribute("lastTab") == 0,
                "large map routes exactly one navigation click and remembers maps");
            Check(Find<FrameworkElement>(window, "CatalogPane").Visibility == Visibility.Collapsed &&
                  Find<FrameworkElement>(window, "ChartPane").Visibility == Visibility.Collapsed, "large map hides side panels");
            Check(MeasuredTableVisible(window) &&
                  MeasuredVisible(Find<FrameworkElement>(window, "GaugeStrip")), "large map retains table and gauges");
            InvokeMenu(window, "Сбросить эту раскладку");
            Check(Find<FrameworkElement>(window, "CatalogPane").Visibility == Visibility.Visible &&
                  Find<FrameworkElement>(window, "ChartPane").Visibility == Visibility.Visible, "reset restores custom default");
            int logClick = 0;
            Find<Button>(window, "TabLogBtn").Click += (_, _) => logClick++;
            InvokeMenu(window, "Логгер (профиль Графики)");
            Check(logClick == 1 && LastNavigation[window] == 1 && Find<FrameworkElement>(window, "LogOptionsPane").Visibility == Visibility.Visible &&
                  (int?)SavedProfile(preferences, 1).Attribute("lastTab") == 1,
                "quick logger requests exactly one navigation click while retaining its actions");
            var controller = layout ?? throw new InvalidOperationException("layout controller missing");
            InvokeMenu(window, "Расположение модулей", "Графики слева / каталог справа");
            InvokeMenu(window, "Расположение модулей", "Параметры логгера слева");
            Check(controller.CreateProfile("Проверка удаления"), "create temporary named profile");
            var namedPlacement = XElement.Load(preferences).Elements("named").Single();
            Check((bool?)namedPlacement.Attribute("mapSidesSwapped") == true && (bool?)namedPlacement.Attribute("logOptionsLeft") == true,
                "named profile copies both module placements");
            InvokeMenu(window, "Расположение модулей", "Каталог слева / графики справа");
            CheckPlacement(window, false, true);
            Check((bool?)SavedProfile(preferences, 1).Attribute("mapSidesSwapped") == true, "named placement is independent of built-in profile");
            Check((int?)XElement.Load(preferences).Elements("named").Single().Attribute("lastTab") == 1,
                "named profile copies current navigation");
            RaiseTabClick(window, 3);
            Check((int?)SavedProfile(preferences, 1).Attribute("lastTab") == 1, "named navigation is independent of built-in profile");
            Close(window); window = null;
            window = Open(preferences, value => controller = value);
            Check(LastNavigation[window] == 3 && Find<TextBlock>(window, "LayoutStatus").Text.Contains("Проверка удаления"),
                "reopen restores named profile and its navigation route");
            CheckPlacement(window, false, true);
            Check(!controller.DeleteProfile(0) && !controller.DeleteProfile(2), "built-in profiles protected");
            Check(controller.DeleteProfile(3) && Find<TextBlock>(window, "LayoutStatus").Text.Contains("Своя") && LastNavigation[window] == 0,
                "delete selected named profile restores the fallback profile and its navigation");
            Check(XElement.Load(preferences).Elements("named").Count() == 0 && controller.CreateProfile("Проверка удаления"), "delete persists and releases the profile name/slot");
            CheckPlacement(window, false, false);
            InvokeMenu(window, "Расположение модулей", "Графики слева / каталог справа");
            InvokeMenu(window, "Расположение модулей", "Параметры логгера слева");
            Close(window); window = null;
            var legacy = XElement.Load(preferences);
            foreach (var profile in legacy.Elements())
                foreach (string attr in new[] { "lastTab", "mapSidesSwapped", "logOptionsLeft" }) profile.Attribute(attr)?.Remove();
            legacy.Save(preferences);
            string legacyContents = File.ReadAllText(preferences);
            window = Open(preferences);
            Check(LastNavigation[window] == 0 && Find<TextBlock>(window, "LayoutStatus").Text.Contains("Проверка удаления"), "old preferences without tab use maps without losing named profiles");
            CheckPlacement(window, false, false);
            Check(File.ReadAllText(preferences) == legacyContents, "restoration does not rewrite legacy preferences");
            Close(window); window = null;
            legacy.Elements("profile").First().SetAttributeValue("mapSidesSwapped", "invalid");
            legacy.Save(preferences);
            string invalidPlacement = File.ReadAllText(preferences);
            window = Open(preferences);
            Check(Find<TextBlock>(window, "LayoutStatus").Text.Contains("не прочитан") && File.ReadAllText(preferences) == invalidPlacement,
                "invalid saved module placement falls back without destroying preferences");
            CheckPlacement(window, false, false);
            Close(window); window = null;
            legacy.Elements("profile").First().Attribute("mapSidesSwapped")?.Remove();
            legacy.Elements("profile").First().SetAttributeValue("lastTab", 4);
            legacy.Save(preferences);
            string outOfRangeTab = File.ReadAllText(preferences);
            window = Open(preferences);
            Check(LastNavigation[window] == 0 && Find<TextBlock>(window, "LayoutStatus").Text.Contains("не прочитан") &&
                File.ReadAllText(preferences) == outOfRangeTab, "invalid saved tab safely falls back without overwriting preferences");
            Close(window); window = null;
            File.WriteAllText(preferences, "<workspaces><bad");
            window = Open(preferences);
            VerifyDefault(window);
            Check(Find<TextBlock>(window, "LayoutStatus").Text.Contains("не прочитан"), "invalid settings fallback is visible");
            Close(window); window = null;
            // Ordinary layout write failure must remain visible through a resize, until a later successful save.
            string blockedParent = Path.Combine(directory, "file-instead-of-directory");
            string blockedPreferences = Path.Combine(blockedParent, "layout.xml");
            File.WriteAllText(blockedParent, "fixture");
            window = Open(blockedPreferences);
            InvokeMenu(window, "Масштаб таблицы", "125%");
            Check(Find<TextBlock>(window, "LayoutStatus").Text.Contains("не сохранено на диск"), "layout save failure reported");
            Resize(window, 1024, 640);
            Check(Find<TextBlock>(window, "LayoutStatus").Text.Contains("не сохранено на диск") &&
                  File.ReadAllText(blockedParent) == "fixture", "layout save warning survives resize and keeps original file");
            File.Delete(blockedParent);
            Directory.CreateDirectory(blockedParent);
            InvokeMenu(window, "Масштаб таблицы", "150%");
            Check(File.Exists(blockedPreferences) && !Find<TextBlock>(window, "LayoutStatus").Text.Contains("не сохранено на диск"), "successful later save clears failure");
            Resize(window, 1500, 880);
            Check(!Find<TextBlock>(window, "LayoutStatus").Text.Contains("не сохранено на диск"), "resolved save warning remains cleared after resize");
            Close(window); window = null;
            VerifyLocalBackup(directory);
            VerifyFloatingOwnerClose(directory);
            VerifyPortableLayouts(directory);
            VerifyGaugeLayouts(directory);
            VerifyGaugeDashboard(directory);
            VerifySavedPanelAndVisibleGaugeOrder(directory);
            VerifyNavigationShortcuts(directory);
            VerifyDiagSectionPicker(directory);
            VerifyHeaderActions(directory);
            VerifyReferenceCatalogPreviews();
            VerifyPublishedStockMapsPreview();
            VerifyEditorMapTrackingSourceSwitch();
            VerifyLocalDiffWorkspace(directory);
            VerifySavedDraftCompareWindow();
            if (_layoutOnly) VerifyStockLocalProject(directory);
            CaptureAllWorkspacePreviews(directory);
            if (_layoutOnly)
            {
                Console.WriteLine("PASS: ISOLATED_WPF_MEASURE_AND_HANDLERS (layout-only, not displayed-window acceptance)");
                Console.WriteLine("NOT_RUN: displayed Window, ContentRendered, native popup and OS keyboard focus/interaction.");
            }
            else Console.WriteLine("PASS: ISOLATED_NATIVE_WPF_LAYOUT (not full Studio, no engine or diagnostic provider)");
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


    private static void VerifySavedDraftCompareWindow()
    {
        var rows = new List<DiffRow>
        {
            new("a", "Локальная A", 0, 0, "#1", 2, 3, 1, 50, 2) { UnitCaption = "u (демо)" },
            new("b", "Локальная B", 0, 0, "#1", 0, 5, 5, double.NaN, 2) { UnitCaption = "u (демо)" }
        };
        var w = new LocalSavedDraftCompareWindow("a.json", "b.json", rows);
        try
        {
            var root = (DockPanel)w.Content;
            var heading = root.Children.OfType<StackPanel>().Single();
            var grid = root.Children.OfType<DataGrid>().Single();
            var filter = heading.Children.OfType<TextBox>().Single();
            var summary = heading.Children.OfType<TextBlock>().Single(t => AutomationProperties.GetName(t) == "Итог сравнения A/B");
            Check(grid.IsReadOnly && !grid.CanUserAddRows && !grid.CanUserDeleteRows &&
                grid.Items.Count == 2 && heading.Children.OfType<TextBlock>().Any(t => t.Text == "A: a.json\nB: b.json"),
                "saved-draft A/B window explicitly names both sides and is read-only");
            Check(grid.Columns[3].Header?.ToString() == "A" && grid.Columns[4].Header?.ToString() == "B",
                "comparison headings distinguish saved A and B");
            filter.Text = "Локальная B";
            Check(grid.Items.Count == 1 && ((DiffRow)grid.Items[0]).PctDisplay == "—" && summary.Text.Contains("1 из 2"),
                "actual A/B window filters saved rows without confusing zero baseline");
            filter.Clear();
            Check(grid.Items.Count == 2 && rows.Count == 2, "filter reset restores all A/B rows");
        }
        finally { w.Close(); }
    }

    private static void VerifyLocalDiffWorkspace(string directory)
    {
        var w = Open(Path.Combine(directory, "diff-layout.xml"));
        try
        {
            var grid = Find<DataGrid>(w, "DiffGrid");
            var filter = Find<TextBox>(w, "DiffFilterBox");
            var summary = Find<TextBlock>(w, "DiffSummaryText");
            var view = new LocalDiffPresentation(grid, filter, summary);
            CalibrationMap Fixture(string id, string name, double initial, double current) => new()
            {
                Id = id, Group = "neutral", Name = name, Unit = "u", Step = 1,
                Decimals = 2, Min = 0, Max = 10, Is1D = true, XLabel = "X", YLabel = "u",
                XAxis = new[] { 0d }, YAxis = new[] { 0d },
                Stock = new double[,] {{ initial }}, Values = new double[,] {{ current }}
            };
            var m1 = Fixture("m1", "Нейтральная A", 1d, 1.00000001);
            var m2 = Fixture("m2", "Нейтральная B", 0d, 2d);
            Check(view.Show(new[]{m1,m2}) == 2 && grid.Items.Count == 2, "comparison shows real local difference rows");
            Check(grid.IsReadOnly && !grid.CanUserAddRows && !grid.CanUserDeleteRows &&
                grid.Columns.OfType<DataGridTextColumn>().Select(c => ((System.Windows.Data.Binding)c.Binding).Path.Path)
                    .SequenceEqual(new[] {"MapName","CellLabel","Point","StockDisplay","CurrentDisplay","DeltaDisplay","UnitCaption","PctDisplay"}),
                "comparison binds eight actual read-only presentation columns");
            filter.Text = "Нейтральная A";
            Check(grid.Items.Count == 1 && ((DiffRow)grid.Items[0]).CurrentDisplay == "1.00000001" &&
                summary.Text.Contains("1 из 2"), "real filter narrows rows but retains total");
            filter.Text = "Нет совпадений";
            Check(grid.Items.Count == 0 && summary.Text.Contains("Нет совпадений") &&
                view.Show(new[]{m1,m2}) == 2, "filter cannot change full rollback count or hide its meaning");
            filter.Clear();
            Check(grid.Items.Count == 2 && summary.Text == "2 изменённых ячеек", "clearing restores all comparison rows");
            m1.Values[0,0] = m1.Stock[0,0];
            Check(view.Show(new[]{m1}) == 0 && grid.Items.Count == 0 && summary.Text == "0 изменённых ячеек",
                "new local snapshot clears old comparison rows");
        }
        finally { Close(w); }
    }

    private static void VerifyReferenceCatalogPreviews()
    {
        // This is the exact independent production catalog window, linked as source;
        // it has only descriptive metadata, no project/engine/diagnostic source.
        var catalog = new ReferenceCatalogWindow { Width = 1500, Height = 880 };
        try
        {
            var root = (Grid)catalog.Content;
            // Rendering the content excludes Window chrome. Preserve the same themed backing brush.
            root.Background = catalog.Background;
            var tools = root.Children.OfType<WrapPanel>().Single();
            var kind = tools.Children.OfType<ComboBox>().Single(c =>
                AutomationProperties.GetName(c) == "Раздел справочника");
            var table = root.Children.OfType<DataGrid>().Single();
            Check(table.IsReadOnly && table.Columns.All(c => c.IsReadOnly) &&
                !table.CanUserAddRows && !table.CanUserDeleteRows,
                "catalog preview is read-only");
            Check(tools.Children.OfType<Button>().Any(c =>
                AutomationProperties.GetName(c) == "Открыть справочные таблицы стока B25" && c.IsEnabled),
                "reference catalog exposes the separate published table viewer");
            Check(ReferenceCatalog.All.Count == 151 && table.Items.Count == 151,
                "all 151 real descriptive reference entries available");
            Check(kind.SelectedIndex == 0, "default catalog starts with all entries");
            var confidence = tools.Children.OfType<ComboBox>().Single(c =>
                AutomationProperties.GetName(c) == "Доказательность справочника");
            var search = tools.Children.OfType<TextBox>().Single(c =>
                AutomationProperties.GetName(c) == "Поиск в справочнике KB44");
            var footer = root.Children.OfType<TextBlock>().Single();
            var details = (TextBlock)root.Children.OfType<ScrollViewer>().Single().Content;
            Check(table.Columns.Count == 12 && table.Columns.Cast<DataGridTextColumn>().Select(c => ((System.Windows.Data.Binding)c.Binding).Path.Path)
                .SequenceEqual(new[] { "Id", "ReferenceName", "StockDisplay", "Shape", "GeometryLabel", "RoleLabel", "NameBasisLabel",
                    "CandidateLabel", "Units", "AxisUnitsLabel", "AxisGroupsLabel", "Source" }), "all catalog columns including stock values and confidence are bound");
            Check(footer.Text.Contains("4 ряда ячеек в об/мин по XDF") && footer.Text.Contains("51 значение RAW") &&
                  footer.Text.Contains("Без детальной роли: 127"),
                "unresolved total visible");
            confidence.SelectedIndex = 2;
            Check(table.Items.Count == 24 && table.Items.Cast<ReferenceCatalogEntry>().All(x => x.RoleLimited),
                "confidence selector filters limited roles");
            kind.SelectedIndex = 3; confidence.SelectedIndex = 5;
            Check(table.Items.Count == 31, "combined unknown title constant filter");
            search.Text = "Константа 51";
            Check(table.Items.Count == 1 && ((ReferenceCatalogEntry)table.Items[0]).Ordinal == 51,
                "real search and confidence selector compose");
            Check(details.Text.Contains("Источник:") && details.Text.Contains("Константа 51"),
                "selected row shows original provenance");
            search.Text = "нет такого имени";
            Check(table.Items.Count == 0 && details.Text.Contains("Совпадений нет") && !details.Text.Contains("Константа 51") && footer.Text.Contains("Показано 0 / 151"),
                "empty selection clears old detail and counts");
            var reset = tools.Children.OfType<Button>().Single(c =>
                AutomationProperties.GetName(c) == "Сбросить поиск и фильтры справочника");
            reset.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
            Check(table.Items.Count == 151 && search.Text.Length == 0 && kind.SelectedIndex == 0 && confidence.SelectedIndex == 0,
                "one reset click restores complete original catalog");
            search.Text = "№87 об/мин";
            Check(table.Items.Count == 1 && ((ReferenceCatalogEntry)table.Items[0]).Ordinal == 87 &&
                details.Text.Contains("960 / 840 / 680 / 660"), "advertised search selects published row and displays stock evidence");
            search.Clear();
            confidence.SelectedItem = "Ось: об/мин по исторической сверке";
            Check(table.Items.Count == 49 && table.Items.Cast<ReferenceCatalogEntry>().All(x => x.HasRpmAxisEvidence),
                "real selector filters evidence for axis, not body");
            var priorRow = (ReferenceCatalogEntry)table.SelectedItem;
            reset.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
            Check(table.Items.Count == 151 && ReferenceEquals(table.SelectedItem, priorRow) && details.Text.Contains(priorRow.Id),
                "reset keeps the current row when it remains visible and refreshes details");
            double priorWidth = catalog.Width, priorHeight = catalog.Height;
            catalog.Width = catalog.MinWidth; catalog.Height = catalog.MinHeight;
            MeasureContent(catalog, "catalog compact controls");
            Check(MeasuredVisible(search) && MeasuredVisible(confidence) && MeasuredVisible(table) &&
                search.DesiredSize.Width <= tools.ActualWidth && confidence.DesiredSize.Width <= tools.ActualWidth &&
                table.HorizontalScrollBarVisibility == ScrollBarVisibility.Auto,
                "compact catalog keeps filter and scrollable table visible");
            catalog.Width = priorWidth; catalog.Height = priorHeight;


            if (_previewDirectory == null) return; // Required interaction checks above also run without PNG output.
            void CaptureSection(int index, ReferenceKind expectedKind, int expectedCount, string file)
            {
                // Use the original selector event, not a parallel list or reconstructed display.
                kind.SelectedIndex = index;
                Check(table.Items.Count == expectedCount && table.Items.Cast<object>().All(item =>
                    item is ReferenceCatalogEntry entry && entry.Kind == expectedKind &&
                    ReferenceCatalog.All.Any(row => ReferenceEquals(row, entry))),
                    "catalog selector displays original entries: " + file);
                table.ApplyTemplate();
                MeasureContent(catalog, "catalog rows " + file);
                table.ScrollIntoView(table.Items[0]);
                table.UpdateLayout();
                MeasureContent(catalog, "catalog first visible row " + file);
                // A PNG of an empty header is insufficient: demand a real measured generated row.
                Check(table.ItemContainerGenerator.ContainerFromIndex(0) is DataGridRow first &&
                    ReferenceEquals(first.Item, table.Items[0]) && MeasuredVisible(first),
                    "actual catalog row generated and measured: " + file);
                CapturePreview(catalog, file);
            }

            CaptureSection(1, ReferenceKind.StructuralMap, 99, "04-kb44-map-reference.png");
            CaptureSection(3, ReferenceKind.Constant, 51, "05-kb44-constant-reference.png");
        }
        finally { catalog.Close(); }
    }

    private static void VerifyEditorMapTrackingSourceSwitch()
    {
        // Actual editor surface and the same projection called by MainWindow.
        // Inputs are neutral UI fixtures, not a virtual runtime or live samples.
        var owner = CalibrationMap.CreateDemoMaps()[0];
        var another = CalibrationMap.CreateDemoMaps()[0];
        var surface = new MotronicStudio.Wpf.Controls.Surface3DControl();
        LocalEditorMapPoint Apply(string source, bool current, CalibrationMap map, int row, int column)
        {
            var point = LocalEditorMapPoint.Project(source, current, owner, map, row, column);
            surface.UpdateState(map, 0, 0, point.Row, point.Column, point.Reason);
            return point;
        }
        bool Unavailable(LocalEditorMapPoint point) => point.Row == -1 && point.Column == -1 &&
            surface.ToolTip?.ToString()?.Contains("Трекинг: UNAVAILABLE") == true;
        var first = Apply("MODEL", true, owner, 0, 1);
        Check(first.Row == 0 && first.Column == 1 &&
            surface.ToolTip?.ToString()?.Contains("PLANT_ONLY") == true,
            "only exact current model-map owner admits model cell");
        var foreign = Apply("MODEL", true, another, 0, 1);
        Check(Unavailable(foreign), "equal shape and ID do not prove a model map owner");
        Apply("MODEL", true, owner, 0, 1);
        var virtualPoint = Apply("VIRTUAL", true, owner, 0, 1);
        Check(Unavailable(virtualPoint) && virtualPoint.Reason.Contains("VIRTUAL") &&
            surface.ToolTip?.ToString()?.Contains("PLANT_ONLY") == false,
            "virtual source clears preceding model trace even with apparent current model coordinates");
        Check(Unavailable(Apply("VIRTUAL", true, another, 0, 1)),
            "virtual source never lights an arbitrary selected map");
        Check(Unavailable(Apply("MODEL", false, owner, 0, 1)),
            "return to model awaits a fresh observation, not a cached point");
        Check(Unavailable(Apply("MODEL", true, owner, -1, 0)) &&
            Unavailable(Apply("MODEL", true, owner, owner.Rows, owner.Cols)),
            "invalid model cell is absent, never clamped");
        Check(Apply("MODEL", true, owner, 1, 2).Column == 2 &&
            surface.ToolTip?.ToString()?.Contains("PLANT_ONLY") == true,
            "new exact local observation restores local tracking only");
    }

    private static void VerifyPublishedStockMapsPreview()
    {
        // Only immutable published observations, never a binary, editable map,
        // external session or model trace.
        var view = new PublishedStockMapsWindow(27) { Width = 1600, Height = 900 };
        try
        {
            var root = (DockPanel)((Border)view.Content).Child;
            root.Background = view.Background;
            var workspace = root.Children.OfType<Grid>().Single();
            var left = workspace.Children.OfType<DockPanel>().First();
            var right = workspace.Children.OfType<DockPanel>().Last();
            var search = left.Children.OfType<StackPanel>().Single().Children.OfType<TextBox>().Single();
            var list = left.Children.OfType<ListBox>().Single();
            var table = right.Children.OfType<DataGrid>().Single();
            var header = right.Children.OfType<StackPanel>().Single();
            var legend = header.Children.OfType<Border>().Single();
            var legendText = header.Children.OfType<TextBlock>().Single(t =>
                AutomationProperties.GetName(t) == "Минимум и максимум выбранной карты RAW");
            var selected = header.Children.OfType<TextBlock>().Single(t =>
                AutomationProperties.GetName(t) == "Выбранная ячейка справочника");
            var expander = right.Children.OfType<Expander>().Single();
            var plot = (PublishedStockMapPlot)expander.Content;
            var plotMode = ((WrapPanel)expander.Header).Children.OfType<ComboBox>().Single();
            Check(plotMode.IsEnabled && plotMode.SelectedIndex == 0, "matrix initially offers the original 3D / 2D row modes");
            Check(list.Items.Count == 99 && list.SelectedIndex == 26 &&
                table.Items.Count == 16 && table.Columns.Count == 13,
                "99 reference maps selectable; actual selected 16×12 table with both axes");
            Check(table.IsReadOnly && !table.CanUserAddRows && !table.CanUserDeleteRows &&
                !table.CanUserSortColumns && table.Columns.All(c => c.IsReadOnly) &&
                table.SelectionUnit == DataGridSelectionUnit.Cell,
                "published numeric table cannot modify or reorder observations; selection is cell-only");
            var stock = PublishedStockMapCatalog.All.Single(x => x.Ordinal == 27);
            var range = PublishedStockMapRange.Of(stock);
            Check(range.Minimum == 128 && range.Maximum == 143 &&
                legend.Background is LinearGradientBrush gradient && gradient.GradientStops.Count == 6 &&
                gradient.GradientStops[0].Color == LocalMapHeat.Fill(0) &&
                gradient.GradientStops[^1].Color == LocalMapHeat.Fill(1) &&
                legendText.Text.Contains("min 128") && legendText.Text.Contains("max 143"),
                "legend uses current published RAW range and actual local spectrum");

            // Real DataGridTextColumn binding, realized cell color and readable ink.
            // No generated image or alternative table implementation.
            (DataGridCell Cell, TextBlock Text) Realize(int row, int col)
            {
                table.ApplyTemplate();
                MeasureContent(view, "published stock colored RAW matrix");
                table.ScrollIntoView(table.Items[row], table.Columns[col + 1]); table.UpdateLayout();
                MeasureContent(view, "published stock RAW measured cell");
                var text = table.Columns[col + 1].GetCellContent(table.Items[row]) as TextBlock
                    ?? throw new InvalidOperationException("No realized published cell text");
                DependencyObject? parent = text;
                while (parent != null && parent is not DataGridCell) parent = VisualTreeHelper.GetParent(parent);
                return (parent as DataGridCell ?? throw new InvalidOperationException("No realized cell"), text);
            }
            static double Luminance(Color x)
            {
                static double Lin(byte c) { double s = c / 255.0; return s <= .04045 ? s / 12.92 : Math.Pow((s + .055) / 1.055, 2.4); }
                return .2126 * Lin(x.R) + .7152 * Lin(x.G) + .0722 * Lin(x.B);
            }
            void VerifyCell(PublishedStockMapTable map, int row, int col)
            {
                var (cell, text) = Realize(row, col);
                var color = PublishedStockMapRange.Of(map).Paint(map.Cell(row, col));
                if (cell.Background is not SolidColorBrush bg || text.Foreground is not SolidColorBrush ink)
                    throw new InvalidOperationException("Missing RAW heat or ink brush");
                double a = Luminance(bg.Color), b = Luminance(ink.Color);
                Check(text.Text == map.Cell(row, col).ToString() && MeasuredVisible(text) &&
                    bg.Color == color && (Math.Max(a,b) + .05) / (Math.Min(a,b) + .05) >= 4.5,
                    "actual measured WPF numeric value, heat color and sufficient text contrast");
            }
            VerifyCell(stock, 0, 0);
            int maxAt = stock.Cells.ToList().IndexOf(range.Maximum);
            int mr = maxAt / stock.Columns, mc = maxAt % stock.Columns;
            VerifyCell(stock, mr, mc);
            var target = new DataGridCellInfo(table.Items[mr], table.Columns[mc + 1]);
            table.SelectedCells.Clear(); table.CurrentCell = target;
            if (!table.SelectedCells.Contains(target)) table.SelectedCells.Add(target);
            VerifyCell(stock, mr, mc);
            var selectedVisual = Realize(mr, mc).Cell;
            Check(selectedVisual.IsSelected && selectedVisual.BorderThickness.Left >= 2 &&
                selectedVisual.BorderBrush is SolidColorBrush outline && outline.Color == Color.FromRgb(255,223,82) &&
                selected.Text.Contains($"значение RAW {range.Maximum}") && plot.SelectedRow == mr && plot.SelectedColumn == mc &&
                ReferenceEquals(plot.Table, stock) && plot.PlotKind == "SURFACE_RAW",
                "selected high cell keeps heat fill, receives explicit outline and same-node static surface cursor");
            Check(MeasuredVisible(plot), "actual offscreen static 3D surface has a measured viewport");

            // Studio v2 had a selectable row curve for a full matrix as well as its 3D view.
            plotMode.SelectedIndex = 1;
            MeasureContent(view, "published matrix selected row 2D curve");
            Check(plot.PlotKind == "ROW_CURVE_RAW" && MeasuredVisible(plot) &&
                plot.SelectedRow == mr && plot.SelectedColumn == mc &&
                plot.CurveValues.SequenceEqual(Enumerable.Range(0, stock.Columns).Select(c => stock.Cell(mr, c))),
                "2D row plot uses the exact selected row in the same immutable matrix");
            var other = new DataGridCellInfo(table.Items[0], table.Columns[2]);
            table.SelectedCells.Clear(); table.CurrentCell = other;
            if (!table.SelectedCells.Contains(other)) table.SelectedCells.Add(other);
            Check(plot.SelectedRow == 0 && plot.SelectedColumn == 1 &&
                plot.CurveValues.SequenceEqual(Enumerable.Range(0, stock.Columns).Select(c => stock.Cell(0, c))),
                "changing the selected cell changes the 2D row and marker without changing values");
            if (_previewDirectory != null) CapturePreview(view, "16-stock-B25-published-row-curve.png");
            table.SelectedCells.Clear();
            Check(plot.CurveValues.Count == 0 && plot.SelectedRow == -1, "no numeric cell leaves no stale 2D row");
            plotMode.SelectedIndex = 0;
            Check(plot.PlotKind == "SURFACE_RAW" && ReferenceEquals(plot.Table, stock), "return to full 3D surface");
            expander.IsExpanded = false;
            MeasureContent(view, "published map with collapsed static plot");
            Check(MeasuredVisible(table) && table.Items.Count == 16, "collapse plot retains actual colored matrix");
            expander.IsExpanded = true;
            var first = new DataGridCellInfo(table.Items[0], table.Columns[1]);
            table.SelectedCells.Clear(); table.CurrentCell = first;
            if (!table.SelectedCells.Contains(first)) table.SelectedCells.Add(first);
            VerifyCell(stock, 0, 0);
            if (_previewDirectory != null) CapturePreview(view, "14-stock-B25-published-raw-table.png");

            search.Text = "#87";
            var curve = PublishedStockMapCatalog.All.Single(x => x.Ordinal == 87);
            Check(list.Items.Count == 1 && table.Items.Count == 4 && table.Columns.Count == 2 &&
                ReferenceEquals(plot.Table, curve) && plot.PlotKind == "CURVE_RAW" &&
                !plotMode.IsEnabled && plotMode.SelectedIndex == 0 && plot.CurveValues.SequenceEqual(curve.Cells),
                "search selects real 4×1 curve, disables matrix modes and plots its actual values");
            VerifyCell(curve, 0, 0);
            if (_previewDirectory != null) CapturePreview(view, "15-stock-B25-published-raw-curve.png");

            search.Text = "#8";
            var equal = PublishedStockMapCatalog.All.Single(x => x.Ordinal == 8);
            var equalRange = PublishedStockMapRange.Of(equal);
            VerifyCell(equal, 0, 0);
            Check(!equalRange.HasSpread && legend.Background is SolidColorBrush neutral &&
                neutral.Color == LocalMapHeat.Fill(double.NaN) &&
                legendText.Text.Contains("нейтральный") && ReferenceEquals(plot.Table, equal),
                "constant RAW table is neutral with explicit legend, not red/blue extreme");
            search.Text = "несуществующая карта";
            Check(list.Items.Count == 0 && table.Items.Count == 0 && table.Columns.Count == 0 &&
                legend.Background == null && selected.Text.Length == 0 && plot.Table == null &&
                !plotMode.IsEnabled && plot.CurveValues.Count == 0,
                "empty search clears old colors, numeric cells, plot and row controls");
            search.Clear();
            Check(list.Items.Count == 99, "clearing published table search restores all 99");
            search.Text = "#27";
            Check(list.Items.Count == 1 && table.Items.Count == 16 && table.Columns.Count == 13 &&
                ReferenceEquals(plot.Table, stock) && plotMode.IsEnabled && plotMode.SelectedIndex == 0,
                "search returns exact 16×12 matrix and matching plot again");
        }
        finally { view.Close(); }
    }

    // Local, read-only file acceptance using the same importers as MainWindow. No engine or transport.
    private static void VerifyStockLocalProject(string directory)
    {
        const string referenceSha = "57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822";
        string dir = Path.Combine(AppContext.BaseDirectory, "offline-stock");
        string xdf = Path.Combine(dir, "7951_B25_MAF_IDLE_INSPECT.xdf");
        var bytes = XdfBinaryLoader.LoadBinary(Path.Combine(dir, "7951.bin"), out string sha, out bool stock);
        if (!stock || bytes.Length != 32768 || !referenceSha.Equals(sha, StringComparison.OrdinalIgnoreCase))
            throw new InvalidDataException("Offline preview rejected: stock 7951 SHA or length mismatch.");
        var project = XdfBinaryLoader.LoadXdf(xdf, bytes);
        Check(project.Maps.Count == 2 && project.SkippedCount == 0, "stock 7951 / inspection XDF: exactly two local tables");
        var idle = project.Maps.Single(m => m.Name.StartsWith("Idle-speed comparison", StringComparison.Ordinal));
        var maf = project.Maps.Single(m => m.Name.StartsWith("MAF transfer lookup", StringComparison.Ordinal));
        Check(idle.Rows == 1 && idle.Cols == 4 && idle.Values.Cast<double>().SequenceEqual(new double[] {960,840,680,660}),
            "stock 7951: four idle comparison values in XDF units, not live RPM");
        Check(maf.Rows == 1 && maf.Cols == 256 && maf.Values.Cast<double>().All(double.IsFinite),
            "stock 7951: all 256 MAF lookup cells, not a kg/h measurement");
        Check(project.Maps.All(m => m.IsBinaryBacked && m.CountModified() == 0), "both local tables untouched");
        var w = Open(Path.Combine(directory, "stock-offline-layout.xml"));
        try
        {
            Resize(w, 1500, 880);
            foreach (string view in new[] { "ViewLog", "ViewDiag", "ViewDiff" })
                Find<FrameworkElement>(w, view).Visibility = Visibility.Collapsed;
            Find<FrameworkElement>(w, "ViewTune").Visibility = Visibility.Visible;
            Find<FrameworkElement>(w, "ProjectLandingPane").Visibility = Visibility.Collapsed;
            Find<FrameworkElement>(w, "MapActionsToolbar").IsEnabled = false;
            Find<TextBlock>(w, "PlantStateText").Text = "ОФЛАЙН · ЭБУ и двигатель не запущены";
            Find<TextBlock>(w, "BinStatusText").Text = "7951.bin · SHA-256 " + sha.Substring(0, 12) + "…";
            Find<TextBlock>(w, "ProjectStatusText").Text = "Локальный проект · B25 MAF / idle XDF · 2 таблицы";
            var list = Find<ListBox>(w, "MapListBox");
            var table = Find<Grid>(w, "CalTableGrid");
            foreach (var m in project.Maps) list.Items.Add(m.Name);
            var band = Find<Border>(w, "MapOverviewBand");
            var host = Find<Border>(w, "MapOverviewHost");
            var caption = Find<TextBlock>(w, "MapOverviewCaption");
            Check(band.Visibility == Visibility.Collapsed && host.Child == null, "no local map means no plot");
            var matrix = new CalibrationMap { Id="overview-fixture", Group="layout", Name="Нейтральная матрица",
                Unit="", Step=1, Decimals=0, Min=0, Max=20, Is1D=false, XLabel="X", YLabel="Y",
                XAxis=new double[] {1,2,3}, YAxis=new double[] {1,2}, Values=new double[,] {{2,3,1},{6,5,4}},
                Stock=new double[,] {{2,3,1},{6,5,4}} };
            InlineMapOverview.Show(band, host, caption, matrix, 1, 1);
            Check(host.Child is MotronicStudio.Wpf.Controls.Surface3DControl && caption.Text.Contains("2×3"),
                "2D matrix selects the existing surface with its true dimensions");
            foreach (var m in new[] { idle, maf })
            {
                list.SelectedItem = m.Name;
                InlineMapOverview.Show(band, host, caption, m, 0, m.Cols - 1);
                Check(host.Child is MotronicStudio.Wpf.Controls.Curve2DControl && !host.IsHitTestVisible &&
                    caption.Text.Contains(m.DimensionLabel), "stock vector uses a read-only curve, not a flat surface");
                Find<TextBlock>(w, "ActiveMapHeader").Text = m.Name + " · " + m.DimensionLabel;
                Find<TextBlock>(w, "SelectionInfo").Text = "Офлайн-значения из файла · не телеметрия";
                Find<TextBlock>(w, "MapValueOverview").Text = m.LocalNumericSummary(true, true);
                table.Children.Clear(); table.RowDefinitions.Clear(); table.ColumnDefinitions.Clear();
                table.RowDefinitions.Add(new RowDefinition { Height = new GridLength(38) });
                table.RowDefinitions.Add(new RowDefinition { Height = new GridLength(38) });
                bool xKnown = m.XAxisLabelsComplete && m.XAxis.Length == m.Cols && m.XAxis.All(double.IsFinite);
                double lo = m.Values.Cast<double>().Min(), hi = m.Values.Cast<double>().Max();
                void Column(string axis, string cell)
                {
                    int col = table.ColumnDefinitions.Count;
                    table.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(col == 0 ? 105 : 64) });
                    for (int r = 0; r < 2; r++)
                    {
                        var label = new TextBlock { Text = r == 0 ? axis : cell, FontSize = 15,
                            Foreground = (Brush)w.FindResource("TextBrush"), HorizontalAlignment = HorizontalAlignment.Center,
                            VerticalAlignment = VerticalAlignment.Center };
                        Color? fill = col > 0 && r == 1 && hi > lo
                            ? LocalMapHeat.Fill((m.Values[0, col-1] - lo) / (hi - lo)) : null;
                        if (fill.HasValue) label.Foreground = LocalMapHeat.Ink(fill.Value);
                        var box = new Border { Child = label, BorderThickness = new Thickness(1),
                            BorderBrush = (Brush)w.FindResource("BorderBrush"),
                            Background = fill.HasValue ? new SolidColorBrush(fill.Value) :
                                (Brush)w.FindResource(r == 0 ? "Panel2Brush" : "InstrumentBrush") };
                        Grid.SetRow(box, r); Grid.SetColumn(box, col); table.Children.Add(box);
                    }
                }
                Column(xKnown ? "Ось X (XDF)" : "Индекс", ReferenceEquals(m, idle) ? "RPM (XDF)" : "RAW");
                for (int c = 0; c < m.Cols; c++)
                    Column(xKnown ? m.XAxis[c].ToString("G", System.Globalization.CultureInfo.InvariantCulture) : "#" + c,
                        CalibrationMap.FormatLocalValue(m.Values[0, c], m.Decimals));
                MeasureContent(w, "local stock " + m.Name);
                Check(table.Children.Count == 2*(m.Cols+1) && MeasuredVisible((FrameworkElement)table.Children[3]),
                    "all file cells present and first numeric cell arranged for " + m.Name);
                Check(MeasuredVisible(host) && host.ActualHeight >= 80 && host.ActualWidth >= 100,
                    "the overview reaches the actual plot renderer's minimum extent");
                if (_previewDirectory != null)
                    CapturePreview(w, ReferenceEquals(m, idle) ? "12-stock-7951-idle-xdf-offline.png" : "13-stock-7951-maf-xdf-offline.png");
            }
            Resize(w, 1024, 640);
            Check(Find<FrameworkElement>(w, "ChartPane").Visibility == Visibility.Collapsed &&
                MeasuredVisible(host) && host.ActualHeight >= 80 &&
                Find<ScrollViewer>(w, "CalTableScroll").ActualHeight >= 90,
                "compact map keeps both the real table and inline plot even with side graphs hidden");
            InlineMapOverview.Show(band, host, caption, null, 0, 0);
            Check(host.Child == null && band.Visibility == Visibility.Collapsed, "clearing map drops the last plot");
        }
        finally { w.Close(); }
    }

    // Optional isolated visual exercise, not MainWindow code-behind. The only populated
    // numeric controls are a unitless neutral fixture in the existing table Grid. None of
    // these values are calibrations, measurements, or a source publication.
    private static void CaptureAllWorkspacePreviews(string directory)
    {
        if (_previewDirectory == null) return;
        var w = Open(Path.Combine(directory, "preview-layout.xml"));
        try
        {
            Resize(w, 1500, 880);
            var views = new[] { "ViewTune", "ViewLog", "ViewDiag", "ViewDiff" }
                .Select(name => Find<FrameworkElement>(w, name)).ToArray();
            void SelectVisual(int tab)
            {
                for (int i = 0; i < views.Length; i++)
                    views[i].Visibility = i == tab ? Visibility.Visible : Visibility.Collapsed;
                MeasureContent(w, "isolated workspace " + tab);
                Check(views.Count(v => v.Visibility == Visibility.Visible) == 1 && MeasuredVisible(views[tab]),
                    "exactly one actual XAML workspace measured " + tab);
            }

            var banner = Find<TextBlock>(w, "PlantStateText");
            banner.Text = "Изолированный WPF-просмотр · ЭБУ, модель и измерения отсутствуют";
            Find<TextBlock>(w, "ProjectStatusText").Text = "Проект не открыт · только просмотр компоновки";
            Find<TextBlock>(w, "BinStatusText").Text = "BIN/XDF не загружены · нейтральная матрица";

            SelectVisual(0);
            var table = Find<Grid>(w, "CalTableGrid");
            var list = Find<ListBox>(w, "MapListBox");
            Check(table.Children.Count == 0 && list.Items.Count == 0 && table.RowDefinitions.Count == 0 &&
                  table.ColumnDefinitions.Count == 0, "isolated source is empty before neutral table preview");
            Find<FrameworkElement>(w, "MapActionsToolbar").IsEnabled = false;
            Find<FrameworkElement>(w, "ProjectLandingPane").Visibility = Visibility.Collapsed;
            Find<TextBlock>(w, "ActiveMapHeader").Text = "ТЕСТОВАЯ МАТРИЦА 3×4 · не данные ЭБУ";
            Find<TextBlock>(w, "SelectionInfo").Text = "Нейтральные числа для проверки компоновки";
            Find<TextBlock>(w, "MapValueOverview").Text = "Ячейки: 1 … 12 · без единиц · оси: индексы";
            list.Items.Add("Тестовая матрица (без единиц)");
            list.SelectedIndex = 0;
            for (int row = 0; row < 4; row++) table.RowDefinitions.Add(new RowDefinition { Height = new GridLength(30) });
            for (int col = 0; col < 5; col++) table.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(80) });
            for (int row = 0; row < 4; row++)
                for (int col = 0; col < 5; col++)
                {
                    bool header = row == 0 || col == 0;
                    string label = row == 0 && col == 0 ? "Y / X" : row == 0 ? "#" + col : col == 0 ? "#" + row :
                        ((row - 1) * 4 + col).ToString(System.Globalization.CultureInfo.InvariantCulture);
                    var value = new TextBlock { Text = label, FontSize = 13,
                        FontFamily = new FontFamily("Consolas"), HorizontalAlignment = HorizontalAlignment.Center,
                        VerticalAlignment = VerticalAlignment.Center };
                    var cell = new Border { Child = value, BorderThickness = new Thickness(1),
                        Background = (Brush)w.FindResource(header ? "Panel2Brush" : "InstrumentBrush"),
                        BorderBrush = (Brush)w.FindResource("BorderBrush") };
                    value.Foreground = header ? (Brush)w.FindResource("TextBrush") : Brushes.White;
                    Grid.SetRow(cell, row);
                    Grid.SetColumn(cell, col);
                    table.Children.Add(cell);
                }
            var fixture = new CalibrationMap { Id="layout-grid", Group="layout", Name="Нейтральная матрица",
                Unit="", Step=1, Decimals=0, Min=1, Max=12, Is1D=false, XLabel="X", YLabel="Y",
                XAxis=new double[] {1,2,3,4}, YAxis=new double[] {1,2,3},
                Stock=new double[,] {{1,2,3,4},{5,6,7,8},{9,10,11,12}},
                Values=new double[,] {{1,2,3,4},{5,6,7,8},{9,10,11,12}} };
            InlineMapOverview.Show(Find<Border>(w,"MapOverviewBand"), Find<Border>(w,"MapOverviewHost"),
                Find<TextBlock>(w,"MapOverviewCaption"), fixture, 1, 1);
            foreach (Border tile in table.Children)
            {
                int r = Grid.GetRow(tile)-1, c = Grid.GetColumn(tile)-1;
                if (r < 0 || c < 0) continue;
                var fill = LocalMapHeat.Fill((fixture.Values[r,c] - 1) / 11);
                tile.Background = new SolidColorBrush(fill);
                ((TextBlock)tile.Child).Foreground = LocalMapHeat.Ink(fill);
            }
            MeasureContent(w, "neutral numeric table fixture");
            Check(table.Children.Count == 20 && table.Children.Cast<Border>().All(MeasuredVisible) &&
                table.Children.Cast<Border>().Select(c => ((TextBlock)c.Child).Text).Contains("12"),
                "all 20 neutral cells and numeric fixture arranged");
            Check(Find<TextBlock>(w, "ActiveMapHeader").Text.Contains("не данные ЭБУ"),
                "numeric fixture visibly labelled not ECU values");
            CapturePreview(w, "06-maps-neutral-test-matrix.png");

            SelectVisual(1);
            Check(MeasuredVisible(Find<FrameworkElement>(w, "LogOptionsPane")) &&
                  Find<TextBlock>(w, "AtStatsText").Text.EndsWith(": 0") &&
                  Find<TextBlock>(w, "LogRecText").Text.Contains("остановлена"),
                "logger and AutoTune remain empty, original WPF panels");
            CapturePreview(w, "07-logger-autotune-isolated-empty.png");
            SelectVisual(2);
            Check(Find<ItemsControl>(w, "NamedDiagnosticRows").Items.Count == 0 &&
                  Find<TextBlock>(w, "NamedDiagnosticStatusText").Text.StartsWith("UNAVAILABLE") &&
                  Find<TextBlock>(w, "DtcStatusText").Text.StartsWith("UNAVAILABLE"),
                "diagnostic preview contains no simulated results");
            Check(Find<DataGrid>(w, "JobStatusGrid").Items.Count == 34 &&
                  Find<TextBlock>(w, "JobStatusHeader").Text.StartsWith("UNAVAILABLE"),
                  "diagnostic tab preview contains 34 unavailable catalog rows, not execution evidence");
            CapturePreview(w, "08-diagnostics-isolated-unavailable.png");
            SelectVisual(3);
            Check(Find<DataGrid>(w, "DiffGrid").Items.Count == 0 &&
                Find<TextBlock>(w, "DiffSummaryText").Text == "0 изменённых ячеек",
                "comparison is an empty original table");
            CapturePreview(w, "09-compare-isolated-empty.png");

            // The real layout ContextMenu is built by the linked production controller.
            // Never open a native popup here; keep the other previews even if a detached
            // ContextMenu cannot be measured/rendered on this runner.
            CaptureDetachedMenuPreview(w);
        }
        finally { Close(w); }
    }

    private static void CaptureDetachedMenuPreview(Window w)
    {
        var menu = Find<Button>(w, "LayoutButton").ContextMenu ?? throw new InvalidOperationException("missing actual layout menu");
        Check(!menu.IsOpen && menu.Items.OfType<MenuItem>().Any(i => i.Header?.ToString() == "Приборы"),
            "real layout menu exists, no native popup");
        const string name = "10-layout-menu-isolated-no-popup.png";
        try
        {
            Check(PresentationSource.FromVisual(menu) == null, "menu is offscreen");
            menu.ApplyTemplate();
            menu.Measure(new Size(520, 850));
            double width = Math.Ceiling(menu.DesiredSize.Width), height = Math.Ceiling(menu.DesiredSize.Height);
            Check(width > 0 && height > 0 && width <= 520 && height <= 850, "actual detached menu measured");
            menu.Arrange(new Rect(0, 0, width, height));
            menu.UpdateLayout();
            Check(!menu.IsOpen && menu.Items.OfType<MenuItem>().Any(MeasuredVisible),
                "actual menu item arranged without opening popup");
            CapturePreviewElement(menu, name);
        }
        catch (Exception e)
        {
            string path = Path.Combine(_previewDirectory!, name);
            if (File.Exists(path)) File.Delete(path);
            Console.WriteLine("PREVIEW NOT_RUN: detached layout menu render unavailable; native popup not opened (" + e.GetType().Name + " " + e.Message + ")");
        }
    }

    private static void CaptureMainPreview(Window w, string name)
    {
        if (_previewDirectory == null) return;
        // Existing presentation labels clarify that this is a neutral XAML-only preview.
        // Do not fill the empty catalog/table/gauges/plot placeholders or start any source.
        var banner = Find<TextBlock>(w, "PlantStateText");
        var catalog = Find<TextBlock>(w, "BinStatusText");
        string priorBanner = banner.Text, priorCatalog = catalog.Text;
        try
        {
            banner.Text = "Изолированный WPF-просмотр · без подключения, модели и измерений";
            catalog.Text = "BIN/XDF не загружены · таблица пуста";
            CapturePreview(w, name);
        }
        finally
        {
            banner.Text = priorBanner;
            catalog.Text = priorCatalog;
            MeasureContent(w, "restore preview-only labels");
        }
    }

    private static void CapturePreview(Window w, string name)
    {
        if (_previewDirectory == null) return;
        Check(_layoutOnly && !w.IsVisible && PresentationSource.FromVisual(w) == null,
            "preview must use an unshown WPF view without a presentation source");
        MeasureContent(w, "capture " + name);
        CapturePreviewElement((FrameworkElement)w.Content, name);
    }

    private static void CapturePreviewElement(FrameworkElement content, string name)
    {
        Check(_previewDirectory != null && _layoutOnly && PresentationSource.FromVisual(content) == null,
            "preview element cannot be a native visible view");
        int width = checked((int)Math.Ceiling(content.ActualWidth));
        int height = checked((int)Math.Ceiling(content.ActualHeight));
        Check(width > 0 && height > 0 && width <= 4096 && height <= 4096, "bounded preview dimensions");
        var bitmap = new RenderTargetBitmap(width, height, 96, 96, PixelFormats.Pbgra32);
        bitmap.Render(content);
        // A blank or uniform offscreen render is not a screenshot. Fail rather than fake one.
        int stride = checked(width * 4);
        byte[] pixels = new byte[checked(stride * height)];
        bitmap.CopyPixels(pixels, stride, 0);
        var colors = new HashSet<int>();
        int opaque = 0;
        for (int i = 0; i < pixels.Length; i += 4)
        {
            if (pixels[i + 3] >= 250) ++opaque;
            if (colors.Count < 128 && pixels[i + 3] >= 250)
                colors.Add(pixels[i] | pixels[i + 1] << 8 | pixels[i + 2] << 16);
        }
        Check(opaque > width * height / 2 && colors.Count >= 32, "offscreen render missing or uniform: " + name);
        var encoder = new PngBitmapEncoder();
        encoder.Frames.Add(BitmapFrame.Create(bitmap));
        using var encoded = new MemoryStream();
        encoder.Save(encoded);
        byte[] png = encoded.ToArray();
        Check(png.Length > 8 && png.Take(8).SequenceEqual(new byte[] { 137,80,78,71,13,10,26,10 }),
            "valid PNG signature: " + name);
        string path = Path.Combine(_previewDirectory, name);
        using (var output = new FileStream(path, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            output.Write(png, 0, png.Length);
        Console.WriteLine($"PREVIEW: {name} ({width}x{height}, isolated XAML, no device/model)");
    }

    private static void VerifyLocalBackup(string directory)
    {
        string folder = Path.Combine(directory, "neutral-backup");
        Directory.CreateDirectory(folder);
        string destination = Path.Combine(folder, "text.json");
        LocalDraftBackup.SaveText(destination, "{\"value\":1}");
        Check(File.ReadAllText(destination) == "{\"value\":1}", "local text initially saved");
        // Windows sharing rules deny replacement while the prior file is locked.
        bool blocked = false;
        using (var hold = new FileStream(destination, FileMode.Open, FileAccess.Read, FileShare.None))
        {
            try { LocalDraftBackup.SaveText(destination, "{\"value\":2}"); }
            catch (Exception ex) when (ex is IOException or UnauthorizedAccessException) { blocked = true; }
        }
        Check(blocked && File.ReadAllText(destination) == "{\"value\":1}" &&
              !Directory.EnumerateFiles(folder, ".motronic-draft-*.tmp").Any(), "failed replacement preserves previous backup and cleans staging file");
        LocalDraftBackup.SaveText(destination, "{\"value\":3}");
        Check(File.ReadAllText(destination) == "{\"value\":3}" &&
              !Directory.EnumerateFiles(folder, ".motronic-draft-*.tmp").Any(), "unlocked text replacement succeeds with no staging file");
    }

    // Only this exact, passive panel on this exact list belongs in the isolated loader.
    private static bool IsNamedRowsPanelProperty(XElement el)
    {
        if (el.Name != P + "ItemsControl.ItemsPanel" || el.HasAttributes ||
            el.Parent?.Name != P + "ItemsControl" || (string?)el.Parent.Attribute(X + "Name") != "NamedDiagnosticRows")
            return false;
        var templates = el.Elements().ToArray();
        if (templates.Length != 1 || templates[0].Name != P + "ItemsPanelTemplate" || templates[0].HasAttributes)
            return false;
        var grids = templates[0].Elements().ToArray();
        return grids.Length == 1 && grids[0].Name == P + "UniformGrid" && !grids[0].HasElements &&
            grids[0].Attributes().Count() == 1 && (string?)grids[0].Attribute("Columns") == "2" &&
            !el.DescendantNodes().OfType<XText>().Any(t => !string.IsNullOrWhiteSpace(t.Value));
    }

    private static void VerifyNamedRowsPanelGuard(XElement root)
    {
        var list = root.Descendants(P + "ItemsControl").Single(e => (string?)e.Attribute(X + "Name") == "NamedDiagnosticRows");
        var candidate = list.Elements(P + "ItemsControl.ItemsPanel").Single();
        Check(IsNamedRowsPanelProperty(candidate), "two-column named diagnostic card panel is admitted");
        var changed = new XElement(list);
        changed.Descendants(P + "UniformGrid").Single().SetAttributeValue("Columns", "3");
        Check(!IsNamedRowsPanelProperty(changed.Elements(P + "ItemsControl.ItemsPanel").Single()), "other geometry rejected");
        changed = new XElement(list);
        changed.SetAttributeValue(X + "Name", "OtherItems");
        Check(!IsNamedRowsPanelProperty(changed.Elements(P + "ItemsControl.ItemsPanel").Single()), "panel on another list rejected");
        changed = new XElement(list);
        changed.Descendants(P + "UniformGrid").Single().SetAttributeValue("DataContext", "unexpected");
        Check(!IsNamedRowsPanelProperty(changed.Elements(P + "ItemsControl.ItemsPanel").Single()), "panel with extra property rejected");
        changed = new XElement(list);
        changed.Descendants(P + "UniformGrid").Single().Add(new XElement(P + "Border"));
        Check(!IsNamedRowsPanelProperty(changed.Elements(P + "ItemsControl.ItemsPanel").Single()), "additional panel content rejected");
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
            if ((string?)root.Attribute(X + "Class") == "MotronicStudio.Wpf.MainWindow")
                VerifyNamedRowsPanelGuard(root);
            root.Attribute(X + "Class")?.Remove();
            foreach (var el in root.DescendantsAndSelf().ToArray())
            {
                foreach (var attr in el.Attributes().Where(a => !a.IsNamespaceDeclaration && a.Name.Namespace == XNamespace.None && Events.Contains(a.Name.LocalName)).ToArray())
                    attr.Remove();
                if (el.Attribute("ScrollChanged") is { } tableScroll)
                {
                    Check(el.Name == P + "ScrollViewer" && (string?)el.Attribute(X + "Name") == "CalTableScroll" &&
                          tableScroll.Value == "CalTableScroll_ScrollChanged", "known map-header presentation scroll handler");
                    tableScroll.Remove();
                }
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
            // The new named-diagnostic list is a neutral ItemsControl with an empty data template.
            // Permit only this exact visual subtree; do not globally admit arbitrary item controls,
            // templates or data providers into the isolated XAML loader.
            bool namedList = el.Name == P + "ItemsControl" && (string?)el.Attribute(X + "Name") == "NamedDiagnosticRows" &&
                el.Attribute("ItemsSource") == null && el.Attribute("DataContext") == null &&
                el.Elements().Select(x => x.Name).SequenceEqual(new[] { P + "ItemsControl.ItemsPanel", P + "ItemsControl.ItemTemplate" });
            namedList |= IsNamedRowsPanelProperty(el);
            bool namedTemplateProperty = el.Name == P + "ItemsControl.ItemTemplate" &&
                el.Parent?.Name == P + "ItemsControl" && (string?)el.Parent.Attribute(X + "Name") == "NamedDiagnosticRows" &&
                el.Elements().Select(x => x.Name).SequenceEqual(new[] { P + "DataTemplate" });
            bool namedTemplate = el.Name == P + "DataTemplate" && el.Parent?.Name == P + "ItemsControl.ItemTemplate" &&
                el.Parent.Parent?.Name == P + "ItemsControl" && (string?)el.Parent.Parent.Attribute(X + "Name") == "NamedDiagnosticRows" &&
                !el.HasAttributes && el.Elements().Select(x => x.Name).SequenceEqual(new[] { P + "Border" });
            bool engineDrawing = file == "EngineWindow.source.xaml" && stripMainWindow && el.Name == P + "Viewbox" &&
                (string?)el.Attribute(X + "Name") == "EngineDrawing" && (string?)el.Attribute("Stretch") == "Uniform" &&
                el.Elements().Select(c => c.Name).SequenceEqual(new[] { P + "Canvas" }) &&
                el.Attributes().All(a => a.Name == X + "Name" || (a.Name.Namespace == XNamespace.None &&
                    (a.Name.LocalName is "Stretch" or "MaxHeight" or "AutomationProperties.Name")));
            bool engineDetails = engineDrawing || el.Name == P + "Expander" &&
                ((string?)el.Attribute(X + "Name") is "EngineDetailExpander" or "ResetConditionsExpander" or "EngineHelpExpander") &&
                el.Attribute("DataContext") == null && el.Elements().Count() == 1;
            bool mapTools = file == "MainWindow.source.xaml" && stripMainWindow && el.Name == P + "Expander" &&
                (string?)el.Attribute("Header") == "Правка карты · значения, выделение и история" &&
                (string?)el.Attribute("IsExpanded") == "False" &&
                (string?)el.Attribute("AutomationProperties.Name") == "Развернуть инструменты редактора" &&
                el.Attributes().All(a => a.Name.Namespace == XNamespace.None &&
                    (a.Name.LocalName is "Header" or "IsExpanded" or "Margin" or "Foreground" or "AutomationProperties.Name")) &&
                el.Ancestors(P + "Grid").Any(g => (string?)g.Attribute(X + "Name") == "ViewTune") &&
                el.Elements().Select(c => c.Name).SequenceEqual(new[] { P + "WrapPanel" }) &&
                (string?)el.Elements().Single().Attribute(X + "Name") == "MapActionsToolbar";
            Check(el.Name.Namespace == P && (Visuals.Contains(el.Name.LocalName.Split('.')[0]) || namedList || namedTemplateProperty || namedTemplate || engineDetails || mapTools),
                "presentation-only element " + el.Name);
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
            // The isolated view strips MainWindow event bindings; observe the actual navigation Click route instead.
            LastNavigation[w] = -1;
            for (int j = 0; j < NavNames.Length; j++)
            {
                int i = j;
                Find<Button>(w, NavNames[j]).Click += (_, _) => LastNavigation[w] = i;
            }
            // Isolated XAML has no MainWindow.InitGauges. Populate neutral owned cards only;
            // the production code uses its existing card/value instances and the same layout controller.
            var strip = Find<UniformGrid>(w, "GaugeStrip");
            for (int j = 0; j < WorkspaceLayout.GaugeLabels.Length; j++)
                strip.Children.Add(new Border { Tag = j, Child = new TextBlock { Text = WorkspaceLayout.GaugeLabels[j] + " —" } });
            var layout = new WorkspaceLayout(w, preferences); // Exact production layout controller, isolated settings.
            Layouts.Add(w, layout);
            onLayout?.Invoke(layout);
            if (_layoutOnly)
            {
                layout.RestoreNavigation(); // Same presentation route normally invoked by Window.Loaded.
                layout.AdaptForWidth(w.Width);
                MeasureContent(w, "main view");
            }
            else
            {
                bool rendered = false, loaded = false;
                w.Loaded += (_, _) => loaded = true;
                w.ContentRendered += (_, _) => rendered = true;
                w.Show();
                PumpUntil(() => loaded && rendered, TimeSpan.FromSeconds(8), "main view Loaded/ContentRendered");
                Check(w.IsLoaded && w.IsVisible && PresentationSource.FromVisual(w) != null, "native window loaded/rendered");
            }
            Check(MeasuredVisible(Find<FrameworkElement>(w, "GaugeStrip")), "gauges arranged and visible within view");
            Check(Find<TextBlock>(w, "DtcStatusText").Text.Contains("UNAVAILABLE"), "no diagnostic result is fabricated by isolated view");
            Check(Find<TextBlock>(w, "ModeReadOnlyStatusText").Text == "Активный режим: UNKNOWN · UNAVAILABLE", "passive mode status cannot assert a connection");
            var localCorrections = Find<DataGrid>(w, "AtRowsGrid");
            Check(localCorrections.IsReadOnly && !localCorrections.CanUserAddRows && !localCorrections.CanUserDeleteRows &&
                  localCorrections.Items.Count == 0 && localCorrections.Columns.Count == 6 &&
                  localCorrections.Columns.Cast<DataGridTextColumn>().Select(c => ((System.Windows.Data.Binding)c.Binding).Path.Path)
                      .SequenceEqual(new[] { "Cell", "Hits", "QualityText", "AfrText", "BeforeText", "AfterText" }),
                  "isolated local corrections table remains empty and read only with the six evidence columns");
            Check(!Find<Button>(w, "RollbackLocalDraftBtn").IsEnabled &&
                  Find<TextBlock>(w, "DiffLocalEmptyText").Text.Contains("локальном черновике"),
                  "local rollback is not enabled without actual draft differences");
            // Mark the catalog as an unconnected presentation, even in preview images.
            // Bind the real null-source projection, never a list of simulated successes.
            var jobs = Find<DataGrid>(w, "JobStatusGrid");
            var absent = QualifiedNamedDiagnosticsPresentation.BuildJobStatuses(true, null);
            jobs.ItemsSource = absent.Rows;
            Find<TextBlock>(w, "JobStatusHeader").Text = absent.Header;
            Check(jobs.IsReadOnly && !jobs.CanUserAddRows && !jobs.CanUserDeleteRows &&
                  jobs.Items.Count == 34 && absent.ReportedCount == 0 &&
                  jobs.Items.Cast<JobStatusDisplayRow>().All(row => !row.Reported && row.Status == "UNAVAILABLE") &&
                  jobs.Columns.Cast<DataGridTextColumn>().Select(c => ((System.Windows.Data.Binding)c.Binding).Path.Path)
                      .SequenceEqual(new[] { "Name", "Status", "Detail", "Label" }),
                  "real WPF 34-job table binds exact read-only catalog rows without a source");
            var rows = Find<ItemsControl>(w, "NamedDiagnosticRows");
            Check(rows.ItemsSource == null && rows.Items.Count == 0 &&
                Find<TextBlock>(w, "NamedDiagnosticStatusText").Text.Contains("UNAVAILABLE"),
                "isolated named diagnostic list remains empty and unavailable");
            return w;
        }
        catch { Layouts.Remove(w); LastNavigation.Remove(w); w.Close(); throw; }
    }

    private static void VerifyEnginePreview(Window owner)
    {
        var preview = (Window)LoadPresentation("EngineWindow.source.xaml", true);
        try
        {
            if (_layoutOnly) MeasureContent(preview, "isolated engine view");
            else
            {
                preview.Owner = owner;
                bool loaded = false, rendered = false;
                preview.Loaded += (_, _) => loaded = true;
                preview.ContentRendered += (_, _) => rendered = true;
                preview.Show();
                PumpUntil(() => loaded && rendered, TimeSpan.FromSeconds(8), "engine preview Loaded/ContentRendered");
                Check(preview.IsLoaded && PresentationSource.FromVisual(preview) != null, "isolated engine view loaded/rendered");
            }
            Check(Find<TextBlock>(preview, "RpmText").Text == "—", "no synthetic RPM");
            Check(Find<TextBlock>(preview, "CoolantText").Text == "—", "no synthetic coolant");
            Check(!Find<FrameworkElement>(preview, "ModelActionsPanel").IsEnabled, "standalone preview has no model owner");
            Check(MeasuredVisible(Find<FrameworkElement>(preview, "Trend")), "placeholder trend area measured");
            CapturePreview(preview, "03-engine-isolated-no-data.png");
            if (_previewDirectory != null)
            {
                preview.Height = 1200;
                Find<Expander>(preview, "EngineDetailExpander").IsExpanded = true;
                Find<FrameworkElement>(preview, "NamedEnginePanel").Visibility = Visibility.Visible;
                MeasureContent(preview, "engine detail empty preview");
                Check(Find<TextBlock>(preview, "NamedEngineStatusText").Text.StartsWith("UNAVAILABLE") &&
                    Find<TextBlock>(preview, "NamedEngineValuesText").Text == "" &&
                    Find<TextBlock>(preview, "RpmText").Text == "—",
                    "named and model engine detail remain unavailable");
                CapturePreview(preview, "11-engine-details-isolated-unavailable.png");
            }
        }
        finally
        {
            preview.Close();
            if (!_layoutOnly) owner.Activate();
        }
    }

    private static T Find<T>(Window w, string name) where T : class =>
        w.FindName(name) as T ?? throw new InvalidOperationException("Missing view element " + name);

    private static void VerifyDefault(Window w)
    {
        CheckPlacement(w, false, false);
        Check(Find<TextBlock>(w, "LayoutStatus").Text.Contains("Карты"), "default maps profile");
        foreach (string name in new[] { "CatalogPane", "ChartPane", "LogOptionsPane" })
            Check(Find<FrameworkElement>(w, name).Visibility == Visibility.Visible, "default " + name);
        CheckScale(w, 1.0);
        CheckChartRows(w, true, true);
    }

    private static void CheckPlacement(Window w, bool swapped, bool loggerLeft)
    {
        Check(Grid.GetColumn(Find<FrameworkElement>(w, "CatalogPane")) == (swapped ? 4 : 0) &&
              Grid.GetColumn(Find<FrameworkElement>(w, "ChartPane")) == (swapped ? 0 : 4), "map dock placement");
        Check(Grid.GetColumn(Find<GridSplitter>(w, "CatalogGrip")) == (swapped ? 3 : 1) &&
              Grid.GetColumn(Find<GridSplitter>(w, "ChartGrip")) == (swapped ? 1 : 3), "map grips follow their modules");
        Check(Grid.GetColumn(Find<FrameworkElement>(w, "LogOptionsPane")) == (loggerLeft ? 0 : 2) &&
              Grid.GetColumn(Find<FrameworkElement>(w, "LogChartPane")) == (loggerLeft ? 2 : 0) &&
              Grid.GetColumn(Find<GridSplitter>(w, "LogGrip")) == 1, "logger plot and options swap around the shared grip");
        var plotSlot = Find<ColumnDefinition>(w, loggerLeft ? "LogPanelColumn" : "LogContentColumn");
        Check(plotSlot.Width.IsStar && double.IsPositiveInfinity(plotSlot.MaxWidth), "logger chart remains flexible after moving options");
        var catalog = Find<Border>(w, "CatalogPane");
        var options = Find<Border>(w, "LogOptionsPane");
        Check(catalog.BorderThickness == (swapped ? new Thickness(1,0,0,0) : new Thickness(0,0,1,0)) &&
              options.BorderThickness == (loggerLeft ? new Thickness(0,0,1,0) : new Thickness(1,0,0,0)), "panel inner borders follow placement");
    }

    private static double? SavedWidth(string preferences, int profile, int module) =>
        (double?)SavedProfile(preferences, profile).Elements("panel").Single(p => (int?)p.Attribute("id") == module).Attribute("width");

    private static void ResizeModule(Window w, string physicalColumn, string moduleGrip, double width)
    {
        Find<ColumnDefinition>(w, physicalColumn).Width = new GridLength(width);
        Find<GridSplitter>(w, moduleGrip).RaiseEvent(new DragCompletedEventArgs(0, 0, false) { RoutedEvent = Thumb.DragCompletedEvent });
    }

    private static void VerifyModulePlacement(Window w, string preferences)
    {
        var table = Find<FrameworkElement>(w, "CalTableScroll");
        var tune = Find<Grid>(w, "ViewTune");
        var log = Find<Grid>(w, "ViewLog");
        var catalog = Find<FrameworkElement>(w, "CatalogPane");
        var charts = Find<FrameworkElement>(w, "ChartPane");
        var left = Find<ColumnDefinition>(w, "CatalogColumn");
        var right = Find<ColumnDefinition>(w, "ChartColumn");
        InvokeMenu(w, "Расположение модулей", "Графики слева / каталог справа");
        CheckPlacement(w, true, false);
        Check(left.Width.Value == 380 && right.Width.Value == 260 && left.MaxWidth == 420 && right.MaxWidth == 320,
            "swapped chart/catalog slots follow logical widths and constraints");
        Check(ReferenceEquals(table, Find<FrameworkElement>(w, "CalTableScroll")) && MeasuredTableVisible(w) &&
              charts.TranslatePoint(new Point(0,0), tune).X < table.TranslatePoint(new Point(0,0), tune).X &&
              table.TranslatePoint(new Point(0,0), tune).X < catalog.TranslatePoint(new Point(0,0), tune).X,
              "actual measured map layout places original central table between left charts and right catalog");
        CaptureMainPreview(w, "02-maps-swapped-isolated-no-data.png");
        ResizeModule(w, "ChartColumn", "CatalogGrip", 285);
        ResizeModule(w, "CatalogColumn", "ChartGrip", 405);
        Check(SavedWidth(preferences, 0, 0) == 285 && SavedWidth(preferences, 0, 1) == 405,
            "swapped grips save new widths against logical module ids");
        // A narrow window temporarily hides the chart without overwriting the saved placement and width.
        Resize(w, 1024, 640);
        Check(charts.Visibility == Visibility.Collapsed && left.Width.Value == 0 && right.Width.Value == 285 &&
              Find<ColumnDefinition>(w, "CatalogGripColumn").Width.Value == 0 &&
              (bool?)SavedProfile(preferences, 0).Attribute("mapSidesSwapped") == true && SavedWidth(preferences, 0, 1) == 405,
              "responsive hide releases the left chart slot and keeps its saved preference");
        Resize(w, 1500, 880);
        Check(charts.Visibility == Visibility.Visible && left.Width.Value == 405 && right.Width.Value == 285,
              "widening automatically restores original chart module width on the chosen side");
        InvokeMenu(w, "Расположение модулей", "Каталог слева / графики справа");
        CheckPlacement(w, false, false);
        Check(left.Width.Value == 285 && right.Width.Value == 405, "returning to default sides does not exchange module widths");
        InvokeMenu(w, "Расположение модулей", "Графики слева / каталог справа");
        InvokeMenu(w, "Расположение модулей", "Параметры логгера слева");
        CheckPlacement(w, true, true);
        var plot = Find<FrameworkElement>(w, "LogChartPane");
        var opts = Find<FrameworkElement>(w, "LogOptionsPane");
        var logLeft = Find<ColumnDefinition>(w, "LogContentColumn");
        var logRight = Find<ColumnDefinition>(w, "LogPanelColumn");
        Check(logLeft.Width.Value == 320 && logLeft.MinWidth == 205 && logLeft.MaxWidth == 540,
              "logger moved options retain their saved size and limits");
        // Isolated XAML strips MainWindow navigation; arrange the existing logger view explicitly for geometry only.
        tune.Visibility = Visibility.Collapsed; log.Visibility = Visibility.Visible;
        try
        {
            if (_layoutOnly) MeasureContent(w, "logger on left"); else w.UpdateLayout();
            Check(MeasuredVisible(opts) && MeasuredVisible(plot) && opts.TranslatePoint(new Point(0,0), log).X < plot.TranslatePoint(new Point(0,0), log).X,
                "actual WPF logger layout measures options left of plot");
            ResizeModule(w, "LogContentColumn", "LogGrip", 390);
            Check(SavedWidth(preferences, 0, 2) == 390, "logger grip saves moved options width");
        }
        finally { tune.Visibility = Visibility.Visible; log.Visibility = Visibility.Collapsed; }
        InvokeMenu(w, "Расположение модулей", "Параметры логгера справа");
        CheckPlacement(w, true, false);
        Check(logRight.Width.Value == 390 && logLeft.Width.IsStar, "moving options back retains size and leaves plot flexible");
        InvokeMenu(w, "Расположение модулей", "Параметры логгера слева");
        CheckPlacement(w, true, true);
        Check((bool?)SavedProfile(preferences, 0).Attribute("mapSidesSwapped") == true &&
              (bool?)SavedProfile(preferences, 0).Attribute("logOptionsLeft") == true && LastNavigation[w] == 0 &&
              MeasuredTableVisible(w) && MeasuredVisible(Find<FrameworkElement>(w, "GaugeStrip")),
              "both placements persist without navigating or replacing map/telemetry");
    }

    private static Window OpenFloatingCharts(Window w)
    {
        InvokeMenu(w, "Открыть графики в отдельном окне");
        var popup = Layouts[w].FloatingChartWindow ?? throw new InvalidOperationException("chart window not created");
        if (_layoutOnly)
        {
            Check(!popup.IsVisible && popup.Owner == null, "layout-only chart window remains unshown");
            MeasureContent(popup, "floating chart pair");
        }
        else
        {
            PumpUntil(() => popup.IsVisible && popup.IsLoaded && PresentationSource.FromVisual(popup) != null,
                TimeSpan.FromSeconds(8), "native chart window readiness");
            popup.UpdateLayout();
            Check(ReferenceEquals(popup.Owner, w) && w.IsVisible && w.IsEnabled, "native chart popup is owned and non-modal");
        }
        return popup;
    }

    private static Button FloatingReturnButton(Window popup) =>
        ((DockPanel)popup.Content).Children.OfType<DockPanel>().Single().Children.OfType<Button>().Single();

    private static void VerifyDetachedCharts(Window w, string preferences)
    {
        var host = Find<Grid>(w, "ViewTune");
        var chart = Find<Grid>(w, "ChartPane");
        var surface = Find<FrameworkElement>(w, "Surface3D");
        var curve = Find<FrameworkElement>(w, "Curve2D");
        var surfaceParent = LogicalTreeHelper.GetParent(surface);
        var curveParent = LogicalTreeHelper.GetParent(curve);
        var originalIndex = host.Children.IndexOf(chart);
        int originalCount = host.Children.Count;
        string before = File.ReadAllText(preferences);
        var chartSlot = Find<ColumnDefinition>(w, "CatalogColumn"); // profile currently places charts on the left
        var chartGripSlot = Find<ColumnDefinition>(w, "CatalogGripColumn");
        var layout = Layouts[w];
        var popup = OpenFloatingCharts(w);
        Check(!host.Children.Contains(chart) && host.Children.Count == originalCount - 1 &&
              ((DockPanel)popup.Content).Children.Contains(chart) && ReferenceEquals(LogicalTreeHelper.GetParent(chart), popup.Content),
              "floating popup reparents the exact existing graph pair, not a copy");
        Check(ReferenceEquals(surfaceParent, LogicalTreeHelper.GetParent(surface)) && ReferenceEquals(curveParent, LogicalTreeHelper.GetParent(curve)) &&
              MeasuredVisible(chart) && MeasuredVisible(surface) && MeasuredVisible(curve), "both original chart elements and their visual branches survive detachment");
        Check(chartSlot.Width.Value == 0 && chartSlot.MaxWidth == 0 && chartGripSlot.Width.Value == 0 &&
              Find<GridSplitter>(w, "ChartGrip").Visibility == Visibility.Collapsed && MeasuredTableVisible(w) &&
              MeasuredVisible(Find<FrameworkElement>(w, "GaugeStrip")), "floating graph releases main dock and retains map and gauges");
        Check(File.ReadAllText(preferences) == before && LastNavigation[w] == 0 &&
              Find<TextBlock>(w, "LayoutStatus").Text.Contains("графики отдельно"), "detachment is temporary and leaves profile/navigation untouched");
        Resize(w, 1024, 640);
        Check(Find<FrameworkElement>(w, "CatalogPane").Visibility == Visibility.Visible && chart.Visibility == Visibility.Visible &&
              !Find<TextBlock>(w, "LayoutStatus").Text.Contains("часть панелей временно скрыта") && File.ReadAllText(preferences) == before,
              "narrow owner retains catalog and does not mistake a floating chart for automatic hiding");
        Resize(w, 1500, 880);
        popup.Width = 740; popup.Height = 570;
        var redock = FloatingReturnButton(popup);
        Check(!string.IsNullOrWhiteSpace(AutomationProperties.GetName(redock)), "floating return button accessible");
        redock.RaiseEvent(new RoutedEventArgs(Button.ClickEvent, redock));
        Check(layout.FloatingChartWindow == null && host.Children.IndexOf(chart) == originalIndex && host.Children.Count == originalCount &&
              ReferenceEquals(chart, Find<Grid>(w, "ChartPane")) && chartSlot.Width.Value == 405 && chartGripSlot.Width.Value == 6 &&
              File.ReadAllText(preferences) == before, "return button restores same chart dock index, original width and preferences");
        popup = OpenFloatingCharts(w);
        Check(popup.Width == 740 && popup.Height == 570, "floating window remembers size for this application session");
        popup.Close();
        Check(layout.FloatingChartWindow == null && host.Children.IndexOf(chart) == originalIndex, "closing the popup returns its chart module");
        popup = OpenFloatingCharts(w);
        InvokeMenu(w, "Вернуть графики в Studio");
        Check(layout.FloatingChartWindow == null && host.Children.Contains(chart), "main menu can also return the floating graph pair");
        popup = OpenFloatingCharts(w);
        var menu = Find<Button>(w, "LayoutButton").ContextMenu!;
        var showCharts = menu.Items.OfType<MenuItem>().Single(i => i.Header?.ToString() == "3D и 2D");
        // Routed Click bypasses MenuItem's physical-input check toggle, so set the exact requested value.
        showCharts.IsChecked = false;
        InvokeMenu(w, "3D и 2D");
        Check(layout.FloatingChartWindow == null && chart.Visibility == Visibility.Collapsed &&
              !menu.Items.OfType<MenuItem>().Single(i => i.Header?.ToString() == "Открыть графики в отдельном окне").IsEnabled,
              "explicitly hiding the graph module closes its popup and disables opening until shown again");
        showCharts.IsChecked = true;
        InvokeMenu(w, "3D и 2D");
        Check(chart.Visibility == Visibility.Visible && chartSlot.Width.Value == 405, "showing graphs restores their saved dock width");
        popup = OpenFloatingCharts(w);
        // Placement/profile edits remain normal, but the same visible popup consumes no physical dock slot.
        SelectPreset(w, "Графики");
        Check(ReferenceEquals(popup, layout.FloatingChartWindow) && Find<ColumnDefinition>(w, "ChartColumn").Width.Value == 0 &&
              ((DockPanel)popup.Content).Children.Contains(chart), "switching to another visible-chart profile preserves the single popup and releases its new dock");
        SelectPreset(w, "Карты");
        Check(ReferenceEquals(popup, layout.FloatingChartWindow) && chartSlot.Width.Value == 0 && SavedWidth(preferences, 0, 1) == 405,
              "returning to original profile keeps popup and saved logical module width");
        InvokeMenu(w, "Крупная карта (Своя)");
        Check(layout.FloatingChartWindow == null && host.Children.Contains(chart) && chart.Visibility == Visibility.Collapsed,
              "a profile explicitly hiding graphs closes and redocks the popup without displaying it");
        SelectPreset(w, "Карты");
        CheckPlacement(w, true, true);
        Check(chart.Visibility == Visibility.Visible && chartSlot.Width.Value == 405 && host.Children.IndexOf(chart) == originalIndex,
              "re-enabling charts restores configured original side and size");
    }

    private static void VerifyHeaderActions(string directory)
    {
        string prefs = Path.Combine(directory, "panel-headers.xml");
        var w = Open(prefs);
        try
        {
            Resize(w, 1500, 880);
            var source = Find<ComboBox>(w, "SourceCombo");
            int selectedSource = source.SelectedIndex;
            string origin = Find<TextBlock>(w, "GaugeOrigin").Text;
            var catalog = Find<FrameworkElement>(w, "CatalogPane");
            var chart = Find<Grid>(w, "ChartPane");
            var surface = Find<FrameworkElement>(w, "Surface3D");
            var curve = Find<FrameworkElement>(w, "Curve2D");
            string[] buttons = { "CatalogPanelMenuBtn", "Chart3DPanelMenuBtn", "Chart2DPanelMenuBtn", "LogOptionsPanelMenuBtn", "LogChartPanelMenuBtn" };
            foreach (string name in buttons)
            {
                var b = Find<Button>(w, name);
                Check(b.ContextMenu != null && b.Focusable && !string.IsNullOrWhiteSpace(AutomationProperties.GetName(b)),
                    "panel header menu is keyboard reachable and named: " + name);
            }
            foreach (string name in buttons.Take(3))
                Check(MeasuredVisible(Find<Button>(w, name)), "visible map header shortcut: " + name);
            void Header(string anchor, params string[] path) => InvokeMenuAt(w, anchor, path);
            bool SavedShow(int module) => (bool?)SavedProfile(prefs, 0).Elements("panel")
                .Single(e => (int?)e.Attribute("id") == module).Attribute("show") == true;
            void GlobalMenuChecked(string label, bool shown) =>
                Check(Find<Button>(w, "LayoutButton").ContextMenu!.Items.OfType<MenuItem>()
                    .Single(i => string.Equals(i.Header?.ToString(), label, StringComparison.Ordinal)).IsChecked == shown, "global and header visibility synchronized: " + label);

            Header("Chart3DPanelMenuBtn", "Скрыть: Каталог карт");
            Check(catalog.Visibility == Visibility.Collapsed && !SavedShow(0), "chart header hides catalog in active profile");
            GlobalMenuChecked("Каталог карт", false);
            Header("Chart2DPanelMenuBtn", "Показать: Каталог карт");
            Check(MeasuredVisible(catalog) && SavedShow(0), "other graph header restores same catalog in active profile");
            GlobalMenuChecked("Каталог карт", true);
            Header("CatalogPanelMenuBtn", "Скрыть: 3D и 2D");
            Check(chart.Visibility == Visibility.Collapsed && !SavedShow(1), "catalog header hides graph pair");
            Header("CatalogPanelMenuBtn", "Показать: 3D и 2D");
            Check(MeasuredVisible(chart) && SavedShow(1), "catalog header restores same chart pair");
            Header("CatalogPanelMenuBtn", "Поменять стороны каталога и графиков");
            CheckPlacement(w, true, false);
            Check((bool?)SavedProfile(prefs, 0).Attribute("mapSidesSwapped") == true, "header swap persisted");
            Header("Chart3DPanelMenuBtn", "Высота графиков", "Только 2D");
            CheckChartRows(w, false, true);
            Check(MeasuredVisible(Find<Button>(w, "Chart2DPanelMenuBtn")), "2D-only mode still has header menu");
            Header("Chart2DPanelMenuBtn", "Высота графиков", "Только 3D");
            CheckChartRows(w, true, false);
            Check(MeasuredVisible(Find<Button>(w, "Chart3DPanelMenuBtn")), "3D-only mode still has header menu");
            Header("Chart3DPanelMenuBtn", "Высота графиков", "Исходное соотношение");
            CheckChartRows(w, true, true);
            string beforeFloat = File.ReadAllText(prefs);
            Header("Chart2DPanelMenuBtn", "Открыть графики в отдельном окне");
            var popup = Layouts[w].FloatingChartWindow ?? throw new InvalidOperationException("header float did not open");
            if (_layoutOnly) MeasureContent(popup, "header floating chart");
            Check(ReferenceEquals(LogicalTreeHelper.GetParent(chart), popup.Content) &&
                ReferenceEquals(Find<FrameworkElement>(w, "Surface3D"), surface) &&
                ReferenceEquals(Find<FrameworkElement>(w, "Curve2D"), curve), "header floats original graph controls");
            Header("Chart3DPanelMenuBtn", "Вернуть графики в Studio");
            Check(Layouts[w].FloatingChartWindow == null && Find<Grid>(w, "ViewTune").Children.Contains(chart) &&
                  File.ReadAllText(prefs) == beforeFloat, "header redocks same chart pair without profile rewrite");

            // Production navigation is deliberately stripped; measure the real logger panel explicitly.
            var tune = Find<Grid>(w, "ViewTune"); var logger = Find<Grid>(w, "ViewLog");
            tune.Visibility = Visibility.Collapsed; logger.Visibility = Visibility.Visible;
            if (_layoutOnly) MeasureContent(w, "logger header actions"); else w.UpdateLayout();
            var options = Find<FrameworkElement>(w, "LogOptionsPane");
            Check(MeasuredVisible(Find<Button>(w, "LogOptionsPanelMenuBtn")) &&
                  MeasuredVisible(Find<Button>(w, "LogChartPanelMenuBtn")), "both logger header shortcuts initially visible");
            Header("LogOptionsPanelMenuBtn", "Скрыть: Параметры логгера");
            Check(options.Visibility == Visibility.Collapsed && !SavedShow(2) &&
                  MeasuredVisible(Find<Button>(w, "LogChartPanelMenuBtn")), "logger plot header stays reachable with options hidden");
            GlobalMenuChecked("Параметры логгера", false);
            Header("LogChartPanelMenuBtn", "Показать: Параметры логгера");
            Check(MeasuredVisible(options) && SavedShow(2), "logger plot header restores same options pane");
            Header("LogChartPanelMenuBtn", "Поменять сторону параметров логгера");
            CheckPlacement(w, true, true);
            Check((bool?)SavedProfile(prefs, 0).Attribute("logOptionsLeft") == true &&
                LastNavigation[w] == 0 && source.SelectedIndex == selectedSource &&
                Find<TextBlock>(w, "GaugeOrigin").Text == origin, "header actions preserve source and navigation");
        }
        finally { Close(w); }
        // Existing saved schema is still used: re-open verifies both persisted placements and visibility.
        w = Open(prefs);
        try
        {
            CheckPlacement(w, true, true);
            Check(Find<FrameworkElement>(w, "CatalogPane").Visibility == Visibility.Visible &&
                  Find<FrameworkElement>(w, "ChartPane").Visibility == Visibility.Visible &&
                  Find<FrameworkElement>(w, "LogOptionsPane").Visibility == Visibility.Visible, "header settings restore through existing layout file");
            Resize(w, 1500, 880);
            InvokeMenu(w, "Широкая карта · график логгера справа");
            CheckPlacement(w, false, true);
            Check(Find<ColumnDefinition>(w, "ChartColumn").Width.Value == 224 &&
                  Find<ScrollViewer>(w, "CalTableScroll").ActualWidth >= 850,
                  "reference layout keeps a broad central editor and compact chart rail");
            var caption = Find<TextBlock>(w, "LogProjectMapCaption");
            var binding = caption.GetBindingExpression(TextBlock.TextProperty);
            Check(binding?.ParentBinding.ElementName == "ActiveMapHeader" && binding.ParentBinding.Path.Path == "Text",
                  "logger project caption follows the editor label, not a copied telemetry value");
        }
        finally { Close(w); }
    }

    private static void VerifyFloatingOwnerClose(string directory)
    {
        Window owner = Open(Path.Combine(directory, "floating-owner.xml"));
        var layout = Layouts[owner];
        bool ownerDidClose = false;
        try
        {
            var popup = OpenFloatingCharts(owner);
            bool popupDidClose = false;
            popup.Closed += (_, _) => popupDidClose = true;
            owner.Closed += (_, _) => ownerDidClose = true;
            System.ComponentModel.CancelEventHandler cancel = (_, e) => e.Cancel = true;
            owner.Closing += cancel;
            try { owner.Close(); }
            finally { owner.Closing -= cancel; }
            Check(!ownerDidClose && !popupDidClose && ReferenceEquals(popup, layout.FloatingChartWindow), "canceled owner close leaves existing chart window intact");
            Close(owner);
            Check(ownerDidClose && popupDidClose && layout.FloatingChartWindow == null, "closing owner disposes its one chart window and clears the reference");
        }
        finally { if (!ownerDidClose) Close(owner); }
    }

    // Exercise the production XAML selector; there are no command handlers attached to its items.
    private static void VerifyDiagSectionPicker(string directory)
    {
        var w = Open(Path.Combine(directory, "diag-section-picker.xml"));
        try
        {
            var picker = Find<ListBox>(w, "DiagSectionPicker");
            var panes = new[] { "Identity", "Faults", "Readouts", "Jobs", "Summary" }
                .Select(s => Find<StackPanel>(w, "DiagSection" + s)).ToArray();
            var rows = Find<DataGrid>(w, "JobStatusGrid");
            var snapshot = rows.ItemsSource;
            Check(picker.Items.Count == panes.Length && picker.SelectedIndex == 2,
                  "DIS opens on named readings, with five local destinations");
            foreach (int n in new[] { 2, 0, 3, 4, 1, 2 })
            {
                picker.SelectedIndex = n;
                w.Dispatcher.Invoke(DispatcherPriority.Background, new Action(() => { }));
                Check(panes.Select((p, i) => p.Visibility == (i == n ? Visibility.Visible : Visibility.Collapsed)).All(v => v),
                      "DIS navigation shows only selected section " + n);
                Check(ReferenceEquals(snapshot, rows.ItemsSource) && rows.Items.Count == 34 &&
                      rows.Items.Cast<JobStatusDisplayRow>().All(r => !r.Reported && r.Status == "UNAVAILABLE"),
                      "local DIS navigation cannot fabricate or replace a job result");
            }
            picker.SelectedIndex = 4;
            w.Dispatcher.Invoke(DispatcherPriority.Background, new Action(() => { }));
            Check(panes[4].Visibility == Visibility.Visible &&
                Find<Button>(w, "SaveNamedReportBtn").Visibility == Visibility.Visible &&
                Find<TextBlock>(w, "NamedReportNoticeText").Text.Contains("не отсутствие ошибок") &&
                Find<TextBlock>(w, "QualifiedReceiptSummaryText").Text.Contains("нет ответа: 34"),
                "DIS summary includes local qualified-only report action and an honest empty count");
            foreach (var pair in new[] {
                ("DiagIdentitySessionMessage", "Kw71IdText"), ("DiagSummarySource", "NamedDiagnosticStatusText"),
                ("DiagSummaryJobs", "JobStatusHeader"), ("DiagSummaryFaults", "DtcStatusText"),
                ("DiagSummaryMode", "ModeReadOnlyStatusText") })
            {
                var text = Find<TextBlock>(w, pair.Item1);
                var binding = text.GetBindingExpression(TextBlock.TextProperty);
                Check(binding != null && binding.ParentBinding.ElementName == pair.Item2 &&
                      text.Text == Find<TextBlock>(w, pair.Item2).Text,
                      "DIS summary mirrors the existing display exactly: " + pair.Item1);
            }
        }
        finally { Close(w); }
    }

    private static void VerifyNavigationShortcuts(string directory)
    {
        string prefs = Path.Combine(directory, "keyboard-workspace.xml");
        var owner = Open(prefs);
        try
        {
            var controller = Layouts[owner];
            var nav = Find<Button>(owner, "TabTuneBtn");
            int clicks = 0;
            Find<Button>(owner, "TabLogBtn").Click += (_, _) => clicks++;
            Check(controller.TryNavigateShortcut(Key.D2, ModifierKeys.Control, nav) &&
                  LastNavigation[owner] == 1 && clicks == 1 &&
                  (int?)SavedProfile(prefs, 0).Attribute("lastTab") == 1,
                "shortcut routes the single existing navigation event and persists selection");
            Check(!controller.TryNavigateShortcut(Key.D2, ModifierKeys.Control, Find<TextBox>(owner, "SearchBox")) &&
                  !controller.TryNavigateShortcut(Key.D3, ModifierKeys.Control, Find<ComboBox>(owner, "SourceCombo")) &&
                  !controller.TryNavigateShortcut(Key.D2, ModifierKeys.Control, new Button()) &&
                  !controller.TryNavigateShortcut(Key.D2, ModifierKeys.Control | ModifierKeys.Shift, nav) && clicks == 1,
                "workspace shortcuts never intercept editing, unrelated focus or other modifiers");
            Check(controller.TryNavigateShortcut(Key.NumPad4, ModifierKeys.Control, nav) &&
                  LastNavigation[owner] == 3 &&
                  (int?)SavedProfile(prefs, 0).Attribute("lastTab") == 3 &&
                  (string?)Find<Button>(owner, "TabDiffBtn").ToolTip ==
                      "Рабочая область: Ctrl+4 (вне полей ввода)", "numeric keypad and visible shortcut hint");
        }
        finally { Close(owner); }
        owner = Open(prefs);
        try { Check(LastNavigation[owner] == 3, "shortcut navigation restored from local profile"); }
        finally { Close(owner); }
    }

    private static void VerifyGaugeDashboard(string directory)
    {
        var owner = Open(Path.Combine(directory, "gauge-dashboard.xml"));
        GaugeDashboard? dashboard = null;
        try
        {
            var opener = Find<Button>(owner, "OpenGaugeDashboardBtn");
            Check(MeasuredVisible(opener) && !string.IsNullOrWhiteSpace(AutomationProperties.GetName(opener)),
                "dashboard route is visible and accessible from the main workspace");
            var strip = Find<UniformGrid>(owner, "GaugeStrip");
            var source = strip.Children.Cast<Border>().Select(e => (TextBlock)e.Child).ToArray();
            foreach (var text in source) { text.Text = "—"; text.Foreground = Brushes.Goldenrod; }
            var target = Find<TextBlock>(owner, "SelectedSourceChip");
            var evidence = Find<TextBlock>(owner, "GaugeOrigin");
            target.Text = "Цель · VIRTUAL_7951_12MHZ";
            evidence.Text = "Приборы · UNAVAILABLE";
            evidence.ToolTip = "Нет принятого кадра";
            dashboard = new GaugeDashboard(owner, opener, WorkspaceLayout.GaugeLabels, source, target, evidence);
            opener.RaiseEvent(new RoutedEventArgs(Button.ClickEvent, opener));
            var child = dashboard.Current ?? throw new InvalidOperationException("dashboard did not open");
            Check(child.WindowState == WindowState.Maximized && child.Readouts.Count == 9 &&
                child.Readouts.All(t => t.Text == "—") && child.TargetReadout.Text == target.Text &&
                child.EvidenceReadout.Text == evidence.Text && Equals(child.EvidenceReadout.ToolTip,evidence.ToolTip),
                "dashboard mirrors nine unavailable readings and distinct owner evidence");
            opener.RaiseEvent(new RoutedEventArgs(Button.ClickEvent, opener));
            Check(ReferenceEquals(dashboard.Current,child), "repeated dashboard action creates no second window");
            child.WindowState = WindowState.Normal;
            child.Width = 1080; child.Height = 700;
            void CheckDashboardBounds(string label)
            {
                MeasureContent(child, label);
                var root = (FrameworkElement)child.Content;
                Check(Math.Abs(root.ActualWidth-child.Width)<1 && Math.Abs(root.ActualHeight-child.Height)<1,
                    label + ": full viewport, not cropped to inner margin");
                var extent = new Rect(0, 0, root.ActualWidth, root.ActualHeight);
                bool Fits(FrameworkElement control)
                {
                    var r = control.TransformToAncestor(root).TransformBounds(new Rect(control.RenderSize));
                    return r.Width > 0 && r.Height > 0 && extent.Contains(r);
                }
                Check(Fits(child.CloseButton), label + ": entire close action fits");
                foreach (var readout in child.Readouts)
                {
                    DependencyObject? parent = VisualTreeHelper.GetParent(readout);
                    while (parent is not Border && parent is not null)
                        parent = VisualTreeHelper.GetParent(parent);
                    Check(parent is Border card && Fits(card) && Fits(readout),
                        label + ": entire card and reading fit");
                    Check(MeasuredVisible(readout) && !string.IsNullOrWhiteSpace(AutomationProperties.GetName(readout)),
                        label + ": reading arranged and accessible");
                }
            }
            CheckDashboardBounds("dashboard neutral 1080x700");
            if (_layoutOnly)
            {
                child.Width = 560; child.Height = 420;
                CheckDashboardBounds("dashboard compact 560x420");
                child.Width = 1080; child.Height = 700;
                CheckDashboardBounds("dashboard restored 1080x700");
            }
            CapturePreview(child, "14-gauges-isolated-unavailable.png");
            // Synthetic fixture is written only to the existing owner readouts.
            // The dashboard cannot obtain or invent any own sample.
            target.Text = "Цель · PLANT_ONLY";
            evidence.Text = "Приборы · PLANT_ONLY · нейтральный тест";
            source[0].Text = "640"; source[6].Text = "82°C";
            Check(child.Readouts[0].Text == "640" && child.Readouts[6].Text == "82°C" &&
                  child.Readouts[1].Text == "—" && child.EvidenceReadout.Text == evidence.Text,
                "one-way dashboard bindings reflect fresh existing text and preserve missing channels");
            InvokeMenu(owner, "Приборы", "RPM", "Показывать");
            Check(strip.Children.Cast<Border>().Single(b => (int)b.Tag == 0).Visibility == Visibility.Collapsed &&
                  child.Readouts[0].Text == "640" && MeasuredVisible(child.Readouts[0]),
                "hiding a main-strip card does not hide or duplicate its dashboard reading");
            foreach (var text in source) text.Text = "—";
            evidence.Text = "Приборы · UNAVAILABLE";
            Check(child.Readouts.All(t => t.Text == "—") && child.EvidenceReadout.Text == evidence.Text,
                "unavailable owner clears every dashboard reading");
            child.CloseButton.RaiseEvent(new RoutedEventArgs(Button.ClickEvent, child.CloseButton));
            Check(dashboard.Current is null && child.Readouts.All(t => !System.Windows.Data.BindingOperations.IsDataBound(t,TextBlock.TextProperty)),
                "closing dashboard clears bindings and its window reference");
            opener.RaiseEvent(new RoutedEventArgs(Button.ClickEvent, opener));
            Check(dashboard.Current is GaugeDashboardWindow reopened && !ReferenceEquals(child,reopened) &&
                reopened.Readouts.All(t => t.Text == "—") && reopened.EvidenceReadout.Text == evidence.Text,
                "reopening dashboard never retains historical sample");
        }
        finally { Close(owner); }
        Check(dashboard?.Current is null, "closing owner closes its dashboard");
    }

    private static void VerifyGaugeLayouts(string directory)
    {
        string prefs = Path.Combine(directory, "gauge-layout.xml");
        string portable = Path.Combine(directory, "gauge-portable.xml");
        string imported = Path.Combine(directory, "gauge-imported.xml");
        Window owner = Open(prefs);
        try
        {
            var strip = Find<UniformGrid>(owner, "GaugeStrip");
            var original = strip.Children.Cast<Border>().ToArray();
            Check(original.Length == 9 && strip.Columns == 9, "nine existing gauge cards initially visible");
            var status = Find<TextBlock>(owner, "GaugeOrigin").Text;
            int source = Find<ComboBox>(owner, "SourceCombo").SelectedIndex;
            InvokeMenu(owner, "Приборы", "ДТОЖ", "Переместить влево");
            InvokeMenu(owner, "Приборы", "RPM", "Показывать");
            Check(ReferenceEquals(strip.Children[5], original[6]) && ReferenceEquals(strip.Children[6], original[5]) &&
                  original[0].Visibility == Visibility.Collapsed && strip.Columns == 8, "real gauge actions preserve original card objects and update columns");
            Check((string?)SavedProfile(prefs, 0).Attribute("gaugeOrder") == "0,1,2,3,4,6,5,7,8" &&
                  (int?)SavedProfile(prefs, 0).Attribute("gaugeMask") == 510, "gauge order and visibility persist in selected profile");
            SelectPreset(owner, "Графики");
            Check(original[0].Visibility == Visibility.Visible && strip.Columns == 9 && ReferenceEquals(strip.Children[6], original[6]),
                "independent profile defaults remain intact");
            SelectPreset(owner, "Карты");
            Check(original[0].Visibility == Visibility.Collapsed && ReferenceEquals(strip.Children[5], original[6]),
                "profile switch restores gauge order without reconstructing cards");
            Check(Find<TextBlock>(owner, "GaugeOrigin").Text == status && Find<ComboBox>(owner, "SourceCombo").SelectedIndex == source,
                "gauge layout never changes source or display evidence");
            Check(Layouts[owner].ExportLayoutFile(portable), "portable gauge layout exported");
        }
        finally { Close(owner); }
        owner = Open(prefs);
        try
        {
            var strip = Find<UniformGrid>(owner, "GaugeStrip");
            Check(((Border)strip.Children[5]).Tag is int orderId && orderId == 6 &&
                  strip.Children.Cast<Border>().Single(b => (int)b.Tag == 0).Visibility == Visibility.Collapsed &&
                  strip.Columns == 8, "reopen restores persisted gauge appearance");
            foreach (string label in WorkspaceLayout.GaugeLabels.Skip(1).Take(7))
                InvokeMenu(owner, "Приборы", label, "Показывать");
            Check(strip.Columns == 1, "one remaining gauge permitted");
            InvokeMenu(owner, "Приборы", "БОРТСЕТЬ", "Показывать");
            Check(strip.Columns == 1 && strip.Children.Cast<Border>().Count(b => b.Visibility == Visibility.Visible) == 1,
                "cannot hide final gauge even with routed action");
            InvokeMenu(owner, "Приборы", "Исходные приборы");
            Check(strip.Columns == 9 && strip.Children.Cast<Border>().Select(b => (int)b.Tag).SequenceEqual(Enumerable.Range(0, 9)) &&
                  strip.Children.Cast<Border>().All(b => b.Visibility == Visibility.Visible), "reset restores original gauge order and visibility");
        }
        finally { Close(owner); }
        owner = Open(imported);
        try
        {
            var controller = Layouts[owner];
            Check(controller.ImportLayoutFile(portable, () => true), "portable gauge layout accepted");
            var strip = Find<UniformGrid>(owner, "GaugeStrip");
            Check(strip.Columns == 8 && (int)((Border)strip.Children[5]).Tag == 6, "portable layout restores existing gauge order");
            string stable = File.ReadAllText(imported);
            foreach (var malformed in new[] { ("gaugeOrder", "0,0,2,3,4,5,6,7,8"), ("gaugeMask", "0"), ("gaugeMask", "512") })
            {
                string file = Path.Combine(directory, "invalid-gauge.xml");
                var xml = XElement.Load(portable);
                xml.Elements("profile").First().SetAttributeValue(malformed.Item1, malformed.Item2);
                xml.Save(file);
                bool asked = false;
                Check(!controller.ImportLayoutFile(file, () => { asked = true; return true; }) &&
                      !asked && File.ReadAllText(imported) == stable && strip.Columns == 8,
                    "invalid gauge layout rejected before mutation or confirmation: " + malformed.Item2);
            }
        }
        finally { Close(owner); }
        // Old preferences omit gauge attributes. A missing field is not a malformed new field.
        var legacy = XElement.Load(prefs);
        foreach (var entry in legacy.Elements())
        {
            entry.Attribute("gaugeOrder")?.Remove();
            entry.Attribute("gaugeMask")?.Remove();
        }
        legacy.Save(prefs);
        owner = Open(prefs);
        try { Check(Find<UniformGrid>(owner, "GaugeStrip").Columns == 9, "legacy layout defaults to all nine gauges"); }
        finally { Close(owner); }
    }

    private static void VerifySavedPanelAndVisibleGaugeOrder(string directory)
    {
        string prefs = Path.Combine(directory, "visible-order-layout.xml");
        Window owner = Open(prefs);
        try
        {
            SelectPreset(owner, "Графики");
            RaiseTabClick(owner, 1);
            var menu = Find<Button>(owner, "LayoutButton").ContextMenu!;
            var controls = menu.Items.OfType<MenuItem>().Single(i => i.Header?.ToString() == "Параметры логгера");
            controls.IsChecked = false; // Routed Click does not perform the physical check toggle.
            InvokeMenu(owner, "Параметры логгера");
            Check(Find<FrameworkElement>(owner, "LogOptionsPane").Visibility == Visibility.Collapsed &&
                (bool?)SavedProfile(prefs, 1).Elements("panel").Single(e => (int?)e.Attribute("id") == 2).Attribute("show") == false,
                "plots profile explicitly hides logger options");
            SelectPreset(owner, "Карты");
            SelectPreset(owner, "Графики");
            Check(Find<FrameworkElement>(owner, "LogOptionsPane").Visibility == Visibility.Collapsed &&
                (bool?)SavedProfile(prefs, 1).Elements("panel").Single(e => (int?)e.Attribute("id") == 2).Attribute("show") == false,
                "reselecting the saved plots profile does not rewrite hidden logger options");
        }
        finally { Close(owner); }
        owner = Open(prefs);
        try
        {
            Check(LastNavigation[owner] == 1 && Find<FrameworkElement>(owner, "LogOptionsPane").Visibility == Visibility.Collapsed,
                "reopening preserves saved plots workspace and hidden controls");
            SelectPreset(owner, "Карты");
            // Unlike normal profile selection, this command intentionally opens its action panel.
            InvokeMenu(owner, "Логгер (профиль Графики)");
            Check(LastNavigation[owner] == 1 && Find<FrameworkElement>(owner, "LogOptionsPane").Visibility == Visibility.Visible &&
                (bool?)SavedProfile(prefs, 1).Elements("panel").Single(e => (int?)e.Attribute("id") == 2).Attribute("show") == true,
                "explicit logger shortcut still restores and saves the action panel");
            SelectPreset(owner, "Карты");
            var strip = Find<UniformGrid>(owner, "GaugeStrip");
            var original = strip.Children.Cast<Border>().ToArray();
            InvokeMenu(owner, "Приборы", "НАГРУЗКА", "Показывать");
            InvokeMenu(owner, "Приборы", "УОЗ", "Показывать");
            MenuItem Action(string gauge, string caption)
            {
                var gauges = Find<Button>(owner, "LayoutButton").ContextMenu!.Items.OfType<MenuItem>()
                    .Single(m => m.Header?.ToString() == "Приборы");
                var card = gauges.Items.OfType<MenuItem>().Single(m => m.Header?.ToString() == gauge);
                return card.Items.OfType<MenuItem>().Single(m => m.Header?.ToString() == caption);
            }
            Check(!Action("НАГРУЗКА", "Переместить вправо").IsEnabled &&
                  !Action("RPM", "Переместить влево").IsEnabled &&
                   Action("AFR (MODEL)", "Переместить влево").IsEnabled,
                "only a visible instrument with a visible neighbor can be moved");
            string before = File.ReadAllText(prefs);
            InvokeMenu(owner, "Приборы", "НАГРУЗКА", "Переместить вправо");
            Check(File.ReadAllText(prefs) == before, "disabled hidden instrument action cannot rewrite order");
            InvokeMenu(owner, "Приборы", "AFR (MODEL)", "Переместить влево");
            Check(ReferenceEquals(strip.Children[0], original[3]) && ReferenceEquals(strip.Children[3], original[0]) &&
                ReferenceEquals(strip.Children[1], original[1]) && ReferenceEquals(strip.Children[2], original[2]) &&
                strip.Columns == 7 && (string?)SavedProfile(prefs, 0).Attribute("gaugeOrder") == "3,1,2,0,4,5,6,7,8",
                "one visible move crosses two hidden instruments and preserves their slots");
        }
        finally { Close(owner); }
        owner = Open(prefs);
        try
        {
            var strip = Find<UniformGrid>(owner, "GaugeStrip");
            Check(strip.Columns == 7 &&
                strip.Children.Cast<Border>().Where(e => e.Visibility == Visibility.Visible).Select(e => (int)e.Tag)
                    .SequenceEqual(new[] { 3, 0, 4, 5, 6, 7, 8 }),
                "restart restores exact visible gauge order");
            InvokeMenu(owner, "Приборы", "НАГРУЗКА", "Показывать");
            Check(strip.Columns == 8 &&
                strip.Children.Cast<Border>().Where(e => e.Visibility == Visibility.Visible).Select(e => (int)e.Tag)
                    .SequenceEqual(new[] { 3, 1, 0, 4, 5, 6, 7, 8 }),
                "showing a hidden instrument restores its original saved slot");
        }
        finally { Close(owner); }
    }

    private static void VerifyPortableLayouts(string directory)
    {
        string sourcePrefs = Path.Combine(directory, "portable-source.xml");
        string destinationPrefs = Path.Combine(directory, "portable-destination.xml");
        string portable = Path.Combine(directory, "Motronic_Studio_Workspaces.xml");
        Window source = Open(sourcePrefs);
        try
        {
            var layout = Layouts[source];
            var menus = Find<Button>(source, "LayoutButton").ContextMenu!.Items.OfType<MenuItem>();
            Check(menus.Any(i => i.Header?.ToString() == "Экспорт раскладок…") &&
                  menus.Any(i => i.Header?.ToString() == "Импорт раскладок…"), "portable layout actions exposed in actual menu");
            InvokeMenu(source, "Расположение модулей", "Графики слева / каталог справа");
            InvokeMenu(source, "Расположение модулей", "Параметры логгера слева");
            InvokeMenu(source, "Масштаб таблицы", "125%");
            InvokeMenu(source, "Высота графиков", "3D 50% / 2D 50%");
            RaiseTabClick(source, 3);
            Check(layout.CreateProfile("Запасной вид"), "prepare another portable named layout");
            SelectPreset(source, "Карты");
            Check(layout.CreateProfile("Переносимая раскладка"), "prepare selected named portable layout");
            ResizeModule(source, "CatalogColumn", "ChartGrip", 398);
            ResizeModule(source, "ChartColumn", "CatalogGrip", 278);
            var popup = OpenFloatingCharts(source);
            string saved = File.ReadAllText(sourcePrefs);
            Check(layout.ExportLayoutFile(portable) && File.Exists(portable) && File.ReadAllText(sourcePrefs) == saved &&
                  ReferenceEquals(popup, layout.FloatingChartWindow), "export leaves local settings and existing floating graph intact");
            var root = XElement.Load(portable);
            var names = new[] { "schema", "version", "selected", "selectedNamed", "name", "id", "zoom", "chartRatio",
                "lastTab", "mapSidesSwapped", "logOptionsLeft", "gaugeOrder", "gaugeMask", "show", "width" };
            Check(root.Name == "workspaces" && (string?)root.Attribute("schema") == "motronic.studio.wpf-layout" &&
                  (string?)root.Attribute("version") == "1" && (string?)root.Attribute("selectedNamed") == "Переносимая раскладка" &&
                  root.Elements("named").Select(e => (string?)e.Attribute("name")).SequenceEqual(new[] { "Запасной вид", "Переносимая раскладка" }) &&
                  root.DescendantsAndSelf().All(e => new[] { "workspaces", "profile", "named", "panel" }.Contains(e.Name.LocalName) &&
                      e.Name.Namespace == XNamespace.None && e.Attributes().All(a => names.Contains(a.Name.LocalName) && a.Name.Namespace == XNamespace.None)),
                  "portable file contains only explicit layout schema and metadata");
            Check(!layout.ExportLayoutFile(sourcePrefs) && File.ReadAllText(sourcePrefs) == saved, "export cannot overwrite its active preferences file");
            string oldPortable = File.ReadAllText(portable);
            using (var hold = new FileStream(portable, FileMode.Open, FileAccess.Read, FileShare.Read))
                Check(!layout.ExportLayoutFile(portable) && File.ReadAllText(portable) == oldPortable, "failed atomic export preserves existing file");
        }
        finally { Close(source); }

        Window destination = Open(destinationPrefs);
        try
        {
            var layout = Layouts[destination];
            InvokeMenu(destination, "Масштаб таблицы", "150%");
            string baseline = File.ReadAllText(destinationPrefs);
            var gaugeText = Find<TextBlock>(destination, "GaugeOrigin").Text;
            int sourceChoice = Find<ComboBox>(destination, "SourceCombo").SelectedIndex;
            int confirms = 0;
            bool Allow() { confirms++; return true; }
            bool Decline() { confirms++; return false; }
            string Mutated(string name, Action<XElement> edit)
            {
                string file = Path.Combine(directory, name + ".xml");
                var fixture = XElement.Load(portable);
                edit(fixture); fixture.Save(file);
                return file;
            }
            string huge = Path.Combine(directory, "too-large-layout.xml");
            File.WriteAllText(huge, new string('x', 32769));
            string dtd = Path.Combine(directory, "dtd-layout.xml");
            File.WriteAllText(dtd, "<!DOCTYPE workspaces [<!ENTITY safe 'literal'>]><workspaces version='1' schema='motronic.studio.wpf-layout' selected='0'/>");
            string[] invalid =
            {
                Mutated("bad-schema", e => e.SetAttributeValue("schema", "unknown")),
                Mutated("missing-schema", e => e.Attribute("schema")?.Remove()),
                Mutated("foreign-attribute", e => e.SetAttributeValue("source", "neutral")),
                Mutated("foreign-element", e => e.Add(new XElement("project", "neutral"))),
                Mutated("duplicate-name", e => e.Add(new XElement(e.Elements("named").First()))),
                Mutated("bad-width", e => e.Descendants("panel").First().SetAttributeValue("width", 99999)),
                Mutated("bad-selected", e => e.SetAttributeValue("selectedNamed", "нет такой раскладки")),
                huge, dtd
            };
            foreach (string file in invalid)
                Check(!layout.ImportLayoutFile(file, Allow) && confirms == 0 &&
                      File.ReadAllText(destinationPrefs) == baseline && LastNavigation[destination] == 0,
                      "invalid portable file is rejected before confirmation or mutation: " + Path.GetFileName(file));
            Check(!layout.ImportLayoutFile(portable, Decline) && confirms == 1 && File.ReadAllText(destinationPrefs) == baseline,
                "valid import cancellation preserves active preferences");
            using (var hold = new FileStream(destinationPrefs, FileMode.Open, FileAccess.Read, FileShare.Read))
                Check(!layout.ImportLayoutFile(portable, Allow) && confirms == 2 && File.ReadAllText(destinationPrefs) == baseline &&
                      LastNavigation[destination] == 0, "failed local write does not apply imported layout");
            Check(!Directory.EnumerateFiles(directory, Path.GetFileName(destinationPrefs) + ".*.tmp").Any(), "failed import cleans temporary file");
            CheckScale(destination, 1.5);
            Check(layout.ImportLayoutFile(portable, Allow) && confirms == 3 &&
                  LastNavigation[destination] == 3 && layout.FloatingChartWindow == null &&
                  Find<TextBlock>(destination, "LayoutStatus").Text.Contains("Переносимая раскладка"),
                  "valid import restores named profile and navigation without auto-opening a popup");
            CheckPlacement(destination, true, true);
            CheckScale(destination, 1.25);
            Check(Find<ColumnDefinition>(destination, "CatalogColumn").Width.Value == 398 &&
                  Find<ColumnDefinition>(destination, "ChartColumn").Width.Value == 278 &&
                  Find<Grid>(destination, "ChartPane").RowDefinitions[0].Height.Value == .5 &&
                  XElement.Load(destinationPrefs).Attribute("schema") == null &&
                  XElement.Load(destinationPrefs).Elements("named").Select(e => (string?)e.Attribute("name")).SequenceEqual(new[] { "Запасной вид", "Переносимая раскладка" }),
                  "import persists exact dock widths, chart ratio and ordinary v1 local format");
            Check(Find<TextBlock>(destination, "GaugeOrigin").Text == gaugeText &&
                  Find<ComboBox>(destination, "SourceCombo").SelectedIndex == sourceChoice,
                  "layout import does not alter selected source or evidence label");
            var popup = OpenFloatingCharts(destination);
            Check(layout.ImportLayoutFile(portable, Allow) && ReferenceEquals(layout.FloatingChartWindow, popup),
                "import with charts shown retains the existing floating graph window");
            string hidden = Mutated("hidden-graphs", e => e.Elements("named").Single(n => (string?)n.Attribute("name") == "Переносимая раскладка").Elements("panel").Single(p => (int?)p.Attribute("id") == 1).SetAttributeValue("show", false));
            Check(layout.ImportLayoutFile(hidden, Allow) && layout.FloatingChartWindow == null &&
                  Find<FrameworkElement>(destination, "ChartPane").Visibility == Visibility.Collapsed,
                  "import with explicitly hidden chart profile redocks and closes popup");
            string older = Mutated("older-layout-fields", e =>
            {
                foreach (var profile in e.Elements())
                    foreach (string attr in new[] { "zoom", "chartRatio", "lastTab", "mapSidesSwapped", "logOptionsLeft" }) profile.Attribute(attr)?.Remove();
            });
            Check(layout.ImportLayoutFile(older, Allow) && LastNavigation[destination] == 0 && layout.FloatingChartWindow == null,
                "optional older portable fields fall back to safe presentation defaults");
            CheckPlacement(destination, false, false);
            CheckScale(destination, 1.0);
        }
        finally { Close(destination); }
    }

    private static void Resize(Window w, double width, double height)
    {
        w.Width = width; w.Height = height;
        if (_layoutOnly)
        {
            Layouts[w].AdaptForWidth(width);
            MeasureContent(w, $"resize {width}x{height}");
        }
        else
        {
            w.UpdateLayout();
            PumpUntil(() => Math.Abs(w.ActualWidth - width) < 2 && Math.Abs(w.ActualHeight - height) < 2,
                      TimeSpan.FromSeconds(3), $"native resize {width}x{height}");
        }
        Check(MeasuredTableVisible(w), "table visible after resize");
        var table = Find<ScrollViewer>(w, "CalTableScroll");
        var commands = Find<ScrollViewer>(w, "MapHeaderScroll");
        Check(table.ActualHeight >= 90 && table.ActualHeight >= commands.ActualHeight,
            $"usable editor viewport after resize: table={table.ActualHeight:F1}, commands={commands.ActualHeight:F1}");
        var identity = Find<Border>(w, "MapIdentityBand");
        Check(MeasuredVisible(identity) && ReferenceEquals(identity.Parent, table.Parent) &&
              Grid.GetRow(identity) + 1 == Grid.GetRow(table) && table.ActualHeight >= 2.5 * commands.ActualHeight,
              "map identity stays outside both scrollers, just above the dominant cell viewport");
        Check(commands.VerticalScrollBarVisibility == ScrollBarVisibility.Auto &&
              commands.ActualHeight > 0 && commands.Focusable,
            "bounded command/landing region remains reachable by scroll and focus");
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
        if (_layoutOnly) return; // logical focus above, OS keyboard focus not exercised.
        w.Activate();
        if (w.IsActive)
        {
            Check(ReferenceEquals(Keyboard.Focus(search), search), "keyboard focus search");
            Check(ReferenceEquals(Keyboard.Focus(button), button), "keyboard focus layout");
        }
        else Console.WriteLine("NOT_RUN: keyboard focus (window not active); logical focus checked");
    }

    private static XElement SavedProfile(string preferences, int index) =>
        XElement.Load(preferences).Elements("profile").Single(p => (int?)p.Attribute("id") == index);

    private static void RaiseTabClick(Window w, int index)
    {
        var nav = Find<Button>(w, NavNames[index]);
        nav.RaiseEvent(new RoutedEventArgs(Button.ClickEvent, nav));
    }

    private static void SelectPreset(Window w, string header) => InvokeMenu(w, "Выбрать раскладку", header);

    private static void InvokeMenu(Window w, params string[] headers) => InvokeMenuAt(w, "LayoutButton", headers);

    private static void InvokeMenuAt(Window w, string anchor, params string[] headers)
    {
        var button = Find<Button>(w, anchor);
        var menu = button.ContextMenu ?? throw new InvalidOperationException("missing menu");
        if (!_layoutOnly)
        {
            button.RaiseEvent(new RoutedEventArgs(Button.ClickEvent, button));
            PumpUntil(() => menu.IsOpen, TimeSpan.FromSeconds(2), "native layout popup");
        }
        // Layout-only: use the actual menu built by WorkspaceLayout without opening a native popup.
        ItemsControl items = menu;
        MenuItem? selected = null;
        foreach (string header in headers)
        {
            selected = items.Items.OfType<MenuItem>().Single(x => string.Equals(x.Header?.ToString(), header, StringComparison.Ordinal));
            items = selected;
        }
        // Routed Click exercises the actual layout handler, not physical pointer/OS input.
        selected!.RaiseEvent(new RoutedEventArgs(MenuItem.ClickEvent, selected));
        if (_layoutOnly)
        {
            Layouts[w].AdaptForWidth(w.Width);
            MeasureContent(w, "layout menu " + string.Join(" / ", headers));
        }
        else
        {
            menu.IsOpen = false;
            w.UpdateLayout();
        }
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
        Layouts.Remove(w);
        LastNavigation.Remove(w);
        if (_layoutOnly) { w.Close(); return; }
        bool closed = false;
        w.Closed += (_, _) => closed = true;
        w.Close();
        PumpUntil(() => closed && !w.IsVisible, TimeSpan.FromSeconds(2), "native window Close");
    }

    private static void MeasureContent(Window w, string label)
    {
        var content = w.Content as FrameworkElement ?? throw new InvalidOperationException(label + ": missing content");
        Check(double.IsFinite(w.Width) && double.IsFinite(w.Height) && w.Width > 0 && w.Height > 0, label + ": finite bounds");
        content.Measure(new Size(w.Width, w.Height));
        content.Arrange(new Rect(0, 0, w.Width, w.Height));
        content.UpdateLayout();
        Check(content.IsMeasureValid && content.IsArrangeValid, label + ": WPF measure/arrange valid");
        Check(double.IsFinite(content.ActualWidth) && double.IsFinite(content.ActualHeight) &&
              content.ActualWidth > 0 && content.ActualHeight > 0, label + ": nonempty measured content");
    }

    private static bool MeasuredTableVisible(Window w)
    {
        var table = Find<FrameworkElement>(w, "CalTableGrid");
        // In the isolated tree there are no generated cells. Measure the real scroll viewport,
        // not the intentionally empty table's zero desired size.
        return _layoutOnly
            ? table.Visibility == Visibility.Visible && MeasuredVisible(Find<FrameworkElement>(w, "CalTableScroll"))
            : table.IsVisible;
    }

    private static bool MeasuredVisible(FrameworkElement e)
    {
        if (!_layoutOnly) return e.IsVisible;
        if (e.ActualWidth <= 0 || e.ActualHeight <= 0 ||
            !double.IsFinite(e.ActualWidth) || !double.IsFinite(e.ActualHeight)) return false;
        // An unshown Window itself is intentionally not visible; measure its actual content.
        for (DependencyObject? n = e; n != null && n is not Window; n = LogicalTreeHelper.GetParent(n))
            if (n is UIElement u && u.Visibility != Visibility.Visible) return false;
        return true;
    }

    private static void PumpUntil(Func<bool> ready, TimeSpan timeout, string stage)
    {
        if (ready()) return;
        var frame = new DispatcherFrame();
        var timer = new DispatcherTimer(DispatcherPriority.Background) { Interval = TimeSpan.FromMilliseconds(25) };
        var watch = Stopwatch.StartNew();
        timer.Tick += (_, _) => { if (ready() || watch.Elapsed >= timeout) frame.Continue = false; };
        timer.Start();
        try { Dispatcher.PushFrame(frame); }
        finally { timer.Stop(); }
        if (!ready()) throw new TimeoutException("WPF readiness timeout: " + stage);
    }

    private static void Check(bool ok, string label)
    {
        if (!ok) throw new InvalidOperationException(label);
        // Avoid thousands of scanner logs: the final PASS identifies the complete run.
    }
}
