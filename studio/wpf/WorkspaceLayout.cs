using System;
using System.Globalization;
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
        internal static Layout Default(int i) => i == 1 ? new Layout { Show = new[] { false, true, false }, Width = new[] { 220d, 410d, 320d } } : new Layout();
    }
    private readonly Layout[] pages = { Layout.Default(0), Layout.Default(1), Layout.Default(2) };
    private readonly FrameworkElement[] panels;
    private readonly ColumnDefinition[] widths, margins;
    private readonly GridSplitter[] grips;
    private readonly string path;
    private readonly Button button;
    private readonly TextBlock status;
    private readonly MenuItem[] checks = new MenuItem[3], presets = new MenuItem[3];
    private readonly ContextMenu menu = new();
    private readonly ScaleTransform tableScale = new(1, 1);
    private readonly Grid chartPane;
    private readonly FrameworkElement chartTop, chartBottom;
    private readonly MenuItem[] zoomItems = new MenuItem[ZoomLevels.Length];
    private readonly MenuItem[] chartItems = new MenuItem[ChartRatios.Length];
    private bool applying;
    private int current;

    internal static void Attach(Window w)
    {
        var path = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "MotronicStudio", "Wpf", "workspace-layout-v1.xml");
        _ = new WorkspaceLayout(w, path);
    }

    internal WorkspaceLayout(Window w, string path)
    {
        this.path = path;
        // Optional companion theme. The layout patch remains compatible with the pinned branch's resources.
        if (w.TryFindResource("NavButtonStyle") is Style)
            foreach (string n in new[] { "TabTuneBtn", "TabLogBtn", "TabDiagBtn", "TabDiffBtn" })
                if (w.FindName(n) is Button nav) nav.SetResourceReference(FrameworkElement.StyleProperty, "NavButtonStyle");
        if (w.TryFindResource("TitleBandBrush") is System.Windows.Media.Brush && w.FindName("LayoutTitleBand") is Border bar)
            bar.SetResourceReference(Border.BackgroundProperty, "TitleBandBrush");
        T Find<T>(string n) where T : class => w.FindName(n) as T ?? throw new InvalidOperationException(n);
        panels = new[] { Find<FrameworkElement>("CatalogPane"), Find<FrameworkElement>("ChartPane"), Find<FrameworkElement>("LogOptionsPane") };
        widths = new[] { Find<ColumnDefinition>("CatalogColumn"), Find<ColumnDefinition>("ChartColumn"), Find<ColumnDefinition>("LogPanelColumn") };
        margins = new[] { Find<ColumnDefinition>("CatalogGripColumn"), Find<ColumnDefinition>("ChartGripColumn"), Find<ColumnDefinition>("LogGripColumn") };
        grips = new[] { Find<GridSplitter>("CatalogGrip"), Find<GridSplitter>("ChartGrip"), Find<GridSplitter>("LogGrip") };
        button = Find<Button>("LayoutButton"); status = Find<TextBlock>("LayoutStatus");
        // Scale the scrollable table only: no change to gauge strip, toolbars or plot controls.
        Find<FrameworkElement>("CalTableGrid").LayoutTransform = tableScale;
        chartPane = Find<Grid>("ChartPane");
        if (chartPane.RowDefinitions.Count != 2)
            throw new InvalidOperationException("ChartPane must contain two graph rows.");
        chartTop = chartPane.Children.OfType<FrameworkElement>().Single(e => Grid.GetRow(e) == 0);
        chartBottom = chartPane.Children.OfType<FrameworkElement>().Single(e => Grid.GetRow(e) == 1);
        var open = new MenuItem { Header = "Выбрать раскладку" }; menu.Items.Add(open);
        for (int j = 0; j < Profiles.Length; j++)
        {
            int i = j;
            presets[i] = new MenuItem { Header = Profiles[i], IsCheckable = true };
            presets[i].Click += (_, _) => { current = i; Apply(); Save(); };
            open.Items.Add(presets[i]);
        }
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
        var bigMap = new MenuItem { Header = "Крупная карта (Своя)" };
        bigMap.Click += (_, _) =>
        {
            current = 2;
            pages[current].Show[0] = pages[current].Show[1] = false;
            Apply(); Save();
            // Reuse existing WPF navigation; do not create a second workspace view.
            Find<Button>("TabTuneBtn").RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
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
        menu.Items.Add(new Separator());
        var reset = new MenuItem { Header = "Сбросить эту раскладку" };
        reset.Click += (_, _) => { pages[current] = Layout.Default(current); Apply(); Save(); };
        menu.Items.Add(reset);
        button.ContextMenu = menu;
        button.Click += (_, _) => { menu.PlacementTarget = button; menu.Placement = PlacementMode.Top; menu.IsOpen = true; };
        bool loaded = Load(); Apply();
        if (!loaded) status.Text += " · файл настроек не прочитан, использованы исходные размеры";
    }

    private void Apply()
    {
        applying = true;
        try
        {
            for (int i = 0; i < 3; i++)
            {
                bool v = pages[current].Show[i];
                panels[i].Visibility = grips[i].Visibility = v ? Visibility.Visible : Visibility.Collapsed;
                widths[i].MinWidth = v ? Min[i] : 0;
                widths[i].Width = new GridLength(v ? pages[current].Width[i] : 0);
                margins[i].Width = new GridLength(v ? 6 : 0);
                checks[i].IsChecked = v;
                presets[i].IsChecked = i == current;
            }
            double zoom = pages[current].TableZoom;
            tableScale.ScaleX = tableScale.ScaleY = zoom;
            for (int i = 0; i < zoomItems.Length; i++) zoomItems[i].IsChecked = ZoomLevels[i] == zoom;
            double ratio = pages[current].ChartRatio;
            chartPane.RowDefinitions[0].Height = ratio == 0 ? new GridLength(0) : new GridLength(ratio, GridUnitType.Star);
            chartPane.RowDefinitions[1].Height = ratio == 1 ? new GridLength(0) : new GridLength(1 - ratio, GridUnitType.Star);
            chartTop.Visibility = ratio == 0 ? Visibility.Collapsed : Visibility.Visible;
            chartBottom.Visibility = ratio == 1 ? Visibility.Collapsed : Visibility.Visible;
            for (int i = 0; i < chartItems.Length; i++) chartItems[i].IsChecked = ChartRatios[i] == ratio;
            status.Text = "Раскладка: " + Profiles[current] + $" · таблица {zoom * 100:0}%";
        }
        finally { applying = false; }
    }
    private void CommitSize(int i)
    {
        if (applying || !pages[current].Show[i] || !widths[i].Width.IsAbsolute) return;
        double v = Math.Clamp(widths[i].Width.Value, Min[i], Max[i]);
        if (!double.IsFinite(v) || Math.Abs(v - pages[current].Width[i]) < .01) return;
        pages[current].Width[i] = v; Save();
    }

    private bool Load()
    {
        if (!File.Exists(path)) return true;
        try
        {
            using var xr = XmlReader.Create(path, new XmlReaderSettings { DtdProcessing = DtdProcessing.Prohibit, XmlResolver = null, MaxCharactersInDocument = 8192 });
            var root = XElement.Load(xr);
            if (root.Name != "workspaces" || (string?)root.Attribute("version") != "1") return false;
            var loaded = new Layout[3]; var selected = (int?)root.Attribute("selected");
            if (selected is not (>= 0 and <= 2)) return false;
            foreach (var x in root.Elements("profile"))
            {
                int id = (int?)x.Attribute("id") ?? -1; if (id < 0 || id > 2 || loaded[id] != null) return false;
                var v = Layout.Default(id); var nodes = x.Elements("panel").ToArray(); if (nodes.Length != 3) return false;
                for (int i = 0; i < 3; i++)
                {
                    var n = nodes[i];
                    if ((int?)n.Attribute("id") != i || !bool.TryParse((string?)n.Attribute("show"), out v.Show[i]) ||
                        !double.TryParse((string?)n.Attribute("width"), NumberStyles.Float, CultureInfo.InvariantCulture, out var size) ||
                        !double.IsFinite(size) || size < Min[i] || size > Max[i]) return false;
                    v.Width[i] = size;
                }
                // Optional version-1 fields preserve existing preference files.
                if (x.Attribute("zoom") is XAttribute zoomAttr)
                {
                    if (!double.TryParse(zoomAttr.Value, NumberStyles.Float, CultureInfo.InvariantCulture, out var zoom) ||
                        !ZoomLevels.Contains(zoom)) return false;
                    v.TableZoom = zoom;
                }
                if (x.Attribute("chartRatio") is XAttribute ratioAttr)
                {
                    if (!double.TryParse(ratioAttr.Value, NumberStyles.Float, CultureInfo.InvariantCulture, out var ratio) ||
                        !ChartRatios.Contains(ratio)) return false;
                    v.ChartRatio = ratio;
                }
                loaded[id] = v;
            }
            if (loaded.Any(x => x == null)) return false;
            Array.Copy(loaded, pages, 3); current = selected.Value; return true;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or XmlException or FormatException or OverflowException) { return false; }
    }

    private void Save()
    {
        string temp = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try
        {
            var root = new XElement("workspaces", new XAttribute("version", 1), new XAttribute("selected", current),
                pages.Select((x, id) => new XElement("profile", new XAttribute("id", id),
                    new XAttribute("zoom", x.TableZoom), new XAttribute("chartRatio", x.ChartRatio),
                    x.Width.Select((v, i) => new XElement("panel", new XAttribute("id", i), new XAttribute("show", x.Show[i]), new XAttribute("width", v))))));
            Directory.CreateDirectory(Path.GetDirectoryName(path)!);
            using (var writer = XmlWriter.Create(temp, new XmlWriterSettings { Indent = true })) root.WriteTo(writer);
            File.Move(temp, path, true);
            status.Text = "Раскладка: " + Profiles[current] + $" · таблица {pages[current].TableZoom * 100:0}% · сохранено";
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or XmlException) { status.Text = "Раскладка: " + Profiles[current] + " · не сохранено на диск"; }
        finally { try { File.Delete(temp); } catch (IOException) { } catch (UnauthorizedAccessException) { } }
    }
}
