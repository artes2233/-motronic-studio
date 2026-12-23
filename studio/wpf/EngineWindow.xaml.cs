using System;
using System.Collections.Generic;
using System.Globalization;
using System.Windows;
using System.Windows.Input;
using MotronicStudio.Wpf.Models;

namespace MotronicStudio.Wpf;

public partial class EngineWindow : Window
{
    private readonly EnginePanelActions _actions;
    private bool _ready, _applying, _modelAvailable, _starterHeld;

    internal EngineWindow(EnginePanelActions actions)
    {
        _actions = actions ?? throw new ArgumentNullException(nameof(actions));
        InitializeComponent();
        StarterControl.LostMouseCapture += (_, _) => { if (!StarterControl.IsMouseCaptured) ReleaseStarter(); };
        StarterControl.IsEnabledChanged += (_, _) => { if (!StarterControl.IsEnabled) ReleaseStarter(); };
        StarterControl.IsVisibleChanged += (_, _) => { if (!StarterControl.IsVisible) ReleaseStarter(); };
        StarterControl.Unloaded += (_, _) => ReleaseStarter();
        Deactivated += (_, _) => ReleaseStarter();
        Closed += (_, _) => { _ready = false; ReleaseStarter(); };
        _ready = true;
    }

    private static string Format(double? value, string format, string unit = "") =>
        value is double n && double.IsFinite(n) ? n.ToString(format, CultureInfo.CurrentCulture) + unit : "—";

    internal void ApplySnapshot(EnginePanelSnapshot s, IReadOnlyList<EngineTrendPoint> history)
    {
        if (!_ready || _applying) return;
        _applying = true;
        try
        {
            _modelAvailable = s.IsModelSource;
            if (!_modelAvailable) ReleaseStarter();
            ModelActionsPanel.IsEnabled = _modelAvailable;
            var frame = _modelAvailable ? s.Frame : null;
            OriginText.Text = _modelAvailable ? "MODEL · локальная модель" : "UNAVAILABLE · общий источник не подключён";
            OriginText.Foreground = (System.Windows.Media.Brush)FindResource(_modelAvailable ? "EmeraldBrush" : "AmberBrush");
            EngineStateText.Text = !_modelAvailable ? "Нет текущих данных двигателя"
                : frame is null ? (s.Advancing ? "MODEL · ожидание нового кадра" : "Пауза MODEL · нет кадра")
                : !s.Advancing ? "Пауза MODEL · последний кадр"
                : s.EngineRunning ? "MODEL · двигатель работает" : "MODEL · двигатель не запущен";
            FrameTimeText.Text = frame is TelemetryFrame t ? "Кадр MODEL · " + t.TimestampUtc.ToLocalTime().ToString("HH:mm:ss.fff", CultureInfo.CurrentCulture) : "";
            RpmText.Text = Format(frame?.Rpm, "0");
            CoolantText.Text = Format(frame?.EctC, "0.0", " °C");
            FanText.Text = frame is null || s.FanOn is null ? "Вентилятор —" : s.FanOn.Value ? "Вентилятор ВКЛ" : "Вентилятор ВЫКЛ";
            TorqueText.Text = Format(frame is null ? null : s.TorqueNm, "0.0", " Н·м");
            LoadText.Text = Format(frame?.LoadMs, "0.00", " мс");
            IacText.Text = Format(frame is null ? null : s.IacvPct, "0.0", " %");
            AfrText.Text = Format(frame?.Afr, "0.00");
            TargetAfrText.Text = Format(frame?.TargetAfr, "0.00");
            SparkText.Text = Format(frame?.IgnDeg, "0.0", " °");
            TpsText.Text = Format(frame?.TpsPct, "0.0", " %");
            BatteryText.Text = Format(frame?.Vbat, "0.0", " В");
            AmbientText.Text = Format(_modelAvailable ? s.AmbientC : null, "0.0", " °C");
            IgnitionControl.Content = !_modelAvailable ? "Зажигание —" : s.Ignition ? "Зажигание ВКЛ" : "Зажигание ВЫКЛ";
            StarterControl.Content = _modelAvailable && s.Starter ? "Стартер ВКЛ · отпустить" : "Стартер · удерживать мышь";
            AdvanceControl.Content = _modelAvailable && s.Advancing ? "⏸ Пауза MODEL" : "▶ Пуск MODEL";
            PedalValueText.Text = Format(_modelAvailable ? s.PedalPct : null, "0", " %");
            BrakeValueText.Text = Format(_modelAvailable ? s.BrakeNm : null, "0", " Н·м");
            if (_modelAvailable && s.PedalPct is double pedal && double.IsFinite(pedal))
                PedalControl.Value = Math.Clamp(pedal, PedalControl.Minimum, PedalControl.Maximum);
            else PedalControl.Value = PedalControl.Minimum;
            if (_modelAvailable && s.BrakeNm is double brake && double.IsFinite(brake))
                BrakeControl.Value = Math.Clamp(brake, BrakeControl.Minimum, BrakeControl.Maximum);
            else BrakeControl.Value = BrakeControl.Minimum;
            Trend.UpdatePoints(_modelAvailable ? history : Array.Empty<EngineTrendPoint>());
            TrendStatusText.Text = !_modelAvailable ? "UNAVAILABLE · текущих кадров нет"
                : history.Count == 0 ? "Нет кадров MODEL"
                : $"{history.Count} кадров локальной модели · разрывы не интерполируются";
        }
        finally { _applying = false; }
    }

    private bool CanAct => _ready && !_applying && _modelAvailable;
    private void Ignition_Click(object sender, RoutedEventArgs e) { if (CanAct) _actions.ToggleIgnition(); }
    private void ColdStart_Click(object sender, RoutedEventArgs e) { if (CanAct) { ReleaseStarter(); _actions.ColdStart(); } }
    private void Advance_Click(object sender, RoutedEventArgs e) { if (CanAct) _actions.ToggleAdvance(); }
    private void Pedal_Changed(object sender, RoutedPropertyChangedEventArgs<double> e) { if (CanAct) _actions.SetPedal(e.NewValue); }
    private void Brake_Changed(object sender, RoutedPropertyChangedEventArgs<double> e) { if (CanAct) _actions.SetBrake(e.NewValue); }

    private void Starter_Down(object sender, MouseButtonEventArgs e)
    {
        e.Handled = true;
        if (!CanAct || !IsActive || !StarterControl.IsEnabled || e.LeftButton != MouseButtonState.Pressed) return;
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
        _starterHeld = false;
        if (StarterControl.IsMouseCaptured) StarterControl.ReleaseMouseCapture();
        if (held) _actions.SetStarter(false);
    }
}
