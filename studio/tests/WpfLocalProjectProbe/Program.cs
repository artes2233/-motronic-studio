using System;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Xml;
using System.Xml.Linq;
using MotronicStudio.Wpf;

internal static class Program
{
    private static int _count;
    private static void Check(bool condition, string evidence)
    {
        if (!condition) throw new InvalidOperationException(evidence);
        _count++;
    }

    [STAThread]
    private static int Main()
    {
        var app = new Application { ShutdownMode = ShutdownMode.OnExplicitShutdown };
        Window? w = null;
        try
        {
            // Neutral project metadata only; no production MainWindow, map values or source.
            var noProject = LocalProjectView.Describe(null, null, false, true, 3, true, false);
            var awaiting = LocalProjectView.Describe("neutral.bin", null, false, true, 3, true, true);
            var loaded = LocalProjectView.Describe("neutral.bin", "neutral.xdf", true, false, 5, true, false);
            var noMatch = LocalProjectView.Describe("neutral.bin", "neutral.xdf", true, false, 5, false, true);
            var uncommitted = LocalProjectView.Describe("neutral.bin", "rejected.xdf", false, true, 3, true, false);
            var zero = LocalProjectView.Describe(null, null, false, false, 0, false, false);
            Check(noProject.Kind == LocalProjectLandingKind.NoProject && noProject.NeedsFiles &&
                noProject.ShowLanding && !noProject.NoMatches && noProject.LandingDetail.Contains("демонстрационный каталог"), "no project is not an imported catalog");
            Check(awaiting.Kind == LocalProjectLandingKind.AwaitingXdf && awaiting.ShowLanding &&
                awaiting.Summary.Contains("Несохранённые") && awaiting.Summary.Contains("XDF не открыт"), "selected BIN alone is not a loaded project");
            Check(loaded.Kind == LocalProjectLandingKind.Loaded && !loaded.ShowLanding &&
                loaded.Summary.Contains("neutral.bin / neutral.xdf") && loaded.Summary.Contains("карт: 5"), "committed local catalog reports actual names and count");
            Check(loaded.Detail.Contains("не показания ЭБУ"), "local project is not a measurement claim");
            Check(noMatch.Kind == LocalProjectLandingKind.Loaded && noMatch.ShowLanding &&
                noMatch.NoMatches && !noMatch.NeedsFiles && noMatch.Summary.Contains("карт: 5"), "search no match preserves loaded catalog identity");
            Check(uncommitted.Kind == LocalProjectLandingKind.AwaitingXdf && !uncommitted.Summary.Contains("rejected.xdf") &&
                uncommitted.ShowLanding, "an uncommitted XDF cannot appear loaded");
            Check(zero.ShowLanding && !zero.NoMatches && zero.LandingDetail.Contains("таблиц пока нет"), "empty catalog has a truthful no-data state");
            Check(LocalProjectView.Describe("neutral.bin", "neutral.xdf", true, false, 5, true, false) == loaded,
                "unchanged accepted project stays identical");

            // The actual presentation controller owns only ordinary WPF controls.
            // This isolated test does not show a Window or open a native file dialog.
            w = new Window();
            NameScope.SetNameScope(w, new NameScope());
            var body = new StackPanel();
            w.Content = body;
            T Add<T>(string name, T element) where T : FrameworkElement
            {
                element.Name = name;
                w.RegisterName(name, element);
                body.Children.Add(element);
                return element;
            }
            var file = Add("ProjectActionsBtn", new Button());
            var landing = Add("ProjectLandingPane", new Border());
            var landingFiles = Add("ProjectLandingFilesBtn", new Button());
            var clear = Add("ProjectClearSearchBtn", new Button());
            var search = Add("SearchBox", new TextBox());
            var status = Add("ProjectStatusText", new TextBlock());
            var title = Add("ProjectLandingTitle", new TextBlock());
            var detail = Add("ProjectLandingDetail", new TextBlock());
            var bin = Add("OpenBinProjectRouteBtn", new Button { Visibility = Visibility.Collapsed });
            var xdf = Add("OpenXdfProjectRouteBtn", new Button { Visibility = Visibility.Collapsed });
            var open = Add("OpenDraftBtn", new Button { Visibility = Visibility.Collapsed });
            var save = Add("SaveDraftProjectRouteBtn", new Button { Visibility = Visibility.Collapsed });
            var routeButtons = new[] { bin, xdf, open, save };
            int[] clicks = new int[4];
            for (int i = 0; i < routeButtons.Length; i++)
            {
                int slot = i;
                routeButtons[i].Click += (_, _) => clicks[slot]++;
            }
            var presentation = new LocalProjectPresentation(w);
            var routes = file.ContextMenu!.Items.OfType<MenuItem>().ToArray();
            Check(routes.Length == 4, "only existing local project selection and JSON routes in shared menu");
            Check(!routes.Any(r => (r.Header?.ToString() ?? "").Contains("Сохранить .bin")), "no binary export route added");
            presentation.Refresh(noProject);
            Check(landing.Visibility == Visibility.Visible && landingFiles.Visibility == Visibility.Visible &&
                clear.Visibility == Visibility.Collapsed && title.Text == noProject.LandingTitle, "normal landing shows file choice without blocking table");
            Check(Equals(status.ToolTip, noProject.Detail), "project status includes full local context in tooltip");
            presentation.Refresh(loaded);
            Check(landing.Visibility == Visibility.Collapsed && status.Text == loaded.Summary, "loaded state hides landing, keeps project summary");
            presentation.Refresh(noMatch);
            Check(landing.Visibility == Visibility.Visible && clear.Visibility == Visibility.Visible &&
                landingFiles.Visibility == Visibility.Collapsed && detail.Text == noMatch.LandingDetail, "empty search action leaves committed project selected");
            int searchChanges = 0;
            search.Text = "not found";
            search.TextChanged += (_, _) => searchChanges++;
            clear.RaiseEvent(new RoutedEventArgs(Button.ClickEvent, clear));
            Check(search.Text.Length == 0 && searchChanges == 1, "clear search uses original TextBox event route");
            for (int i = 0; i < routes.Length; i++)
                routes[i].RaiseEvent(new RoutedEventArgs(MenuItem.ClickEvent, routes[i]));
            Check(clicks.SequenceEqual(new[] { 1, 1, 1, 1 }), "four original routes invoked exactly once even when old controls hidden");
            open.IsEnabled = false;
            open.ToolTip = "Недоступно";
            presentation.Refresh(loaded);
            Check(!routes[2].IsEnabled && Equals(routes[2].ToolTip, open.ToolTip), "disabled route and its explanation preserved");
            routes[2].RaiseEvent(new RoutedEventArgs(MenuItem.ClickEvent, routes[2]));
            Check(clicks[2] == 1, "disabled route never invokes its button");
            open.IsEnabled = true;
            presentation.Refresh(loaded);
            Check(routes[2].IsEnabled, "availability restored");

            // Confirm the application XAML still binds the original handlers. Parse as
            // inert XML, not XAML execution; no production source or IO is activated.
            using var reader = XmlReader.Create(Path.Combine(AppContext.BaseDirectory, "MainWindow.source.xaml"),
                new XmlReaderSettings { DtdProcessing = DtdProcessing.Prohibit, XmlResolver = null, MaxCharactersInDocument = 2_000_000 });
            var doc = XDocument.Load(reader);
            XNamespace x = "http://schemas.microsoft.com/winfx/2006/xaml";
            XElement Named(string name) => doc.Descendants().Single(el => (string?)el.Attribute(x + "Name") == name);
            var original = new[] {
                ("OpenBinProjectRouteBtn", "OpenBin_Click"), ("OpenXdfProjectRouteBtn", "OpenXdf_Click"),
                ("OpenDraftBtn", "OpenDraft_Click"), ("SaveDraftProjectRouteBtn", "ExportJson_Click")
            };
            foreach (var (name, handler) in original)
                Check((string?)Named(name).Attribute("Click") == handler, "existing handler preserved: " + name);
            Check(Named("ProjectActionsBtn").Ancestors().Any(el => ReferenceEquals(el, Named("LayoutTitleBand"))),
                "global file/project menu remains outside the tabs");
            Check(!Named("ProjectLandingPane").Descendants().Any(el => (string?)el.Attribute(x + "Name") == "CalTableGrid"),
                "landing never contains or replaces table");
            Console.WriteLine($"PASS: WPF_LOCAL_PROJECT_PRESENTATION ({_count} neutral checks; no visible windows, files, source or ECU)");
            return 0;
        }
        catch (Exception e) { Console.Error.WriteLine(e); return 1; }
        finally
        {
            w?.Close();
            app.Shutdown();
        }
    }
}
