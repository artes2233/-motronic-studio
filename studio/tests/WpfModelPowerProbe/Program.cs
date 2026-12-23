using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using MotronicStudio.Wpf;
using MotronicStudio.Wpf.Models;

internal static class Program
{
    private static int checks;
    private static void Check(bool ok, string name)
    {
        if (!ok) throw new InvalidOperationException(name);
        checks++;
    }

    [STAThread]
    public static int Main()
    {
        var app = new Application { ShutdownMode = ShutdownMode.OnExplicitShutdown };
        try
        {
            VerifyPureHistory();
            VerifyWindow();
            Console.WriteLine($"PASS: {checks} checks of local MODEL power calculation, history and isolated WPF presentation; no engine or external source created.");
            return 0;
        }
        catch (Exception e)
        {
            Console.Error.WriteLine("FAIL: " + e.Message);
            return 1;
        }
        finally { app.Shutdown(); }
    }

    private static void VerifyPureHistory()
    {
        var h = new LocalModelPowerHistory();
        Guid run = Guid.NewGuid(), other = Guid.NewGuid();
        Check(h.Latest == null && h.PeakKw == null && !h.StartCapture(), "no data is missing, not zero");
        Check(!h.TryObserve(run,false,0,6000,100) && h.Live.Count == 0, "unaccepted source refused");
        Check(h.TryObserve(run,true,0,6000,100), "first accepted current local sample");
        Check(Math.Abs(h.Latest!.Value.PowerKw - 20*Math.PI) < 1e-9, "100 Nm at 6000 RPM is 62.83185 kW");
        Check(h.TryObserve(run,true,1,6000,-100) && Math.Abs(h.Latest!.Value.PowerKw + 20*Math.PI) < 1e-9,
            "signed negative resultant power is retained");
        Check(h.TryObserve(run,true,2,0,200) && h.Latest!.Value.PowerKw == 0, "zero RPM yields zero power, not missing");
        Check(h.StartCapture() && !h.ClearCapture(), "explicit fresh capture and no clear while recording");
        Check(h.TryObserve(run,true,3,3000,100) && h.Captured.Count == 1 && h.ShowingCapture &&
            Math.Abs(h.PeakKw!.Value - 10*Math.PI) < 1e-9, "capture starts at next fresh point, not a replay");
        h.StopCapture();
        Check(!h.IsCapturing && h.Captured.Count == 1 && !h.StartCapture(), "stop preserves recording; no implicit overwrite");
        Check(h.TryObserve(run,true,4,4000,200) && h.Captured.Count == 1, "stopped recording stays fixed");
        Check(h.ClearCapture() && !h.ShowingCapture && h.Live.Count > 0, "clear completed capture retains live trace");
        Check(h.StartCapture(), "new explicit capture works after clear");
        Check(!h.TryObserve(run,true,4,4000,200) && h.Latest == null && !h.IsCapturing &&
              h.Captured.Count == 0 && h.Live.Count == 0, "duplicate time rejects, clears and stops");
        Check(h.TryObserve(run,true,5,1000,10), "next fresh same-run point resumes live trace without capture");
        Check(h.StartCapture() && h.TryObserve(run,true,6,1000,10), "prepare current run recording");
        h.Suspend();
        Check(h.Latest == null && h.Live.Count == 0 && h.Captured.Count == 0 && !h.IsCapturing, "pause/expiry clears all");
        Check(!h.TryObserve(run,true,6,1000,10), "pause cannot replay old receipt");
        Check(h.TryObserve(run,true,7,2000,40), "new same-run point after pause");
        Check(!h.TryObserve(other,true,8,2000,40) && h.Latest == null, "foreign history refused");
        h.Reset();
        Check(h.TryObserve(other,true,0,2000,40), "explicit reset permits new run");
        Check(!h.TryObserve(other,true,1,2000,double.NaN) && h.Latest == null, "nonfinite torque rejected");
        Check(!h.TryObserve(other,true,1,-1,40) && h.Latest == null, "negative RPM rejected");
        Check(!h.TryObserve(other,true,null,2000,40), "missing model time rejected");
        Check(h.TryObserve(other,true,1,1200,20) && h.StartCapture(), "prepare bounded recording");
        for (int i = 0; i < LocalModelPowerHistory.CaptureCapacity; i++)
            Check(h.TryObserve(other,true,i+2,1200,20), "bounded fresh sample");
        Check(h.Live.Count == LocalModelPowerHistory.LiveCapacity &&
            h.Captured.Count == LocalModelPowerHistory.CaptureCapacity && !h.IsCapturing,
            "capture stops at hard capacity, live ring bounded");
        Check(h.TryObserve(other,true,LocalModelPowerHistory.CaptureCapacity+2,1200,20) &&
            h.Captured.Count == LocalModelPowerHistory.CaptureCapacity, "no silent overwrite on capacity");
        h.Reset();
        Check(h.Captured.Count == 0 && h.Live.Count == 0 && h.Latest == null && h.PeakKw == null,
            "source/history reset removes every observation");
    }

