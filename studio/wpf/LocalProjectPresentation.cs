using System;
using System.IO;
using System.Collections.Generic;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Automation;

namespace MotronicStudio.Wpf;

// View state only. Never reads a project file, starts a source, or changes map values.
internal enum LocalProjectLandingKind { NoProject, AwaitingXdf, Loaded }

internal sealed record LocalProjectView(
    LocalProjectLandingKind Kind, bool NoMatches, string Summary, string Detail,
    string LandingTitle, string LandingDetail)
{
    internal bool NeedsFiles => Kind != LocalProjectLandingKind.Loaded;
    internal bool ShowLanding => NeedsFiles || NoMatches;

    internal static LocalProjectView Describe(
        string? binPath, string? xdfPath, bool committedLocalCatalog, bool demoCatalog, int mapCount,
        bool hasVisibleMap, bool dirty)
    {
        if (mapCount < 0) throw new ArgumentOutOfRangeException(nameof(mapCount));
        string? bin = FileLabel(binPath), xdf = FileLabel(xdfPath);
        // A chosen file name alone does not establish a loaded catalog.
        bool ready = committedLocalCatalog && bin != null && xdf != null && mapCount > 0;
        var kind = ready ? LocalProjectLandingKind.Loaded :
            bin == null ? LocalProjectLandingKind.NoProject : LocalProjectLandingKind.AwaitingXdf;
        bool noMatches = mapCount > 0 && !hasVisibleMap;
        string edit = dirty ? "Несохранённые правки" : "Нет несохранённых правок";
        string context = kind switch
        {
            LocalProjectLandingKind.Loaded => $"Локальный каталог: {bin} / {xdf} · карт: {mapCount}",
            LocalProjectLandingKind.AwaitingXdf => $"BIN выбран: {bin} · XDF не открыт",
            _ => "Локальный проект не открыт"
        };
        if (!ready && demoCatalog && mapCount > 0) context += $" · демо-карт: {mapCount}";
        string detail = context + "\n" + edit + "\nЛокальные файлы редактора, не подключение и не показания ЭБУ.";
        string summary = edit + " · " + context;
        string title, instruction;
        if (noMatches)
        {
            title = "Поиск: карт не найдено";
            instruction = "Очистите фильтр, чтобы вернуться к текущему локальному каталогу.";
            if (!ready) instruction += " XDF-проект пока не открыт.";
        }
        else if (ready)
        {
            title = "Локальный каталог открыт";
            instruction = "";
        }
        else
        {
            title = kind == LocalProjectLandingKind.AwaitingXdf ? "BIN открыт · необходим XDF" : "Проект не открыт";
            string local = mapCount == 0 ? "Локальных таблиц пока нет." : demoCatalog
                ? "Доступен локальный демонстрационный каталог."
                : "Прежние локальные таблицы сохранены; новый каталог не подтверждён.";
            instruction = (kind == LocalProjectLandingKind.AwaitingXdf
                ? "Выберите совместимое описание XDF. " : "Выберите локальные BIN и XDF. ") + local;
        }
        return new(kind, noMatches, summary, detail, title, instruction);
    }

    private static string? FileLabel(string? path)
    {
        if (string.IsNullOrWhiteSpace(path)) return null;
        string? name = Path.GetFileName(path);
        return string.IsNullOrWhiteSpace(name) ? null : name;
    }
}

// Presentation-only menu: each item invokes the existing native button's routed Click.
// No independent file operation, extra export, device action, or parallel handler.
internal sealed class LocalProjectPresentation
{
    private readonly Button projectButton, landingButton, clearSearch;
    private readonly TextBox search;
    private readonly TextBlock status, landingTitle, landingDetail;
    private readonly FrameworkElement landing;
    private readonly ContextMenu menu = new() { Placement = PlacementMode.Bottom };
    private readonly List<(MenuItem Item, Button Route)> routes = new();

    internal LocalProjectPresentation(Window window)
    {
        T Find<T>(string name) where T : FrameworkElement =>
            window.FindName(name) as T ?? throw new InvalidOperationException("Missing local project control: " + name);
        projectButton = Find<Button>("ProjectActionsBtn");
        landingButton = Find<Button>("ProjectLandingFilesBtn");
        clearSearch = Find<Button>("ProjectClearSearchBtn");
        search = Find<TextBox>("SearchBox");
        status = Find<TextBlock>("ProjectStatusText");
        landingTitle = Find<TextBlock>("ProjectLandingTitle");
        landingDetail = Find<TextBlock>("ProjectLandingDetail");
        landing = Find<FrameworkElement>("ProjectLandingPane");
        AddRoute("Открыть локальный BIN…", Find<Button>("OpenBinProjectRouteBtn"));
        AddRoute("Открыть XDF…", Find<Button>("OpenXdfProjectRouteBtn"));
        menu.Items.Add(new Separator());
        AddRoute("Открыть локальный черновик (.json)…", Find<Button>("OpenDraftBtn"));
        AddRoute("Сохранить локальный черновик (.json)…", Find<Button>("SaveDraftProjectRouteBtn"));
        menu.Opened += (_, _) => RefreshRoutes();
        projectButton.ContextMenu = menu;
        projectButton.Click += (_, _) => ShowMenu(projectButton);
        landingButton.Click += (_, _) => ShowMenu(landingButton);
        clearSearch.Click += (_, _) =>
        {
            // Existing SearchBox.TextChanged performs the entire filter update.
            search.Clear();
            if (search.IsVisible && search.IsEnabled) search.Focus();
            else projectButton.Focus();
        };
        RefreshRoutes();
    }

    private void AddRoute(string label, Button original)
    {
        var item = new MenuItem { Header = label };
        item.Click += (_, _) =>
        {
            if (original.IsEnabled)
                original.RaiseEvent(new RoutedEventArgs(Button.ClickEvent, original));
        };
        routes.Add((item, original));
        menu.Items.Add(item);
    }

    private void ShowMenu(Button anchor)
    {
        RefreshRoutes();
        menu.PlacementTarget = anchor;
        menu.IsOpen = true;
    }

    private void RefreshRoutes()
    {
        foreach (var (item, original) in routes)
        {
            // Visibility intentionally isn't a prerequisite: the original route can
            // be in a hidden/swapped catalog or another workspace tab.
            item.IsEnabled = original.IsEnabled;
            item.ToolTip = original.ToolTip is string hint ? hint : null;
            ToolTipService.SetShowOnDisabled(item, true);
        }
    }

    internal void Refresh(LocalProjectView view)
    {
        status.Text = view.Summary;
        status.ToolTip = view.Detail;
        AutomationProperties.SetName(status, "Состояние локального проекта: " + view.Summary);
        landingTitle.Text = view.LandingTitle;
        landingDetail.Text = view.LandingDetail;
        landing.Visibility = view.ShowLanding ? Visibility.Visible : Visibility.Collapsed;
        landingButton.Visibility = view.NeedsFiles ? Visibility.Visible : Visibility.Collapsed;
        clearSearch.Visibility = view.NoMatches ? Visibility.Visible : Visibility.Collapsed;
        RefreshRoutes();
    }
}
