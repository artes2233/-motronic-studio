using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using MotronicStudio.Wpf.Controls;
using MotronicStudio.Wpf.Models;

namespace MotronicStudio.Wpf;

public partial class EngineWindow : Window
{
    private readonly EnginePanelActions _actions;
    private readonly string? _trendPreferencesPath;
    private bool _ready, _applying, _modelAvailable, _hasTrendFrame, _starterHeld, _starterKeyHeld;

    // This file contains only two display selectors, never observations or owner state.
    internal static string DefaultTrendPreferencesPath => Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
        "MotronicStudio", "Wpf", "engine-trend-v1.txt");

    internal EngineWindow(EnginePanelActions actions, string? trendPreferencesPath = null)
    {
        _actions = actions ?? throw new ArgumentNullException(nameof(actions));
        _trendPreferencesPath = trendPreferencesPath;
        InitializeComponent();
        RestoreTrendPreferences();
        StarterControl.LostMouseCapture += (_, _) => { if (!StarterControl.IsMouseCaptured) ReleaseStarter(); };
        StarterControl.LostKeyboardFocus += (_, _) => { if (_starterKeyHeld) ReleaseStarter(); };
        StarterControl.IsEnabledChanged += (_, _) => { if (!StarterControl.IsEnabled) ReleaseStarter(); };
        StarterControl.IsVisibleChanged += (_, _) => { if (!StarterControl.IsVisible) ReleaseStarter(); };
        StarterControl.Unloaded += (_, _) => ReleaseStarter();
        Deactivated += (_, _) => ReleaseStarter();
        Closed += (_, _) => { _ready = false; ReleaseStarter(); };
        _ready = true;
        ApplyTrendOptions();
    }

    private static string Format(double? value, string format, string unit = "") =>
        value is double n && double.IsFinite(n) ? n.ToString(format, CultureInfo.CurrentCulture) + unit : "—";

    // These are display limits, not ECU limits. Missing / outside-scale is never shown as zero.
    private static void SetModelNeedle(System.Windows.Shapes.Line needle, double? value, double min, double max)
    {
        if (value is not double n || !double.IsFinite(n) || n < min || n > max)
        {
            needle.Visibility = Visibility.Collapsed;
            return;
        }
        double radians = (-135 + 270 * (n - min) / (max - min)) * Math.PI / 180;
        needle.X2 = 46 + 30 * Math.Sin(radians);
        needle.Y2 = 46 - 30 * Math.Cos(radians);
        needle.Visibility = Visibility.Visible;
    }

    private static string PhaseCaption(EngineCockpitObservation? observation) => observation?.Phase switch
    {
        EngineCockpitPhase.Stopped => "двигатель остановлен",
        EngineCockpitPhase.Cranking => "прокрутка стартером",
        EngineCockpitPhase.Running => "двигатель работает",
        EngineCockpitPhase.Coasting => "выбег вала",
        _ => "фаза расчёта недоступна"
    };

    internal void ApplySnapshot(EnginePanelSnapshot s, IReadOnlyList<EngineTrendPoint> history)
    {
        if (!_ready || _applying) return;
        _applying = true;
        try
        {
            _modelAvailable = s.IsModelSource && (s.SelectedSourceMode is null or "MODEL");
            // An input hold belongs only to an advancing MODEL. A pause releases it;
            // resume requires a new deliberate press, not a previously captured input.
            if (!_modelAvailable || !s.Advancing) ReleaseStarter();
            ModelActionsPanel.IsEnabled = _modelAvailable;
            StarterControl.IsEnabled = _modelAvailable && s.Advancing;
            var frame = _modelAvailable ? s.Frame : null;
            // Only the local MODEL owner may supply this display. Do not show a
            // replay, another source, or an incomplete sample as a current model.
            if (frame is TelemetryFrame candidate &&
                (candidate.SourceTag != "MODEL" || candidate.ModelTimeSeconds is not double clock || !double.IsFinite(clock) || clock < 0 ||
                 !double.IsFinite(candidate.Rpm) || candidate.Rpm < 0))
                frame = null;
            var observed = frame?.ModelTimeSeconds is double frameClock && s.Observation is { } observation &&
                observation.ModelTimeSeconds == frameClock ? observation : null;
            // The selected source and the accepted frame are separate pieces of evidence.
            var selectedMode = s.SelectedSourceMode ?? (_modelAvailable ? "MODEL" : null);
            if (selectedMode != "VIRTUAL")
            {
                ApplyNamedReadOnlyPresentation(false, null);
                ApplyUnverifiedVirtualPreview(false, null);
            }
            else if (NamedEnginePanel.Visibility != Visibility.Visible)
                ApplyNamedReadOnlyPresentation(true, null);
            OriginText.Text = FrameEvidencePresentation.Describe(selectedMode, frame is not null, s.Advancing);
            OriginText.Foreground = (System.Windows.Media.Brush)FindResource(frame is not null ? "EmeraldBrush" : "AmberBrush");
            EngineStateText.Text = !_modelAvailable ? "Нет текущих данных: общий источник не подключён"
                : frame is null ? (s.Advancing ? "MODEL · ожидание нового кадра" : "Пауза MODEL · нет кадра")
                : !s.Advancing ? "Пауза MODEL · последний кадр PLANT_ONLY: " + PhaseCaption(observed)
                : "PLANT_ONLY · " + PhaseCaption(observed);
            EngineStateText.ToolTip = "Фаза последнего завершённого шага MODEL; переключатели показывают текущие команды.";
            FrameTimeText.Text = frame is TelemetryFrame t ? "Время модели: " + Format(t.ModelTimeSeconds, "0.000", " с") : "";
            RpmText.Text = Format(frame?.Rpm, "0");
            SetModelNeedle(ModelRpmNeedle, frame?.Rpm, 0, 8000);
            SetModelNeedle(ModelCoolantNeedle, frame?.EctC, -40, 140);
            IdleTargetText.Text = "Цель ХХ PLANT_ONLY: " + Format(observed?.IdleTargetRpm, "0", " об/мин");
            IdleControlText.Text = observed is null ? "Регулятор ХХ: —" :
                "Регулятор ХХ: " + (observed.IdleControlActive ? "активен" : "неактивен") +
                (observed.IacvLimited ? " · РХХ на ограничении" : "");
            CoolantText.Text = Format(frame?.EctC, "0.0", " °C");
            FanText.Text = frame is null || s.FanOn is null ? "Вентилятор —" : s.FanOn.Value ? "Вентилятор ВКЛ" : "Вентилятор ВЫКЛ";
            ThermostatText.Text = "Термостат: " + Format(observed?.ThermostatOpenPct, "0.0", " %");
            var air = observed?.Manifold is { IsValid: true } acceptedAir ? acceptedAir : null;
            ManifoldPressureText.Text = "Абс. давление: " + Format(air?.PressurePa / 1000, "0.0", " кПа") +
                " · Температура: " + Format(air?.TemperatureK - 273.15, "0.0", " °C");
            ManifoldFlowText.Text = "Приток: " + Format(air?.FreshInKgPerS * 1000, "0.0", " г/с") +
                " · В цилиндры: " + Format(air?.CylinderKgPerS * 1000, "0.0", " г/с") +
                " · Отток: " + Format(air?.VentKgPerS * 1000, "0.0", " г/с");
            ManifoldMassText.Text = "Масса воздуха: " + Format(air?.MassKg * 1000, "0.00", " г");
            SetModelNeedle(ModelTorqueNeedle, observed?.NetShaftTorqueNm, -200, 320);
            TorqueText.Text = Format(observed?.NetShaftTorqueNm, "0.0", " Н·м");
            CombustionTorqueText.Text = Format(observed?.CombustionTorqueNm, "0.0", " Н·м");
            StarterTorqueText.Text = Format(observed?.StarterTorqueNm, "0.0", " Н·м");
            FrictionTorqueText.Text = Format(observed?.FrictionTorqueNm, "0.0", " Н·м");
            BrakeTorqueText.Text = Format(observed?.BrakeTorqueNm, "0.0", " Н·м");
            ConstraintTorqueText.Text = Format(observed?.ConstraintTorqueNm, "0.0", " Н·м");
            bool combustionValuesAvailable = frame is TelemetryFrame active && active.ModelCombustionValuesValid;
            LoadText.Text = Format(combustionValuesAvailable ? frame?.LoadMs : null, "0.00", " мс");
            IacText.Text = Format(frame is null ? null : s.IacvPct, "0.0", " %");
            SetModelNeedle(ModelAfrNeedle, combustionValuesAvailable ? frame?.Afr : null, 7, 24);
            AfrText.Text = Format(combustionValuesAvailable ? frame?.Afr : null, "0.00");
            TargetAfrText.Text = Format(combustionValuesAvailable ? frame?.TargetAfr : null, "0.00");
            SparkText.Text = Format(combustionValuesAvailable ? frame?.IgnDeg : null, "0.0", " °");
            LoadText.ToolTip = AfrText.ToolTip = TargetAfrText.ToolTip = SparkText.ToolTip =
                combustionValuesAvailable ? "Оценка локальной модели PLANT_ONLY, не измерение." :
                "— Нет подтверждённой активной фазы сгорания локальной модели.";
            TpsText.Text = Format(frame?.TpsPct, "0.0", " %");
            BatteryText.Text = Format(frame?.Vbat, "0.0", " В");
            AmbientText.Text = Format(_modelAvailable ? s.AmbientC : null, "0.0", " °C");
            IgnitionControl.Content = !_modelAvailable ? "Зажигание —" : s.Ignition ? "Зажигание ВКЛ" : "Зажигание ВЫКЛ";
            StarterControl.Content = !_modelAvailable ? "Стартер —" : !s.Advancing ? "Стартер · модель на паузе" :
                s.Starter ? "Стартер ВКЛ · отпустить" : "Стартер · мышь / пробел";
            AdvanceControl.Content = _modelAvailable && s.Advancing ? "⏸ Пауза MODEL" : "▶ Пуск MODEL";
            PedalValueText.Text = Format(_modelAvailable ? s.PedalPct : null, "0", " %");
            BrakeValueText.Text = Format(_modelAvailable ? s.BrakeNm : null, "0", " Н·м");
            if (_modelAvailable && s.PedalPct is double pedal && double.IsFinite(pedal))
                PedalControl.Value = Math.Clamp(pedal, PedalControl.Minimum, PedalControl.Maximum);
            else PedalControl.Value = PedalControl.Minimum;
            if (_modelAvailable && s.BrakeNm is double brake && double.IsFinite(brake))
                BrakeControl.Value = Math.Clamp(brake, BrakeControl.Minimum, BrakeControl.Maximum);
            else BrakeControl.Value = BrakeControl.Minimum;
            ResetCoolantValueText.Text = Format(_modelAvailable ? s.PendingCoolantC : null, "0", " °C");
            ResetAmbientValueText.Text = Format(_modelAvailable ? s.PendingAmbientC : null, "0", " °C");
            if (_modelAvailable && s.PendingCoolantC is double resetCoolant)
                ResetCoolantControl.Value = resetCoolant;
            if (_modelAvailable && s.PendingAmbientC is double resetAmbient)
                ResetAmbientControl.Value = resetAmbient;
            _hasTrendFrame = frame is not null;
            Trend.UpdatePoints(frame is not null ? history : Array.Empty<EngineTrendPoint>(), frame?.ModelTimeSeconds);
            RefreshTrendStatus();
        }
        finally { _applying = false; }
    }

    // Separate passive preview: never adjusts model needles or enables model actions.
    internal void ApplyUnverifiedVirtualPreview(bool selectedVirtual, string? text)
    {
        if (!_ready) return;
        UnverifiedVirtualText.Visibility = selectedVirtual && text is not null ? Visibility.Visible : Visibility.Collapsed;
        UnverifiedVirtualText.Text = selectedVirtual ? text ?? "" : "";
    }

    // The controller supplies the same immutable, already-validated projection to both windows.
    // This card never reads a provider, changes a model frame, or calls an engine action.
    internal void ApplyNamedReadOnlyPresentation(bool selectedVirtual, NamedDiagnosticPresentation? presentation)
    {
        if (!_ready) return;
        NamedEnginePanel.Visibility = selectedVirtual ? Visibility.Visible : Visibility.Collapsed;
        if (!selectedVirtual || presentation is null)
        {
            NamedEngineStatusText.Text = "UNAVAILABLE · нет общего снимка";
            NamedEngineValuesText.Text = "";
            return;
        }
        if (presentation.DisplayedCount <= 0 || presentation.Identity is null)
        {
            NamedEngineStatusText.Text = presentation.DisplayedCount == 0 ? presentation.StatusText :
                "UNAVAILABLE · отсутствует идентификатор принятого снимка";
            NamedEngineValuesText.Text = "";
            return;
        }
        NamedEngineStatusText.Text = presentation.StatusText;
        NamedEngineValuesText.Text = string.Join("\n", System.Linq.Enumerable.Select(presentation.Rows,
            row => row.Label + ": " + row.ValueText));
    }

    // These are presentation controls only: they do not invoke owner actions
    // or advance model time. Empty/unavailable history stays empty in every view.
    private void TrendOptions_Changed(object sender, SelectionChangedEventArgs e)
    {
        if (!_ready || _applying) return;
        ApplyTrendOptions();
        SaveTrendPreferences();
    }

    private static string? SelectedTag(ComboBox box) => (box.SelectedItem as ComboBoxItem)?.Tag as string;

    private static int FindTag(ComboBox box, string tag)
    {
        for (int i = 0; i < box.Items.Count; i++)
            if (box.Items[i] is ComboBoxItem item && item.Tag is string label && label == tag) return i;
        return -1;
    }

    private void RestoreTrendPreferences()
    {
        if (_trendPreferencesPath is null || !File.Exists(_trendPreferencesPath)) return;
        try
        {
            using var stream = new FileStream(_trendPreferencesPath, FileMode.Open, FileAccess.Read, FileShare.Read);
            if (stream.Length is < 1 or > 96) return;
            using var reader = new StreamReader(stream);
            var parts = reader.ReadToEnd().Split('|');
            if (parts.Length != 3 || parts[0] != "trend-v1") return;
            int channel = FindTag(TrendChannels, parts[1]), window = FindTag(TrendWindow, parts[2]);
            if (channel < 0 || window < 0) return;
            // Both selectors are validated before either changes. _ready is still false.
            TrendChannels.SelectedIndex = channel;
            TrendWindow.SelectedIndex = window;
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }

    private void SaveTrendPreferences()
    {
        string? channel = SelectedTag(TrendChannels), window = SelectedTag(TrendWindow);
        if (_trendPreferencesPath is null || channel is null || window is null) return;
        string? temporary = null;
        try
        {
            string destination = Path.GetFullPath(_trendPreferencesPath);
            Directory.CreateDirectory(Path.GetDirectoryName(destination)!);
            temporary = destination + "." + Guid.NewGuid().ToString("N") + ".tmp";
            File.WriteAllText(temporary, $"trend-v1|{channel}|{window}");
            File.Move(temporary, destination, overwrite: true);
            TrendPreferencesText.Text = "Настройки вида сохранены · история не сохраняется";
        }
        catch (IOException) { TrendPreferencesText.Text = "Вид изменён · настройки не сохранены"; }
        catch (UnauthorizedAccessException) { TrendPreferencesText.Text = "Вид изменён · настройки не сохранены"; }
        finally
        {
            if (temporary is not null)
                try { File.Delete(temporary); }
                catch (IOException) { }
                catch (UnauthorizedAccessException) { }
        }
    }

    private void ApplyTrendOptions()
    {
        var mode = ((TrendChannels.SelectedItem as ComboBoxItem)?.Tag as string) switch
        {
            "rpm" => EngineTrendMode.Rpm,
            "coolant" => EngineTrendMode.Coolant,
            "thermal" => EngineTrendMode.Thermal,
            "metal" => EngineTrendMode.Metal,
            "radiator" => EngineTrendMode.Radiator,
            "thermostat" => EngineTrendMode.Thermostat,
            "pressure" => EngineTrendMode.IntakePressure,
            "airflow" => EngineTrendMode.IntakeFlow,
            "intaketemp" => EngineTrendMode.IntakeTemperature,
            "appliedtps" => EngineTrendMode.AppliedTps,
            _ => EngineTrendMode.Both
        };
        var window = ((TrendWindow.SelectedItem as ComboBoxItem)?.Tag as string) switch
        {
            "10" => EngineTrendWindow.Seconds10,
            "20" => EngineTrendWindow.Seconds20,
            "5" => EngineTrendWindow.Seconds5,
            "15" => EngineTrendWindow.Seconds15,
            _ => EngineTrendWindow.Available
        };
        Trend.SetView(mode, window);
        RefreshTrendStatus();
    }

    private void RefreshTrendStatus()
    {
        string Label(string name, EngineTrendSeries series) =>
            Trend.HasVisibleValues(series) ? name : name + " — нет принятого значения";
        string legend = Trend.ViewMode switch
        {
            EngineTrendMode.Rpm => Label("Обороты (бирюзовый), об/мин", EngineTrendSeries.Rpm),
            EngineTrendMode.Coolant => Label("ОЖ (янтарный), °C", EngineTrendSeries.Coolant),
            EngineTrendMode.Thermal => Label("ОЖ (янтарный)", EngineTrendSeries.Coolant) + " · " +
                Label("Металл (коралловый пунктир)", EngineTrendSeries.Metal) + " · " +
                Label("Радиатор (голубой штрих-точка)", EngineTrendSeries.Radiator) + " · °C",
            EngineTrendMode.Metal => Label("Металл (коралловый пунктир), °C", EngineTrendSeries.Metal),
            EngineTrendMode.Radiator => Label("Радиатор (голубой штрих-точка), °C", EngineTrendSeries.Radiator),
            EngineTrendMode.Thermostat => Label("Термостат (фиолетовый), %", EngineTrendSeries.Thermostat),
            EngineTrendMode.IntakePressure => Label("Абсолютное давление впуска (зелёный), кПа", EngineTrendSeries.IntakePressure),
            EngineTrendMode.IntakeTemperature => Label("ОЖ (янтарный)", EngineTrendSeries.Coolant) + " · " +
                Label("Воздух коллектора MODEL (зелёный пунктир, не датчик IAT)", EngineTrendSeries.IntakeTemperature) + " · °C",
            EngineTrendMode.AppliedTps => Label("TPS · применено в кадре MODEL (бирюзовый), %", EngineTrendSeries.AppliedTps),
            EngineTrendMode.IntakeFlow => Label("Приток (бирюзовый)", EngineTrendSeries.IntakeFresh) + " · " +
                Label("В цилиндры (фиолетовый пунктир)", EngineTrendSeries.IntakeCylinder) + " · " +
                Label("Отток (коралловый штрих-точка)", EngineTrendSeries.IntakeVent) + " · г/с",
            _ => Label("Обороты (бирюзовый), об/мин", EngineTrendSeries.Rpm) + " · " +
                Label("ОЖ (янтарный), °C", EngineTrendSeries.Coolant)
        };
        TrendLegendText.Text = legend + " · время модели, с";
        TrendStatusText.Text = !_modelAvailable ? "UNAVAILABLE · текущих кадров нет"
            : !_hasTrendFrame || Trend.AvailablePointCount == 0 ? "Нет кадров MODEL"
            : Trend.VisibleDrawableCount == 0 ? "PLANT_ONLY · нет принятых значений выбранного ряда"
            : $"{Trend.VisibleDrawableCount} из {Trend.VisiblePointCount} кадров окна содержат значения выбранных рядов · PLANT_ONLY · разрывы не интерполируются";
    }

    private bool CanAct => _ready && !_applying && _modelAvailable;
    private void Ignition_Click(object sender, RoutedEventArgs e) { if (CanAct) _actions.ToggleIgnition(); }
    private void ColdStart_Click(object sender, RoutedEventArgs e) { if (CanAct) { ReleaseStarter(); _actions.ColdStart(); } }
    private void Advance_Click(object sender, RoutedEventArgs e) { if (CanAct) _actions.ToggleAdvance(); }
    private void Pedal_Changed(object sender, RoutedPropertyChangedEventArgs<double> e) { if (CanAct) _actions.SetPedal(e.NewValue); }
    private void Brake_Changed(object sender, RoutedPropertyChangedEventArgs<double> e) { if (CanAct) _actions.SetBrake(e.NewValue); }
    private void ResetCoolant_Changed(object sender, RoutedPropertyChangedEventArgs<double> e) { if (CanAct) _actions.SetResetCoolant(e.NewValue); }
    private void ResetAmbient_Changed(object sender, RoutedPropertyChangedEventArgs<double> e) { if (CanAct) _actions.SetResetAmbient(e.NewValue); }

    private void Starter_KeyDown(object sender, KeyEventArgs e)
    {
        if (e.Key != Key.Space) return;
        e.Handled = true;
        if (e.IsRepeat || !CanAct || !IsActive || !StarterControl.IsEnabled || !StarterControl.IsKeyboardFocusWithin || _starterHeld) return;
        _starterKeyHeld = _starterHeld = true;
        _actions.SetStarter(true);
    }

    private void Starter_KeyUp(object sender, KeyEventArgs e)
    {
        if (e.Key != Key.Space) return;
        e.Handled = true;
        if (_starterKeyHeld) ReleaseStarter();
    }

    private void Starter_Down(object sender, MouseButtonEventArgs e)
    {
        e.Handled = true;
        if (!CanAct || !IsActive || !StarterControl.IsEnabled || e.LeftButton != MouseButtonState.Pressed) return;
        if (_starterKeyHeld) ReleaseStarter();
        if (!StarterControl.CaptureMouse() || !StarterControl.IsMouseCaptured) { ReleaseStarter(); return; }
        _starterHeld = true;
        _actions.SetStarter(true);
    }

    private void Starter_Up(object sender, MouseButtonEventArgs e)
    {
        e.Handled = true;
        ReleaseStarter();
    }

    private void ReleaseStarter()
    {
        bool held = _starterHeld;
        _starterHeld = _starterKeyHeld = false;
        if (StarterControl.IsMouseCaptured) StarterControl.ReleaseMouseCapture();
        if (held) _actions.SetStarter(false);
    }
}
