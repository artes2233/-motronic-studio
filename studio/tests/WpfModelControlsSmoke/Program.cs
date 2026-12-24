using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text.RegularExpressions;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Threading;
using MotronicStudio.Wpf;
using MotronicStudio.Wpf.Controls;
using MotronicStudio.Wpf.Models;

internal static class Program
{
    private static int _checks;
    private static readonly DateTime Epoch = new(2026, 1, 1, 0, 0, 0, DateTimeKind.Utc);

    private static bool _layoutOnly;

    [STAThread]
    public static int Main(string[] args)
    {
        _layoutOnly = args.SequenceEqual(new[] { "--layout-only" });
        if (args.Length != 0 && !_layoutOnly) { Console.Error.WriteLine("Expected no arguments or --layout-only"); return 2; }
        Console.WriteLine(_layoutOnly ? "MODE: WPF_LAYOUT_ONLY (no visible windows)" : "MODE: NATIVE_WINDOW (strict readiness)");
        CultureInfo.CurrentCulture = CultureInfo.InvariantCulture;
        CultureInfo.CurrentUICulture = CultureInfo.InvariantCulture;
        var app = new Application { ShutdownMode = ShutdownMode.OnExplicitShutdown };
        try
        {
            VerifyFixtureShape();
            app.Resources.MergedDictionaries.Add(new ResourceDictionary
            {
                Source = new Uri("/WpfModelControlsSmoke;component/Themes/InstrumentPaper.xaml", UriKind.Relative)
            });
            VerifyEngineControls();
            VerifyLoggerControls();
            Console.WriteLine(_layoutOnly
                ? $"PASS: WPF_MODEL_MEASURE_AND_HANDLERS ({_checks} checks, neutral fixtures; no displayed windows)"
                : $"PASS: NATIVE_MODEL_CONTROLS ({_checks} checks, production handlers, neutral fixtures)");
            if (_layoutOnly) Console.WriteLine("NOT_RUN: visible Window, ContentRendered, native rendering and OS input.");
            Console.WriteLine("NOT_RUN: MainWindow integration, engine window launch from MainWindow, physical mouse/capture, external source; separate acceptance required.");
            return 0;
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine("FAIL: " + ex.GetType().Name + " " + ex.Message);
            return 1;
        }
        finally { app.Shutdown(); }
    }