    private static IEnumerable<DependencyObject> Tree(DependencyObject root)
    {
        yield return root;
        foreach (object child in LogicalTreeHelper.GetChildren(root))
            if (child is DependencyObject d)
                foreach (var nested in Tree(d)) yield return nested;
    }

    private static void VerifyWindow()
    {
        var h = new LocalModelPowerHistory();
        Guid run = Guid.NewGuid();
        bool gate = false;
        var w = new ModelPowerWindow(h, () => gate);
        try
        {
            T Find<T>(string name) where T : FrameworkElement => Tree((FrameworkElement)w.Content)
                .OfType<T>().Single(x => AutomationProperties.GetName(x) == name);
            var start = Find<Button>("Начать запись модельной мощности");
            var stop = Find<Button>("Остановить запись модельной мощности");
            var clear = Find<Button>("Очистить запись модельной мощности");
            var power = Find<TextBlock>("Расчётная мощность, кВт");
            var status = Find<TextBlock>("Доступность модельной мощности");
            var plot = Find<FrameworkElement>("Трасса расчётной мощности MODEL, кВт от времени");
            void Click(Button b) => b.RaiseEvent(new RoutedEventArgs(Button.ClickEvent,b));
            var content = (FrameworkElement)w.Content;
            content.Measure(new Size(w.Width,w.Height));
            content.Arrange(new Rect(0,0,w.Width,w.Height));
            content.UpdateLayout();
            Check(plot.ActualWidth > 0 && plot.ActualHeight > 0 && !w.IsVisible, "actual unshown WPF plot measured");
            Check(power.Text == "—" && status.Text.Contains("UNAVAILABLE") && !start.IsEnabled,
                "no sample displayed as unavailable");
            Click(start);
            Check(!h.IsCapturing, "unavailable button cannot start recording");
            gate = true;
            Check(h.TryObserve(run,true,0,3000,40), "neutral test sample accepted");
            w.Present(true,"");
            Check(start.IsEnabled && power.Text.EndsWith("кВт") && status.Text.Contains("PLANT_ONLY"),
                "accepted local sample enables capture and labels units");
            Click(start);
            Check(h.IsCapturing && stop.IsEnabled, "actual start handler arms next model sample");
            h.TryObserve(run,true,1,3000,-20);
            w.Present(true,"");
            Check(h.Captured.Count == 1 && h.Captured[0].PowerKw < 0, "recorded negative value not clipped");
            Click(stop);
            Check(!h.IsCapturing && clear.IsEnabled && h.Captured.Count == 1, "actual stop handler retains capture");
            Click(clear);
            Check(start.IsEnabled && h.Captured.Count == 0, "actual clear handler allows fresh new capture");
            gate = false; h.Suspend(); w.Present(false,"модель на паузе");
            Click(start);
            Check(power.Text == "—" && status.Text.Contains("UNAVAILABLE") && !h.IsCapturing,
                "pause clears values and cannot start via routed click");
        }
        finally { w.Close(); }
    }
}
