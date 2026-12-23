# Isolated WPF layout smoke — d75473a8

Copy the project to studio/tests/WpfUiSmoke/ (not into studio/wpf; the production SDK project glob would otherwise ingest the test entry point).

Windows .NET 8 SDK, interactive WPF desktop:
  dotnet run -c Release --project studio/tests/WpfUiSmoke/WpfUiSmoke.csproj

This compiles only WorkspaceLayout.cs, the independent local text helper LocalDraftBackup.cs, and the test entry point. Current MainWindow.xaml, EngineWindow.xaml and InstrumentPaper.xaml are copied as source data; the harness removes original event hookups and substitutes neutral Border placeholders for the explicitly allowlisted plotting controls (including EngineTrendControl) and LogIntervalPanel. A closed presentation namespace/type list rejects unexpected source/data provider constructs. No reference to production MainWindow class, virtual engine, diagnostics, process or firmware components. Preferences use a new temporary XML file. The isolated test also exercises a recoverable preference write failure and the local text helper against neutral temporary text. It locks that text on Windows to verify that a failed replacement preserves the previous file, then verifies a successful replacement after unlocking it.

Actual WPF runtime assertions: Loaded/ContentRendered/PresentationSource, view default and gauge presence (empty gauge strip, not data), two resizes, accessible button name, focus style, logical focus and keyboard focus if active; routed Click (not physical pointer) through production layout and preset items, 150% scaling, 2D chart row visibility, splitter DragCompleted save, close/reopen persistence of width and layout, large-map/restore, corrupt preference fallback. The additional isolated EngineWindow preview verifies empty RPM/coolant, disabled model actions without owner and native readiness; no model engine is instantiated. No assertion about actual engine, map data, production application command handlers or physical input. If no interactive active window, keyboard focus is reported NOT_RUN. If native readiness is not reached, run fails with timeout.

CI: Windows .NET 8 build on a Windows runner, then execute this project on a runner with native interactive WPF session. Do not convert compile-only success to a runtime pass. The test should have a CI job timeout. A failed/absent interactive readiness is not a successful smoke.

Source base: d75473a8c18edbd9748173005b26d37e7b829d47. Static cross-check:
PASS 50 code-behind event hookups removed
PASS exact three custom controls replaced
PASS all XAML elements covered by presentation allowlist
PASS no code directives or external sources
PASS 19 required view names and exact types
PASS two graph rows with unique visual children
PASS diagnostic text default UNAVAILABLE
PASS accessible layout name
PASS keyboard cues on production style
PASS actual controller constructor, handlers and labels
PASS only layout C# linked, no project reference
PASS two XAML data sources
PASS no full app or worker launch
PASS WPF net8 and STA entry
STATIC 14/14; NATIVE NOT_RUN

Native executable not run: cloud Linux is read-only apart from explicitly authorized temp artifacts, .NET compiler absent. No user PC use.

Combined R2 adaptation: exact four source modes, wrap-safe header, separate engine view and new interval panel. The original 14 static checks describe the original module; combined static allowlist and identities checked separately. Native runtime NOT_RUN.

### Explicit CI mode (noninteractive)

    dotnet run -c Release --project studio/tests/WpfUiSmoke/WpfUiSmoke.csproj -- --layout-only

This mode constructs the same XAML tree on STA, performs real WPF Measure/Arrange at specified bounds, applies the actual layout controller with explicit width, invokes the actual routed menu-item handlers, and verifies arranged content and preferences. It never shows a Window or opens a native popup. Displayed window/ContentRendered, native popup and OS keyboard focus/interaction are reported NOT_RUN. Layout and handler failures still fail. The default interactive command above retains strict displayed-window readiness; there is no automatic fallback to this mode after a failure.

### Dock-side customization

`Панели → Расположение модулей` changes which side holds the catalog and 2D/3D charts, and independently which side holds logger options. The smoke exercises real Grid column assignments, splitter DragCompleted routes, measured left/center/right geometry, a narrow-width hide/restore transition, module-specific widths, named-profile persistence, and legacy v1 preference fallback. The logger view is explicitly selected for isolated measurement because production MainWindow bindings are intentionally stripped. No floating-window or free-form docking behavior is claimed. Native pointer drag and full application acceptance are still separate from layout-only CI.

### Floating graph pair

`Панели → Открыть графики в отдельном окне` reparents the original 2D/3D container into one non-modal owned WPF window. The test uses the same routed menu handler in both modes: layout-only creates an unshown popup and measures its content; native mode requires a visible owned popup while the owner remains enabled. It checks identity of the chart container and original chart children, zero dock width/grip while detached, unchanged preferences, restored size/side/index on return button, popup close and main return action, explicit module hiding and profile switching (a hidden graph profile closes the popup), canceled owner close, and final owner closure. The popup size is remembered within the application session; saved layout files retain dock sizes and placement, not window position or an automatic popup launch. This is one bounded detachable presentation module, not arbitrary floating docking, and no second engine, logger, or diagnostic session is involved. Plot controls are neutral placeholders in this harness, so full production graph interactions and displayed-window behavior are not proven by layout-only CI.