    private static void VerifyFixtureShape()
    {
        // This is a type-only guard. It neither loads nor executes production source.
        var source = File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "TelemetrySource.contract.cs.txt"));
        var match = Regex.Match(source, @"public\s+readonly\s+record\s+struct\s+TelemetryFrame\s*\(([^)]*)\)\s*(;|\{)");
        Check(match.Success, "production frame declaration found");
        var expected = new[] { "double Rpm", "double LoadMs", "double IgnDeg", "double Afr", "double TargetAfr",
            "double EctC", "double TpsPct", "double Vbat", "int TraceRow", "int TraceCol", "string SourceTag", "DateTime TimestampUtc" };
        var actual = match.Groups[1].Value.Split(',').Select(p => Regex.Replace(p.Trim(), @"\s+", " ")).ToArray();
        Check(expected.SequenceEqual(actual), "fixture frame shape matches production declaration");
        if (match.Groups[2].Value == "{")
        {
            Check(Regex.IsMatch(source, @"public\s+double\?\s+ModelTimeSeconds\s*\{\s*get;\s*init;\s*\}"), "fixture supports the optional production model-time member");
            Check(Regex.IsMatch(source, @"public\s+bool\s+ModelCombustionValuesValid\s*\{\s*get;\s*init;\s*\}"), "fixture supports explicit combustion availability");
        }
    }

    private static TelemetryFrame Frame(double seconds, double rpm, double afr = 14.7, string source = "MODEL") =>
        new(rpm, 2.0, 10.0, afr, 14.7, 22.0, 5.0, 12.0, 0, 0, source, Epoch.AddSeconds(seconds))
            { ModelTimeSeconds = seconds, ModelCombustionValuesValid = source == "MODEL" && rpm > 350 };

    private static bool Eq(double? actual, double expected) =>
        actual is double x && Math.Abs(x - expected) < .000001;

    private static void VerifyEngineControls()
    {
        // A selection and actual evidence are independent; external requests
        // are unavailable even if a stale local-frame flag is accidentally supplied.
        foreach (var (mode, selected) in new (string?, string)[] {
            ("MODEL", "PLANT_ONLY"), ("VIRTUAL", "VIRTUAL_7951_12MHZ"),
            ("KW71", "HW_KW71"), ("ZEROCAL", "ZERO_CAL_UI"), (null, "UNKNOWN")
        })
        {
            Check(FrameEvidencePresentation.SelectedCategory(mode) == selected &&
                  FrameEvidencePresentation.ActualCategory(mode, false) == "UNAVAILABLE", "selector alone has no frame: " + selected);
            Check(FrameEvidencePresentation.ActualCategory(mode, true) == (mode == "MODEL" ? "PLANT_ONLY" : "UNAVAILABLE"),
                "accepted local flag cannot establish external evidence: " + selected);
        }
        Check(FrameEvidencePresentation.Describe("MODEL", true, false).Contains("пауза, последний кадр") &&
              FrameEvidencePresentation.Describe("MODEL", false, true).Contains("кадр UNAVAILABLE"),
              "main/cockpit common label distinguishes a paused prior frame from absence");
        Check(LogViewPresentation.Label(LogViewOrigin.ImportedA).Contains("IMPORTED_LOG") &&
              LogViewPresentation.Label(LogViewOrigin.SavedModel).Contains("RECORDED_PLANT_ONLY") &&
              LogViewPresentation.Label(LogViewOrigin.CurrentModel).Contains("текущий MODEL"),
              "imported, recorded and current log labels remain distinct");
        int ignition = 0, advances = 0, cold = 0, starter = 0, pedalCalls = 0, brakeCalls = 0;
        int coolantCalls = 0, ambientCalls = 0;
        double pedal = -1, brake = -1, coolant = double.NaN, ambient = double.NaN;
        var actions = Construct<EnginePanelActions>("ToggleIgnition", new Dictionary<string, object?>
        {
            ["ToggleIgnition"] = (Action)(() => ignition++),
            ["SetStarter"] = (Action<bool>)(_ => starter++),
            ["ColdStart"] = (Action)(() => cold++),
            ["SetPedal"] = (Action<double>)(v => { pedalCalls++; pedal = v; }),
            ["SetBrake"] = (Action<double>)(v => { brakeCalls++; brake = v; }),
            ["SetResetCoolant"] = (Action<double>)(v => { coolantCalls++; coolant = v; }),
            ["SetResetAmbient"] = (Action<double>)(v => { ambientCalls++; ambient = v; }),
            ["ToggleAdvance"] = (Action)(() => advances++),
        });
        string trendPreferences = Path.Combine(Path.GetTempPath(), "MotronicNeutralTrend-" + Guid.NewGuid().ToString("N"), "prefs.txt");
        var view = new EngineWindow(actions, trendPreferences);
        try
        {
            Show(view, "real engine view");
            var panel = Find<FrameworkElement>(view, "ModelActionsPanel");
            var ignitionButton = Find<Button>(view, "IgnitionControl");
            var advanceButton = Find<Button>(view, "AdvanceControl");
            var coldButton = Descendants(view).OfType<Button>().Single(x => x.Content?.ToString() is string label && (label.StartsWith("Холодный пуск", StringComparison.Ordinal) || label.StartsWith("Сброс модели", StringComparison.Ordinal)));
            var pedalControl = Find<Slider>(view, "PedalControl");
            var brakeControl = Find<Slider>(view, "BrakeControl");
            var resetCoolant = Find<Slider>(view, "ResetCoolantControl");
            var resetAmbient = Find<Slider>(view, "ResetAmbientControl");
            var starterButton = Find<Button>(view, "StarterControl");
            var details = Find<Expander>(view, "EngineDetailExpander");
            var conditions = Find<Expander>(view, "ResetConditionsExpander");
            var help = Find<Expander>(view, "EngineHelpExpander");
            var trendChannels = Find<ComboBox>(view, "TrendChannels");
            var trendWindow = Find<ComboBox>(view, "TrendWindow");
            var engineTrend = Find<EngineTrendControl>(view, "Trend");
            Check(!details.IsExpanded && !conditions.IsExpanded && !help.IsExpanded,
                "advanced/detail/reset/help groups start collapsed");
            Check(!panel.IsEnabled && Find<TextBlock>(view, "RpmText").Text == "—", "initial view has no owner snapshot");
            var sample = Construct<EnginePanelSnapshot>("IsModelSource", new Dictionary<string, object?>
            {
                ["IsModelSource"] = true, ["Advancing"] = true, ["Ignition"] = true,
                ["Starter"] = false, ["EngineRunning"] = true, ["PedalPct"] = 5.0,
                ["BrakeNm"] = 9.0, ["AmbientC"] = 22.0, ["PendingCoolantC"] = 22.0,
                ["PendingAmbientC"] = 22.0, ["Frame"] = Frame(0, 800), ["IacvPct"] = 28.0,
                ["TorqueNm"] = 15.0, ["FanOn"] = false,
            });
            var trend = new[] { Trend(0, 800, 22) };
            view.ApplySnapshot(sample, trend);
            if (_layoutOnly) MeasureContent(view, "updated engine view"); else view.UpdateLayout();
            Check(panel.IsEnabled, "local MODEL actions available");
            view.Width = view.MinWidth; view.Height = view.MinHeight;
            if (_layoutOnly) MeasureContent(view, "compact engine defaults"); else view.UpdateLayout();
            Check(new FrameworkElement[] { ignitionButton, advanceButton, starterButton, pedalControl, brakeControl }
                .All(c => c.IsEnabled && c.ActualHeight > 0 && c.ActualWidth > 0),
                "quick local engine controls remain laid out at minimum size with groups collapsed");
            details.IsExpanded = conditions.IsExpanded = help.IsExpanded = true;
            if (_layoutOnly) MeasureContent(view, "expanded engine groups"); else view.UpdateLayout();
            Check(resetCoolant.ActualHeight > 0 && resetAmbient.ActualHeight > 0 && coldButton.IsEnabled &&
                Find<TextBlock>(view, "CombustionTorqueText").ActualHeight > 0,
                "advanced parameters and reset controls remain accessible after expanding");
            details.IsExpanded = conditions.IsExpanded = help.IsExpanded = false;
            Check(ignition == 0 && advances == 0 && cold == 0 && starter == 0 &&
                pedalCalls == 0 && brakeCalls == 0 && coolantCalls == 0 && ambientCalls == 0,
                "presentation expand/collapse issues no owner actions");

            // This is a neutral chronological fixture, not an engine measurement.
            var bounded = Enumerable.Range(0, 300).Select(i => Trend(i * .11, 800 + i, 22 + i * .01)).ToArray();
            double latest = bounded[^1].ModelTimeSeconds;
            var graphSample = sample with { Frame = Frame(latest, 1099) };
            view.ApplySnapshot(graphSample, bounded);
            Check(engineTrend.ViewMode == EngineTrendMode.Both && engineTrend.ViewWindow == EngineTrendWindow.Available &&
                engineTrend.AvailablePointCount == 240 && engineTrend.VisiblePointCount == 240,
                "engine chart keeps at most the existing owner history tail");
            trendChannels.SelectedIndex = 1; trendWindow.SelectedIndex = 1;
            Check(engineTrend.ViewMode == EngineTrendMode.Rpm && engineTrend.ViewWindow == EngineTrendWindow.Seconds10 &&
                engineTrend.VisiblePointCount == 91 && Find<TextBlock>(view, "TrendLegendText").Text.Contains("Обороты"),
                "local RPM trend selects only last ten seconds of existing points");
            trendChannels.SelectedIndex = 2; trendWindow.SelectedIndex = 2;
            Check(engineTrend.ViewMode == EngineTrendMode.Coolant && engineTrend.ViewWindow == EngineTrendWindow.Seconds20 &&
                engineTrend.VisiblePointCount == 182 && Find<TextBlock>(view, "TrendLegendText").Text.StartsWith("ОЖ"),
                "local coolant trend selects only last twenty seconds");

            // The neutral old 3-field fixture has no historical thermal nodes.
            // Selecting additional rows must not synthesize their values.
            trendChannels.SelectedIndex = 3;
            Check(engineTrend.ViewMode == EngineTrendMode.Thermal &&
                engineTrend.HasVisibleValues(EngineTrendSeries.Coolant) &&
                !engineTrend.HasVisibleValues(EngineTrendSeries.Metal) &&
                !engineTrend.HasVisibleValues(EngineTrendSeries.Radiator) &&
                Find<TextBlock>(view, "TrendLegendText").Text.Contains("нет принятого значения"),
                "thermal mode preserves missing-node provenance in previously supplied history");
            trendChannels.SelectedIndex = 4;
            Check(engineTrend.ViewMode == EngineTrendMode.Metal && engineTrend.VisibleDrawableCount == 0 &&
                Find<TextBlock>(view, "TrendStatusText").Text.Contains("нет принятых значений"),
                "metal mode does not invent missing thermal samples");

            // Neutral, already completed local projection with one absent/invalid
            // sample and an explicit time gap. No owner action is invoked.
            var thermalHistory = new[]
            {
                Trend(latest - 1.10, 800, 25) with { MetalC = 40, RadiatorC = 22, ThermostatOpenPct = 0 },
                Trend(latest - .99, 800, 26) with { MetalC = 41, RadiatorC = 23, ThermostatOpenPct = 10 },
                Trend(latest - .88, 800, 27) with { MetalC = null, RadiatorC = double.NaN, ThermostatOpenPct = -1 },
                Trend(latest - .77, 800, 28) with { MetalC = 42, RadiatorC = 24, ThermostatOpenPct = 35 },
                Trend(latest, 800, 29) with { MetalC = 43, RadiatorC = 25, ThermostatOpenPct = 100 }
            };
            var thermalSample = graphSample with { Frame = Frame(latest, 800) with { EctC = 29 } };
            view.ApplySnapshot(thermalSample, thermalHistory);
            Check(engineTrend.VisibleDrawableCount == 4 && engineTrend.VisibleRunCount(EngineTrendSeries.Metal) == 3,
                "metal visible accepted points split on missing sample and actual time gap");
            trendChannels.SelectedIndex = 5;
            Check(engineTrend.ViewMode == EngineTrendMode.Radiator &&
                engineTrend.VisibleDrawableCount == 4 && engineTrend.VisibleRunCount(EngineTrendSeries.Radiator) == 3 &&
                Find<TextBlock>(view, "TrendLegendText").Text.Contains("Радиатор"),
                "radiator skips nonfinite values and preserves gap");
            trendChannels.SelectedIndex = 3;
            Check(engineTrend.VisibleDrawableCount == 5 && engineTrend.VisibleRunCount(EngineTrendSeries.Coolant) == 2 &&
                Find<TextBlock>(view, "TrendLegendText").Text.Contains("°C"),
                "three thermal nodes share temperature mode, coolant still breaks at actual gap");
            trendChannels.SelectedIndex = 6;
            Check(engineTrend.ViewMode == EngineTrendMode.Thermostat && engineTrend.VisibleDrawableCount == 4 &&
                engineTrend.VisibleRunCount(EngineTrendSeries.Thermostat) == 3 &&
                Find<TextBlock>(view, "TrendLegendText").Text.Contains("%") &&
                !Find<TextBlock>(view, "TrendLegendText").Text.Contains("°C"),
                "thermostat accepts zero and hundred percent and has separate percent mode");
            view.ApplySnapshot(thermalSample with { Advancing = false }, thermalHistory);
            Check(engineTrend.VisibleDrawableCount == 4 && !starterButton.IsEnabled,
                "paused thermal view retains only accepted history and cannot advance model");
            view.ApplySnapshot(thermalSample with { IsModelSource = false, SelectedSourceMode = "VIRTUAL" }, thermalHistory);
            trendChannels.SelectedIndex = 3;
            Check(engineTrend.VisibleDrawableCount == 0 && !engineTrend.HasVisibleValues(EngineTrendSeries.Metal) &&
                Find<TextBlock>(view, "TrendStatusText").Text.Contains("UNAVAILABLE"),
                "external source clears all thermal series; selection cannot restore previous local history");
            view.ApplySnapshot(graphSample with { Frame = Frame(latest - .11, 1098) }, thermalHistory);
            Check(engineTrend.AvailablePointCount == 0 && !engineTrend.HasVisibleValues(EngineTrendSeries.Radiator),
                "future thermal observations cannot appear behind earlier frame");

            // Intake history is optional and belongs to the accepted local MODEL clock.
            view.ApplySnapshot(graphSample, bounded);
            trendChannels.SelectedIndex = 7;
            Check(engineTrend.ViewMode == EngineTrendMode.IntakePressure &&
                engineTrend.VisibleDrawableCount == 0 &&
                Find<TextBlock>(view, "TrendLegendText").Text.Contains("кПа"),
                "old model history cannot invent intake pressure");
            trendChannels.SelectedIndex = 8;
            Check(engineTrend.ViewMode == EngineTrendMode.IntakeFlow &&
                engineTrend.VisibleDrawableCount == 0 &&
                Find<TextBlock>(view, "TrendLegendText").Text.Contains("г/с") &&
                !Find<TextBlock>(view, "TrendLegendText").Text.Contains("кПа"),
                "old model history cannot invent flow or use pressure units");

            var manifoldNeutral = new EngineManifoldObservation(90000, 303, .010, .012, -.002, .004);
            var intakeHistory = new[]
            {
                Trend(latest - 1.20, 800, 25) with { Manifold = manifoldNeutral },
                Trend(latest - 1.09, 800, 26) with { Manifold = manifoldNeutral with { PressurePa = 95000 } },
                Trend(latest - .98, 800, 27) with { Manifold = null },
                Trend(latest - .87, 800, 28) with { Manifold = manifoldNeutral with { VentKgPerS = .001 } },
                Trend(latest - .76, 800, 29) with { Manifold = manifoldNeutral },
                Trend(latest, 800, 30) with { Manifold = manifoldNeutral with { VentKgPerS = 0 } }
            };
            view.ApplySnapshot(graphSample, intakeHistory);
            Check(engineTrend.VisibleDrawableCount == 4 &&
                engineTrend.VisibleRunCount(EngineTrendSeries.IntakeFresh) == 3 &&
                engineTrend.VisibleRunCount(EngineTrendSeries.IntakeCylinder) == 3 &&
                engineTrend.VisibleRunCount(EngineTrendSeries.IntakeVent) == 3,
                "intake flow accepts signed/zero vent, splits missing/invalid history and time gap");
            trendChannels.SelectedIndex = 7;
            Check(engineTrend.ViewMode == EngineTrendMode.IntakePressure &&
                engineTrend.VisibleDrawableCount == 4 &&
                engineTrend.VisibleRunCount(EngineTrendSeries.IntakePressure) == 3 &&
                !Find<TextBlock>(view, "TrendLegendText").Text.Contains("г/с"),
                "absolute pressure has isolated units, same accepted history and gaps");
            view.ApplySnapshot(graphSample with { Advancing = false }, intakeHistory);
            Check(engineTrend.VisibleDrawableCount == 4 && !starterButton.IsEnabled,
                "pause preserves accepted intake samples without advancing model");
            view.ApplySnapshot(graphSample with { IsModelSource = false, SelectedSourceMode = "VIRTUAL" }, intakeHistory);
            trendChannels.SelectedIndex = 8;
            Check(engineTrend.AvailablePointCount == 0 && !engineTrend.HasVisibleValues(EngineTrendSeries.IntakeFresh) &&
                Find<TextBlock>(view, "TrendStatusText").Text.Contains("UNAVAILABLE"),
                "external source clears intake history; selection cannot restore model values");
            view.ApplySnapshot(graphSample with { Frame = Frame(latest - .11, 1098) }, intakeHistory);
            Check(engineTrend.AvailablePointCount == 0 && !engineTrend.HasVisibleValues(EngineTrendSeries.IntakeVent),
                "future intake observations cannot appear behind earlier frame");

            // Restore legacy temperature / applied pedal graph modes using only existing local samples.
            view.ApplySnapshot(graphSample, bounded);
            trendChannels.SelectedIndex = 9;
            Check(engineTrend.ViewMode == EngineTrendMode.IntakeTemperature &&
                !engineTrend.HasVisibleValues(EngineTrendSeries.IntakeTemperature) &&
                engineTrend.HasVisibleValues(EngineTrendSeries.Coolant) &&
                Find<TextBlock>(view, "TrendLegendText").Text.Contains("не датчик IAT"),
                "legacy intake thermal view does not invent intake temperature from ambient or coolant");
            var legacyHistory = intakeHistory.Select((p, i) => p with
            {
                AppliedTpsPct = i switch { 0 => 0.0, 1 => 25.0, 2 => null, 3 => 101.0, 4 => 70.0, _ => 100.0 }
            }).ToArray();
            view.ApplySnapshot(graphSample, legacyHistory);
            Check(engineTrend.VisibleRunCount(EngineTrendSeries.IntakeTemperature) == 3 &&
                engineTrend.VisibleRunCount(EngineTrendSeries.Coolant) == 2,
                "intake temperature keeps absent/invalid manifold and explicit history gaps");
            trendChannels.SelectedIndex = 10;
            Check(engineTrend.ViewMode == EngineTrendMode.AppliedTps && engineTrend.VisibleDrawableCount == 4 &&
                engineTrend.VisibleRunCount(EngineTrendSeries.AppliedTps) == 3 &&
                Find<TextBlock>(view, "TrendLegendText").Text.Contains("применено") &&
                !Find<TextBlock>(view, "TrendLegendText").Text.Contains("°C"),
                "applied TPS accepts 0/100, rejects missing/invalid data, and uses percent scale");
            view.ApplySnapshot(graphSample with { Advancing = false, PedalPct = 99 }, legacyHistory);
            Check(engineTrend.VisibleDrawableCount == 4 && !starterButton.IsEnabled,
                "paused engine shows accepted applied pedal history rather than new draft input");
            view.ApplySnapshot(graphSample with { IsModelSource = false, SelectedSourceMode = "VIRTUAL" }, legacyHistory);
            Check(engineTrend.VisiblePointCount == 0 && !engineTrend.HasVisibleValues(EngineTrendSeries.AppliedTps) &&
                Find<TextBlock>(view, "TrendStatusText").Text.Contains("UNAVAILABLE"),
                "new legacy series clear when switching away from MODEL");
            trendChannels.SelectedIndex = 9;
            Check(!engineTrend.HasVisibleValues(EngineTrendSeries.IntakeTemperature),
                "temperature selector cannot revive previous run samples");
            view.ApplySnapshot(graphSample, bounded);
            trendWindow.SelectedIndex = 3;
            Check(engineTrend.ViewWindow == EngineTrendWindow.Seconds5 && engineTrend.VisiblePointCount == 46,
                "legacy five-second window slices by accepted model timestamps");
            trendWindow.SelectedIndex = 4;
            Check(engineTrend.ViewWindow == EngineTrendWindow.Seconds15 && engineTrend.VisiblePointCount == 137,
                "legacy fifteen-second window slices by accepted model timestamps");
            trendWindow.SelectedIndex = 2;

            // Restore the preexisting fixture and original view for legacy checks.
            trendChannels.SelectedIndex = 2;
            view.ApplySnapshot(graphSample, bounded);
            view.ApplySnapshot(graphSample with { Advancing = false }, bounded);
            Check(engineTrend.VisiblePointCount == 182 && !starterButton.IsEnabled,
                "pause preserves the visible accepted graph and disables starter hold");
            view.ApplySnapshot(graphSample with { Frame = Frame(latest - .11, 1098) }, bounded);
            Check(engineTrend.VisiblePointCount == 0, "future points cannot appear behind an earlier accepted frame");
            view.ApplySnapshot(graphSample, new[] { Trend(latest, 1099, 25), Trend(latest, 1099, 25) });
            Check(engineTrend.VisiblePointCount == 0, "non-increasing graph timestamps fail closed");
            view.ApplySnapshot(graphSample with { IsModelSource = false, SelectedSourceMode = "VIRTUAL" }, bounded);
            trendChannels.SelectedIndex = 0; trendWindow.SelectedIndex = 0;
            Check(engineTrend.AvailablePointCount == 0 && engineTrend.VisiblePointCount == 0 &&
                Find<TextBlock>(view, "TrendStatusText").Text.Contains("UNAVAILABLE"),
                "source loss clears graph; presentation selections cannot restore stale points");
            view.ApplySnapshot(sample, trend);
            Check(engineTrend.VisiblePointCount == 1 && ignition == 0 && advances == 0 && cold == 0 && starter == 0 &&
                pedalCalls == 0 && brakeCalls == 0 && coolantCalls == 0 && ambientCalls == 0,
                "graph controls do not acquire or advance the local model");
            Check(Find<TextBlock>(view, "RpmText").Text == "800", "current MODEL RPM");
            var rpmNeedle = Find<System.Windows.Shapes.Line>(view, "ModelRpmNeedle");
            var torqueNeedle = Find<System.Windows.Shapes.Line>(view, "ModelTorqueNeedle");
            var afrNeedle = Find<System.Windows.Shapes.Line>(view, "ModelAfrNeedle");
            var ectNeedle = Find<System.Windows.Shapes.Line>(view, "ModelCoolantNeedle");
            Check(rpmNeedle.Visibility == Visibility.Visible && Eq(rpmNeedle.X2, 46 + 30 * Math.Sin(-108 * Math.PI / 180)) &&
                Eq(rpmNeedle.Y2, 46 - 30 * Math.Cos(-108 * Math.PI / 180)) &&
                ectNeedle.Visibility == Visibility.Visible, "needles follow the accepted MODEL sample");
            view.ApplySnapshot(sample with { Frame = Frame(0, 9000) with { EctC = double.NaN } }, trend);
            Check(rpmNeedle.Visibility == Visibility.Collapsed && ectNeedle.Visibility == Visibility.Collapsed &&
                Find<TextBlock>(view, "RpmText").Text == "9000" && Find<TextBlock>(view, "CoolantText").Text == "—",
                "out-of-scale and unknown inputs do not peg either gauge or clamp numeric values");
            view.ApplySnapshot(sample with { Frame = Frame(0, 0) }, trend);
            Check(rpmNeedle.Visibility == Visibility.Visible && rpmNeedle.X2 < 46 && rpmNeedle.Y2 > 46,
                "a true zero RPM has a needle distinct from an absent sample");
            view.ApplySnapshot(sample, trend);
            Check(afrNeedle.Visibility == Visibility.Visible &&
                  Eq(afrNeedle.X2, 46 + 30 * Math.Sin((-135 + 270 * (14.7 - 7) / 17) * Math.PI / 180)),
                  "AFR reads the accepted local combustion value");
            view.ApplySnapshot(sample with { Frame = Frame(0, 800, 31) }, trend);
            Check(afrNeedle.Visibility == Visibility.Collapsed && Find<TextBlock>(view, "AfrText").Text != "—",
                  "off-scale model AFR is not pinned to the dial maximum");
            view.ApplySnapshot(sample, trend);
            var activeNames = new[] { "LoadText", "AfrText", "TargetAfrText", "SparkText" };
            Check(activeNames.All(n => Find<TextBlock>(view, n).Text != "—"), "valid local combustion values displayed");
            // Same finite nominal payload, unavailable observation; preserve RPM/coolant.
            var stoppedFrame = Frame(0, 0) with { TraceRow = -1, TraceCol = -1, ModelCombustionValuesValid = false };
            view.ApplySnapshot(sample with { Frame = stoppedFrame }, trend);
            Check(afrNeedle.Visibility == Visibility.Collapsed && activeNames.All(n => Find<TextBlock>(view, n).Text == "—") &&
                Find<TextBlock>(view, "RpmText").Text == "0" && Find<TextBlock>(view, "CoolantText").Text != "—",
                "stopped nominal combustion values hidden, other MODEL observations retained");
            view.ApplySnapshot(sample, trend);
            Check(activeNames.All(n => Find<TextBlock>(view, n).Text != "—"), "valid new MODEL observation restores combustion display");
            Check(Find<TextBlock>(view, "OriginText").Text.Contains("Выбран PLANT_ONLY · кадр PLANT_ONLY"), "accepted local MODEL has explicit PLANT_ONLY evidence");
            Check(Eq(pedalControl.Value, 5) && Eq(brakeControl.Value, 9), "owner state reaches controls");
            Check(Eq(resetCoolant.Value, 22) && Eq(resetAmbient.Value, 22), "owner pending temperatures reach local controls");
            Check(Find<TextBlock>(view, "FrameTimeText").Text.Contains("0.000", StringComparison.Ordinal), "frame time displays model clock");
            Check(pedalCalls == 0 && brakeCalls == 0 && coolantCalls == 0 && ambientCalls == 0,
                "snapshot refresh does not echo commands");

            // Neutral, typed snapshots exercise the actual UI without a model instance or provider.
            string Label(string n) => Find<TextBlock>(view, n).Text;
            var observed = new EngineCockpitObservation(0, EngineCockpitPhase.Running, 780, true, true,
                20, 5, 4, 2, -3, 16, 20);
            foreach (var (phase, caption) in new[] {
                (EngineCockpitPhase.Stopped, "остановлен"),
                (EngineCockpitPhase.Cranking, "прокрутка"),
                (EngineCockpitPhase.Running, "работает"),
                (EngineCockpitPhase.Coasting, "выбег") })
            {
                bool active = phase == EngineCockpitPhase.Running;
                var typedFrame = Frame(0, 800) with { ModelCombustionValuesValid = active,
                    TraceRow = active ? 0 : -1, TraceCol = active ? 0 : -1 };
                view.ApplySnapshot(sample with { SelectedSourceMode = "MODEL", Frame = typedFrame,
                    Observation = observed with { Phase = phase } }, trend);
                Check(Label("EngineStateText").Contains(caption), "typed model phase: " + phase);
            }
            string Number(double value, string unit) => value.ToString("0.0", CultureInfo.CurrentCulture) + unit;
            Check(Label("RpmText") == "800" && Label("IdleTargetText").Contains("780") &&
                  Label("IdleControlText").Contains("РХХ на ограничении"), "idle target differs from current MODEL RPM and preserves control state");
            Check(torqueNeedle.Visibility == Visibility.Visible &&
                  Eq(torqueNeedle.X2, 46 + 30 * Math.Sin((-135 + 270.0 * (16 + 200) / 520) * Math.PI / 180)),
                  "shaft moment uses a signed scale and the same-time typed observation");
            Check(Label("TorqueText") == Number(16, " Н·м") &&
                  Label("CombustionTorqueText") == Number(20, " Н·м") &&
                  Label("StarterTorqueText") == Number(5, " Н·м") &&
                  Label("FrictionTorqueText") == Number(4, " Н·м") &&
                  Label("BrakeTorqueText") == Number(2, " Н·м") &&
                  Label("ConstraintTorqueText") == Number(-3, " Н·м") &&
                  Label("ThermostatText").Contains(Number(20, " %")), "computed model observation is rendered without recomputing torque");
            view.ApplySnapshot(sample with { SelectedSourceMode = "MODEL", Advancing = false,
                Frame = Frame(0, 800) with { ModelCombustionValuesValid = false, TraceRow = -1, TraceCol = -1 },
                Observation = observed with { Phase = EngineCockpitPhase.Coasting } }, trend);
            Check(Label("EngineStateText").Contains("Пауза") && Label("EngineStateText").Contains("выбег") &&
                  Label("TorqueText") == Number(16, " Н·м"), "paused display keeps explicitly labelled last observation");
            view.ApplySnapshot(sample with { SelectedSourceMode = "MODEL", Observation = observed with { ModelTimeSeconds = 1 } }, trend);
            Check(torqueNeedle.Visibility == Visibility.Collapsed && Label("RpmText") == "800" && Label("TorqueText") == "—" &&
                  Label("IdleTargetText").EndsWith("—") && Label("EngineStateText").Contains("фаза расчёта недоступна"),
                  "observation from another model time is never attached to the frame");
            view.ApplySnapshot(sample with { SelectedSourceMode = "MODEL", Observation = observed with { ConstraintTorqueNm = double.NaN } }, trend);
            Check(Label("ConstraintTorqueText") == "—", "non-finite optional component is unavailable");
            view.ApplySnapshot(sample with { SelectedSourceMode = "MODEL", Frame = Frame(0, 800, source: "DEMO"), Observation = observed }, trend);
            Check(Label("RpmText") == "—" && Label("TorqueText") == "—" && Label("IdleTargetText").EndsWith("—") &&
                  Label("OriginText").Contains("Выбран PLANT_ONLY · кадр UNAVAILABLE"),
                "foreign frame cannot provide current local model values");
            view.ApplySnapshot(sample with { IsModelSource = false, SelectedSourceMode = "VIRTUAL", Observation = observed }, trend);
            Check(!panel.IsEnabled && Label("OriginText").Contains("Выбран VIRTUAL_7951_12MHZ · кадр UNAVAILABLE") &&
                  Label("RpmText") == "—" && Label("TorqueText") == "—" && Label("IdleTargetText").EndsWith("—"),
                "unqualified virtual selector clears model values and disables local model actions");
            var namedPanel = Find<FrameworkElement>(view, "NamedEnginePanel");
            Check(namedPanel.Visibility == Visibility.Visible && Label("NamedEngineStatusText").StartsWith("UNAVAILABLE") &&
                Label("NamedEngineValuesText") == "", "virtual named card starts unavailable");
            var unverifiedText = Find<TextBlock>(view, "UnverifiedVirtualText");
            view.ApplyUnverifiedVirtualPreview(true, "UNVERIFIED · нейтральная сводка сообщения");
            Check(unverifiedText.Visibility == Visibility.Visible && unverifiedText.Text.StartsWith("UNVERIFIED") &&
                !panel.IsEnabled && Label("RpmText") == "—" && Label("NamedEngineValuesText") == "",
                "isolated message preview never becomes a MODEL gauge, diagnostic value or enabled action");
            view.ApplyUnverifiedVirtualPreview(true, null);
            Check(unverifiedText.Visibility == Visibility.Collapsed && unverifiedText.Text == "",
                "expired preview is cleared without a replacement");
            view.ApplyUnverifiedVirtualPreview(true, "UNVERIFIED · нейтральная сводка сообщения");
            // Neutral, already-projected values only; no real source or engine exists in this fixture.
            var namedOwner = new NamedSessionOwner("neutral-cockpit", NamedSampleOrigin.Virtual);
            var namedFrame = new NamedObservationFrame(namedOwner, NamedSampleOrigin.Virtual, 1, new DateTimeOffset(Epoch),
                new[] { new NamedDisplayObservation("STATUS_MOTORDREHZAHL", 1.25, "1/min"),
                        new NamedDisplayObservation("STATUS_MOTORTEMPERATUR", 2.5, "Grad C") });
            var named = QualifiedNamedDiagnosticsPresentation.Build(true,
                new NamedSessionView(NamedSessionViewStatus.AcceptedNew, namedFrame));
            view.ApplyNamedReadOnlyPresentation(true, named);
            Check(named.Identity is { Sequence: 1 } && ReferenceEquals(named.Identity.Owner, namedOwner) &&
                named.Identity.ObservedUtc == namedFrame.ObservedUtc && Label("NamedEngineStatusText") == named.StatusText,
                "shared named identity is owner token, sequence and timestamp");
            Check(Label("NamedEngineValuesText").Contains("1.25 об/мин") &&
                Label("NamedEngineValuesText").Contains("2.5 °C") && Label("NamedEngineValuesText").Contains("—"),
                "cockpit mirrors projected exact-unit values without inventing missing fields");
            Check(!panel.IsEnabled && Label("RpmText") == "—" && Label("TorqueText") == "—",
                "named projection neither substitutes model frame nor enables local controls");
            view.ApplyNamedReadOnlyPresentation(true, QualifiedNamedDiagnosticsPresentation.Build(true,
                new NamedSessionView(NamedSessionViewStatus.Stale, null)));
            Check(Label("NamedEngineStatusText").Contains("устарел") && Label("NamedEngineValuesText") == "",
                "stale publication clears cockpit named values");
            view.ApplyNamedReadOnlyPresentation(true, named);
            view.ApplySnapshot(sample with { IsModelSource = false, SelectedSourceMode = "KW71", Observation = observed }, trend);
            Check(namedPanel.Visibility == Visibility.Collapsed && Label("NamedEngineValuesText") == "",
                "source change hides and clears named values");
            Check(unverifiedText.Visibility == Visibility.Collapsed && unverifiedText.Text == "",
                "source change clears the separate unverified preview");
            Check(!panel.IsEnabled && Label("OriginText").Contains("Выбран HW_KW71 · кадр UNAVAILABLE") &&
                  Label("RpmText") == "—" && Label("TorqueText") == "—" && Label("IdleTargetText").EndsWith("—"),
                "hardware selection cannot relabel a stale local sample as hardware evidence");
            view.ApplySnapshot(sample with { SelectedSourceMode = "MODEL", Frame = null, Observation = observed }, trend);
            Check(panel.IsEnabled && Label("OriginText").Contains("Выбран PLANT_ONLY · кадр UNAVAILABLE") &&
                  Label("RpmText") == "—" && Label("TorqueText") == "—",
                "return to local mode without a new frame remains unavailable");
            view.ApplySnapshot(sample with { SelectedSourceMode = "MODEL", Observation = observed }, trend);
            var air = new EngineManifoldObservation(85260, 303.15, .012, .013, -.001, .0042);
            var withAir = observed with { Manifold = air };
            var airSnapshot = sample with { SelectedSourceMode = "MODEL", Observation = withAir };
            view.ApplySnapshot(airSnapshot, trend);
            Check(Label("ManifoldPressureText").Contains("85.3 кПа") && Label("ManifoldPressureText").Contains("30.0 °C"),
                "local air display converts pressure and temperature; explicit absolute pressure");
            Check(Label("ManifoldFlowText").Contains("12.0 г/с") && Label("ManifoldFlowText").Contains("13.0 г/с") &&
                Label("ManifoldFlowText").Contains("-1.0 г/с") && Label("ManifoldMassText").Contains("4.20 г"),
                "local air display converts rates and signed vent, not a MAF value");
            view.ApplySnapshot(airSnapshot with { Advancing = false }, trend);
            Check(Label("EngineStateText").Contains("Пауза") && Label("ManifoldPressureText").Contains("кПа"),
                "intentional pause retains labelled last local air observation");
            foreach (var invalid in new[] {
                airSnapshot with { Observation = withAir with { ModelTimeSeconds = 1 } },
                airSnapshot with { Observation = withAir with { Manifold = air with { VentKgPerS = 0.001 } } },
                airSnapshot with { Observation = withAir with { Manifold = air with { PressurePa = double.NaN } } },
                airSnapshot with { IsModelSource = false, SelectedSourceMode = "VIRTUAL" },
                airSnapshot with { Frame = Frame(0, 800, source: "DEMO") },
                airSnapshot with { Frame = null },
                airSnapshot with { Observation = observed } })
            {
                view.ApplySnapshot(invalid, trend);
                Check(!Label("ManifoldPressureText").Contains("кПа") && !Label("ManifoldFlowText").Contains("г/с") &&
                    Label("ManifoldMassText").EndsWith("—"), "invalid or foreign air context clears all quantities");
            }
            view.ApplySnapshot(sample with { SelectedSourceMode = "MODEL", Observation = observed }, trend);
            Check(pedalCalls == 0 && brakeCalls == 0 && coolantCalls == 0 && ambientCalls == 0,
                "phase and source presentation changes never issue local input callbacks");

            Click(ignitionButton);
            Click(advanceButton);
            conditions.IsExpanded = true; // the same control route a person opens
            resetCoolant.Value = -11;
            resetAmbient.Value = 7;
            Check(coolantCalls == 1 && Eq(coolant, -11) && ambientCalls == 1 && Eq(ambient, 7),
                "production pending coolant/ambient slider handlers stay independent");
            Click(coldButton);
            pedalControl.Value = 17;
            brakeControl.Value = 34;
            Check(ignition == 1 && advances == 1 && cold == 1, "production button handlers invoke local callbacks");
            Check(pedalCalls == 1 && Eq(pedal, 17), "production pedal handler");
            Check(brakeCalls == 1 && Eq(brake, 34), "production brake handler");
            Check(starter == 0, "starter never engaged in neutral callback test");

            view.ApplySnapshot(sample with { Advancing = false, Frame = null, PendingCoolantC = -11, PendingAmbientC = 7 }, Array.Empty<EngineTrendPoint>());
            Check(Find<TextBlock>(view, "RpmText").Text == "—", "absent frame is not substituted");
            Check(!starterButton.IsEnabled, "paused model disables starter hold");
            Check(Eq(resetCoolant.Value, -11) && Eq(resetAmbient.Value, 7), "independent pending temperatures retained");
            Check(pedalCalls == 1 && brakeCalls == 1 && coolantCalls == 1 && ambientCalls == 1,
                "owner refresh still does not echo callbacks");
            view.ApplySnapshot(sample with { Advancing = true, PendingCoolantC = -11, PendingAmbientC = 7 }, trend);
            Check(starterButton.IsEnabled && starter == 0, "local resume enables only a new explicit starter action");

            view.ApplySnapshot(sample with { IsModelSource = false }, trend);
            Check(!panel.IsEnabled && Find<TextBlock>(view, "RpmText").Text == "—", "unavailable source clears MODEL display");
            Check(Find<TextBlock>(view, "CoolantText").Text == "—", "unavailable coolant cleared");
            Check(rpmNeedle.Visibility == Visibility.Collapsed && ectNeedle.Visibility == Visibility.Collapsed &&
                  torqueNeedle.Visibility == Visibility.Collapsed && afrNeedle.Visibility == Visibility.Collapsed,
                  "source loss clears all four needles");
            Check(Find<TextBlock>(view, "ResetCoolantValueText").Text == "—" &&
                  Find<TextBlock>(view, "ResetAmbientValueText").Text == "—" &&
                  !resetCoolant.IsEnabled && !resetAmbient.IsEnabled && !starterButton.IsEnabled,
                "unavailable source clears pending labels and disables model actions");
            Check(Find<TextBlock>(view, "OriginText").Text.Contains("кадр UNAVAILABLE", StringComparison.Ordinal), "unavailable source label");
            // Raise a routed event directly to verify the handler guard, even without physical input.
            Click(ignitionButton, requireEnabled: false);
            Click(advanceButton, requireEnabled: false);
            Click(coldButton, requireEnabled: false);
            pedalControl.Value = 23;
            brakeControl.Value = 58;
            resetCoolant.Value = -24;
            resetAmbient.Value = 18;
            Check(ignition == 1 && advances == 1 && cold == 1 && pedalCalls == 1 && brakeCalls == 1 &&
                  coolantCalls == 1 && ambientCalls == 1 && starter == 0, "unavailable source rejects callbacks");
        }
        finally
        {
            Find<ComboBox>(view, "TrendChannels").SelectedIndex = 8;
            Find<ComboBox>(view, "TrendWindow").SelectedIndex = 2;
            view.Close();
        }

        Check(File.ReadAllText(trendPreferences) == "trend-v1|airflow|20", "only two display selectors persisted");
        var reopened = new EngineWindow(actions, trendPreferences);
        try
        {
            Show(reopened, "reopened real engine view");
            Check(!Find<FrameworkElement>(reopened, "ModelActionsPanel").IsEnabled, "reopen never inherits stale owner");
            Check(Find<TextBlock>(reopened, "RpmText").Text == "—", "reopen has no stale frame");
            var restoredTrend = Find<EngineTrendControl>(reopened, "Trend");
            Check(Find<ComboBox>(reopened, "TrendChannels").SelectedIndex == 8 &&
                Find<ComboBox>(reopened, "TrendWindow").SelectedIndex == 2 &&
                restoredTrend.ViewMode == EngineTrendMode.IntakeFlow &&
                restoredTrend.VisibleDrawableCount == 0, "stored mode and horizon restored without old history");
        }
        finally { reopened.Close(); }
        try
        {
            foreach (string invalid in new[] { "trend-v1|airflow|bogus", "trend-v1|bad|20", "trend-v1|rpm|10|extra", new string('x', 97) })
            {
                File.WriteAllText(trendPreferences, invalid);
                var rejected = new EngineWindow(actions, trendPreferences);
                try
                {
                    Check(Find<ComboBox>(rejected, "TrendChannels").SelectedIndex == 0 &&
                          Find<ComboBox>(rejected, "TrendWindow").SelectedIndex == 0 &&
                          File.ReadAllText(trendPreferences) == invalid,
                          "invalid trend preferences rejected atomically without overwrite");
                }
                finally { rejected.Close(); }
            }
        }
        finally { Directory.Delete(Path.GetDirectoryName(trendPreferences)!, true); }
    }

    private static void VerifyLoggerControls()
    {
        var chart = new LogViewerControl();
        var panel = new LogIntervalPanel { Chart = chart };
        var dock = new DockPanel();
        DockPanel.SetDock(panel, Dock.Bottom);
        dock.Children.Add(panel);
        dock.Children.Add(chart);
        var w = new Window { Title = "MODEL logger regression (neutral frames)", Content = dock, Width = 900, Height = 600 };
        try
        {
            Show(w, "real logger controls");
            var all = FindButton(panel, "Весь интервал A/B");
            var fit = FindButton(panel, "Всё время на графике");
            var prev = FindButton(panel, "◀ Кадр");
            var next = FindButton(panel, "Кадр ▶");
            var start = FindButton(panel, "Начало");
            var end = FindButton(panel, "Конец");
            int openedA=0,clearedA=0,openedPair=0,savedPair=0,savedCsv=0,savedMsl=0,openedB=0,clearedB=0;
            panel.OpenARequested += () => openedA++;
            panel.ClearARequested += () => clearedA++;
            panel.OpenPairRequested += () => openedPair++;
            panel.SavePairRequested += () => savedPair++;
            panel.SaveCsvRequested += () => savedCsv++;
            panel.SaveMslRequested += () => savedMsl++;
            panel.OpenBRequested += () => openedB++;
            panel.ClearBRequested += () => clearedB++;
            var closeA=FindButton(panel,"Закрыть импорт A");
            var saveCsv=FindButton(panel,"Сохранить A .csv");
            var saveMsl=FindButton(panel,"Сохранить A .msl");
            var closeB=FindButton(panel,"Закрыть B");
            var savePair=FindButton(panel,"Сохранить A/B");
            Check(!all.IsEnabled && !prev.IsEnabled && !next.IsEnabled && !start.IsEnabled && !end.IsEnabled, "empty logger disables buttons");
            Check(!closeA.IsEnabled&&!saveCsv.IsEnabled&&!saveMsl.IsEnabled&&!closeB.IsEnabled&&!savePair.IsEnabled,
                "persistent toolbar disables unavailable close/export actions");
            Check(panel.SourceAChipLabel.Contains("UNAVAILABLE")&&panel.SourceBChipLabel.Contains("нет импорта"),
                "empty source chips distinguish unavailable A and absent B");
            // The actual panel/chart route must not turn finite stopped-engine placeholders into observations.
            var stoppedForLog=Frame(.2, 320) with { ModelCombustionValuesValid=false, LoadMs=77, Afr=40, TargetAfr=55, IgnDeg=88 };
            var phaseLog=new[]{Frame(0, 800),stoppedForLog,Frame(.4, 900)};
            chart.UpdateFrames(phaseLog,1,Array.Empty<TelemetryFrame>(),LogViewOrigin.CurrentModel);
            Check(chart.CursorReadout(0,"F0") == "320" && chart.CursorReadout(1,"F2") == "—" &&
                  chart.CursorReadout(2,"F2") == "—" && chart.CursorReadout(4,"F1") == "—",
                  "logger inspector uses actual cursor RPM and masks stopped-engine placeholders");
            // Render the real control offscreen; outlined dots are exact cursor
            // samples, distinct from the filled line-start dots. No hardware.
            int RenderCursorDots(IReadOnlyList<TelemetryFrame> samples,int cursor)
            {
                // Use a separate unparented control so its dimensions do not
                // depend on the UI-test window/monitor.
                var probe = new LogViewerControl();
                probe.UpdateFrames(samples, cursor, Array.Empty<TelemetryFrame>(), LogViewOrigin.CurrentModel);
                probe.Measure(new Size(720,320)); probe.Arrange(new Rect(0,0,720,320));
                var visual=new DrawingVisual();
                using(var draw=visual.RenderOpen())
                    typeof(LogViewerControl).GetMethod("OnRender",BindingFlags.Instance|BindingFlags.NonPublic)!.Invoke(probe,new object[]{draw});
                int Count(Drawing node) => node is DrawingGroup group ? group.Children.Sum(Count) :
                    node is GeometryDrawing gd && gd.Pen!=null && gd.Geometry is EllipseGeometry eg &&
                    eg.RadiusX==3&&eg.RadiusY==3 ? 1 : 0;
                return Count(visual.Drawing);
            }
            Check(RenderCursorDots(Array.Empty<TelemetryFrame>(),-1)==0,"empty chart has no invented cursor dots");
            Check(RenderCursorDots(phaseLog,1)==1,"stopped frame: only confirmed RPM cursor dot");
            Check(RenderCursorDots(phaseLog,0)==5,"five real observations produce five cursor dots");
            var byPhase=chart.AnalyzeModelA();
            Check(byPhase.SampleCount==3 && Enumerable.Range(1,4).All(j=>byPhase.Channels[j].ValidCount==2)
                && byPhase.Channels[0].ValidCount==3 && Enumerable.Range(5,3).All(j=>byPhase.Channels[j].ValidCount==3)
                && Eq(byPhase.Channels[3].Mean,14.7),"inactive phase excludes only four combustion channels, not the real sample or RPM");
            var betweenPhase=LogTimeline.VisibleSpan(phaseLog,.10,.15,f=>LogObservation.Combustion(f,f.Afr));
            Check(betweenPhase.First==betweenPhase.EndExclusive,"finite placeholder cannot bridge AFR plot across stopped combustion");
            var inactiveCursor=Descendants(panel).OfType<TextBlock>().FirstOrDefault(x=>x.Text.StartsWith("Курсор "));
            Check(inactiveCursor!=null && inactiveCursor.Text.Contains("RPM 320") && inactiveCursor.Text.Contains("AFR —/—")
                && inactiveCursor.Text.Contains("УОЗ —") && inactiveCursor.Text.Contains("Нагр. —"),
                "actual logger cursor retains RPM but shows dashes, never plausible inactive fuel/spark values");
            var legacyLog=new[]{stoppedForLog with{SourceTag="IMPORTED_MODEL", ModelTimeSeconds=null}};
            chart.UpdateFrames(legacyLog,0,Array.Empty<TelemetryFrame>(),LogViewOrigin.ImportedA);
            Check(Eq(chart.AnalyzeModelA().Channels[3].Mean,40) &&
                Descendants(panel).OfType<TextBlock>().Any(x=>x.Text.Contains(LogObservation.ImportNote)),
                "legacy imported file retains stated value with visible warning about missing phase flag");
            var a = new[] { Frame(0, 700), Frame(2, 900, double.NaN), Frame(4, 1100) };
            var b = new[] { Frame(0,99999) with{SourceTag="IMPORTED_MODEL",ModelTimeSeconds=null},
                Frame(4,99999) with{SourceTag="IMPORTED_MODEL",ModelTimeSeconds=null} };
            chart.UpdateFrames(a,-1,b,LogViewOrigin.CurrentModel);
            if (_layoutOnly) MeasureContent(w, "populated logger view"); else w.UpdateLayout();
            Check(all.IsEnabled && prev.IsEnabled && next.IsEnabled && start.IsEnabled && end.IsEnabled, "populated logger enables buttons");
            Click(FindButton(panel,"Открыть A"));
            Click(saveCsv);Click(saveMsl);
            Click(FindButton(panel,"Открыть B"));Click(closeB);
            Click(FindButton(panel,"Открыть A/B"));Click(savePair);
            Check(openedA==1&&clearedA==0&&openedPair==1&&savedPair==1&&savedCsv==1&&savedMsl==1&&openedB==1&&clearedB==1,
                "persistent local file toolbar routes each existing action exactly once");
            Check(!closeA.IsEnabled&&panel.SourceAChipLabel.Contains("PLANT_ONLY")&&
                panel.SourceAChipLabel.Contains("текущий MODEL")&&panel.SourceAChipLabel.Contains("3 кадров")&&
                panel.SourceBChipLabel.Contains("IMPORTED_LOG")&&panel.SourceBChipLabel.Contains("2 кадров"),
                "typed current A and imported B chips show independent actual counts");
            Check(chart.ActiveCursorIndex == 2, "latest MODEL A frame default cursor");
            Check(chart.AnalyzeModelA().SampleCount == 3 && Eq(chart.AnalyzeModelA().Channels[0].Mean, 900), "analysis excludes B");
            Check(chart.AnalyzeModelA().Channels[3].ValidCount == 2, "invalid samples excluded per channel");
            Check(chart.AnalyzeB().SampleCount == 2 && Eq(chart.AnalyzeB().Channels[0].Mean, 99999),
                "comparison B computed separately");
            var toggles = Descendants(panel).OfType<CheckBox>().ToArray();
            Check(LogViewerControl.SignalLabels.Count == 8 && toggles.Length == 8, "eight local signal switches");
            for (int i = 0; i < LogViewerControl.SignalLabels.Count; i++)
            {
                var toggle = toggles.Single(x => x.Content?.ToString() == LogViewerControl.SignalLabels[i]);
                bool old = chart.IsSignalVisible(i);
                toggle.IsChecked = !old;
                Check(chart.IsSignalVisible(i) == !old, "real channel toggle " + i);
                toggle.IsChecked = old;
                Check(chart.IsSignalVisible(i) == old, "restore channel toggle " + i);
            }

            // Viewport is a local display calculation; reflection checks the result of actual routed button handlers.
            var wholeViewport = ReadViewport(chart);
            Check(Eq(wholeViewport.From, 0) && Eq(wholeViewport.To, 4), "initial shared time viewport");
            Click(FindButton(panel, "+"));
            var zoomed = ReadViewport(chart);
            Check(Eq(zoomed.To - zoomed.From, 2), "zoom-in button halves displayed duration");
            Click(FindButton(panel, "←"));
            var panned = ReadViewport(chart);
            Check(panned.From < zoomed.From && Eq(panned.To - panned.From, 2), "pan-left button shifts within time range");
            Click(FindButton(panel, "→"));
            Check(Eq(ReadViewport(chart).From, zoomed.From), "pan-right returns viewport");
            Click(FindButton(panel, "−"));
            Check(Eq(ReadViewport(chart).To - ReadViewport(chart).From, 4), "zoom-out restores duration");
            Click(FindButton(panel, "+"));
            Click(fit);
            Check(Eq(ReadViewport(chart).From, 0) && Eq(ReadViewport(chart).To, 4), "fit button restores whole viewport");

            Click(prev);
            Check(chart.ActiveCursorIndex == 1, "previous frame handler");
            Click(start);
            Click(next);
            Check(chart.ActiveCursorIndex == 2, "next frame handler");
            Click(end);
            var selected = chart.AnalyzeModelA();
            Check(chart.HasInterval && selected.SampleCount == 2 && Eq(selected.Channels[0].Mean, 1000), "start/end handlers select actual A interval");
            Check(selected.First == Epoch.AddSeconds(2) && selected.Last == Epoch.AddSeconds(4), "selection retains original timestamps");
            Click(FindButton(panel,"+"));
            var selectedViewport=ReadViewport(chart);
            Click(all);
            Check(!chart.HasInterval&&chart.AnalyzeModelA().SampleCount==3&&
                Eq(ReadViewport(chart).From,selectedViewport.From)&&Eq(ReadViewport(chart).To,selectedViewport.To),
                "whole A/B analysis resets selection without changing zoom");
            Click(start);Click(end);Click(fit);
            Check(chart.HasInterval&&chart.AnalyzeModelA().SampleCount==1&&
                Eq(ReadViewport(chart).From,0)&&Eq(ReadViewport(chart).To,4),
                "fit all graph time leaves independent analysis interval selected");
            Click(all);
            chart.UpdateFrames(Array.Empty<TelemetryFrame>(), -1, Array.Empty<TelemetryFrame>());
            Check(chart.AnalyzeModelA().SampleCount == 0 && !all.IsEnabled, "cleared source resets visible analysis and actions");
            Check(chart.CursorReadout(0,"F0") == "—" && chart.CursorReadout(7,"F2") == "—",
                  "empty logger clears numeric cards, not zero measurements");
            var thumbnailMap = new double[,]{{4, double.NaN}, {8, 12}};
            static Color PreviewColor(double t) => Color.FromRgb((byte)(t * 255), 0, 0);
            var thumbnail = LogViewerControl.MakeProjectPreview(thumbnailMap, PreviewColor, out var mapCaption);
            Check(thumbnail?.IsFrozen == true && mapCaption.StartsWith("2×2 · все ячейки") &&
                  thumbnailMap[0,0] == 4 && double.IsNaN(thumbnailMap[0,1]) &&
                  LogViewerControl.MakeProjectPreview(null, PreviewColor, out _) == null &&
                  LogViewerControl.MakeProjectPreview(new double[,]{{double.NaN}}, PreviewColor, out _) == null,
                  "actual local values yield a frozen read-only thumbnail; empty/missing values yield no brush");
            var wideMap = new double[1,256]; wideMap[0,255] = 37;
            Check(LogViewerControl.MakeProjectPreview(wideMap, PreviewColor, out var wideCaption) != null &&
                  wideCaption.Contains("выборка 48×1") && wideCaption.Contains("37"),
                  "256-column preview labels decimation, retaining last column");

            // Integrate actual local file import with the actual WPF chart. Pure
            // format/invalid-write tests belong to WpfLoggerFileProbe.
            var fixtureA = new[]
            {
                Frame(10, 721.5) with { TimestampUtc = Epoch },
                Frame(10.11, 888.125) with { TimestampUtc = Epoch.AddHours(2) },
            };
            var fixtureB = new[] { Frame(20, 1234) with { TimestampUtc = Epoch.AddDays(1) } };
            var imported = RoundTripPair(fixtureA, fixtureB);
            chart.UpdateFrames(imported.A,-1,imported.B,LogViewOrigin.ImportedA);
            Check(chart.IsImportedA && chart.FrameCount == 2 && chart.CompareFrameCount == 1 &&
                  chart.TryGetACursor(out var importedCursor) && importedCursor.SourceTag == "IMPORTED_MODEL" &&
                  Eq(importedCursor.Rpm, 888.125) && Eq(chart.CursorElapsed, .11),
                "actual imported A/B file populates chart using saved model elapsed and nonlive origin");
            Check(chart.AnalyzeModelA().SampleCount == 2 && chart.AnalyzeB().SampleCount == 1,
                "imported A/B separate statistics");
            Click(closeA);
            Check(clearedA==1&&panel.SourceAChipLabel.Contains("IMPORTED_LOG")&&
                panel.SourceAChipLabel.Contains("2 кадров"),"explicit imported A enables its existing close action and chip");
            var onlyB = RoundTripPair(Array.Empty<TelemetryFrame>(), fixtureB);
            Check(onlyB.A.Count == 0, "B-only pair load preserves absent A");
            var singleB = onlyB.B;
            chart.UpdateFrames(onlyB.A,-1,singleB,LogViewOrigin.ImportedA);
            Check(chart.AOrigin==LogViewOrigin.ImportedA&&chart.IsImportedA&&chart.AClockLabel=="нет кадров",
                "empty imported A is still explicitly imported, never current MODEL");
            Check(!saveCsv.IsEnabled&&!saveMsl.IsEnabled&&closeA.IsEnabled&&closeB.IsEnabled&&savePair.IsEnabled&&
                panel.SourceAChipLabel.Contains("0 кадров")&&panel.SourceBChipLabel.Contains("1 кадров"),
                "B-only import cannot export absent A; pair and explicit close remain available");
            Check(chart.FrameCount == 1 && chart.PrimaryIsB && chart.ActiveCursorIndex == 0 &&
                  chart.TryGetCursor(out var onlyBFrame) && Eq(onlyBFrame.Rpm, 1234), "single B frame is a valid primary cursor");
            Check(chart.CursorReadout(0,"F0") == "1234" && chart.EventLeadingSeries.StartsWith("B · IMPORTED_LOG"),
                  "reference inspector follows B-only imported cursor rather than the absent A");
            Check(!chart.TryGetACursor(out _) && chart.TryGetCompareCursor(out var compare) && Eq(compare.Rpm, 1234),
                "B-only cursor never fabricated as A");
            Check(chart.AnalyzeModelA().SampleCount == 0 && chart.AnalyzeB().SampleCount == 1 && prev.IsEnabled,
                "single B has independent statistics and controls");
            Click(start);
            Click(end);
            Check(chart.HasInterval && chart.AnalyzeB().SampleCount == 1, "one-frame B interval");
            Click(all);

            // Clock regression: actual MODEL elapsed is clean even when observed UTC repeats/goes backward.
            var modelClock = new[]
            {
                Frame(10, 700) with { TimestampUtc = Epoch.AddHours(1) },
                Frame(10.11, 900) with { TimestampUtc = Epoch.AddHours(1) },
                Frame(10.22, 1100) with { TimestampUtc = Epoch },
            };
            chart.UpdateFrames(modelClock,-1,Array.Empty<TelemetryFrame>(),LogViewOrigin.CurrentModel);
            chart.ResetCursor();
            Check(chart.ActiveCursorIndex == 2 && Eq(chart.CursorElapsed, .22), "MODEL cursor elapsed independent of wall clock");
            Click(prev);
            Check(chart.ActiveCursorIndex == 1 && Eq(chart.CursorElapsed, .11), "MODEL previous cursor preserves elapsed");
            Click(start);
            Click(next);
            Click(end);
            var modelSelected = chart.AnalyzeModelA();
            Check(chart.HasInterval && modelSelected.SampleCount == 2 && Eq(modelSelected.Channels[0].Mean, 1000),
                "MODEL interval uses elapsed despite duplicate/backward observed UTC");
            Click(all);
            Check(chart.AnalyzeModelA().SampleCount == 3, "MODEL whole interval restores all samples");

            // Real local capture grows beyond imported B. The pair has not
            // changed: keep the chosen elapsed interval and snap its cursor to A.
            var growing = new List<TelemetryFrame> { Frame(10, 700), Frame(10.11, 900) };
            var longB = new[] {
                Frame(0, 200) with { SourceTag="IMPORTED_MODEL", ModelTimeSeconds=null },
                Frame(.11, 300) with { SourceTag="IMPORTED_MODEL", ModelTimeSeconds=null },
                Frame(.22, 400) with { SourceTag="IMPORTED_MODEL", ModelTimeSeconds=null }
            };
            chart.UpdateFrames(growing,-1,longB,LogViewOrigin.CurrentModel);
            Check(chart.PrimaryIsB && Eq(chart.CursorElapsed,.22),"longer B leads shared elapsed cursor");
            Click(prev); Click(start); Click(next); Click(end);
            Check(chart.HasInterval && chart.AnalyzeB().SampleCount==2,"B-led interval before A grows");
            growing.Add(Frame(10.22,1100)); growing.Add(Frame(10.33,1300));
            chart.UpdateFrames(growing,-1,longB,LogViewOrigin.CurrentModel);
            Check(!chart.PrimaryIsB && chart.HasInterval && Eq(chart.CursorElapsed,.22),
                "growing A overtakes B without losing cursor or interval");
            Check(chart.TryGetACursor(out var rebasedA) && Eq(rebasedA.Rpm,1100) &&
                  chart.TryGetCompareCursor(out var rebasedB) && Eq(rebasedB.Rpm,400),
                "rebased cursor selects same elapsed samples of separate runs");
            Check(chart.AnalyzeModelA().SampleCount==2 && Eq(chart.AnalyzeModelA().Channels[0].Mean,1000) &&
                  chart.AnalyzeB().SampleCount==2 && Eq(chart.AnalyzeB().Channels[0].Mean,350),
                "rebased fractional interval preserves exact A/B sample counts");

            // Actual chart actions -> local pair file -> imported chart.
            // The restored channel controls, interval and cursor must match
            // the same independent A/B samples and the elapsed viewport.
            for(int i=0;i<LogViewerControl.SignalLabels.Count;i++)
                toggles.Single(x=>x.Content?.ToString()==LogViewerControl.SignalLabels[i]).IsChecked=i==2;
            Click(FindButton(panel, "+"));Click(FindButton(panel, "←"));
            var savedViewport=ReadViewport(chart);
            var savedComparison=RoundTripPair(growing,longB,chart.CapturePairView());
            Check(savedComparison.View!=null&&savedComparison.View.VisibleChannels.SequenceEqual(new[]{"afr"}),
                "actual chart captures only selected stable channel ID");
            chart.UpdateFrames(savedComparison.A,-1,savedComparison.B,LogViewOrigin.ImportedA);
            Check(!chart.HasInterval&&Eq(ReadViewport(chart).To,.33),"opening data replaces old analysis before restoring saved view");
            foreach(var toggle in toggles)toggle.IsChecked=true;
            chart.RestorePairView(savedComparison.View);
            Check(LogViewerControl.SignalLabels.Select((label,i)=>
                chart.IsSignalVisible(i)==(i==2)&&
                (toggles.Single(x=>x.Content?.ToString()==label).IsChecked==true)==(i==2)).All(x=>x),
                "restored channel checkboxes match actual graph visibility");
            Check(chart.HasInterval&&Eq(chart.CursorElapsed,.22)&&chart.TryGetACursor(out var savedA)&&
                savedA.SourceTag=="IMPORTED_MODEL"&&Eq(savedA.Rpm,1100)&&chart.TryGetCompareCursor(out var savedB)&&
                savedB.SourceTag=="IMPORTED_MODEL"&&Eq(savedB.Rpm,400),"restored cursor points at actual imported samples");
            Check(chart.AnalyzeModelA().SampleCount==2&&chart.AnalyzeB().SampleCount==2&&
                Eq(chart.AnalyzeModelA().Channels[0].Mean,1000)&&Eq(chart.AnalyzeB().Channels[0].Mean,350),
                "restored analysis interval computes the original independent means");
            var restoredViewport=ReadViewport(chart);
            Check(Eq(savedViewport.From,restoredViewport.From)&&Eq(savedViewport.To,restoredViewport.To),
                "restored zoom and pan match the saved viewport");
            chart.UpdateFrames(imported.A,-1,imported.B,LogViewOrigin.ImportedA);chart.RestorePairView(imported.View);
            Check(imported.View==null&&!chart.HasInterval&&Eq(ReadViewport(chart).To,.11)&&chart.IsSignalVisible(2),
                "older data-only pair retains ordinary reset and current channel preference");
            for(int i=0;i<LogViewerControl.SignalLabels.Count;i++)
                toggles.Single(x=>x.Content?.ToString()==LogViewerControl.SignalLabels[i]).IsChecked=i<5;

            var shortA = new[]{Frame(20, 500)};
            chart.UpdateFrames(shortA,-1,longB,LogViewOrigin.CurrentModel);
            Click(start); Click(end); Click(FindButton(panel, "+"));
            Check(chart.PrimaryIsB && chart.HasInterval,"explicit B-led range on shorter A");
            var differentA = new[]{Frame(30, 600)};
            chart.UpdateFrames(differentA,-1,longB,LogViewOrigin.CurrentModel);
            Check(chart.PrimaryIsB && !chart.HasInterval && chart.AnalyzeModelA().SampleCount==1 &&
                  Eq(ReadViewport(chart).To,.22),"replacing A resets selection even if B stays primary");
            Click(start); Click(end);
            int analysisUpdates=0;
            chart.AnalysisChanged+=()=>analysisUpdates++;
            chart.ClearCompare();
            Check(analysisUpdates==1 && chart.CompareFrameCount==0 && !chart.PrimaryIsB &&
                  !chart.HasInterval && chart.AnalyzeB().SampleCount==0 && chart.ActiveCursorIndex==0,
                "clear B invalidates cursor/range and refreshes analysis immediately");

            chart.UpdateFrames(modelClock,-1,singleB,LogViewOrigin.Unavailable);
            Check(chart.AOrigin==LogViewOrigin.Unavailable&&!chart.TryGetACursor(out _)&&chart.AnalyzeModelA().SampleCount==0&&
                chart.TryGetCompareCursor(out _),"source unavailable discards stale MODEL A, keeping imported B separate");
            chart.UpdateFrames(imported.A,-1,singleB,LogViewOrigin.CurrentModel);
            Check(chart.AOrigin==LogViewOrigin.Unavailable&&chart.AnalyzeModelA().SampleCount==0,
                "an imported A cannot be reclassified as current MODEL by a view selection");
            chart.UpdateFrames(modelClock,-1,modelClock,LogViewOrigin.SavedModel);
            Check(chart.AOrigin==LogViewOrigin.SavedModel&&chart.AnalyzeModelA().SampleCount==3&&chart.CompareFrameCount==0,
                "stored local recording remains distinct; B refuses non-imported direct MODEL frames");
            Check(panel.SourceAChipLabel.Contains("RECORDED_PLANT_ONLY")&&
                panel.SourceBChipLabel.Contains("нет импорта")&&!closeB.IsEnabled,
                "saved-model source chip distinct from current and imported A");

            // Optional playback is a presentation view of an explicit local
            // recorded/imported log, never a current or recording MODEL mode.
            Check(chart.CanPlayback,"explicit saved capture can be viewed");
            var scrub=Descendants(panel).OfType<Slider>().Single();
            Check(scrub.IsEnabled&&scrub.Maximum==2&&scrub.Value==2,
                "saved recording has discrete seek slider at current real frame");
            scrub.Value=0;
            Check(chart.ActiveCursorIndex==0&&chart.CursorElapsed==0&&chart.AFrameCount==3,
                "scrubbing saved recording selects actual first frame without editing recording");
            Click(FindButton(panel,"▶ Просмотр записи"));
            Check(chart.IsPlaybackRunning&&chart.ActiveCursorIndex==0,"saved playback starts at an existing frame");
            chart.UpdateFrames(modelClock,-1,Array.Empty<TelemetryFrame>(),LogViewOrigin.RecordingModel);
            Check(!chart.CanPlayback&&!chart.IsPlaybackRunning&&
                !FindButton(panel,"▶ Просмотр записи").IsEnabled,"recording mode stops and disables playback");
            chart.TogglePlayback();
            Check(!chart.IsPlaybackRunning,"recording guard also enforced by chart action");
            Check(!scrub.IsEnabled&&scrub.Maximum==0&&!chart.CanScrubRecorded,
                "recording cannot be scrubbed as archived capture");
            var recordingCursor=chart.ActiveCursorIndex;
            chart.SeekRecordedFrame(0);
            Check(chart.ActiveCursorIndex==recordingCursor,"direct seek cannot change recording-mode cursor");

            // Cursor is in the trailing recording's actual gap. Previously the
            // chart returned the nearest edge, even 0.1 s into a missing span.
            var nestedGap=RoundTripPair(new[]{Frame(0,900),Frame(.2,950),Frame(.9,960),Frame(1.2,970)},
                new[]{Frame(0,400),Frame(.1,410),Frame(1,420),Frame(1.2,430)});
            chart.UpdateFrames(nestedGap.A,1,nestedGap.B,LogViewOrigin.ImportedA);
            Check(scrub.IsEnabled&&scrub.Maximum==3&&scrub.Value==1,"import seeks across actual primary frames");
            Check(chart.TryGetACursor(out var earlyA)&&Eq(earlyA.Rpm,950)&&!chart.TryGetCompareCursor(out _),
                "cursor presents A but no early B gap edge from reopened pair");
            scrub.Value=2;
            Check(chart.TryGetACursor(out var lateA)&&Eq(lateA.Rpm,960)&&!chart.TryGetCompareCursor(out _),
                "scrub selects actual A but no future B gap edge");
            Check(chart.ActiveCursorIndex==2&&Eq(chart.CursorElapsed,.9)&&scrub.Value==2,
                "scrub position follows actual irregular time, not a fictitious interpolated sample");
            chart.MoveCursor(1);
            Check(chart.TryGetCompareCursor(out var resumedB,out var resumedTime)&&Eq(resumedB.Rpm,430)&&Eq(resumedTime,1.2),
                "actual B observation returns after the gap");

            var gapPair=RoundTripPair(new[]{Frame(0,700),Frame(.1,900),Frame(1,1100),Frame(1.2,1300)},fixtureB);
            chart.UpdateFrames(gapPair.A,-1,gapPair.B,LogViewOrigin.ImportedA);
            Click(FindButton(panel,"▶ Просмотр записи"));
            Check(chart.IsPlaybackRunning&&chart.ActiveCursorIndex==0&&
                chart.TryGetCursor(out var pbStart)&&pbStart.SourceTag=="IMPORTED_MODEL",
                "imported playback is explicitly nonlive and starts on real sample");
            // Exercise the timer's deterministic advancement core through the
            // actual WPF control; no dispatcher-clock timing assumptions.
            chart.AdvancePlaybackBy(.05);
            Check(chart.ActiveCursorIndex==0,"playback holds the first frame before the next timestamp");
            chart.AdvancePlaybackBy(.05);
            Check(chart.ActiveCursorIndex==1&&Eq(chart.CursorElapsed,.1),"playback reaches the actual next sample time");
            Check(scrub.Value==1&&chart.IsPlaybackRunning,
                "playback drives slider without causing another seek or interrupting playback");
            chart.AdvancePlaybackBy(.6);
            Check(chart.ActiveCursorIndex==1&&chart.PlaybackStatus.Contains("разрыв"),"playback holds cursor across a gap");
            Click(FindButton(panel,"⏸ Пауза просмотра"));
            chart.AdvancePlaybackBy(1);
            Check(!chart.IsPlaybackRunning&&chart.ActiveCursorIndex==1,"paused presentation ignores advancement");
            Click(FindButton(panel,"▶ Просмотр записи"));
            chart.AdvancePlaybackBy(.31);
            Check(chart.IsPlaybackRunning&&chart.ActiveCursorIndex==2&&Eq(chart.CursorElapsed,1),
                "resume retains elapsed gap progress, selects actual next frame");
            scrub.Value=1;
            Check(!chart.IsPlaybackRunning&&chart.ActiveCursorIndex==1&&Eq(chart.CursorElapsed,.1),
                "manual slider seek pauses playback without adding data");
            scrub.Value=2;Click(next);
            Check(!chart.IsPlaybackRunning&&chart.ActiveCursorIndex==3&&chart.FrameCount==4&&scrub.Value==3,
                "manual frame step pauses without adding data and refreshes slider");
            Click(FindButton(panel,"■ К началу записи"));
            Check(!chart.IsPlaybackRunning&&chart.ActiveCursorIndex==0,"stop returns to first actual sample");

            Click(next);Click(start);Click(next);Click(end);
            Check(chart.HasInterval&&chart.AnalyzeModelA().SampleCount==2,"selected playback interval contains two samples");
            scrub.Value=3;
            Check(chart.HasInterval&&chart.AnalyzeModelA().SampleCount==2&&chart.ActiveCursorIndex==3,
                "manual seek outside selected range does not change interval or analysis");
            chart.SeekRecordedFrame(-1);chart.SeekRecordedFrame(4);
            Check(chart.ActiveCursorIndex==3,"invalid seek indices leave actual cursor unchanged");
            Click(FindButton(panel,"▶ Просмотр записи"));
            Check(chart.IsPlaybackRunning&&chart.ActiveCursorIndex==1,"playback respects selected interval start");
            chart.AdvancePlaybackBy(.95);
            Check(!chart.IsPlaybackRunning&&chart.ActiveCursorIndex==2&&chart.HasInterval&&
                chart.AnalyzeModelA().SampleCount==2&&chart.PlaybackStatus.Contains("завершён"),
                "playback stops at actual interval end without changing analysis");
            Click(FindButton(panel,"▶ Просмотр записи"));
            chart.RaiseEvent(new RoutedEventArgs(FrameworkElement.UnloadedEvent,chart));
            Check(!chart.IsPlaybackRunning,"unloaded chart stops presentation timer");
            Click(FindButton(panel,"▶ Просмотр записи"));
            chart.UpdateFrames(onlyB.A,-1,singleB,LogViewOrigin.ImportedA);
            Check(!chart.IsPlaybackRunning&&!chart.HasInterval&&chart.FrameCount==1,
                "replacement clears playback and prior interval");
            Check(!scrub.IsEnabled&&scrub.Maximum==0&&scrub.Value==0,
                "single-frame replacement resets and disables slider");
            Click(FindButton(panel,"▶ Просмотр записи"));
            Check(!chart.IsPlaybackRunning&&chart.ActiveCursorIndex==0&&chart.PrimaryIsB,
                "B-only single-frame playback finishes without starting timer");
            chart.UpdateFrames(modelClock,-1,Array.Empty<TelemetryFrame>(),LogViewOrigin.CurrentModel);
            Check(!chart.CanPlayback&&!chart.IsPlaybackRunning,"current MODEL cannot start archived playback");

            // Neutral local event navigation uses the leading actual series,
            // never a synthetic/nearest sample from the shorter other series.
            var eventA=new[]{Frame(0,1100),Frame(.1,1100),Frame(.2,800),Frame(.3,790),
                Frame(.4,760),Frame(.5,1100),Frame(1.2,1100),Frame(1.3,1100)};
            var eventB=new[]{Frame(0,1000),Frame(.8,1000)};
            var eventPair=RoundTripPair(eventA,eventB);
            chart.UpdateFrames(eventPair.A,-1,eventPair.B,LogViewOrigin.ImportedA);
            var prevEvent=FindButton(panel,"◀ Событие");
            var nextEvent=FindButton(panel,"Событие ▶");
            Check(chart.AEventCount==2&&chart.BEventCount==1&&chart.EventLeadingSeries=="A · IMPORTED_LOG"&&
                prevEvent.IsEnabled&&nextEvent.IsEnabled,"separate A/B observations and exact leading imported series");
            Click(nextEvent);
            Check(chart.ActiveCursorIndex==2&&Eq(chart.CursorElapsed,.2)&&
                chart.TryGetACursor(out var dropFrame)&&Eq(dropFrame.Rpm,800)&&dropFrame.SourceTag=="IMPORTED_MODEL"&&
                chart.EventStatus.Contains("снижение RPM")&&!prevEvent.IsEnabled,
                "first observation jumps to actual low episode start, not a fabricated sample");
            Click(start);
            var eventIntervalCount=chart.AnalyzeModelA().SampleCount;
            Click(nextEvent);
            Check(chart.ActiveCursorIndex==6&&Eq(chart.CursorElapsed,1.2)&&chart.EventStatus.Contains("разрыв")&&
                !nextEvent.IsEnabled&&prevEvent.IsEnabled&&chart.HasInterval&&
                chart.AnalyzeModelA().SampleCount==eventIntervalCount,
                "next gap jumps to first post-gap sample without changing analysis interval");
            Click(prevEvent);
            Check(chart.ActiveCursorIndex==2&&Eq(chart.CursorElapsed,.2),"previous event returns to exact earlier marker");
            Click(FindButton(panel,"▶ Просмотр записи"));
            Check(chart.IsPlaybackRunning,"optional local playback active before event jump");
            Click(nextEvent);
            Check(!chart.IsPlaybackRunning&&chart.ActiveCursorIndex==6,"event navigation stops playback and selects actual marker");

            var leadingB=RoundTripPair(new[]{Frame(0,900)},eventA);
            chart.UpdateFrames(leadingB.A,-1,leadingB.B,LogViewOrigin.ImportedA);
            Check(chart.PrimaryIsB&&chart.AEventCount==0&&chart.BEventCount==2&&
                chart.EventLeadingSeries=="B · IMPORTED_LOG","longer B becomes explicitly leading event series");
            Click(nextEvent);
            Check(chart.PrimaryIsB&&chart.ActiveCursorIndex==2&&Eq(chart.CursorElapsed,.2)&&
                !chart.TryGetACursor(out _)&&chart.TryGetCompareCursor(out var exactB)&&
                Eq(exactB.Rpm,800)&&exactB.SourceTag=="IMPORTED_MODEL",
                "B event navigation preserves exact B observation without assigning it to shorter A");
            chart.UpdateFrames(Array.Empty<TelemetryFrame>(),-1,Array.Empty<TelemetryFrame>(),LogViewOrigin.Unavailable);
            Check(chart.AEventCount==0&&chart.BEventCount==0&&!nextEvent.IsEnabled&&!prevEvent.IsEnabled,
                "source replacement clears event navigation and stale markers");
        }
        finally { w.Close(); }
    }

    private static (double From, double To) ReadViewport(LogViewerControl chart)
    {
        var method = typeof(LogViewerControl).GetMethod("Viewport", BindingFlags.NonPublic | BindingFlags.Instance)
            ?? throw new InvalidOperationException("Missing local viewport calculation");
        return (ValueTuple<double, double>)(method.Invoke(chart, null)
            ?? throw new InvalidOperationException("No viewport"));
    }

    private static (List<TelemetryFrame> A, List<TelemetryFrame> B, SessionLogger.PairViewState? View) RoundTripPair(
        IReadOnlyList<TelemetryFrame> a,IReadOnlyList<TelemetryFrame> b,SessionLogger.PairViewState? view=null)
    {
        string dir = Path.Combine(Path.GetTempPath(), "MotronicNeutralChartPair-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(dir);
        try
        {
            string path = Path.Combine(dir, "roundtrip.json");
            SessionLogger.SavePair(path,a,b,view);
            return SessionLogger.LoadPairWithView(path);
        }
        finally { Directory.Delete(dir, true); }
    }

    // Two explicitly known snapshot/action shapes are supported during the integration.
    // Fail closed on any new constructor parameter, rather than silently inventing a fixture.
    private static T Construct<T>(string requiredName, IReadOnlyDictionary<string, object?> values)
    {
        var ctors = typeof(T).GetConstructors(BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
        var ctor = ctors.Single(c => c.GetParameters().Any(p => p.Name == requiredName));
        var args = ctor.GetParameters().Select(p =>
            p.Name != null && values.TryGetValue(p.Name, out var v) ? v :
                throw new InvalidOperationException("Unqualified fixture parameter: " + p.Name)).ToArray();
        return (T)ctor.Invoke(args);
    }

    private static EngineTrendPoint Trend(double seconds, double rpm, double coolant)
    {
        var values = new Dictionary<string, object?>
        {
            ["TimestampUtc"] = Epoch.AddSeconds(seconds), ["ModelTimeSeconds"] = seconds,
            ["Rpm"] = rpm, ["CoolantC"] = coolant
        };
        return Construct<EngineTrendPoint>("Rpm", values);
    }

    private static void Click(Button b, bool requireEnabled = true)
    {
        if (requireEnabled) Check(b.IsEnabled, "available action: " + b.Content);
        b.RaiseEvent(new RoutedEventArgs(Button.ClickEvent, b));
    }

    private static T Find<T>(Window w, string name) where T : class =>
        w.FindName(name) as T ?? throw new InvalidOperationException("Missing production element " + name);

    private static IEnumerable<DependencyObject> Descendants(DependencyObject root)
    {
        foreach (var child in LogicalTreeHelper.GetChildren(root).OfType<DependencyObject>())
        {
            yield return child;
            foreach (var nested in Descendants(child)) yield return nested;
        }
    }

    private static Button FindButton(DependencyObject root, string text) =>
        Descendants(root).OfType<Button>().Single(x => string.Equals(x.Content?.ToString(), text, StringComparison.Ordinal));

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

    private static void Show(Window w, string label)
    {
        if (_layoutOnly) { MeasureContent(w, label); return; }
        bool loaded = false, rendered = false;
        w.Loaded += (_, _) => loaded = true;
        w.ContentRendered += (_, _) => rendered = true;
        w.Show();
        var loop = new DispatcherFrame();
        var watch = Stopwatch.StartNew();
        var timer = new DispatcherTimer(DispatcherPriority.Background) { Interval = TimeSpan.FromMilliseconds(25) };
        timer.Tick += (_, _) =>
        {
            if ((loaded && rendered) || watch.Elapsed >= TimeSpan.FromSeconds(8)) loop.Continue = false;
        };
        if (!(loaded && rendered))
        {
            timer.Start();
            try { Dispatcher.PushFrame(loop); } finally { timer.Stop(); }
        }
        Check(loaded && rendered && w.IsVisible && PresentationSource.FromVisual(w) != null, label + " Loaded/ContentRendered");
    }

    private static void Check(bool ok, string label)
    {
        if (!ok) throw new InvalidOperationException(label);
        _checks++;
    }
}
