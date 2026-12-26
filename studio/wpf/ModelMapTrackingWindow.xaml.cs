using System;
using System.Windows;
using MotronicStudio.Wpf.Models;

namespace MotronicStudio.Wpf;

// Detached view and inline view use exactly the same presentation component.
public partial class ModelMapTrackingWindow : Window
{
    public ModelMapTrackingWindow() => InitializeComponent();

    internal void BindOwner(CalibrationMap owner) => TrackingPanel.BindOwner(owner);
    internal void PresentUnavailable(string reason) => TrackingPanel.PresentUnavailable(reason);
    internal void CheckContext(CalibrationMap map, Guid run) => TrackingPanel.CheckContext(map, run);
    internal void AcceptFrame(CalibrationMap map, Guid run, TelemetryFrame frame) =>
        TrackingPanel.AcceptFrame(map, run, frame);
}