### Portable WPF layouts

`Панели → Экспорт раскладок… / Импорт раскладок…` transfers one XML book (`workspaces version="1" schema="motronic.studio.wpf-layout"`, maximum 32 KiB), with three built-in profiles and up to twelve named ones. The portable WPF format is distinct from the browser layout JSON. The existing local settings XML continues to load without the portable schema marker; omitted optional presentation fields use existing defaults. Only names, panel visibility/dimensions, table zoom, graph ratio, dock sides and selected profile/tab are permitted; no project, calibration, measurements, connection settings, source choice or popup state. Import validates the whole file and explicitly confirms replacement before writing local settings atomically and applying them. File failures or cancellation preserve the current book. The test exercises both internal file operations used by the native dialogs, strict schema rejection (including DTD and oversized data), cancel/locked-file rollback, exact selected profile widths/navigation, source label unchanged, and existing popup retained/closed according to imported visibility. It does not drive the native Open/Save dialogs or confirmation dialog; the isolated test provides a neutral confirmation callback.

### Optional actual offscreen presentation PNGs (Windows STA only)

    dotnet run -c Release --project studio/tests/WpfUiSmoke/WpfUiSmoke.csproj -- --layout-only --preview-dir ./wpf-preview

Use a fresh output directory. This explicit layout-only flag renders the actual measured WPF content via RenderTargetBitmap and native PNG encoder at 96 DPI, without showing windows. No production application, model, ECU, device or data source launches. The existing isolated loader still strips code-behind events and replaces specialized plotting controls with neutral Borders. Maps, logs and instrument readings remain empty; preview-only captions in the two maps images clarify that no data is loaded and are restored immediately.

Expected files (if all checks pass):
- `01-maps-default-isolated-no-data.png`
- `02-maps-swapped-isolated-no-data.png` (actual layout menu handler already changed module placement)
- `03-engine-isolated-no-data.png`
- `04-kb44-map-reference.png` — actual read-only reference window, 99 structural map entries selected.
- `05-kb44-constant-reference.png` — same reference window, 51 constant entries selected.

The harness rejects transparent/uniform offscreen output and verifies PNG signature; a failed capture fails the optional run. Files are never overwritten. Do not label these as a screenshot of the full running program, its Windows titlebar, or proof of functioning maps/telemetry/ECU. The popup menu is a separate native visual tree and is not opened/captured; these images show the real workspace before/after an actual menu action. Production native-window acceptance remains NOT_RUN in layout-only mode. Use only the images from a successful whole smoke run; ignore partial files from failed runs.

The named-diagnostic list's exact ItemsControl / ItemTemplate / DataTemplate subtree is explicitly allowlisted in isolation; generic item-provider types remain disallowed. The smoke verifies that the list has no ItemsSource, has zero items, and displays UNAVAILABLE. This is only empty presentation validation, not a diagnostic run.

The optional preview also links exactly the existing independent `Models/ReferenceCatalog.cs` and `ReferenceCatalogWindow.cs` (no assembly reference to the production host). Their source defines 151 descriptive entries (99 structural maps, one separate MAF characteristic, 51 constants), with names, shapes and evidence/status only, no map cell values, addresses, project imports or data acquisition. The real catalog window is opened only in memory, never shown. Its content uses the actual Window background brush in the offscreen image (the OS window chrome is not rendered). Its actual read-only grid and section selector drive the extra PNGs. The test verifies reference identity and count, a read-only grid, and a generated/measured real row for each section before rendering. If the hidden grid cannot generate visible-content rows, the optional run fails instead of returning an empty reference image. The map and constant list screenshots are **not** loaded calibration tables or proof of live ECU data.

### Native panel-header menus

The small named keyboard-focusable `⋯` buttons in catalog, 3D, 2D, logger plot and logger options headers use the existing WorkspaceLayout controller and current profile. Map menus show/hide catalog and plot pair, swap their sides, change chart ratio and open/return the same graph controls; both 2D-only and 3D-only retain an overflow button. The persistent logger plot menu remains reachable after hiding options and restores or flips the options pane. Global Panels remains the fallback when both map side panes are hidden. Layout XML and portable format are unchanged.

The isolated smoke exercises actual routed header menu-item actions, visibility/global-menu synchronization, persistence and reopen, side changes, 2D/3D-only visibility, same-control floating/return, and unchanged source/navigation labels. Layout-only still does not display a native menu popup or exercise OS pointer input. Header shortcuts do not connect data or change acquisition.
