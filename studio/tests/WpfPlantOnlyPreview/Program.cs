using System.Globalization;
using System.IO;
using System.Text;
using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using MotronicStudio.Wpf;
using MotronicStudio.Wpf.Models;
using MotronicStudio.Wpf.Controls;

internal static class Program
{
    private const string Origin = "PLANT_ONLY · локальная модель M50B25 · модельные карты, не 7951 · ЭБУ не подключён";
    private static void Check(bool condition, string message)
    {
        if (!condition) throw new InvalidOperationException(message);
    }
    private static void Capture(FrameworkElement content, string title, string dest, int w, int h)
    {
        Check(PresentationSource.FromVisual(content) == null, "capture must be offscreen");
        content.Measure(new Size(w,h)); content.Arrange(new Rect(0,0,w,h)); content.UpdateLayout();
        var view = new RenderTargetBitmap(w,h,96,96,PixelFormats.Pbgra32);
        view.Render(content);
        byte[] pixels = new byte[checked(w*h*4)];
        view.CopyPixels(pixels,w*4,0);
        var colors = new HashSet<int>();
        for(int i=0; i<pixels.Length && colors.Count<50; i+=4)
            if(pixels[i+3]>100) colors.Add(pixels[i]|pixels[i+1]<<8|pixels[i+2]<<16);
        Check(colors.Count>=30,"blank or uniform native view: "+title);
        var composite = new DrawingVisual();
        using(var g = composite.RenderOpen())
        {
            g.DrawRectangle(new SolidColorBrush(Color.FromRgb(24,27,32)),null,new Rect(0,0,w,h+42));
            g.DrawImage(view,new Rect(0,42,w,h));
            g.DrawText(new FormattedText(title+"   |   "+Origin,CultureInfo.GetCultureInfo("ru-RU"),
                FlowDirection.LeftToRight,new Typeface("Segoe UI"),16,Brushes.Wheat,1),new Point(12,8));
        }
        var bitmap = new RenderTargetBitmap(w,h+42,96,96,PixelFormats.Pbgra32);
        bitmap.Render(composite);
        var png = new PngBitmapEncoder(); png.Frames.Add(BitmapFrame.Create(bitmap));
        using var fs = new FileStream(dest,FileMode.CreateNew); png.Save(fs);
    }
    [STAThread] private static int Main(string[] args)
    {
        if(args.Length != 1) throw new ArgumentException("Supply a fresh output directory.");
        DirectoryInfo dst=Directory.CreateDirectory(args[0]);
        Check(!dst.EnumerateFileSystemInfos().Any(),"output must be empty");
        var app = new Application { ShutdownMode=ShutdownMode.OnExplicitShutdown };
        app.Resources.MergedDictionaries.Add(new ResourceDictionary {
            Source=new Uri("/WpfPlantOnlyPreview;component/Themes/InstrumentPaper.xaml",UriKind.Relative) });
        var plant=new M50B25PlantSource(); var maps=CalibrationMap.CreateDemoMaps();
        plant.SetColdStart(20,20);
        // Exact reusable panel used inside the main window. It observes the
        // same map object and the same sample as the current standalone plant.
        var tracking = new ModelMapTrackingPanel();
        tracking.BindOwner(maps[0]);
        var clearTrail = (Button)tracking.FindName("ClearTrailButton");
        var showTrail = (CheckBox)tracking.FindName("ShowTrail");
        var trailStatus = (TextBlock)tracking.FindName("TrackingStatus");
        bool trailCaptured = false;
        Check(!clearTrail.IsEnabled, "no clear action before any local samples");
        var run=Guid.NewGuid(); var log=new SessionLogger(); Check(log.Start(modelRunId:run),"log start");
        var scope=new LocalModelAutoTuneScope(); scope.Begin(run);
        var warmOnly=new LocalModelAutoTuneScope(); warmOnly.Begin(run);
        var hits=new int[maps[0].Values.GetLength(0),maps[0].Values.GetLength(1)];
        var curve=new LocalModelPowerHistory(); var trend=new List<EngineTrendPoint>();
        var engine=new EngineWindow(new EnginePanelActions(()=>{}, _=>{}, ()=>{}, _=>{}, _=>{}, _=>{}, _=>{}, ()=>{}));
        var power=new ModelPowerWindow(curve,()=>false);
        var phaseCounts=new Dictionary<string,int>();
        var trace=new StringBuilder("source,run,step,model_s,phase,pedal_pct,brake_nm,rpm,ect_C,tps_pct,vbatt,load_ms,afr,target_afr,ign_deg,net_moment_Nm,net_power_kW\n");
        double idleRpm=double.NaN, pedalRpm=double.NaN, loadedMoment=double.NaN;
        int acceptedHits=0; const int count=570;
        static string Num(double n)=>n.ToString("G17",CultureInfo.InvariantCulture);
        for(int i=0;i<count;i++)
        {
            plant.Starter=i>0 && i<=27; plant.Ignition=i<270;
            plant.PedalPct=i>=90 && i<220?35:0; plant.BrakeNm=i>=140 && i<200?25:0;
            var f=plant.Sample(maps[0],maps[1],maps[2]); double t=plant.ModelTimeSeconds;
            bool accepted=f.SourceTag=="MODEL" && f.ModelTimeSeconds==t && Math.Abs(t-.11*(i+1))<1e-8;
            Check(accepted,"nonlocal or nonmonotone frame");
            Check(log.Record(f,run),"invalid sample rejected by production logger");
            tracking.AcceptFrame(maps[0], run, f);
            if (!trailCaptured && i >= 90 && f.ModelCombustionValuesValid && clearTrail.IsEnabled)
            {
                string head = $"клетка R{f.TraceRow+1} C{f.TraceCol+1}";
                Check(trailStatus.Text.Contains("PLANT_ONLY") && trailStatus.Text.Contains(head),
                    "displayed MODEL head must match the active sample's exact cell");
                Capture(tracking, "Рабочая карта MODEL · путь по принятым клеткам", Path.Combine(dst.FullName,"04-model-map-tracking.png"),1240,720);
                showTrail.IsChecked = false;
                Check(clearTrail.IsEnabled, "hidden trace can be explicitly cleared");
                clearTrail.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
                showTrail.IsChecked = true;
                Check(!clearTrail.IsEnabled && trailStatus.Text.Contains(head) &&
                    trailStatus.Text.EndsWith("посещённых клеток: 1", StringComparison.Ordinal),
                    "clicking clear keeps latest qualified MODEL cell and hidden trail must not return");
                trailCaptured = true;
            }
            Check(curve.TryObserve(run,true,t,f.Rpm,plant.NetShaftTorqueNm),"net power rejected");
            Check(plant.Running==f.ModelCombustionValuesValid,"combustion validity mismatch");
            var m=plant.ModelManifold;
            var manifold=new EngineManifoldObservation(m.PressurePa,m.TemperatureK,m.FreshInKgPerS,m.CylinderKgPerS,m.VentKgPerS,m.MassKg);
            Check(manifold.IsValid,"invalid intake state");
            trend.Add(new EngineTrendPoint(t,f.Rpm,f.EctC){MetalC=plant.ModelMetalC,RadiatorC=plant.ModelRadiatorC,
                ThermostatOpenPct=plant.ThermostatOpenPct,Manifold=manifold});
            string phase=plant.MotionState.ToString(); phaseCounts[phase]=phaseCounts.GetValueOrDefault(phase)+1;
            Check(Enum.TryParse<EngineCockpitPhase>(phase,out var enginePhase),"unknown phase");
            var obs=new EngineCockpitObservation(t,enginePhase,plant.IdleTargetRpm,plant.IdleControlActive,plant.IacvLimited,
                plant.CombustionTorqueNm,plant.StarterTorqueNm,plant.FrictionTorqueNm,plant.BrakeTorqueNm,
                plant.ConstraintTorqueNm,plant.NetShaftTorqueNm,plant.ThermostatOpenPct){Manifold=manifold};
            var s=new EnginePanelSnapshot(true,true,plant.Ignition,plant.Starter,plant.Running,plant.PedalPct,plant.BrakeNm,
                plant.AmbientC,20,20,f,plant.IacvPct,plant.TorqueNm,plant.FanOn){SelectedSourceMode="MODEL",Observation=obs};
            if(i==89) idleRpm=f.Rpm;
            if(i==139) pedalRpm=f.Rpm;
            if(i==160) loadedMoment=plant.BrakeTorqueNm;
            // An explicit model threshold below this warm-up scenario avoids the UI's default warm filter.
            bool hit=scope.Observe(run,f.SourceTag,f.ModelTimeSeconds,M50B25PlantSource.SamplePeriodMilliseconds / 1000.0,
                f.ModelCombustionValuesValid,f.EctC,-100,f.TraceRow,f.TraceCol,hits.GetLength(0),hits.GetLength(1),
                f.Afr,f.TargetAfr)==LocalObservationStatus.Accepted;
            if(hit){hits[f.TraceRow,f.TraceCol]++;acceptedHits++;}
            warmOnly.Observe(run,f.SourceTag,f.ModelTimeSeconds,M50B25PlantSource.SamplePeriodMilliseconds / 1000.0,
                f.ModelCombustionValuesValid,f.EctC,72,f.TraceRow,f.TraceCol,hits.GetLength(0),hits.GetLength(1),f.Afr,f.TargetAfr);
            string val(double n)=>f.ModelCombustionValuesValid?Num(n):"";
            trace.AppendLine(string.Join(",",new[]{"PLANT_ONLY",run.ToString(),i.ToString(),Num(t),phase,Num(plant.PedalPct),
                Num(plant.BrakeNm),Num(f.Rpm),Num(f.EctC),Num(f.TpsPct),Num(f.Vbat),val(f.LoadMs),val(f.Afr),val(f.TargetAfr),
                val(f.IgnDeg),Num(plant.NetShaftTorqueNm),Num(curve.Latest!.Value.PowerKw)}));
            if(i==165 || i==count-1)
            {
                engine.ApplySnapshot(s,trend);
                string Label(string name)=>((TextBlock)engine.FindName(name)).Text;
                Check(Label("OriginText").Contains("PLANT_ONLY") && Label("RpmText")!="—","engine did not present accepted model");
                if(i==165)
                {
                    Check(plant.Running && Label("SparkText")!="—","ignition must be measured by active model on this step");
                    Check(Label("TorqueText") != "—" && Label("AfrText") != "—" &&
                          ((System.Windows.Shapes.Line)engine.FindName("ModelAfrNeedle")).Visibility == Visibility.Visible,
                          "cockpit needles must be backed by the active plant sample");
                    Capture((FrameworkElement)engine.Content,"Двигатель · педаль 35% / нагрузка 25 Н·м",Path.Combine(dst.FullName,"01-engine-loaded.png"),1240,780);
                    // The existing accepted PLANT_ONLY sample above populates this
                    // isolated strip fixture. No invented numeric value or extra sample:
                    // the dashboard uses its production one-way bindings to these controls.
                    var labels = new[] { "RPM", "НАГРУЗКА", "УОЗ", "AFR (MODEL)", "ЦЕЛЬ AFR", "Δ СМЕСЬ", "ДТОЖ", "ДПДЗ", "БОРТСЕТЬ" };
                    double error = f.TargetAfr > 0 ? (f.Afr-f.TargetAfr)/f.TargetAfr*100.0 : double.NaN;
                    var readings = new[] { $"{f.Rpm:0}", $"{f.LoadMs:F2} мс", $"{f.IgnDeg:F1}°", $"{f.Afr:F2}",
                        $"{f.TargetAfr:F1}", double.IsFinite(error) ? $"{(error>=0?"+":"")}{error:F1}%" : "—",
                        $"{f.EctC:0}°C", $"{f.TpsPct:0}%", $"{f.Vbat:F1} В" };
                    Check(f.ModelCombustionValuesValid && readings.Take(5).All(v=>v!="—"), "loaded MODEL dashboard needs actual accepted combustion frame");
                    var ownerReadouts = readings.Select(v=>new TextBlock{Text=v,Foreground=(Brush)app.FindResource("AmberBrush")}).ToArray();
                    var chosen = new TextBlock{Text="Цель · PLANT_ONLY",Foreground=(Brush)app.FindResource("SkyBrush")};
                    var available = new TextBlock{Text=$"Приборы · PLANT_ONLY · кадр {t:F2} с",Foreground=(Brush)app.FindResource("EmeraldBrush")};
                    var dashboard = new GaugeDashboardWindow(labels,ownerReadouts,chosen,available);
                    try
                    {
                        dashboard.WindowState=WindowState.Normal;
                        Check(dashboard.Readouts.Select(v=>v.Text).SequenceEqual(readings) &&
                            dashboard.EvidenceReadout.Text==available.Text, "dashboard mirrors only the captured accepted model sample");
                        Capture((FrameworkElement)dashboard.Content,"Приборы · принятый MODEL-кадр",Path.Combine(dst.FullName,"05-gauges-model-loaded.png"),1080,700);
                    }
                    finally { dashboard.Close(); }
                    power.Present(true,"");
                    Capture((FrameworkElement)power.Content,"Мощность · по результирующему моменту модели",Path.Combine(dst.FullName,"02-model-power.png"),1000,650);
                }
                else Check(!plant.Running && plant.Rpm==0 && Label("SparkText")=="—","stopped model should not display ignition");
            }
        }
        Check(phaseCounts.ContainsKey("Running") && phaseCounts.ContainsKey("Cranking") && phaseCounts.ContainsKey("Coasting") &&
            phaseCounts.ContainsKey("Stopped") && Math.Abs(pedalRpm-idleRpm)>1 && loadedMoment>0,"missing dynamic response");
        Check(trailCaptured && !clearTrail.IsEnabled && trailStatus.Text.StartsWith("UNAVAILABLE", StringComparison.Ordinal),
            "running trace and subsequent stopped-model cleanup were both exercised");
        log.Stop(); scope.Stop(); warmOnly.Stop();
        Check(warmOnly.Count(LocalObservationStatus.Accepted)+warmOnly.RejectedCount==count &&
            warmOnly.Count(LocalObservationStatus.Accepted)+warmOnly.Count(LocalObservationStatus.Cold)==acceptedHits,
            "default warm gate must explain all otherwise suitable samples without applying edits");
        var chart=new LogViewerControl(); chart.UpdateFrames(log.Recorded,165,null,LogViewOrigin.SavedModel);
        chart.SetSignalVisible(6,true); chart.Fit();
        Check(chart.AFrameCount==count && chart.AOrigin==LogViewOrigin.SavedModel,"logger failed to display recorded run");
        Capture(chart,"Логгер · запись пуска, педали, нагрузки и остановки",Path.Combine(dst.FullName,"03-model-logger.png"),1250,650);
        var rows=LocalModelAutoTuneRows.Build(scope.HasSamples,hits,null,maps[0].Values,scope,4);
        Check(acceptedHits==phaseCounts["Running"] && scope.RejectedCount==count-acceptedHits &&
            scope.Count(LocalObservationStatus.NoCombustion)==scope.RejectedCount && rows.All(r=>r.AfrText!="—"),
            "every local frame must be classified exactly once, without treating unavailable AFR as zero");
        Check(rows.Sum(r=>r.Hits)==acceptedHits && rows.Count>0 && rows.All(r=>r.BeforeText=="—" && r.AfterText=="—") &&
            scope.AppliedBatches==0 && !scope.HasRollback,"AutoTune MODEL presentation: unexpected edit or missing hits");
        File.WriteAllText(Path.Combine(dst.FullName,"model-frames.csv"),trace.ToString());
        File.WriteAllText(Path.Combine(dst.FullName,"result.json"),JsonSerializer.Serialize(new { source="PLANT_ONLY", run, model="M50B25PlantSource",
            maps="CalibrationMap.CreateDemoMaps; synthetic local tables", nativeEcu=false, stock7951Executed=false, windows="isolated WPF controls; main EXE not launched",
            count, endSeconds=plant.ModelTimeSeconds, phaseCounts,idleRpm,pedalRpm,loadedMoment,
            autoTune=new { acceptedHits, cells=rows.Count, applied=scope.AppliedBatches, rows, minimumEctC=-100,
                minimumHits=4, rejected=scope.RejectedCount, noCombustion=scope.Count(LocalObservationStatus.NoCombustion),
                missing=scope.Count(LocalObservationStatus.Missing), gaps=scope.Count(LocalObservationStatus.Gap),
                defaultUiThreshold=new { minimumEctC=72, accepted=warmOnly.Count(LocalObservationStatus.Accepted), tooCold=warmOnly.Count(LocalObservationStatus.Cold) },
                realWideband=false }, missing="unavailable combustion channels are blank when stopped",
            commit=Environment.GetEnvironmentVariable("GITHUB_SHA")},new JsonSerializerOptions{WriteIndented=true}));
        power.Close(); engine.Close(); app.Shutdown();
        Console.WriteLine($"PASS PLANT_ONLY: {count} frames; {plant.ModelTimeSeconds:F2} model seconds; 5 real control PNGs (including MODEL map and dashboard); native ECU NOT RUN.");
        return 0;
    }
}
