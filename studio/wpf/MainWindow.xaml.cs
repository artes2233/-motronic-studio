using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Threading;
using Microsoft.Win32;
using MotronicStudio.Wpf.Controls;
using MotronicStudio.Wpf.Models;

namespace MotronicStudio.Wpf;

public partial class MainWindow : Window
{
    private List<CalibrationMap> _maps = CalibrationMap.CreateDemoMaps();
    private readonly List<CalibrationMap> _demoMapsForSim = CalibrationMap.CreateDemoMaps();
    private readonly M50B25PlantSource _plant = new();
    private readonly DispatcherTimer _timer;
    private readonly List<TelemetryFrame> _log = new();
    // View-only history of the same accepted local samples, not a second model or recording.
    private readonly List<EngineTrendPoint> _engineTrendHistory = new();
    private List<TelemetryFrame> _logB = new();
    private List<TelemetryFrame>? _importedA;
    private long _lastLogRefreshMs;
    private readonly SessionLogger _logger = new();
    private Guid _localModelRunId=Guid.NewGuid();
    private bool _showRecordedSession;
    private bool _sourceUiReady;
    private bool _hasModelFrame;
    private bool _hasVisibleMap = true;
    private EngineWindow? _engineWindow;
    private ModelMapTrackingWindow? _modelMapTrackingWindow;
    private ModelMapTrackingPanel? _inlineModelMap;
    private bool _showInlineModelMap;
    private ModelPowerWindow? _modelPowerWindow;
    private readonly LocalModelPowerHistory _modelPowerHistory = new();
    private double _pendingModelCoolantC = 10, _pendingModelAmbientC = 20;
    private bool IsModelSource => (SourceCombo?.SelectedItem as ComboBoxItem)?.Tag as string == "MODEL";
    private IReadOnlyList<TelemetryFrame> DisplayedLog => _importedA is not null ? _importedA
        : _showRecordedSession ? _logger.Recorded : IsModelSource ? _log : Array.Empty<TelemetryFrame>();
    private LogViewOrigin CurrentLogOrigin=>LogViewPresentation.Select(IsModelSource,_importedA is not null,_showRecordedSession,_logger.IsRecording);

    private void EndLocalLogHistory()
    {
        if(_logger.IsRecording)_logger.Stop();
        _log.Clear();
        _engineTrendHistory.Clear();
        _localModelRunId=Guid.NewGuid();
        _modelPowerHistory.Reset();
        EndLocalAutoTuneRun();
    }

    // One projection of selected A, recording state and imported B. No archive
    // becomes a current-model display merely because the source combo changes.
    private void RefreshLogPresentation(string? notice=null)
    {
        LogViewModeBtn.IsEnabled=_importedA is not null||_logger.IsRecording||_logger.Count>0;
        LogViewModeBtn.Content=_importedA is not null?"Вернуться к прежнему виду MODEL":
            _showRecordedSession?(IsModelSource?"Показать текущие кадры MODEL":"Скрыть запись MODEL"):"Показать запись MODEL";
        string capture=_logger.IsRecording?$"Запись MODEL включена: {_logger.Count} кадров":$"Запись MODEL остановлена: {_logger.Count} кадров";
        if(_logger.Count>0&&_logger.RecordedModelRunId.HasValue&&_logger.RecordedModelRunId!=_localModelRunId)
            capture+=" (предыдущая локальная история)";
        if(IsModelSource&&!_running)capture+=" · модель на паузе";
        LogRecText.Text=capture;
        if(!string.IsNullOrWhiteSpace(notice))LogRecText.Text+=" · "+notice;
    }

    private bool CurrentLocalMapTrackingAvailable => IsModelSource && _running && _plant.Ignition &&
        _hasModelFrame && SourceStatusChips.IsRecentLocalReceipt(_lastLocalReceiptMs, Environment.TickCount64) &&
        LogViewPresentation.IsCurrentSample(_lastFrame) && _lastFrame.ModelCombustionValuesValid;

    private void RefreshLocalMapTrackingAvailability()
    {
        if (_modelMapTrackingWindow is null && _inlineModelMap is null) return;
        if (!CurrentLocalMapTrackingAvailable)
        {
            string reason = !IsModelSource ? "выбран не локальный источник" :
                !_running ? "локальная модель на паузе" : "нет принятой свежей активной клетки модели";
            _modelMapTrackingWindow?.PresentUnavailable(reason);
            _inlineModelMap?.PresentUnavailable(reason);
            return;
        }
        // Context checks clear stale history (including local map revisions).
        // Neither view may append a cached frame as a fresh observation.
        _modelMapTrackingWindow?.CheckContext(_demoMapsForSim[0], _localModelRunId);
        _inlineModelMap?.CheckContext(_demoMapsForSim[0], _localModelRunId);
    }

    private void PresentAcceptedLocalMapFrame(TelemetryFrame frame)
    {
        if (!CurrentLocalMapTrackingAvailable)
        {
            RefreshLocalMapTrackingAvailability();
            return;
        }
        // Same owner, run and the single accepted frame from TickModelPresentation.
        // Two read-only views do not create a second local model.
        _modelMapTrackingWindow?.AcceptFrame(_demoMapsForSim[0], _localModelRunId, frame);
        _inlineModelMap?.AcceptFrame(_demoMapsForSim[0], _localModelRunId, frame);
    }

    private void RefreshSurfaceTrace()
    {
        RefreshLocalMapTrackingAvailability();
        // TraceRow/TraceCol belong to the first argument of the existing model Sample call.
        // A different editor map, even with equal dimensions/labels, is not that source.
        if (!_hasVisibleMap) { Surface3D.ClearState(); return; }
        bool sameMap = ModelMapOwner.Matches(_demoMapsForSim[0], _activeMap);
        bool valid = CurrentLocalMapTrackingAvailable && sameMap;
        Surface3D.UpdateState(_activeMap, _actR, _actC,
            valid ? _lastFrame.TraceRow : -1, valid ? _lastFrame.TraceCol : -1,
            !IsModelSource || !_hasModelFrame ? "нет кадра" :
            !sameMap ? "источник не совпадает с картой" : !CurrentLocalMapTrackingAvailable ? "нет свежей активной клетки MODEL" : "нет точки");
    }

    // This inspector reads the same leading A/B sample as the plotted cursor.
    // The project thumbnail is independent: it never claims an ECU hit at that location.
    private void RefreshLogInspector()
    {
        if (!ViewLog.IsVisible) return;
        LogSampleOrigin.Text = LogViewer.TryGetCursor(out _)
            ? $"{LogViewer.EventLeadingSeries} · {LogViewer.CursorElapsed:F2} с"
            : "Нет кадров · показания недоступны";
        LogSampleRpm.Text = LogViewer.CursorReadout(0, "F0");
        LogSampleLoad.Text = LogViewer.CursorReadout(1, "F2");
        LogSampleAfr.Text = LogViewer.CursorReadout(2, "F2");
        LogSampleTarget.Text = LogViewer.CursorReadout(3, "F2");
        LogSampleIgn.Text = LogViewer.CursorReadout(4, "F1");
        LogSampleEct.Text = LogViewer.CursorReadout(5, "F1");
        LogSampleTps.Text = LogViewer.CursorReadout(6, "F1");
        LogSampleVolt.Text = LogViewer.CursorReadout(7, "F2");
    }

    private void RefreshLogProjectMap()
    {
        if (ViewLog?.IsVisible != true || LogProjectHeatmap == null || LogProjectPreviewInfo == null) return;
        LogProjectHeatmap.Fill = LogViewerControl.MakeProjectPreview(_hasVisibleMap ? _activeMap.Values : null, Surface3DControl.HeatColor, out string caption);
        LogProjectPreviewInfo.Text = caption;
    }

    private void RefreshLogView(bool resetCursor = false)
    {
        if (resetCursor)
        {
            LogViewer.ResetCursor();
            LogCursorText.Text = "";
        }
        LogViewer.UpdateFrames(DisplayedLog,-1,_logB,CurrentLogOrigin);
    }
    private readonly Kw71ReadOnlySource _kw71 = new();
    private bool _draggingSelection;
    private readonly LocalDraftHistory _draftHistory = new();
    private List<(CalibrationMap Map, double[,] Values)> _savedDraft = new();
    private LocalProjectPresentation? _projectPresentation;
    private LocalDiffPresentation? _localDiff;
    private readonly int[,] _atHits = new int[12, 12];
    private readonly double[,] _atErrSum = new double[12, 12];
    private readonly LocalModelAutoTuneScope _atScope = new();
    private double[,]? _atPreviousModelValues;
    private string? _atNotice;
    private long _lastAutoTuneRowsRefreshMs;

    private byte[]? _loadedBin;
    private string? _loadedBinPath;
    private string? _loadedBinSha;
    private bool _isStock7951;
    private string? _loadedXdfPath;

    private CalibrationMap _activeMap;
    private readonly OpenMapTabs<CalibrationMap> _openMapTabs = new();
    private MapGroupBar<CalibrationMap>? _mapGroups;
    private string _displayMode = "value";
    private bool _running = true;
    private bool _readOnlyMode;
    private int _selR0, _selC0, _selR1, _selC1;
    private int _actR, _actC;
    private TelemetryFrame _lastFrame;
    private TextBlock[] _gaugeValues = Array.Empty<TextBlock>();
    private long? _lastLocalReceiptMs;
    private readonly QualifiedReadOnlySessionView? _qualifiedNamedView; // null at ordinary startup
    private readonly QualifiedNamedWorkspace _namedWorkspace;
    private IReadOnlyList<NamedHistorySample>? _namedPreviewHistory;
    private bool IsNamedVirtualPresentation => (SourceCombo?.SelectedItem as ComboBoxItem)?.Tag as string == "VIRTUAL";


    public MainWindow() : this(null) { }

    // Only an already-bound, independently qualified application view can be injected.
    // The normal StartupUri constructor has no such view; it remains UNAVAILABLE.
    internal MainWindow(QualifiedReadOnlySessionView? qualifiedNamedView)
    {
        _qualifiedNamedView = qualifiedNamedView;
        _namedWorkspace = new QualifiedNamedWorkspace(qualifiedNamedView);
        InitializeComponent();
        InitGauges();
        _ = new GaugeDashboard(this, OpenGaugeDashboardBtn, WorkspaceLayout.GaugeLabels,
            _gaugeValues, SelectedSourceChip, GaugeOrigin);
        WorkspaceLayout.Attach(this);
        _projectPresentation = new LocalProjectPresentation(this);
        _localDiff = new LocalDiffPresentation(DiffGrid, DiffFilterBox, DiffSummaryText);
        _mapGroups = new MapGroupBar<CalibrationMap>(MapGroupTabs, GroupMapPicker, MapGroupNote, map =>
        {
            // Select the original item. The existing selection handler is the only route that opens it.
            var item = MapListBox.Items.OfType<ListBoxItem>().FirstOrDefault(x => ReferenceEquals(x.Tag, map));
            if (item != null) MapListBox.SelectedItem = item;
        });
        _activeMap = _maps[0];
        TryAutoLoadRepoBinAndXdf();
        CaptureSavedDraft();
        RenderMapList();
        RenderTable();
        RenderDtc();
        RefreshComPorts();
        Closing += (_, e) => { if (!ConfirmReplaceLocalDraft()) e.Cancel = true; };
        Closed += (_, _) => _kw71.Dispose();

        bool curveGestureSaved = false;
        Curve2D.DragStarted += () => curveGestureSaved = false;
        Curve2D.PointChanged += (r, c, v) =>
        {
            if (_readOnlyMode || !_hasVisibleMap ||
                !_draftHistory.TryEditCell(_activeMap, r, c, v, ref curveGestureSaved)) return;
            RefreshDraftHistoryButtons();
            RenderTable();
            RefreshSurfaceTrace();
            Curve2D.UpdateState(_activeMap, _actR, _actC);
            UpdateRamBadge();
        };

        LogViewer.AnalysisChanged += RefreshLogInspector;
        LogViewer.CursorChanged += _ => RefreshLogInspector();
        ViewLog.IsVisibleChanged += (_, _) => { RefreshLogInspector(); RefreshLogProjectMap(); };
        LogViewer.CursorChanged += idx =>
        {
            var frames = DisplayedLog;
            if (idx >= 0 && idx < frames.Count)
            {
                var pt = frames[idx];
                var elapsed = LogTimeline.Elapsed(frames, idx);
                LogCursorText.Text = $"{LogViewPresentation.Label(LogViewer.AOrigin)} · {elapsed:F2} с · RPM {pt.Rpm:0} · Нагрузка {LogObservation.Text(pt, pt.LoadMs, "F2")} · AFR {LogObservation.Text(pt, pt.Afr, "F2")} · УОЗ {LogObservation.Text(pt, pt.IgnDeg, "F1", "°")}";
            }
            else LogCursorText.Text = "";
        };

        LogTools.OpenARequested += OpenLogA;
        LogTools.ClearARequested += ClearImportedA;
        LogTools.OpenPairRequested += OpenLogPair;
        LogTools.SavePairRequested += SaveLogPair;
        LogTools.SaveCsvRequested += () => SaveCsv_Click(LogTools,new RoutedEventArgs());
        LogTools.SaveMslRequested += () => SaveMsl_Click(LogTools,new RoutedEventArgs());
        LogTools.OpenBRequested += () => OpenLogB_Click(LogTools,new RoutedEventArgs());
        LogTools.ClearBRequested += () => ClearLogB_Click(LogTools,new RoutedEventArgs());
        _timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(M50B25PlantSource.SamplePeriodMilliseconds) };
        _timer.Tick += (_, _) => TickSim();
        Closed += (_, _) =>
        {
            _timer.Stop(); _namedWorkspace.Close();
            StopVirtualLoop();
            _bootwinCts?.Cancel();
            _bootwinCts?.Dispose();
            _bootwinCts = null;
            _aem.Dispose();
            _bootwin.Dispose();
            _worker34.Dispose();
            _namedPreviewHistory = null;
            NamedHistoryList.ItemsSource = null;
            _hasModelFrame = false; _lastLocalReceiptMs = null;
        };
        _sourceUiReady = true;
        ApplySourcePresentation();
        UpdateRamBadge();
        _timer.Start();
    }

    private void TryAutoLoadRepoBinAndXdf()
    {
        try
        {
            string[] binCandidates =
            {
                Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "..", "..", "firmware", "7951", "7951.bin")),
                Path.GetFullPath(Path.Combine(Environment.CurrentDirectory, "..", "..", "firmware", "7951", "7951.bin"))
            };
            string[] xdfCandidates =
            {
                Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "..", "..", "calibration", "xdf", "7951_B25_MAF_IDLE_INSPECT.xdf")),
                Path.GetFullPath(Path.Combine(Environment.CurrentDirectory, "..", "..", "calibration", "xdf", "7951_B25_MAF_IDLE_INSPECT.xdf"))
            };

            string? binPath = binCandidates.FirstOrDefault(File.Exists);
            if (binPath != null)
            {
                _loadedBin = XdfBinaryLoader.LoadBinary(binPath, out string sha, out bool isStock);
                _loadedBinPath = binPath;
                _loadedBinSha = sha;
                _isStock7951 = isStock;
                SaveBinBtn.IsEnabled = true;
                SaveBinDiffBtn.IsEnabled = true;
                EcuBadgeText.Text = isStock ? "7951 STOCK ✓" : $"BIN {sha[..8]}";
            }

            string? xdfPath = xdfCandidates.FirstOrDefault(File.Exists);
            if (_loadedBin != null && xdfPath != null)
            {
                ApplyXdfFile(xdfPath);
            }
            else if (_loadedBin != null)
            {
                BinStatusText.Text = $"BIN: {Path.GetFileName(_loadedBinPath)} ({(_isStock7951 ? "STOCK ✓" : _loadedBinSha?[..10])})\nНажми «Открыть .xdf» для загрузки карт.";
            }
        }
        catch (Exception ex)
        {
            BinStatusText.Text = $"Автозагрузка пропущена: {ex.Message}";
        }
    }

    private void ApplyXdfFile(string xdfPath)
    {
        if (_loadedBin == null) return;
        var res = XdfBinaryLoader.LoadXdf(xdfPath, _loadedBin);
        string importSummary = $"Пропущено: {res.SkippedCount} · предупреждений: {res.Warnings.Count}";
        BinStatusText.ToolTip = importSummary + (res.Warnings.Count == 0 ? "" :
            "\n" + string.Join("\n", res.Warnings));
        if (res.Maps.Count == 0)
        {
            BinStatusText.Text = $"XDF: совместимых таблиц нет. Прежний каталог не заменён.\n{importSummary}";
            return;
        }
        _loadedXdfPath = xdfPath;
        _maps = res.Maps;
        _openMapTabs.Clear();
        _activeMap = _maps[0];
        _actR = 0; _actC = 0; _selR0 = 0; _selC0 = 0; _selR1 = 0; _selC1 = 0;
        _draftHistory.Clear();
        RefreshDraftHistoryButtons();
        BinStatusText.Text = $"BIN: {Path.GetFileName(_loadedBinPath)} ({(_isStock7951 ? "7951 STOCK ✓" : _loadedBinSha?[..10])})\nXDF: {Path.GetFileName(xdfPath)} ({res.Maps.Count} карт)\n{importSummary}";
        RenderMapList();
        RenderTable();
    }

    // A local draft is dirty relative to the last successful save, not relative to stock.
    private void CaptureSavedDraft()
    {
        _savedDraft.Clear();
        foreach (var map in _maps) _savedDraft.Add((map, map.CloneValues()));
        RefreshProjectPresentation();
    }

    private void RefreshProjectPresentation()
    {
        if (_projectPresentation == null) return;
        bool committedCatalog = _loadedXdfPath != null && _maps.Count > 0 && _maps.All(m => m.IsBinaryBacked);
        bool demoCatalog = _maps.Count > 0 && _maps.All(m => !m.IsBinaryBacked);
        _projectPresentation.Refresh(LocalProjectView.Describe(_loadedBinPath, _loadedXdfPath,
            committedCatalog, demoCatalog, _maps.Count, _hasVisibleMap, HasUnsavedLocalDraft()));
    }

    private bool HasUnsavedLocalDraft()
    {
        if (_savedDraft.Count != _maps.Count) return true;
        for (int i = 0; i < _maps.Count; i++)
        {
            var map = _maps[i];
            var saved = _savedDraft[i];
            if (!ReferenceEquals(map, saved.Map) || saved.Values.GetLength(0) != map.Rows ||
                saved.Values.GetLength(1) != map.Cols) return true;
            for (int r = 0; r < map.Rows; r++)
                for (int c = 0; c < map.Cols; c++)
                    if (!map.Values[r, c].Equals(saved.Values[r, c])) return true;
        }
        return false;
    }

    private bool ConfirmReplaceLocalDraft(bool markBackupSaved = true)
    {
        if (!HasUnsavedLocalDraft()) return true;
        var answer = MessageBox.Show(this,
            "Есть несохранённые локальные правки.\n\nДа — экспортировать резервную копию значений в JSON.\nНет — продолжить без сохранения.\nОтмена — оставить текущий черновик открытым.",
            "Несохранённый черновик", MessageBoxButton.YesNoCancel, MessageBoxImage.Warning, MessageBoxResult.Cancel);
        return answer == MessageBoxResult.No || (answer == MessageBoxResult.Yes && SaveDraftJson(markBackupSaved));
    }

    private void OpenBin_Click(object sender, RoutedEventArgs e)
    {
        var dlg = new OpenFileDialog { Filter = "Binary 32KB (*.bin)|*.bin|All files (*.*)|*.*", Title = "Выбери прошивку 7951.bin (32 КБ)" };
        if (dlg.ShowDialog(this) != true || !ConfirmReplaceLocalDraft(markBackupSaved: false)) return;
        if (_loadedXdfPath != null && !File.Exists(_loadedXdfPath))
        {
            MessageBox.Show(this, "Старое описание XDF недоступно. Выбери описание для текущего проекта, затем повтори открытие BIN. Прежний черновик пока сохраняется.", "XDF недоступен", MessageBoxButton.OK, MessageBoxImage.Warning);
            return;
        }
        var oldMaps = _maps;
        var oldContext = (_loadedBin, _loadedBinPath, _loadedBinSha, _isStock7951, _loadedXdfPath);
        var oldBadge = EcuBadgeText.Text;
        var oldStatus = BinStatusText.Text;
        var oldTip = BinStatusText.ToolTip;
        var oldSave = SaveBinBtn.IsEnabled;
        var oldSaveDiff = SaveBinDiffBtn.IsEnabled;
        void RestoreUnreplacedCatalog()
        {
            (_loadedBin, _loadedBinPath, _loadedBinSha, _isStock7951, _loadedXdfPath) = oldContext;
            EcuBadgeText.Text = oldBadge;
            BinStatusText.Text = oldStatus;
            BinStatusText.ToolTip = oldTip;
            SaveBinBtn.IsEnabled = oldSave;
            SaveBinDiffBtn.IsEnabled = oldSaveDiff;
        }
        try
        {
            _loadedBin = XdfBinaryLoader.LoadBinary(dlg.FileName, out string sha, out bool isStock);
            _loadedBinPath = dlg.FileName;
            _loadedBinSha = sha;
            _isStock7951 = isStock;
            SaveBinBtn.IsEnabled = true;
            SaveBinDiffBtn.IsEnabled = true;
            EcuBadgeText.Text = isStock ? "7951 STOCK ✓" : $"BIN {sha[..8]}";
            if (_loadedXdfPath != null)
            {
                ApplyXdfFile(_loadedXdfPath);
                if (ReferenceEquals(oldMaps, _maps))
                {
                    var importProblem = BinStatusText.Text;
                    RestoreUnreplacedCatalog();
                    MessageBox.Show(this, importProblem + "\nПрежний каталог и его BIN сохранены.", "BIN не заменён", MessageBoxButton.OK, MessageBoxImage.Warning);
                    return;
                }
                CaptureSavedDraft();
            }
            else
            {
                BinStatusText.ToolTip = null;
                BinStatusText.Text = $"BIN: {Path.GetFileName(dlg.FileName)} ({(isStock ? "7951 STOCK ✓" : sha[..10])})\nТеперь открой .xdf файл.";
            }
        }
        catch (Exception ex)
        {
            if (ReferenceEquals(oldMaps, _maps)) RestoreUnreplacedCatalog();
            MessageBox.Show(ex.Message, "Ошибка загрузки BIN", MessageBoxButton.OK, MessageBoxImage.Error);
        }
        finally { RefreshProjectPresentation(); }
    }

    private void OpenXdf_Click(object sender, RoutedEventArgs e)
    {
        if (_loadedBin == null)
        {
            MessageBox.Show("Сначала загрузи файл прошивки 7951.bin (32 КБ).", "Нет BIN-файла", MessageBoxButton.OK, MessageBoxImage.Information);
            return;
        }
        var dlg = new OpenFileDialog { Filter = "TunerPro XDF (*.xdf)|*.xdf|All files (*.*)|*.*", Title = "Выбери XDF-описание карт" };
        if (dlg.ShowDialog(this) != true || !ConfirmReplaceLocalDraft(markBackupSaved: false)) return;
        var oldMaps = _maps;
        var oldStatus = BinStatusText.Text;
        var oldTip = BinStatusText.ToolTip;
        void RestoreCatalogPresentation()
        {
            BinStatusText.Text = oldStatus;
            BinStatusText.ToolTip = oldTip;
        }
        try
        {
            ApplyXdfFile(dlg.FileName);
            if (ReferenceEquals(oldMaps, _maps))
            {
                var importProblem = BinStatusText.Text;
                RestoreCatalogPresentation();
                MessageBox.Show(this, importProblem, "XDF не заменён", MessageBoxButton.OK, MessageBoxImage.Warning);
                return;
            }
            CaptureSavedDraft();
        }
        catch (Exception ex)
        {
            if (ReferenceEquals(oldMaps, _maps)) RestoreCatalogPresentation();
            MessageBox.Show(this, ex.Message, "Ошибка чтения XDF", MessageBoxButton.OK, MessageBoxImage.Error);
        }
        finally { RefreshProjectPresentation(); }
    }

    private void SaveBin_Click(object sender, RoutedEventArgs e)
    {
        if (_loadedBin == null) return;
        var dlg = new SaveFileDialog
        {
            FileName = Path.GetFileNameWithoutExtension(_loadedBinPath ?? "7951") + "_mod.bin",
            Filter = "Binary (*.bin)|*.bin"
        };
        if (dlg.ShowDialog() != true) return;
        try
        {
            byte[] outBin = (byte[])_loadedBin.Clone();
            XdfBinaryLoader.ApplyMapsToBinary(_maps, outBin);
            File.WriteAllBytes(dlg.FileName, outBin);
            // Only claim the local map draft was saved when it was part of this export.
            if (_loadedXdfPath != null && _maps.All(m => m.IsBinaryBacked)) CaptureSavedDraft();
            UpdateRamBadge();
            BinStatusText.Text = $"Сохранено: {Path.GetFileName(dlg.FileName)} ({outBin.Length} Б)";
        }
        catch (Exception ex)
        {
            MessageBox.Show(ex.Message, "Ошибка сохранения BIN", MessageBoxButton.OK, MessageBoxImage.Error);
        }
    }

    private void InitGauges()
    {
        string[] labels = WorkspaceLayout.GaugeLabels;
        _gaugeValues = new TextBlock[labels.Length];
        for (int i = 0; i < labels.Length; i++)
        {
            var stack = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(8, 3, 8, 3) };
            stack.Children.Add(new TextBlock { Text = labels[i], FontSize = 10, FontWeight = FontWeights.SemiBold, Foreground = (Brush)FindResource("MutedBrush") });
            var val = new TextBlock { Text = "—", FontFamily = (FontFamily)FindResource("NumericFace"), FontSize = 18, FontWeight = FontWeights.Bold, Foreground = (Brush)FindResource("AmberBrush") };
            _gaugeValues[i] = val;
            stack.Children.Add(val);
            GaugeStrip.Children.Add(new Border
            {
                Background = (Brush)FindResource("Panel2Brush"),
                BorderBrush = new SolidColorBrush(Color.FromRgb(46, 59, 78)),
                BorderThickness = new Thickness(1),
                CornerRadius = new CornerRadius(4),
                Margin = new Thickness(2, 1, 2, 1),
                Child = stack
            });
        }
    }

    private void RefreshGaugeEvidence()
    {
        var mode = (SourceCombo?.SelectedItem as ComboBoxItem)?.Tag as string;
        // The source selector is never evidence of a received frame.
        bool accepted = IsModelSource && _hasModelFrame && LogViewPresentation.IsCurrentSample(_lastFrame);
        string category = FrameEvidencePresentation.SelectedCategory(mode);
        var target = SourceStatusChips.Target(category);
        var instrument = SourceStatusChips.Instrument(category, accepted, _running,
            _lastLocalReceiptMs, Environment.TickCount64, accepted ? _lastFrame.ModelTimeSeconds : null);
        if (accepted && !instrument.HasAcceptedDisplay)
        {
            _hasModelFrame = false; // Presentation only; no model or session reset.
            PlantStateText.Text = "UNAVAILABLE · локальное наблюдение устарело";
        }
        accepted = instrument.HasAcceptedDisplay;
        if (!accepted) _lastLocalReceiptMs = null;
        if (!accepted)
            foreach (var gauge in _gaugeValues) gauge.Text = "—";
        SelectedSourceChip.Text = target.Text;
        SelectedSourceChip.ToolTip = target.Detail;
        GaugeOrigin.Text = instrument.Text;
        GaugeOrigin.ToolTip = instrument.Detail + "\n" + FrameEvidencePresentation.Describe(mode, accepted, _running) +
            "\nPLANT_ONLY — расчёт локальной модели; не данные ЭБУ. Импорт и записи доступны отдельно в логгере.";
        GaugeOrigin.Foreground = (Brush)FindResource(instrument.Fresh ? "EmeraldBrush" : "AmberBrush");
    }

    private void RejectLocalModelFrame(string reason)
    {
        EndLocalLogHistory();
        _running=false;StopStarterHold();
        StarterBtn.IsEnabled=false;PlayPauseBtn.Content="▶ Пуск MODEL";
        _hasModelFrame=false;
        foreach(var gauge in _gaugeValues)gauge.Text="—";
        PlantStateText.Text="UNAVAILABLE · локальная модель · "+reason;
        RefreshGaugeEvidence();
        RecLogBtn.Content="● Начать запись MODEL";
        RefreshLogPresentation(reason);
        RefreshSurfaceTrace();
        RefreshLogView(resetCursor:true);
        RefreshEngineWindow();
    }

    private void TickModelPresentation()
    {
        TelemetryFrame frame;
        try{frame=_plant.Sample(_demoMapsForSim[0],_demoMapsForSim[1],_demoMapsForSim[2]);}
        catch(Exception ex)when(ex is ArgumentException or InvalidOperationException or OverflowException)
        {RejectLocalModelFrame("отклонён локальный шаг MODEL: "+ex.Message);return;}
        // Never overwrite a sample's provenance with the UI's selected source.
        if(!LogViewPresentation.IsCurrentSample(frame)||(_log.Count>0&&!(LogTimeline.Difference(_log[^1],frame)>0)))
        {RejectLocalModelFrame("неподтверждённый локальный кадр или порядок модельного времени");return;}
        _lastFrame=frame;
        _hasModelFrame = true;
        // Monotonic UI receipt age is presentation evidence only, not a device clock.
        _lastLocalReceiptMs = Environment.TickCount64;
        PresentAcceptedLocalMapFrame(frame);
        PresentAcceptedModelPower(frame);
        PlantStateText.Text = $"PLANT_ONLY · РХХ {_plant.IacvPct:0}% · Момент {_plant.TorqueNm:0} Н·м · Вент. {(_plant.FanOn ? "ВКЛ" : "выкл")}";
        _log.Add(_lastFrame);
        if (_log.Count > 240) _log.RemoveAt(0);
        AppendEngineTrend(frame);
        bool stoppedThisTick=false;
        if (_logger.IsRecording)
        {
            bool recorded=_logger.Record(_lastFrame,_localModelRunId);
            if(!_logger.IsRecording)
            {
                stoppedThisTick=true;
                RecLogBtn.Content="● Начать запись MODEL";
                RefreshLogPresentation(recorded?"Лимит записи достигнут; запись сохранена в памяти":
                    "Запись остановлена: неверная локальная история или время; предыдущие кадры сохранены");
            }
            else RefreshLogPresentation();
        }

        if (_atScope.IsCollecting)
        {
            double? minimumEct = LocalModelAutoTuneScope.TryParseFinite(AtMinEctBox.Text, out double parsedEct) ? parsedEct : null;
            int r = _lastFrame.TraceRow, c = _lastFrame.TraceCol;
            if (_atScope.Observe(_localModelRunId, _lastFrame.SourceTag, _lastFrame.ModelTimeSeconds,
                    M50B25PlantSource.SamplePeriodMilliseconds / 1000.0, _lastFrame.ModelCombustionValuesValid,
                    _lastFrame.EctC, minimumEct, r, c, _atHits.GetLength(0), _atHits.GetLength(1),
                    _lastFrame.Afr, _lastFrame.TargetAfr) == LocalObservationStatus.Accepted)
            {
                _atHits[r, c]++;
                _atErrSum[r, c] += (_lastFrame.Afr - _lastFrame.TargetAfr) / _lastFrame.TargetAfr * 100.0;
            }
        }
        RefreshAutoTunePresentation(refreshRowsImmediately: false);

        bool combustionValuesValid = _lastFrame.ModelCombustionValuesValid;
        _gaugeValues[0].Text = $"{_lastFrame.Rpm:0}";
        _gaugeValues[1].Text = combustionValuesValid ? $"{_lastFrame.LoadMs:F2} мс" : "—";
        _gaugeValues[2].Text = combustionValuesValid ? $"{_lastFrame.IgnDeg:F1}°" : "—";
        _gaugeValues[3].Text = combustionValuesValid ? $"{_lastFrame.Afr:F2}" : "—";
        _gaugeValues[4].Text = combustionValuesValid ? $"{_lastFrame.TargetAfr:F1}" : "—";
        _gaugeValues[5].Text = "—";
        if (combustionValuesValid && _lastFrame.TargetAfr > 0)
        {
            double errPct = (_lastFrame.Afr - _lastFrame.TargetAfr) / _lastFrame.TargetAfr * 100.0;
            if (double.IsFinite(errPct)) _gaugeValues[5].Text = $"{(errPct >= 0 ? "+" : "")}{errPct:F1}%";
        }
        _gaugeValues[6].Text = $"{_lastFrame.EctC:0}°C";
        _gaugeValues[7].Text = $"{_lastFrame.TpsPct:0}%";
        _gaugeValues[8].Text = $"{_lastFrame.Vbat:F1} В";

        RefreshGaugeEvidence();
        if (!_hasModelFrame) RefreshLocalMapTrackingAvailability();
        RefreshSurfaceTrace();
        // Limit presentation to 4 Hz, without dropping recorded MODEL samples.
        long refreshNow=Environment.TickCount64;
        if(ViewLog.Visibility==Visibility.Visible&&_importedA is null&&
            (stoppedThisTick||((_logger.IsRecording||!_showRecordedSession)&&refreshNow-_lastLogRefreshMs>=250)))
        {_lastLogRefreshMs=refreshNow;RefreshLogView();}
        RefreshEngineWindow();
    }

    private void TickSim()
    {
        // Presentation reads only a previously published immutable named result.
        // Local model pause does not prevent freshness expiry for that separate view.
        if (_qualifiedNamedView is not null && IsNamedVirtualPresentation && !_hasVirtualFrame) RefreshNamedDiagnostics();
        if (IsModelSource && _running && _hasModelFrame &&
            !SourceStatusChips.IsRecentLocalReceipt(_lastLocalReceiptMs, Environment.TickCount64))
        {
            RefreshGaugeEvidence();
            RefreshAutoTunePresentation();
            RefreshLocalMapTrackingAvailability();
            RefreshEngineWindow();
        }
        if (!_running) return;
        if (IsModelSource) TickModelPresentation();
        if (_kw71.IsConnected)
        {
            var snap = _kw71.SendKeepaliveIfDue();
            if (!Equals(snap, _kw71.LastSnapshot)) RenderDtc();
        }
    }

    private void RenderMapList()
    {
        if (MapListBox == null || _activeMap == null) return;
        string q = (SearchBox?.Text ?? "").Trim().ToLowerInvariant();
        bool wasVisible = _hasVisibleMap;
        _hasVisibleMap = true;
        MapListBox.Items.Clear();
        foreach (var m in _maps.Where(x => q.Length == 0 ||
            x.Name.Contains(q, StringComparison.OrdinalIgnoreCase) ||
            (x.Group?.Contains(q, StringComparison.OrdinalIgnoreCase) ?? false) ||
            x.Id.Contains(q, StringComparison.OrdinalIgnoreCase) ||
            (x.BinOffset.HasValue && $"@0x{x.BinOffset.Value:X4}".Contains(q, StringComparison.OrdinalIgnoreCase))))
        {
            var item = new ListBoxItem
            {
                Content = MapListCaption(m),
                Tag = m,
                Padding = new Thickness(7, 3, 7, 3),
                ToolTip = m.Name
            };
            MapListBox.Items.Add(item);
            if (m == _activeMap) MapListBox.SelectedItem = item;
        }
        _hasVisibleMap = MapListBox.Items.Count > 0;
        if (_hasVisibleMap && MapListBox.SelectedItem == null)
            MapListBox.SelectedIndex = 0;
        _mapGroups?.Refresh(_loadedXdfPath != null, MapListBox.Items.OfType<ListBoxItem>().Select(x => x.Tag)
            .OfType<CalibrationMap>().Select(m => new MapChoice<CalibrationMap>(m, m.Name, m.Group?.Trim() ?? "")), _hasVisibleMap ? _activeMap : null);
        RenderOpenMapTabs();
        RefreshProjectPresentation();
        if (!wasVisible || !_hasVisibleMap) RenderTable();
    }

    private static string MapListCaption(CalibrationMap m)
    {
        int mod = m.CountModified();
        string addr = m.BinOffset.HasValue ? $" @0x{m.BinOffset.Value:X4}" : "";
        return $"{m.Name} [{m.DimensionLabel}{addr}]{(mod > 0 ? $" •{mod}" : "")}";
    }

    private void RefreshMapCatalogCounters()
    {
        foreach (var item in MapListBox.Items.OfType<ListBoxItem>())
            if (item.Tag is CalibrationMap m) item.Content = MapListCaption(m);
    }

    private readonly TranslateTransform _pinnedMapTop = new();
    private readonly TranslateTransform _pinnedMapLeft = new();
    private readonly TranslateTransform _pinnedMapCorner = new();

    private (double X, double Y) MapTableScale()
    {
        var scale = CalTableGrid.LayoutTransform as ScaleTransform;
        return (scale?.ScaleX ?? 1, scale?.ScaleY ?? 1);
    }

    private void UpdatePinnedMapHeaders()
    {
        if (CalTableGrid == null || CalTableScroll == null) return;
        var scale = MapTableScale();
        double left = CalTableGrid.ColumnDefinitions.Count > 0
            ? MapTableViewport.EffectivePinned(CalTableGrid.ColumnDefinitions[0].ActualWidth, scale.X, CalTableScroll.ViewportWidth) : 0;
        double top = CalTableGrid.RowDefinitions.Count > 0
            ? MapTableViewport.EffectivePinned(CalTableGrid.RowDefinitions[0].ActualHeight, scale.Y, CalTableScroll.ViewportHeight) : 0;
        var x = left > 0 ? MapTableViewport.UnscaledPan(CalTableScroll.HorizontalOffset, scale.X) : 0;
        var y = top > 0 ? MapTableViewport.UnscaledPan(CalTableScroll.VerticalOffset, scale.Y) : 0;
        _pinnedMapTop.Y = y;
        _pinnedMapLeft.X = x;
        _pinnedMapCorner.X = x;
        _pinnedMapCorner.Y = y;
    }

    private void CalTableScroll_ScrollChanged(object sender, ScrollChangedEventArgs e)
    {
        if (ReferenceEquals(e.OriginalSource, CalTableScroll)) UpdatePinnedMapHeaders();
    }

    private string DisplayMapCellText(double value, double stock)
    {
        return _displayMode == "delta"
            ? CalibrationMap.FormatLocalDelta(value, stock, _activeMap.Decimals)
            : CalibrationMap.FormatLocalValue(value, _activeMap.Decimals);
    }

    private void RenderTable(bool revealActiveCell = false)
    {
        RefreshLogProjectMap();
        RefreshLocalMapTrackingAvailability();
        CalTableGrid.Children.Clear();
        CalTableGrid.RowDefinitions.Clear();
        CalTableGrid.ColumnDefinitions.Clear();
        MapActionsToolbar.IsEnabled = _hasVisibleMap;
        if (MapOverviewBand != null && MapOverviewHost != null && MapOverviewCaption != null)
            InlineMapOverview.Show(MapOverviewBand, MapOverviewHost, MapOverviewCaption,
                _hasVisibleMap ? _activeMap : null, _actR, _actC);
        if (!_hasVisibleMap)
        {
            ActiveMapHeader.Text = "Поиск: карт не найдено.";
            SelectionInfo.Text = "Выбор отсутствует.";
            MapValueOverview.Text = "Нет выбранной локальной карты.";
            SliceHint.Text = "";
            Curve2D.ClearState();
            Surface3D.ClearState();
            UpdateRamBadge();
            return;
        }

        string addrNote = _activeMap.BinOffset.HasValue
            ? $" · 0x{_activeMap.BinOffset.Value:X4} ({_activeMap.Bits}b {(_activeMap.IsLittleEndian ? "LE" : "BE")}, eq: {_activeMap.Equation})"
            : " (демо)";
        ActiveMapHeader.Text = $"{_activeMap.Name} · {_activeMap.ValueUnitCaption}{addrNote}";
        int rows = _activeMap.Rows, cols = _activeMap.Cols;
        var xAxis = CurveAxisLayout.Create(_activeMap.XAxis, cols, _activeMap.XAxisLabelsComplete);
        var yAxis = CurveAxisLayout.Create(_activeMap.YAxis, rows, _activeMap.YAxisLabelsComplete);
        string xCaption = SurfacePlotLayout.DescribeAxis(xAxis, _activeMap.XAxisCaption);
        string yCaption = SurfacePlotLayout.DescribeAxis(yAxis, _activeMap.YAxisCaption);
        MapValueOverview.Text = _activeMap.LocalNumericSummary(xAxis.UsesCatalogValues, yAxis.UsesCatalogValues);
        SliceHint.Text = _activeMap.Is1D ? xCaption : $"{yCaption} {yAxis.LabelAt(_actR)}";
        CalTableGrid.RowDefinitions.Add(new RowDefinition { Height = new GridLength(26) });
        for (int r = 0; r < rows; r++) CalTableGrid.RowDefinitions.Add(new RowDefinition { Height = new GridLength(30) });

        // Measure the exact text shown at the selected mode/precision. Fixed
        // readable widths allow the scroll viewer to expose every column instead
        // of compressing a wide map until values overlap or disappear.
        var measured = new Dictionary<(string Text, double Size), double>();
        var face = new Typeface(new FontFamily("Consolas"), FontStyles.Normal, FontWeights.Normal, FontStretches.Normal);
        double dpi = VisualTreeHelper.GetDpi(CalTableGrid).PixelsPerDip;
        double WidthFor(string label, double size)
        {
            if (!measured.TryGetValue((label, size), out double width))
            {
                var ft = new FormattedText(label, CultureInfo.InvariantCulture, FlowDirection.LeftToRight, face, size, Brushes.White, dpi);
                width = Math.Ceiling(ft.WidthIncludingTrailingWhitespace + 14);
                measured.Add((label, size), width);
            }
            return width;
        }
        double leftWidth = Math.Max(68, WidthFor(_activeMap.Is1D ? _activeMap.XLabel : "Y/X", 10.5));
        for (int r = 0; r < rows; r++)
            leftWidth = Math.Max(leftWidth, WidthFor(_activeMap.Is1D ? _activeMap.YLabel : yAxis.LabelAt(r), 10.5));
        CalTableGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(leftWidth) });
        for (int c = 0; c < cols; c++)
        {
            double width = Math.Max(44, WidthFor(xAxis.LabelAt(c), 10.5));
            for (int r = 0; r < rows; r++)
                width = Math.Max(width, WidthFor(DisplayMapCellText(_activeMap.Values[r, c], _activeMap.Stock[r, c]), 11.5));
            CalTableGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(width) });
        }

        // Heat scale belongs to this local table only. A gap must not poison
        // its neighbours, and a constant table has no hot/cold extrema.
        double min = double.PositiveInfinity, max = double.NegativeInfinity;
        foreach (double value in _activeMap.Values)
        {
            if (!double.IsFinite(value)) continue;
            min = Math.Min(min, value);
            max = Math.Max(max, value);
        }
        string legend = _displayMode == "delta"
            ? "Δ: серый = без изменений, янтарный = рост, синий = снижение, — = нет данных"
            : !double.IsFinite(min) ? "Нет конечных значений; — = нет данных"
            : min == max ? "Все доступные значения равны; цвет нейтральный"
            : $"Синий: {min.ToString("G6", CultureInfo.InvariantCulture)} (мин.) · красный: {max.ToString("G6", CultureInfo.InvariantCulture)} (макс.)";
        MapValueOverview.Text += $" · {legend}";

        AddHeaderCell(0, 0, _activeMap.Is1D ? _activeMap.XLabel : "Y/X");
        for (int c = 0; c < cols; c++) AddHeaderCell(0, c + 1, xAxis.LabelAt(c));

        int r0 = Math.Min(_selR0, _selR1), r1 = Math.Max(_selR0, _selR1);
        int c0 = Math.Min(_selC0, _selC1), c1 = Math.Max(_selC0, _selC1);

        Border? activeCell = null;
        for (int r = 0; r < rows; r++)
        {
            AddHeaderCell(r + 1, 0, _activeMap.Is1D ? _activeMap.YLabel : yAxis.LabelAt(r));
            for (int c = 0; c < cols; c++)
            {
                double val = _activeMap.Values[r, c];
                double d = val - _activeMap.Stock[r, c];
                string text = DisplayMapCellText(val, _activeMap.Stock[r, c]);
                Color bg = Color.FromRgb(39, 45, 53); // missing, never a low value
                if (text != "—" && _displayMode == "delta")
                    bg = !_activeMap.IsCellModified(r, c) ? Color.FromRgb(21, 28, 37) : d > 0 ? Color.FromRgb(145, 92, 18) : Color.FromRgb(28, 98, 138);
                else if (double.IsFinite(val) && _displayMode != "delta")
                {
                    if (max == min)
                        bg = Color.FromRgb(52, 65, 78); // no range: deliberately neutral
                    else
                    {
                        double span = max - min;
                        double t = double.IsFinite(span) ? (val - min) / span
                            : (val * 0.5 - min * 0.5) / (max * 0.5 - min * 0.5);
                        bg = LocalMapHeat.Fill(t);
                    }
                }

                bool sel = r >= r0 && r <= r1 && c >= c0 && c <= c1;
                bool act = r == _actR && c == _actC;
                int rr = r, cc = c;

                var border = new Border
                {
                    ToolTip = _activeMap.Is1D ? $"{xCaption}: {xAxis.LabelAt(c)} · {text}"
                        : $"{xCaption}: {xAxis.LabelAt(c)} · {yCaption}: {yAxis.LabelAt(r)} · {text}",
                    Background = new SolidColorBrush(bg),
                    BorderBrush = act ? Brushes.White : sel ? (Brush)FindResource("AmberBrush") : new SolidColorBrush(Color.FromRgb(15, 20, 28)),
                    BorderThickness = act || sel ? new Thickness(2) : new Thickness(0.5),
                    Cursor = Cursors.Cross,
                    Child = new TextBlock
                    {
                        Text = text,
                        FontFamily = new FontFamily("Consolas"),
                        FontSize = 11.5,
                        Foreground = LocalMapHeat.Ink(bg),
                        HorizontalAlignment = HorizontalAlignment.Center,
                        VerticalAlignment = VerticalAlignment.Center
                    }
                };
                border.MouseLeftButtonDown += (_, ev) =>
                {
                    if (ev.ClickCount == 2)
                    {
                        ev.Handled = BeginLocalValueEntry(val);
                        return;
                    }
                    _actR = rr; _actC = cc;
                    if (Keyboard.Modifiers.HasFlag(ModifierKeys.Shift)) { _selR1 = rr; _selC1 = cc; }
                    else { _selR0 = rr; _selC0 = cc; _selR1 = rr; _selC1 = cc; _draggingSelection = true; }
                    RenderTable();
                };
                border.MouseEnter += (_, ev) =>
                {
                    if (_draggingSelection && ev.LeftButton == MouseButtonState.Pressed)
                    {
                        _selR1 = rr; _selC1 = cc;
                        RenderTable();
                    }
                    else _draggingSelection = false;
                };
                border.MouseLeftButtonUp += (_, _) => _draggingSelection = false;
                Grid.SetRow(border, r + 1);
                Grid.SetColumn(border, c + 1);
                CalTableGrid.Children.Add(border);
                if (act) activeCell = border;
            }
        }

        double av = _activeMap.Values[_actR, _actC], sv = _activeMap.Stock[_actR, _actC];
        string point = _activeMap.Is1D ? xAxis.LabelAt(_actC) : $"{yAxis.LabelAt(_actR)}×{xAxis.LabelAt(_actC)}";
        SelectionInfo.Text = $"[{point}] = {CalibrationMap.FormatLocalValue(av, _activeMap.Decimals)} (исходное {CalibrationMap.FormatLocalValue(sv, _activeMap.Decimals)}, Δ {CalibrationMap.FormatLocalDelta(av, sv, _activeMap.Decimals)}) · X: {xCaption}" +
            (_activeMap.Is1D ? "" : $" · Y: {yCaption}");
        UpdatePinnedMapHeaders();
        Dispatcher.BeginInvoke(DispatcherPriority.Loaded, new Action(UpdatePinnedMapHeaders));
        RefreshMapCatalogCounters();
        Curve2D.UpdateState(_activeMap, _actR, _actC);
        RefreshSurfaceTrace();
        UpdateRamBadge();
        if (revealActiveCell && activeCell is Border target)
        {
            // Rebuilt controls have no arranged size yet. The queued reveal is
            // ignored if a later move/map switch has replaced the target.
            Dispatcher.BeginInvoke(DispatcherPriority.Loaded, new Action(() =>
            {
                if (target.IsLoaded && ViewTune.Visibility == Visibility.Visible &&
                    CalTableGrid.Children.Contains(target))
                    RevealMapCell(target);
            }));
        }
    }

    private void RevealMapCell(Border target)
    {
        int row = Grid.GetRow(target), col = Grid.GetColumn(target);
        var scale = MapTableScale();
        double left = CalTableGrid.ColumnDefinitions.Take(col).Sum(x => x.ActualWidth);
        double top = CalTableGrid.RowDefinitions.Take(row).Sum(x => x.ActualHeight);
        double x = MapTableViewport.RevealOffset(left, target.ActualWidth,
            MapTableViewport.EffectivePinned(CalTableGrid.ColumnDefinitions[0].ActualWidth, scale.X, CalTableScroll.ViewportWidth),
            scale.X, CalTableScroll.HorizontalOffset,
            CalTableScroll.ViewportWidth, CalTableScroll.ScrollableWidth);
        double y = MapTableViewport.RevealOffset(top, target.ActualHeight,
            MapTableViewport.EffectivePinned(CalTableGrid.RowDefinitions[0].ActualHeight, scale.Y, CalTableScroll.ViewportHeight),
            scale.Y, CalTableScroll.VerticalOffset,
            CalTableScroll.ViewportHeight, CalTableScroll.ScrollableHeight);
        CalTableScroll.ScrollToHorizontalOffset(x);
        CalTableScroll.ScrollToVerticalOffset(y);
    }

    private void AddHeaderCell(int row, int col, string text)
    {
        var b = new Border
        {
            Background = (Brush)FindResource("Panel2Brush"),
            BorderBrush = (Brush)FindResource("BorderBrush"),
            BorderThickness = new Thickness(0.5),
            ToolTip = text,
            Child = new TextBlock
            {
                Text = text,
                TextTrimming = TextTrimming.CharacterEllipsis,
                FontFamily = new FontFamily("Consolas"),
                FontSize = 10.5,
                Foreground = (Brush)FindResource("MutedBrush"),
                HorizontalAlignment = HorizontalAlignment.Center,
                VerticalAlignment = VerticalAlignment.Center
            }
        };
        // The single table remains the scroll content. Translating the headers
        // in local coordinates cancels its scaled scroll offset. Corner above
        // both headers; headers above data; scroll viewport still clips all.
        b.RenderTransform = row == 0 && col == 0 ? _pinnedMapCorner : row == 0 ? _pinnedMapTop : _pinnedMapLeft;
        Panel.SetZIndex(b, row == 0 && col == 0 ? 3 : 2);
        Grid.SetRow(b, row);
        Grid.SetColumn(b, col);
        CalTableGrid.Children.Add(b);
    }

    private void RefreshDraftHistoryButtons()
    {
        UndoBtn.IsEnabled = !_readOnlyMode && _draftHistory.CanUndo;
        RedoBtn.IsEnabled = !_readOnlyMode && _draftHistory.CanRedo;
        UndoBtn.ToolTip = "Отменить правку локальной карты (Ctrl+Z)";
        RedoBtn.ToolTip = "Повторить правку локальной карты (Ctrl+Y)";
    }

    private void ApplyOp(Func<double, double> fn)
    {
        if (_readOnlyMode || !_hasVisibleMap) return;
        bool saved = false;
        int r0 = Math.Min(_selR0, _selR1), r1 = Math.Max(_selR0, _selR1);
        int c0 = Math.Min(_selC0, _selC1), c1 = Math.Max(_selC0, _selC1);
        for (int r = r0; r <= r1; r++)
            for (int c = c0; c <= c1; c++)
                _draftHistory.TryEditCell(_activeMap, r, c,
                    Math.Round(Math.Clamp(fn(_activeMap.Values[r, c]), _activeMap.Min, _activeMap.Max), _activeMap.Decimals), ref saved);
        if (!saved) return;
        RefreshDraftHistoryButtons();
        RenderMapList();
        RenderTable();
        SyncEditedCellsToWorker34(_activeMap, r0, r1, c0, c1);
    }

    private void SyncEditedCellsToWorker34(CalibrationMap map, int r0, int r1, int c0, int c1)
    {
        if (!_worker34.IsRunning || !IsVirtualSource || _loadedBin is null || !map.IsBinaryBacked || !map.BinOffset.HasValue)
            return;
        try
        {
            byte[] encoded = (byte[])_loadedBin.Clone();
            XdfBinaryLoader.ApplyMapsToBinary(new[] { map }, encoded);
            int byteSize = Math.Max(1, map.Bits / 8);
            var pokes = new List<(ushort Offset, byte Value)>();
            for (int r = r0; r <= r1; r++)
            {
                for (int c = c0; c <= c1; c++)
                {
                    int start = map.BinOffset.Value + (r * map.Cols + c) * byteSize;
                    for (int b = 0; b < byteSize; b++)
                    {
                        int off = start + b;
                        if (off >= 0x6A00 && off <= 0x799B && off < encoded.Length)
                            pokes.Add(((ushort)off, encoded[off]));
                    }
                }
            }
            if (pokes.Count == 0) return;
            _ = PushPokeRomBatchAsync(pokes);
        }
        catch (Exception ex)
        {
            Kw71IdText.Text = $"POKE_ROM ошибка кодирования: {ex.Message}";
        }
    }

    private async Task PushPokeRomBatchAsync(List<(ushort Offset, byte Value)> pokes)
    {
        try
        {
            string? lastReply = null;
            foreach (var (offset, value) in pokes)
                lastReply = await _worker34.PokeRomAsync(offset, value);
            if (lastReply is not null)
                Kw71IdText.Text = $"LIVE CAL ({pokes.Count} Б): {lastReply}";
        }
        catch (Exception ex)
        {
            Kw71IdText.Text = $"POKE_ROM UNAVAILABLE · {ex.Message}";
        }
    }

    private void UpdateRamBadge()
    {
        if (RamSyncBtn == null) return;
        int total = _maps.Sum(m => m.CountModified());
        RamSyncBtn.Content = _readOnlyMode ? "Только чтение" : $"Черновик: {total}Δ";
        RefreshLocalDiffState(total);
        RefreshProjectPresentation();
    }

    private void RenderDiff()
    {
        if (_localDiff == null) return;
        // Keep the full changed-cell count for rollback even when the visible list is filtered.
        RefreshLocalDiffState(_localDiff.Show(_maps));
    }

    private void RefreshLocalDiffState(int count)
    {
        if (RollbackLocalDraftBtn == null || DiffLocalEmptyText == null) return;
        RollbackLocalDraftBtn.IsEnabled = !_readOnlyMode && count > 0;
        DiffLocalEmptyText.Text = count == 0 ? "Нет отличий в локальном черновике."
            : _readOnlyMode ? "Локальные отличия есть; откат недоступен в режиме только чтения."
            : "Откат относится только к локальному черновику.";
    }

    // This view is scoped to the running engine. A separate reader or the model is not its DTC receipt.
    private void RenderDtc()
    {
        DtcStatusText.Text = "UNAVAILABLE · память неисправностей не прочитана.\nНет подтверждённого ответа текущего сеанса двигателя; это не означает, что ошибок нет.";
    }

    private NamedWorkspaceSnapshot? RefreshNamedDiagnostics(bool preserveSeparateJobResults = false)
    {
        if (!_sourceUiReady) return null;
        bool keepIndependentJobs = preserveSeparateJobResults &&
            (!IsNamedVirtualPresentation || _qualifiedNamedView is null);
        return _namedWorkspace.RefreshAndPresent(shot => PresentNamedDiagnostics(shot, keepIndependentJobs));
    }

    private void PresentNamedDiagnostics(NamedWorkspaceSnapshot shot, bool keepIndependentJobs)
    {
        bool selected = IsNamedVirtualPresentation;
        var presentation = shot.Diagnostics;
        if (selected)
        {
            var strip = NamedStripReadout.Project(shot);
            for (int i = 0; i < _gaugeValues.Length; i++) _gaugeValues[i].Text = strip.ValueAt(i);
            GaugeOrigin.Text = strip.Count > 0 ? $"Приборы · VIRTUAL · {strip.Count}/9" : "Приборы · UNAVAILABLE";
            GaugeOrigin.ToolTip = "Только обороты, ОЖ и питание из текущего именованного снимка. " +
                "Остальные приборы не получают значений из модели или истории.\n" + presentation.StatusText;
            GaugeOrigin.Foreground = (Brush)FindResource(strip.Count > 0 ? "SkyBrush" : "AmberBrush");
        }
        NamedDiagnosticStatusText.Text = presentation.StatusText;
        NamedDiagnosticRows.ItemsSource = presentation.Rows;
        // Both projections consume exactly the same gate read; neither requests a job.
        var jobStatuses = shot.Jobs;
        QualifiedReceiptSummaryText.Text = NamedJobReceiptSummary.Build(jobStatuses).Text;
        // Exporting an unavailable qualified view must not erase a separately
        // displayed results table when there is no bound named session to render.
        if (!keepIndependentJobs)
        {
            JobStatusHeader.Text = jobStatuses.Header;
            if (!ReferenceEquals(JobStatusGrid.ItemsSource, jobStatuses.Rows))
                JobStatusGrid.ItemsSource = jobStatuses.Rows;
        }
        // One gate read and one immutable presentation per refresh, shared by both views.
        _engineWindow?.ApplyNamedReadOnlyPresentation(selected, presentation);
        string category = FrameEvidencePresentation.SelectedCategory((SourceCombo?.SelectedItem as ComboBoxItem)?.Tag as string);
        var named = SourceStatusChips.Named(category, presentation.DisplayedCount, shot.Status, presentation.StatusText);
        NamedSourceChipBorder.Visibility = named.Visible ? Visibility.Visible : Visibility.Collapsed;
        NamedSourceChip.Text = named.Text;
        NamedSourceChip.ToolTip = named.Detail;
        NamedSourceChip.Foreground = (Brush)FindResource(named.Fresh ? "SkyBrush" : "AmberBrush");
        // Isolated numeric history; not a MODEL log, a map position, or proof of DTC/IDENT.
        NamedHistoryPanel.Visibility = selected ? Visibility.Visible : Visibility.Collapsed;
        NamedHistoryEmpty.Visibility = shot.History.Count == 0 ? Visibility.Visible : Visibility.Collapsed;
        if (!ReferenceEquals(_namedPreviewHistory, shot.History))
        {
            _namedPreviewHistory = shot.History;
            NamedHistoryList.ItemsSource = shot.History.Reverse().Take(12).Select(sample =>
                FormattableString.Invariant($"{sample.Identity.ObservedUtc:HH:mm:ss.fff} UTC · #{sample.Identity.Sequence}  ") +
                string.Join("  |  ", sample.Values.Select(v => FormattableString.Invariant($"{v.Name} {v.Value:R} {v.Unit}")))
            ).ToArray();
        }
    }

    private void SaveNamedReport_Click(object sender, RoutedEventArgs e)
    {
        var dialog = new SaveFileDialog
        {
            Filter = "Отчёт именованного снимка (*.json)|*.json",
            FileName = "Motronic_named_report.json",
            AddExtension = true,
            DefaultExt = ".json"
        };
        if (dialog.ShowDialog(this) != true) return;

        // The file picker may have remained open past the freshness window.
        // Read and render the immutable result once *after* confirmation, through
        // the existing presentation route. Export precisely the object now shown.
        // The separate transport grid or local MODEL history is not a source for it.
        var shot = RefreshNamedDiagnostics(preserveSeparateJobResults: true);
        if (shot is null) return;
        try
        {
            File.WriteAllText(dialog.FileName, NamedDiagnosticReport.Create(shot, DateTimeOffset.UtcNow));
            NamedReportNoticeText.Text = shot.ReportIdentity is null
                ? $"Сохранено: {Path.GetFileName(dialog.FileName)} · UNAVAILABLE (нет свежего снимка)"
                : $"Сохранено: {Path.GetFileName(dialog.FileName)} · именованный снимок #{shot.ReportIdentity.Sequence}";
        }
        catch (Exception ex) when (ex is IOException || ex is UnauthorizedAccessException || ex is ArgumentException)
        {
            NamedReportNoticeText.Text = "Не удалось сохранить локальный отчёт: " + ex.Message;
        }
    }

    private void Tab_Click(object sender, RoutedEventArgs e)
    {
        string tag = ((Button)sender).Tag?.ToString() ?? "0";
        ViewTune.Visibility = tag == "0" && !_showInlineModelMap ? Visibility.Visible : Visibility.Collapsed;
        ViewModelMap.Visibility = tag == "0" && _showInlineModelMap ? Visibility.Visible : Visibility.Collapsed;
        if (ViewModelMap.Visibility == Visibility.Visible) RefreshLocalMapTrackingAvailability();
        ViewLog.Visibility = tag == "1" ? Visibility.Visible : Visibility.Collapsed;
        ViewDiag.Visibility = tag == "2" ? Visibility.Visible : Visibility.Collapsed;
        ViewDiff.Visibility = tag == "3" ? Visibility.Visible : Visibility.Collapsed;
        if (tag == "1") { RefreshLogView(); RefreshLocalAutoTuneRows(); }
        if (tag == "3") RenderDiff();
    }

    private void SourceCombo_SelectionChanged(object sender, SelectionChangedEventArgs e)
    {
        // XAML raises SelectionChanged before sibling controls are initialized.
        if (!_sourceUiReady) return;
        ApplySourcePresentation();
        UpdateRamBadge();
    }

    private void ApplySourcePresentation()
    {
        string mode = (SourceCombo.SelectedItem as ComboBoxItem)?.Tag as string ?? "";
        _namedWorkspace.Select(mode == "VIRTUAL");
        if (mode == "VIRTUAL" && _worker34.IsRunning) StartVirtualLoop();
        else if (mode != "VIRTUAL") StopVirtualLoop();
        bool model = mode == "MODEL";
        // Preserve existing local-edit modes; an unavailable virtual source is read-only.
        _readOnlyMode = mode != "MODEL" && mode != "ZEROCAL";
        OpenDraftBtn.IsEnabled = !_readOnlyMode;
        RefreshDraftHistoryButtons();
        ModelControls.IsEnabled = model;
        StarterBtn.IsEnabled = model && _running;
        PlayPauseBtn.IsEnabled = model;
        RecLogBtn.IsEnabled = model;
        AtToggleBtn.IsEnabled = model;
        AtApplyBtn.IsEnabled = model;
        ModeAtBtn.IsEnabled = model;

        if (!model)
        {
            StopStarterHold();
            _hasModelFrame = false;
            foreach (var gauge in _gaugeValues) gauge.Text = "—";
            PlantStateText.Text = "UNAVAILABLE · общий источник двигателя не подключён";
            PlayPauseBtn.Content = "Модель отключена";
            EndLocalLogHistory();
            RecLogBtn.Content="● Начать запись MODEL";
            // Preserve the completed capture and imported A/B; the current rolling
            // history is closed, including its model-only run token.
            _showRecordedSession=false;
        }
        else
        {
            PlantStateText.Text = !_running ? (_hasModelFrame ? "PLANT_ONLY · пауза, последний кадр" : "UNAVAILABLE · модель на паузе, нет кадра") :
                _hasModelFrame ? PlantStateText.Text : "UNAVAILABLE · ожидание кадра PLANT_ONLY";
            PlayPauseBtn.Content = _running ? "⏸ Пауза MODEL" : "▶ Пуск MODEL";
            // Do not silently resume a prior recording or AutoTune after a source change.
        }
        RefreshGaugeEvidence();
        // Render after clearing the previous source's strip; read the gate only once.
        RefreshNamedDiagnostics();
        RefreshAutoTunePresentation();
        RefreshLogPresentation();
        RefreshSurfaceTrace();
        RefreshLogView(resetCursor:true);
        RefreshEngineWindow();
    }

    private void RamSyncBtn_Click(object sender, RoutedEventArgs e) => UpdateRamBadge();

    private void PlayPauseBtn_Click(object sender, RoutedEventArgs e) => ToggleModelAdvance();

    private void ToggleModelAdvance()
    {
        if (!IsModelSource) return;
        _running = !_running;
        if (!_running) StopStarterHold();
        else
        {
            // The held pause frame must not become fresh merely by pressing play.
            _hasModelFrame = false;
            _lastLocalReceiptMs = null;
        }
        StarterBtn.IsEnabled = _running;
        PlayPauseBtn.Content = _running ? "⏸ Пауза MODEL" : "▶ Пуск MODEL";
        RefreshLocalMapTrackingAvailability();
        RefreshGaugeEvidence();
        RefreshAutoTunePresentation();
        PlantStateText.Text = _running ? (_hasModelFrame ? "PLANT_ONLY · последний кадр, ожидание следующего" : "UNAVAILABLE · ожидание кадра PLANT_ONLY") :
            _hasModelFrame ? "PLANT_ONLY · пауза, последний кадр" : "UNAVAILABLE · модель на паузе, нет кадра";
        RefreshLogPresentation();
        RefreshEngineWindow();
    }

    private void OpenReferenceCatalog_Click(object sender, RoutedEventArgs e)
    {
        var existing = OwnedWindows.OfType<ReferenceCatalogWindow>().FirstOrDefault();
        if (existing is not null)
        {
            if (existing.WindowState == WindowState.Minimized) existing.WindowState = WindowState.Normal;
            existing.Activate();
            return;
        }
        new ReferenceCatalogWindow { Owner = this }.Show();
    }

    private void SearchBox_TextChanged(object sender, TextChangedEventArgs e) => RenderMapList();

    private void MapListBox_SelectionChanged(object sender, SelectionChangedEventArgs e)
    {
        if (MapListBox == null || _activeMap == null || CalTableGrid == null) return;
        if (MapListBox.SelectedItem is ListBoxItem li && li.Tag is CalibrationMap m && !ReferenceEquals(m, _activeMap))
        {
            ActivateLocalEditorMap(m);
            _mapGroups?.Highlight(m);
            RenderOpenMapTabs();
            RenderTable(revealActiveCell: true);
        }
    }

    private void ActivateLocalEditorMap(CalibrationMap map, bool remember = true)
    {
        if (ReferenceEquals(map, _activeMap)) return;
        if (remember)
            _openMapTabs.Remember(_activeMap, new(_actR, _actC, _selR0, _selC0, _selR1, _selC1));
        _activeMap = map;
        var state = _openMapTabs.Open(map).Clamp(map.Rows, map.Cols);
        (_actR, _actC, _selR0, _selC0, _selR1, _selC1) =
            (state.Row, state.Col, state.R0, state.C0, state.R1, state.C1);
        _draggingSelection = false;
    }

    private void ShowLocalEditorTab(CalibrationMap map, bool remember = true)
    {
        if (!_maps.Any(m => ReferenceEquals(m, map))) return;
        ActivateLocalEditorMap(map, remember);
        // The catalog filter must not leave a selected tab displaying another map.
        if (!MapListBox.Items.OfType<ListBoxItem>().Any(i => ReferenceEquals(i.Tag, map)))
            SearchBox.Clear();
        RenderMapList();
        RenderTable(revealActiveCell: true);
        CalTableScroll.Focus();
    }

    private void CloseLocalEditorTab(CalibrationMap map)
    {
        var next = _openMapTabs.Close(map, _activeMap);
        if (!ReferenceEquals(next, _activeMap)) ShowLocalEditorTab(next, remember: false);
        else RenderOpenMapTabs();
    }

    private void RenderOpenMapTabs()
    {
        if (OpenMapTabsPanel == null || _activeMap == null) return;
        _openMapTabs.Open(_activeMap);
        OpenMapTabsPanel.Children.Clear();
        foreach (var map in _openMapTabs.Items)
        {
            bool active = ReferenceEquals(map, _activeMap);
            var tab = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 4, 0) };
            var select = new Button
            {
                Content = new TextBlock { Text = map.Name, TextTrimming = TextTrimming.CharacterEllipsis, MaxWidth = 170 },
                ToolTip = map.Name + " · локальный редактор",
                Style = (Style)FindResource(active ? "MapModeSelectedStyle" : "CompactToolStyle")
            };
            System.Windows.Automation.AutomationProperties.SetName(select, "Карта: " + map.Name);
            select.Click += (_, _) => ShowLocalEditorTab(map);
            var close = new Button
            {
                Content = "×",
                ToolTip = _openMapTabs.Items.Count <= 1 ? "Последняя рабочая вкладка" : "Закрыть вкладку (правки сохраняются в черновике)",
                Style = (Style)FindResource("CompactToolStyle"),
                IsEnabled = _openMapTabs.Items.Count > 1
            };
            System.Windows.Automation.AutomationProperties.SetName(close, "Закрыть карту: " + map.Name);
            close.Click += (_, _) => CloseLocalEditorTab(map);
            tab.Children.Add(select);
            tab.Children.Add(close);
            OpenMapTabsPanel.Children.Add(tab);
            if (active)
                Dispatcher.BeginInvoke(DispatcherPriority.Loaded, new Action(() =>
                {
                    if (tab.IsLoaded && OpenMapTabsPanel.Children.Contains(tab)) tab.BringIntoView();
                }));
        }
    }

    private void Mode_Click(object sender, RoutedEventArgs e)
    {
        string mode = ((Button)sender).Tag?.ToString() ?? "value";
        if (mode == "autotune")
        {
            // MODEL collection concerns a separate simulation table, not the editor map.
            if (IsModelSource) TabLogBtn.RaiseEvent(new RoutedEventArgs(Button.ClickEvent, TabLogBtn));
            return;
        }
        _displayMode = mode;
        RefreshMapModeVisual();
        RenderTable();
    }

    private void RefreshMapModeVisual()
    {
        // Presentation only: reflect the actual selected mode, not keyboard focus.
        foreach (var button in new[] { ModeValBtn, ModeDeltaBtn, ModeAtBtn })
        {
            var selected = string.Equals(button.Tag?.ToString(), _displayMode, StringComparison.Ordinal);
            button.Style = (Style)FindResource(selected ? "MapModeSelectedStyle" : "CompactToolStyle");
        }
    }

    private void Minus_Click(object sender, RoutedEventArgs e) => ApplyOp(v => v - _activeMap.Step);
    private void Plus_Click(object sender, RoutedEventArgs e) => ApplyOp(v => v + _activeMap.Step);
    private void MulDown_Click(object sender, RoutedEventArgs e) => ApplyOp(v => v * 0.98);
    private void MulUp_Click(object sender, RoutedEventArgs e) => ApplyOp(v => v * 1.02);
    private void SetValue_Click(object sender, RoutedEventArgs e)
    {
        if (double.TryParse(SetValueBox.Text.Replace(',', '.'), NumberStyles.Float, CultureInfo.InvariantCulture, out double v)
            && double.IsFinite(v))
            ApplyOp(_ => v);
    }

    private void InterpH_Click(object sender, RoutedEventArgs e)
    {
        if (_readOnlyMode || !_hasVisibleMap) return;
        int r0 = Math.Min(_selR0, _selR1), r1 = Math.Max(_selR0, _selR1);
        int c0 = Math.Min(_selC0, _selC1), c1 = Math.Max(_selC0, _selC1);
        if (c1 - c0 < 2) return;
        bool saved = false;
        for (int r = r0; r <= r1; r++)
        {
            double a = _activeMap.Values[r, c0], b = _activeMap.Values[r, c1];
            for (int c = c0 + 1; c < c1; c++)
                _draftHistory.TryEditCell(_activeMap, r, c,
                    Math.Round(a + (b - a) * (c - c0) / (c1 - c0), _activeMap.Decimals), ref saved);
        }
        if (!saved) return;
        RefreshDraftHistoryButtons();
        RenderTable();
    }

    private void InterpV_Click(object sender, RoutedEventArgs e)
    {
        if (_readOnlyMode || !_hasVisibleMap) return;
        int r0 = Math.Min(_selR0, _selR1), r1 = Math.Max(_selR0, _selR1);
        int c0 = Math.Min(_selC0, _selC1), c1 = Math.Max(_selC0, _selC1);
        if (r1 - r0 < 2) return;
        bool saved = false;
        for (int c = c0; c <= c1; c++)
        {
            double a = _activeMap.Values[r0, c], b = _activeMap.Values[r1, c];
            for (int r = r0 + 1; r < r1; r++)
                _draftHistory.TryEditCell(_activeMap, r, c,
                    Math.Round(a + (b - a) * (r - r0) / (r1 - r0), _activeMap.Decimals), ref saved);
        }
        if (!saved) return;
        RefreshDraftHistoryButtons();
        RenderTable();
    }

    private void Smooth_Click(object sender, RoutedEventArgs e)
    {
        if (_readOnlyMode || !_hasVisibleMap) return;
        int r0 = Math.Min(_selR0, _selR1), r1 = Math.Max(_selR0, _selR1);
        int c0 = Math.Min(_selC0, _selC1), c1 = Math.Max(_selC0, _selC1);
        bool saved = false;
        var src = _activeMap.CloneValues();
        for (int r = r0; r <= r1; r++)
            for (int c = c0; c <= c1; c++)
            {
                double sum = src[r, c] * 2; int w = 2;
                if (r > 0) { sum += src[r - 1, c]; w++; }
                if (r < _activeMap.Rows - 1) { sum += src[r + 1, c]; w++; }
                if (c > 0) { sum += src[r, c - 1]; w++; }
                if (c < _activeMap.Cols - 1) { sum += src[r, c + 1]; w++; }
                _draftHistory.TryEditCell(_activeMap, r, c, Math.Round(sum / w, _activeMap.Decimals), ref saved);
            }
        if (!saved) return;
        RefreshDraftHistoryButtons();
        RenderTable();
    }

    private void Undo_Click(object sender, RoutedEventArgs e)
    {
        if (_readOnlyMode || !_draftHistory.TryUndo(_maps)) return;
        RefreshDraftHistoryButtons();
        RenderMapList(); RenderTable(); RenderDiff();
    }

    private void Redo_Click(object sender, RoutedEventArgs e)
    {
        if (_readOnlyMode || !_draftHistory.TryRedo(_maps)) return;
        RefreshDraftHistoryButtons();
        RenderMapList(); RenderTable(); RenderDiff();
    }

    private void ResetMap_Click(object sender, RoutedEventArgs e)
    {
        if (_readOnlyMode || !_hasVisibleMap || !_draftHistory.TryResetToStock(new[] { _activeMap })) return;
        RefreshDraftHistoryButtons();
        RenderMapList(); RenderTable(); RenderDiff();
    }

    private void WireBtn_Click(object sender, RoutedEventArgs e)
    {
        Surface3D.ShowStockWireframe = !Surface3D.ShowStockWireframe;
        Surface3D.InvalidateVisual();
    }

    private void ResetOrbit_Click(object sender, RoutedEventArgs e) => Surface3D.ResetOrbit();

    // Only the local model owns these samples. The editor draft and imported logs
    // never participate in the correction history.
    private void EndLocalAutoTuneRun()
    {
        _atScope.EndRun();
        _atPreviousModelValues = null;
        _atNotice = null;
        Array.Clear(_atHits);
        Array.Clear(_atErrSum);
        RefreshAutoTunePresentation();
    }

    private bool HasCurrentAutoTuneFrame => IsModelSource && _hasModelFrame &&
        _lastFrame.ModelCombustionValuesValid;

    private void RefreshAutoTunePresentation(string? notice = null, bool refreshRowsImmediately = true)
    {
        // Can be called from lifecycle cleanup; no controls before initialization.
        if (!_sourceUiReady) return;
        bool model = IsModelSource;
        AtToggleBtn.IsEnabled = model;
        AtToggleBtn.Content = _atScope.IsCollecting ? "Стоп сбора MODEL" : "Старт сбора MODEL";
        var readiness = _atScope.Readiness(_localModelRunId, model, _readOnlyMode,
            HasCurrentAutoTuneFrame, AtMinHitsBox.Text, AtGainBox.Text, _atHits);
        AtApplyBtn.IsEnabled = readiness.CanApply;
        AtReadinessText.Text = readiness.Label;
        AtRollbackBtn.IsEnabled = model && !_readOnlyMode && _atPreviousModelValues is not null &&
            _atScope.CanRollback(_localModelRunId);
        AtClearBtn.IsEnabled = model;
        long total = 0;
        foreach (int hits in _atHits) total += hits;
        AtStatsText.Text = model
            ? $"PLANT_ONLY · попаданий текущего сеанса: {total}\nПакетов модели: {_atScope.AppliedBatches} · отменено: {_atScope.RolledBackBatches}"
            : "UNAVAILABLE · нет текущего сбора MODEL";
        if (model && _atScope.RejectedCount != 0)
            AtStatsText.Text += $"\nПропущено: {_atScope.RejectedCount} · без сгорания {_atScope.Count(LocalObservationStatus.NoCombustion)} · холод {_atScope.Count(LocalObservationStatus.Cold)}" +
                $"\nНет данных {_atScope.Count(LocalObservationStatus.Missing)} · вне карты {_atScope.Count(LocalObservationStatus.NoCell)}" +
                $" · разрыв {_atScope.Count(LocalObservationStatus.Gap)} · порядок {_atScope.Count(LocalObservationStatus.OutOfOrder)} · чужие {_atScope.Count(LocalObservationStatus.OtherSourceOrRun)}";
        if (notice is not null) _atNotice = notice;
        if (model && !string.IsNullOrWhiteSpace(_atNotice)) AtStatsText.Text += "\nПоследнее действие: " + _atNotice;
        if (model && !LocalModelAutoTuneScope.TryParseFinite(AtMinEctBox.Text, out _))
            AtReadinessText.Text += "\nВведите числовой порог ДТОЖ; новые отсчёты не принимаются.";
        RefreshLocalAutoTuneRows(refreshRowsImmediately);
    }

    // Text edits must refresh both buttons and the evidence table even while
    // the local simulation is paused. No tick, sample, or correction is produced.
    private void AtInputs_TextChanged(object sender, TextChangedEventArgs e)
    {
        if (!_sourceUiReady) return;
        RefreshAutoTunePresentation();
    }

    private void RefreshLocalAutoTuneRows(bool immediate = true)
    {
        if (!_sourceUiReady) return;
        bool available = IsModelSource && _atScope.RunId == _localModelRunId;
        long now = Environment.TickCount64;
        // Use the existing presentation tick only. Clear on source/run changes,
        // and refresh immediately on UI actions; running samples update at most 4 Hz.
        if (available && !immediate && (ViewLog.Visibility != Visibility.Visible ||
            now - _lastAutoTuneRowsRefreshMs < 250)) return;
        _lastAutoTuneRowsRefreshMs = now;
        // Single bounded projection of the existing model snapshot, independent of editor maps.
        // No attempt to estimate a pending package or query any external source.
        int? minimumHits = int.TryParse(AtMinHitsBox.Text, out int hitLimit) && hitLimit > 0 ? hitLimit : null;
        var rows = LocalModelAutoTuneRows.Build(available, _atHits,
            _atScope.CanRollback(_localModelRunId) ? _atPreviousModelValues : null,
            _demoMapsForSim[0].Values, _atScope, minimumHits);
        if (!(AtRowsGrid.ItemsSource is IReadOnlyList<LocalModelAutoTuneRow> previous) ||
            !previous.SequenceEqual(rows)) AtRowsGrid.ItemsSource = rows;
        AtRowsStatusText.Text = !IsModelSource ? "UNAVAILABLE · выбран не локальный MODEL-источник."
            : !available || rows.Count == 0 ? "Нет наблюдений или применённого локального пакета."
            : $"{rows.Count} ячеек · PLANT_ONLY · только текущая локальная история.";
    }

    private void AtToggle_Click(object sender, RoutedEventArgs e)
    {
        if (!IsModelSource) return;
        _atNotice = null;
        if (_atScope.IsCollecting) _atScope.Stop();
        else
        {
            if (_atScope.RunId != _localModelRunId) EndLocalAutoTuneRun();
            _atScope.Begin(_localModelRunId);
        }
        RefreshAutoTunePresentation();
    }

    private void AtApply_Click(object sender, RoutedEventArgs e)
    {
        if (!IsModelSource || _readOnlyMode) return;
        if (!_atScope.CanApply(_localModelRunId, HasCurrentAutoTuneFrame)) return;
        var fuel = _demoMapsForSim[0];
        if (!LocalModelAutoTuneScope.TryParseApplyInputs(AtMinHitsBox.Text, AtGainBox.Text, out int minHits, out double gainSetting))
        {
            RefreshAutoTunePresentation("Введите целое число попаданий от 1 и коэффициент от 5 до 100 %. Пакет не применён.");
            return;
        }
        double gain = gainSetting / 100.0;
        // The separate local model has no editor-map history. Never create an
        // editor Undo entry for a correction that acts on that model instead.
        double[,]? before = null;
        for (int r = 0; r < 12; r++)
            for (int c = 0; c < 12; c++)
                if (_atHits[r, c] >= minHits)
                {
                    before ??= fuel.CloneValues();
                    double errPct = _atErrSum[r, c] / _atHits[r, c];
                    fuel.Values[r, c] = Math.Round(Math.Clamp(fuel.Values[r, c] * (1 + errPct / 100.0 * gain), fuel.Min, fuel.Max), fuel.Decimals);
                    _atErrSum[r, c] *= (1 - gain);
                }
        bool changed = _atScope.TryNoteChangedBatch(_localModelRunId, before, fuel.Values);
        if (changed) _atPreviousModelValues = before;
        if (changed) RefreshLocalMapTrackingAvailability(); // wait for a frame after any local map revision
        RefreshAutoTunePresentation(before is null ? "Недостаточно попаданий для пакета." :
            changed ? "Пакет применён только к локальной модели." :
            "Значения ячеек не изменились. Новый пакет не создан; состояние отката сохранено.");
    }

    private void AtRollback_Click(object sender, RoutedEventArgs e)
    {
        if (!IsModelSource || _readOnlyMode || !_atScope.CanRollback(_localModelRunId) ||
            _atPreviousModelValues is not { } before) return;
        var fuel = _demoMapsForSim[0];
        if (before.GetLength(0) != fuel.Rows || before.GetLength(1) != fuel.Cols) return;
        fuel.Values = before;
        _atPreviousModelValues = null;
        _atScope.NoteRollback(_localModelRunId);
        Array.Clear(_atHits);
        Array.Clear(_atErrSum);
        RefreshLocalMapTrackingAvailability(); // do not show prior cells on the restored local revision
        RefreshAutoTunePresentation("Последний пакет локальной модели отменён; статистика очищена.");
    }

    private void AtClear_Click(object sender, RoutedEventArgs e)
    {
        if (!IsModelSource) return;
        _atScope.ClearSamples();
        Array.Clear(_atHits);
        Array.Clear(_atErrSum);
        RefreshAutoTunePresentation("Сбор остановлен; статистика текущего сеанса очищена.");
    }

    private void ExportJson_Click(object sender, RoutedEventArgs e) => SaveDraftJson();

    private (string Kind, string? SourceSha) CurrentDraftCatalog()
    {
        if (_maps.Count > 0 && _maps.All(m => !m.IsBinaryBacked))
            return (LocalDraftDocument.DemoKind, null);
        if (_maps.Count > 0 && _loadedXdfPath != null && _maps.All(m => m.IsBinaryBacked))
            return (LocalDraftDocument.XdfKind, _loadedBinSha);
        throw new InvalidDataException("Локальный каталог не имеет однозначного источника.");
    }

    private bool SaveDraftJson(bool markSaved = true)
    {
        var dlg = new SaveFileDialog { FileName = "motronic_local_draft.json", Filter = "Локальный черновик (*.json)|*.json" };
        if (dlg.ShowDialog(this) != true) return false;
        try
        {
            var identity = CurrentDraftCatalog();
            string payload = LocalDraftDocument.Serialize(_maps, identity.Kind, identity.SourceSha);
            LocalDraftBackup.SaveText(dlg.FileName, payload);
            if (markSaved) CaptureSavedDraft();
            return true;
        }
        catch (Exception ex)
        {
            MessageBox.Show(this, ex.Message, "Локальный черновик не сохранён", MessageBoxButton.OK, MessageBoxImage.Error);
            return false;
        }
    }

    private void OpenSavedDraftCompare_Click(object sender, RoutedEventArgs e)
    {
        try
        {
            var identity = CurrentDraftCatalog();
            var dialog = new OpenFileDialog { Filter = "Локальный черновик (*.json)|*.json",
                Title = "Выбери сохранённый черновик A" };
            if (dialog.ShowDialog(this) != true) return;
            string a = dialog.FileName;
            dialog.Title = "Выбери сохранённый черновик B";
            dialog.FileName = "";
            if (dialog.ShowDialog(this) != true) return;
            string b = dialog.FileName;
            var left = LocalDraftDocument.Open(a, _maps, identity.Kind, identity.SourceSha);
            var right = LocalDraftDocument.Open(b, _maps, identity.Kind, identity.SourceSha);
            var rows = LocalSavedDraftCompare.Compare(left, right, _maps, identity.Kind, identity.SourceSha);
            new LocalSavedDraftCompareWindow(Path.GetFileName(a), Path.GetFileName(b), rows) { Owner = this }.ShowDialog();
        }
        catch (Exception ex)
        {
            MessageBox.Show(this, ex.Message, "Сравнение сохранённых черновиков не выполнено", MessageBoxButton.OK, MessageBoxImage.Error);
        }
    }

    private void OpenDraft_Click(object sender, RoutedEventArgs e)
    {
        if (_readOnlyMode) return;
        var dlg = new OpenFileDialog { Filter = "Локальный черновик (*.json)|*.json",
            Title = "Открыть черновик текущего локального каталога" };
        if (dlg.ShowDialog(this) != true) return;
        try
        {
            var identity = CurrentDraftCatalog();
            // Fully validate before prompting to replace unsaved local edits.
            var prepared = LocalDraftDocument.Open(dlg.FileName, _maps, identity.Kind, identity.SourceSha);
            // A backup during replacement must not mark the current draft clean if
            // the subsequent restore is canceled or fails.
            if (!ConfirmReplaceLocalDraft(markBackupSaved: false)) return;
            identity = CurrentDraftCatalog();
            if (!prepared.TryApply(_maps, identity.Kind, identity.SourceSha, out var baseline))
                throw new InvalidDataException("Текущий каталог изменился. Открытие черновика отменено.");
            _savedDraft = baseline;
            _draftHistory.Clear();
        }
        catch (Exception ex)
        {
            MessageBox.Show(this, ex.Message, "Локальный черновик не открыт", MessageBoxButton.OK, MessageBoxImage.Error);
            return;
        }
        RefreshDraftHistoryButtons();
        RenderMapList(); RenderTable(); RenderDiff();
        MessageBox.Show(this, "Локальные значения восстановлены. История прежних правок очищена.",
            "Черновик открыт", MessageBoxButton.OK, MessageBoxImage.Information);
    }

    private void ResetAll_Click(object sender, RoutedEventArgs e)
    {
        if (_readOnlyMode) return;
        int changedMaps = _maps.Count(LocalDraftHistory.HasDifferences);
        if (changedMaps == 0) return;
        if (MessageBox.Show(this,
            $"Вернуть все изменённые локальные карты ({changedMaps}) к исходным значениям?\nДействие можно отменить одним Ctrl+Z в редакторе карт.",
            "Сброс локального черновика", MessageBoxButton.YesNo, MessageBoxImage.Warning, MessageBoxResult.No) != MessageBoxResult.Yes)
            return;
        if (!_draftHistory.TryResetToStock(_maps)) return;
        RefreshDraftHistoryButtons();
        RenderMapList(); RenderTable(); RenderDiff();
    }

    private void MapTable_PreviewMouseDown(object sender, MouseButtonEventArgs e)
    {
        // The map keyboard shortcuts belong to the table, not to the whole window.
        CalTableScroll.Focus();
    }

    private bool BeginLocalValueEntry(double value)
    {
        if (LogicalTreeHelper.GetParent(MapActionsToolbar) is not Expander panel) return false;
        return LocalMapValueEntry.TryOpen(panel, SetValueBox,
            !_readOnlyMode && _hasVisibleMap && ViewTune.Visibility == Visibility.Visible,
            double.IsFinite(value) ? CalibrationMap.FormatLocalValue(value, _activeMap.Decimals) : string.Empty);
    }

    private bool TryMapNavigationShortcut(KeyEventArgs e)
    {
        // This is deliberately not a global hotkey. Text editing, buttons,
        // other workspaces and hidden catalog layouts retain their usual keys.
        if (SearchBox == null || MapListBox == null || CalTableScroll == null || ViewTune == null) return false;
        var key = e.Key is Key.OemQuestion or Key.Divide ? MapNavigationKey.SearchSlash :
            e.Key == Key.Enter ? MapNavigationKey.Enter : MapNavigationKey.Other;
        if (key == MapNavigationKey.Other) return false;
        var focus = SearchBox.IsKeyboardFocusWithin ? MapNavigationFocus.SearchInput :
            CalTableScroll.IsKeyboardFocusWithin ? MapNavigationFocus.MapTable :
            MapListBox.IsKeyboardFocusWithin ? MapNavigationFocus.MapCatalog :
            MapGroupTabs?.IsKeyboardFocusWithin == true ? MapNavigationFocus.MapGroup : MapNavigationFocus.Other;
        var action = MapNavigationShortcuts.Decide(ViewTune.Visibility == Visibility.Visible,
            SearchBox.IsVisible && SearchBox.IsEnabled, Keyboard.Modifiers == ModifierKeys.None,
            key, focus, MapListBox.Items.Count);
        if (action == MapNavigationAction.FocusSearch)
        {
            if (!SearchBox.Focus()) return false;
            SearchBox.SelectAll();
            return true;
        }
        if (action == MapNavigationAction.OpenSoleResult &&
            MapListBox.Items[0] is ListBoxItem item && item.Tag is CalibrationMap map)
        {
            ShowLocalEditorTab(map);
            return true;
        }
        return false;
    }

    private void Window_PreviewKeyDown(object sender, KeyEventArgs e)
    {
        if (e.Handled) return;
        if (TryMapNavigationShortcut(e)) { e.Handled = true; return; }
        if (e.Key == Key.F2 && Keyboard.Modifiers == ModifierKeys.None &&
            CalTableScroll?.IsKeyboardFocused == true && _hasVisibleMap && !_readOnlyMode)
        {
            e.Handled = BeginLocalValueEntry(_activeMap.Values[_actR, _actC]);
            return;
        }
        if (CalTableScroll == null || !CalTableScroll.IsKeyboardFocusWithin ||
            CalTableGrid.Children.Count == 0 || ViewTune.Visibility != Visibility.Visible) return;
        if ((Keyboard.Modifiers & (ModifierKeys.Alt | ModifierKeys.Windows)) != ModifierKeys.None) return;
        if (e.Key is Key.Home or Key.End)
        {
            // Do not hijack keyboard commands from an inner scrollbar or any
            // other workspace. Focus goes directly to CalTableScroll on selection.
            if (!CalTableScroll.IsKeyboardFocused || !_hasVisibleMap) return;
            var current = new LocalMapSelection(_actR, _actC, _selR0, _selC0, _selR1, _selC1);
            var next = current.MoveToEdge(_activeMap.Rows, _activeMap.Cols, e.Key == Key.End,
                Keyboard.Modifiers.HasFlag(ModifierKeys.Control), Keyboard.Modifiers.HasFlag(ModifierKeys.Shift));
            e.Handled = true;
            if (e.IsRepeat && next == current) return;
            (_actR, _actC, _selR0, _selC0, _selR1, _selC1) = next;
            RenderTable(revealActiveCell: true);
            return;
        }
        if (Keyboard.Modifiers == ModifierKeys.Control)
        {
            if (e.Key == Key.Z) { Undo_Click(sender, e); e.Handled = true; }
            if (e.Key == Key.Y) { Redo_Click(sender, e); e.Handled = true; }
            return;
        }
        if (Keyboard.Modifiers != ModifierKeys.None && Keyboard.Modifiers != ModifierKeys.Shift) return;
        bool moved = false;
        if (e.Key == Key.Up) { _actR = Math.Max(0, _actR - 1); moved = true; }
        else if (e.Key == Key.Down) { _actR = Math.Min(_activeMap.Rows - 1, _actR + 1); moved = true; }
        else if (e.Key == Key.Left) { _actC = Math.Max(0, _actC - 1); moved = true; }
        else if (e.Key == Key.Right) { _actC = Math.Min(_activeMap.Cols - 1, _actC + 1); moved = true; }
        if (moved)
        {
            e.Handled = true;
            if (Keyboard.Modifiers.HasFlag(ModifierKeys.Shift)) { _selR1 = _actR; _selC1 = _actC; }
            else { _selR0 = _actR; _selC0 = _actC; _selR1 = _actR; _selC1 = _actC; }
            RenderTable(revealActiveCell: true);
            return;
        }
        if (e.Key is Key.OemPlus or Key.Add) { Plus_Click(sender, e); e.Handled = true; }
        else if (e.Key is Key.OemMinus or Key.Subtract) { Minus_Click(sender, e); e.Handled = true; }
        else if (Keyboard.Modifiers != ModifierKeys.None) return;
        else if (e.Key == Key.H) { InterpH_Click(sender, e); e.Handled = true; }
        else if (e.Key == Key.V) { InterpV_Click(sender, e); e.Handled = true; }
        else if (e.Key == Key.S) { Smooth_Click(sender, e); e.Handled = true; }
    }


    private void IgnBtn_Click(object sender, RoutedEventArgs e) => ToggleModelIgnition();

    private void ToggleModelIgnition()
    {
        if (!IsModelSource) return;
        _plant.Ignition = !_plant.Ignition;
        IgnBtn.Content = _plant.Ignition ? "Зажигание: ВКЛ" : "Зажигание: ВЫКЛ";
        RefreshLocalMapTrackingAvailability();
        RefreshEngineWindow();
    }

    private void ShowModelMapWorkspace_Click(object sender, RoutedEventArgs e)
    {
        if (_inlineModelMap is null)
        {
            _inlineModelMap = new ModelMapTrackingPanel();
            _inlineModelMap.BindOwner(_demoMapsForSim[0]);
            ModelMapInlineHost.Child = _inlineModelMap;
        }
        _showInlineModelMap = true;
        // Use the existing tab route, preserving workspace navigation and preferences.
        TabTuneBtn.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        RefreshLocalMapTrackingAvailability();
        ModelMapBackBtn.Focus();
    }

    private void ShowLocalProjectWorkspace_Click(object sender, RoutedEventArgs e)
    {
        _showInlineModelMap = false;
        // A hidden read-only presentation is discarded. Re-entry waits for a new
        // accepted frame; the existing editor map, selection, history and XDF stay intact.
        _inlineModelMap?.PresentUnavailable("просмотр закрыт");
        ModelMapInlineHost.Child = null;
        _inlineModelMap = null;
        TabTuneBtn.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        OpenModelMapTrackingBtn.Focus();
    }

    private void OpenModelMapTracking_Click(object sender, RoutedEventArgs e)
    {
        if (_modelMapTrackingWindow is { } existing)
        {
            if (existing.WindowState == WindowState.Minimized) existing.WindowState = WindowState.Normal;
            existing.Activate();
            RefreshLocalMapTrackingAvailability();
            return;
        }
        var window = new ModelMapTrackingWindow { Owner = this };
        window.BindOwner(_demoMapsForSim[0]);
        _modelMapTrackingWindow = window;
        window.Closed += (_, _) =>
        {
            if (ReferenceEquals(_modelMapTrackingWindow, window)) _modelMapTrackingWindow = null;
        };
        RefreshLocalMapTrackingAvailability();
        window.Show();
    }

    private void OpenModelPower_Click(object sender, RoutedEventArgs e)
    {
        if (_modelPowerWindow is { } existing)
        {
            if (existing.WindowState == WindowState.Minimized) existing.WindowState = WindowState.Normal;
            existing.Activate();
            RefreshModelPowerWindow();
            return;
        }
        // One read-only presentation window; no sampling timer, source or model is created.
        var window = new ModelPowerWindow(_modelPowerHistory, CanStartModelPowerCapture) { Owner = this };
        _modelPowerWindow = window;
        window.Closed += (_, _) =>
        {
            if (!ReferenceEquals(_modelPowerWindow, window)) return;
            _modelPowerWindow = null;
            _modelPowerHistory.Reset();
        };
        RefreshModelPowerWindow();
        window.Show();
    }

    private bool ModelPowerReceiptCurrent => IsModelSource && _running && _hasModelFrame &&
        SourceStatusChips.IsRecentLocalReceipt(_lastLocalReceiptMs, Environment.TickCount64);

    private bool CanStartModelPowerCapture() => ModelPowerReceiptCurrent && _modelPowerHistory.Latest.HasValue;

    // Called only after acceptance of the current model step, with the same owner's
    // resulting net moment and the accepted frame's RPM/time. Never replays _lastFrame.
    private void PresentAcceptedModelPower(TelemetryFrame frame)
    {
        if (_modelPowerWindow is null) return;
        _modelPowerHistory.TryObserve(_localModelRunId, ModelPowerReceiptCurrent,
            frame.ModelTimeSeconds, frame.Rpm, _plant.NetShaftTorqueNm);
    }

    private void RefreshModelPowerWindow()
    {
        if (_modelPowerWindow is not { } panel) return;
        bool available = ModelPowerReceiptCurrent && _modelPowerHistory.Latest.HasValue;
        if (!available) _modelPowerHistory.Suspend();
        string reason = !IsModelSource ? "выбран не локальный источник" :
            !_running ? "модель на паузе" : "нет принятого свежего локального кадра";
        panel.Present(available, reason);
    }

    private void OpenEngineWindow_Click(object sender, RoutedEventArgs e)
    {
        if (_engineWindow is { } existing)
        {
            if (existing.WindowState == WindowState.Minimized) existing.WindowState = WindowState.Normal;
            existing.Activate();
            RefreshEngineWindow();
            RefreshNamedDiagnostics();
            return;
        }
        var panel = new EngineWindow(new EnginePanelActions(
            ToggleModelIgnition,
            SetEngineWindowStarter,
            ResetModelColdStart,
            pedal => { if (IsModelSource) PedalSlider.Value = pedal; },
            brake => { if (IsModelSource) LoadSlider.Value = brake; },
            temp => { if (IsModelSource) { _pendingModelCoolantC = temp; RefreshEngineWindow(); } },
            temp => { if (IsModelSource) { _pendingModelAmbientC = temp; RefreshEngineWindow(); } },
            ToggleModelAdvance), EngineWindow.DefaultTrendPreferencesPath)
        {
            Owner = this
        };
        _engineWindow = panel;
        panel.Closed += (_, _) =>
        {
            if (ReferenceEquals(_engineWindow, panel)) _engineWindow = null;
        };
        RefreshEngineWindow();
        RefreshNamedDiagnostics();
        panel.Show();
    }

    private void SetEngineWindowStarter(bool held)
    {
        if (held && (!IsModelSource || !_running)) return;
        _plant.Starter = held;
        RefreshEngineWindow();
    }

    private void AppendEngineTrend(TelemetryFrame frame)
    {
        // Called only after the existing current-sample/order gate has accepted
        // Sample(). The optional thermal fields reflect that completed step.
        if (frame.SourceTag != "MODEL" || frame.ModelTimeSeconds is not double time ||
            !double.IsFinite(time) || time < 0 ||
            (_engineTrendHistory.Count > 0 && time <= _engineTrendHistory[^1].ModelTimeSeconds))
        {
            _engineTrendHistory.Clear();
            return;
        }
        static double? Present(double n) => double.IsFinite(n) ? n : null;
        bool sameClock = _plant.ModelTimeSeconds == time;
        double thermostat = _plant.ThermostatOpenPct;
        var point = new EngineTrendPoint(time, frame.Rpm, frame.EctC)
        {
            AppliedTpsPct = double.IsFinite(frame.TpsPct) && frame.TpsPct >= 0 && frame.TpsPct <= 100 ? frame.TpsPct : null,
            MetalC = sameClock ? Present(_plant.ModelMetalC) : null,
            RadiatorC = sameClock ? Present(_plant.ModelRadiatorC) : null,
            ThermostatOpenPct = sameClock && double.IsFinite(thermostat) && thermostat >= 0 && thermostat <= 100
                ? thermostat : null,
            Manifold = sameClock ? new EngineManifoldObservation(_plant.ModelManifold.PressurePa,
                _plant.ModelManifold.TemperatureK, _plant.ModelManifold.FreshInKgPerS,
                _plant.ModelManifold.CylinderKgPerS, _plant.ModelManifold.VentKgPerS,
                _plant.ModelManifold.MassKg) : null
        };
        _engineTrendHistory.Add(point);
        if (_engineTrendHistory.Count > EngineTrendControl.MaxHistoryPoints) _engineTrendHistory.RemoveAt(0);
    }

    private void RefreshEngineWindow()
    {
        RefreshModelPowerWindow();
        if (_engineWindow is not { } panel) return;
        bool model = IsModelSource;
        bool fresh = model && _hasModelFrame;
        panel.ApplySnapshot(new EnginePanelSnapshot(
            model, model && _running, model && _plant.Ignition,
            model && _plant.Starter, fresh && _plant.Running,
            model ? _plant.PedalPct : null, model ? _plant.BrakeNm : null,
            model ? _plant.AmbientC : null,
            model ? _pendingModelCoolantC : null, model ? _pendingModelAmbientC : null,
            fresh ? _lastFrame : null,
            fresh ? _plant.IacvPct : null, fresh ? _plant.TorqueNm : null,
            fresh ? _plant.FanOn : null)
        {
            SelectedSourceMode = (SourceCombo?.SelectedItem as ComboBoxItem)?.Tag as string,
            Observation = fresh ? new EngineCockpitObservation(
                _plant.ModelTimeSeconds,
                _plant.MotionState switch
                {
                    ModelMotionState.Stopped => EngineCockpitPhase.Stopped,
                    ModelMotionState.Cranking => EngineCockpitPhase.Cranking,
                    ModelMotionState.Running => EngineCockpitPhase.Running,
                    ModelMotionState.Coasting => EngineCockpitPhase.Coasting,
                    _ => EngineCockpitPhase.Unknown
                },
                _plant.IdleTargetRpm, _plant.IdleControlActive, _plant.IacvLimited,
                _plant.CombustionTorqueNm, _plant.StarterTorqueNm, _plant.FrictionTorqueNm,
                _plant.BrakeTorqueNm, _plant.ConstraintTorqueNm, _plant.NetShaftTorqueNm,
                _plant.ThermostatOpenPct)
            {
                Manifold = new EngineManifoldObservation(_plant.ModelManifold.PressurePa,
                    _plant.ModelManifold.TemperatureK, _plant.ModelManifold.FreshInKgPerS,
                    _plant.ModelManifold.CylinderKgPerS, _plant.ModelManifold.VentKgPerS,
                    _plant.ModelManifold.MassKg)
            } : null
        },
            model ? _engineTrendHistory.ToArray() : Array.Empty<EngineTrendPoint>());
    }

    // Model-only momentary control: a lost pointer or inactive window must release it.
    private bool _starterReleaseHooksBound;
    private bool _starterKeyHeld;

    private void BindStarterReleaseHooks()
    {
        if (_starterReleaseHooksBound) return;
        _starterReleaseHooksBound = true;
        StarterBtn.LostMouseCapture += (_, _) =>
        {
            if (!StarterBtn.IsMouseCaptured) StopStarterHold();
        };
        StarterBtn.LostKeyboardFocus += (_, _) => { if (_starterKeyHeld) StopStarterHold(); };
        StarterBtn.IsEnabledChanged += (_, _) =>
        {
            if (!StarterBtn.IsEnabled) StopStarterHold();
        };
        StarterBtn.IsVisibleChanged += (_, _) =>
        {
            if (!StarterBtn.IsVisible) StopStarterHold();
        };
        StarterBtn.Unloaded += (_, _) => StopStarterHold();
        Deactivated += (_, _) => StopStarterHold();
        Closed += (_, _) => StopStarterHold();
    }

    private void StopStarterHold()
    {
        _starterKeyHeld = false;
        _plant.Starter = false;
        if (StarterBtn.IsMouseCaptured) StarterBtn.ReleaseMouseCapture();
        RefreshEngineWindow();
    }

    private void Starter_KeyDown(object sender, KeyEventArgs e)
    {
        if (e.Key != Key.Space) return;
        e.Handled = true;
        BindStarterReleaseHooks();
        if (e.IsRepeat || !IsModelSource || !_running || !IsActive || !StarterBtn.IsEnabled || !StarterBtn.IsVisible ||
            !StarterBtn.IsKeyboardFocusWithin || _plant.Starter) return;
        _starterKeyHeld = true;
        _plant.Starter = true;
        RefreshEngineWindow();
    }

    private void Starter_KeyUp(object sender, KeyEventArgs e)
    {
        if (e.Key != Key.Space) return;
        e.Handled = true;
        if (_starterKeyHeld) StopStarterHold();
    }

    private void Starter_Down(object sender, MouseButtonEventArgs e)
    {
        e.Handled = true;
        BindStarterReleaseHooks();
        if (_starterKeyHeld) StopStarterHold();
        _plant.Starter = IsModelSource && _running && StarterBtn.IsEnabled && StarterBtn.IsVisible
            && IsActive && e.LeftButton == MouseButtonState.Pressed
            && StarterBtn.CaptureMouse() && StarterBtn.IsMouseCaptured;
        if (!_plant.Starter) StopStarterHold();
        else RefreshEngineWindow();
    }

    private void Starter_Up(object sender, MouseButtonEventArgs e)
    {
        e.Handled = true;
        StopStarterHold();
    }

    private void ColdStart_Click(object sender, RoutedEventArgs e) => ResetModelColdStart();

    private void ResetModelColdStart()
    {
        if (!IsModelSource) return;
        StopStarterHold();
        _plant.SetColdStart(_pendingModelCoolantC, _pendingModelAmbientC);
        // A reset starts a distinct MODEL history. Preserve a completed recording
        // and imported comparison B; never append new-run frames to an old recording.
        EndLocalLogHistory();
        _showRecordedSession=false;
        RecLogBtn.Content="● Начать запись MODEL";
        RefreshLogPresentation("Начата новая локальная история MODEL; импорт и предыдущая запись сохранены");
        _hasModelFrame = false;
        foreach (var gauge in _gaugeValues) gauge.Text = "—";
        PlantStateText.Text = _running ? "UNAVAILABLE · ожидание кадра PLANT_ONLY" : "UNAVAILABLE · модель на паузе, нет кадра";
        RefreshGaugeEvidence();
        PedalSlider.Value = 0;
        LoadSlider.Value = 0;
        IgnBtn.Content = "Зажигание: ВКЛ";
        RefreshSurfaceTrace();
        RefreshLogView(resetCursor: true);
        RefreshEngineWindow();
    }

    private void PedalSlider_ValueChanged(object sender, RoutedPropertyChangedEventArgs<double> e)
    {
        if (PedalText == null) return;
        _plant.PedalPct = e.NewValue;
        PedalText.Text = $"{e.NewValue:0}%";
        if (IsVirtualSource && _worker34.IsRunning) _ = _worker34.SetPedalAsync(e.NewValue);
        RefreshEngineWindow();
    }

    private void LoadSlider_ValueChanged(object sender, RoutedPropertyChangedEventArgs<double> e)
    {
        if (LoadText == null) return;
        _plant.BrakeNm = e.NewValue;
        LoadText.Text = $"{e.NewValue:0} Н·м";
        if (IsVirtualSource && _worker34.IsRunning) _ = _worker34.SetLoadAsync(e.NewValue);
        RefreshEngineWindow();
    }


    private void RecLog_Click(object sender, RoutedEventArgs e)
    {
        if (!IsModelSource) return;
        if (!_logger.IsRecording)
        {
            if (_logger.Count>0 && MessageBox.Show("Предыдущая запись MODEL будет заменена. Если она нужна, сначала сохрани её. Начать новую запись?","Новая запись",MessageBoxButton.YesNo,MessageBoxImage.Warning,MessageBoxResult.No)!=MessageBoxResult.Yes) return;
            if (!_logger.Start(replaceExisting:true,modelRunId:_localModelRunId))return;
            _importedA=null;
            _showRecordedSession = true;
            RecLogBtn.Content="■ Остановить запись MODEL";
        }
        else
        {
            _logger.Stop();
            RecLogBtn.Content = "● Начать запись MODEL";
        }
        RefreshLogPresentation();
        RefreshLogView(resetCursor:true);
    }

    private void LogViewMode_Click(object sender, RoutedEventArgs e)
    {
        bool hadImport=_importedA is not null;
        _importedA=null;
        if(!hadImport)_showRecordedSession=!_showRecordedSession;
        RefreshLogPresentation();
        RefreshLogView(resetCursor:true);
    }

    private void SaveCsv_Click(object sender, RoutedEventArgs e)
    {
        var frames=DisplayedLog;
        if(frames.Count==0){MessageBox.Show("В A нет кадров.","Пустой лог");return;}
        var dlg = new SaveFileDialog { FileName = "motronic_log_A.csv", Filter = "CSV (*.csv)|*.csv" };
        if (dlg.ShowDialog() != true) return;
        try
        {
            SessionLogger.SaveCsv(dlg.FileName,frames);
            LogRecText.Text = $"A · CSV сохранён: {frames.Count} кадров";
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or FormatException or ArgumentException)
        {
            LogRecText.Text = "CSV не сохранён.";
            MessageBox.Show(ex.Message, "Ошибка сохранения CSV", MessageBoxButton.OK, MessageBoxImage.Error);
        }
    }

    private void SaveMsl_Click(object sender, RoutedEventArgs e)
    {
        var frames=DisplayedLog;
        if(frames.Count==0){MessageBox.Show("В A нет кадров.","Пустой лог");return;}
        var dlg = new SaveFileDialog { FileName = "motronic_log_A.msl", Filter = "MegaLogViewer MSL (*.msl)|*.msl" };
        if (dlg.ShowDialog() != true) return;
        try
        {
            SessionLogger.SaveMsl(dlg.FileName,frames);
            LogRecText.Text = $"A · MSL сохранён: {frames.Count} кадров";
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or FormatException or ArgumentException)
        {
            LogRecText.Text = "MSL не сохранён.";
            MessageBox.Show(ex.Message, "Ошибка сохранения MSL", MessageBoxButton.OK, MessageBoxImage.Error);
        }
    }

    private bool CanOpenArchive()
    {
        if(!_logger.IsRecording)return true;
        MessageBox.Show("Сначала останови запись MODEL. Импорт не заменяет текущую запись.","Запись активна");return false;
    }
    private void OpenLogA()
    {
        if(!CanOpenArchive())return;
        var dlg=new OpenFileDialog{Filter="Logs (*.csv;*.msl)|*.csv;*.msl"};if(dlg.ShowDialog()!=true)return;
        try{var candidate=SessionLogger.LoadCsvOrMsl(dlg.FileName);_importedA=candidate;RefreshLogView(resetCursor:true);RefreshLogPresentation("Запись MODEL не изменена");}
        catch(Exception ex)when(ex is IOException or UnauthorizedAccessException or FormatException){MessageBox.Show(ex.Message,"A не загружен; прежние данные сохранены",MessageBoxButton.OK,MessageBoxImage.Warning);}
    }
    private void ClearImportedA()
    {
        _importedA=null;_showRecordedSession=_logger.Count>0||_logger.IsRecording;
        RefreshLogView(resetCursor:true);
        RefreshLogPresentation();
    }
    private void OpenLogPair()
    {
        if(!CanOpenArchive())return;
        var dlg=new OpenFileDialog{Filter="Motronic A/B JSON (*.json)|*.json"};if(dlg.ShowDialog()!=true)return;
        try{var pair=SessionLogger.LoadPairWithView(dlg.FileName);_importedA=pair.A;_logB=pair.B;RefreshLogView(resetCursor:true);LogViewer.RestorePairView(pair.View);RefreshLogPresentation("Локальный импорт A/B; текущий источник не изменён");}
        catch(Exception ex)when(ex is IOException or UnauthorizedAccessException or FormatException){MessageBox.Show(ex.Message,"A/B не загружен; прежние данные сохранены",MessageBoxButton.OK,MessageBoxImage.Warning);}
    }
    private void SaveLogPair()
    {
        if(DisplayedLog.Count==0&&_logB.Count==0){MessageBox.Show("В A/B нет кадров.","Пустой лог");return;}
        var dlg=new SaveFileDialog{FileName="motronic_log_AB.json",Filter="Motronic A/B JSON (*.json)|*.json"};if(dlg.ShowDialog()!=true)return;
        try{RefreshLogView();SessionLogger.SavePair(dlg.FileName,DisplayedLog,_logB,LogViewer.CapturePairView());LogRecText.Text=$"A/B сохранён: {DisplayedLog.Count}/{_logB.Count} кадров и состояние анализа";}
        catch(Exception ex)when(ex is IOException or UnauthorizedAccessException or FormatException or System.Text.Json.JsonException or ArgumentException){MessageBox.Show(ex.Message,"A/B не сохранён",MessageBoxButton.OK,MessageBoxImage.Warning);}
    }

    private void OpenLogB_Click(object sender, RoutedEventArgs e)
    {
        var dlg = new OpenFileDialog { Filter = "Logs (*.csv;*.msl)|*.csv;*.msl|All files (*.*)|*.*" };
        if (dlg.ShowDialog() != true) return;
        try
        {
            var candidate = SessionLogger.LoadCsvOrMsl(dlg.FileName);
            if (candidate.Count == 0)
            {
                LogRecText.Text = "Лог B не загружен: нет корректных кадров.";
                return;
            }
            _logB = candidate;
            RefreshLogView(resetCursor: true);
            RefreshLogPresentation("B — пунктир, отдельно от MODEL");
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or FormatException)
        {
            LogRecText.Text = "Лог B не загружен.";
            MessageBox.Show(ex.Message, "Ошибка чтения лога", MessageBoxButton.OK, MessageBoxImage.Error);
        }
    }

    private void ClearLogB_Click(object sender, RoutedEventArgs e)
    {
        _logB.Clear();
        LogViewer.ClearCompare();
        RefreshLogView(resetCursor: true);
        RefreshLogPresentation("Импорт B очищен");
    }


    private void RefreshComPorts()
    {
        var ports = Kw71ReadOnlySource.ListWindowsComPorts();
        KlinePortCombo.Items.Clear();
        AemPortCombo.Items.Clear();
        if (ports.Length == 0)
        {
            KlinePortCombo.Items.Add("Нет COM-портов");
            AemPortCombo.Items.Add("Нет COM-портов");
        }
        else
        {
            foreach (var p in ports)
            {
                KlinePortCombo.Items.Add(p);
                AemPortCombo.Items.Add(p);
            }
        }
        KlinePortCombo.SelectedIndex = 0;
        AemPortCombo.SelectedIndex = 0;
    }

    private void RefreshPorts_Click(object sender, RoutedEventArgs e) => RefreshComPorts();

    private void ConnectKw71Worker_Click(object sender, RoutedEventArgs e)
    {
        var dlg = new OpenFileDialog { Title = "Выбери worker_12mhz_kw71_uart(.exe)", Filter = "Executable (*.*)|*.*" };
        if (dlg.ShowDialog() != true) return;
        string dir = Path.GetDirectoryName(dlg.FileName) ?? "";
        string rom = _loadedBinPath ?? Path.Combine(dir, "7951.bin");
        string mask = Path.Combine(dir, "mask.bin");
        var snap = _kw71.ConnectWorker(dlg.FileName, rom, mask);
        Kw71IdText.Text = _kw71.IdSummary + "\nKeepalive: 900 мс (активен при IsConnected)";
        RenderDtc();
    }

    private readonly MotronicStudio.Wpf.Services.Worker12All34JobsBridge _worker34 = new();
    private readonly MotronicStudio.Wpf.Services.BootwinZeroCalClient _bootwin = new();
    private readonly MotronicStudio.Wpf.Services.AemWidebandClient _aem = new();
    private readonly MotronicStudio.Wpf.Services.DisFaultJournal _faultJournal = new();
    private bool _aemWired;
    private CancellationTokenSource? _virtualLoopCts;
    private MotronicStudio.Wpf.Services.Worker12All34JobsBridge.Virtual7951Frame? _lastVirtualFrame;
    private bool _hasVirtualFrame;

    private bool IsVirtualSource => (SourceCombo?.SelectedItem as ComboBoxItem)?.Tag as string == "VIRTUAL";

    private sealed record LiveJobGridRow(string Name, string Status, string Detail, string Label);

    private static readonly string Worker34PathCacheFile = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
        "MotronicStudio",
        "worker12_path.txt");

    private static string? TryLoadCachedWorker34Path()
    {
        try
        {
            if (!File.Exists(Worker34PathCacheFile)) return null;
            string saved = File.ReadAllText(Worker34PathCacheFile).Trim();
            return (!string.IsNullOrEmpty(saved) && File.Exists(saved)) ? saved : null;
        }
        catch { return null; }
    }

    private static void SaveCachedWorker34Path(string exePath)
    {
        try
        {
            string? cacheDir = Path.GetDirectoryName(Worker34PathCacheFile);
            if (!string.IsNullOrEmpty(cacheDir)) Directory.CreateDirectory(cacheDir);
            File.WriteAllText(Worker34PathCacheFile, exePath);
        }
        catch { }
    }

    private bool EnsureWorker34Started()
    {
        if (_worker34.IsRunning) return true;
        string? exePath = TryLoadCachedWorker34Path();
        if (exePath is null)
        {
            var dlg = new OpenFileDialog { Title = "Выбери worker_12mhz_coupled_m50(.exe)", Filter = "Executable (*.*)|*.*" };
            if (dlg.ShowDialog() != true) return false;
            exePath = dlg.FileName;
            SaveCachedWorker34Path(exePath);
        }
        string dir = Path.GetDirectoryName(exePath) ?? "";
        string rom = (_loadedBinPath is not null && File.Exists(_loadedBinPath)) ? _loadedBinPath : Path.Combine(dir, "7951.bin");
        string mask = Path.Combine(dir, "mask.bin");
        _worker34.Start(exePath, rom, mask);
        if (IsVirtualSource) StartVirtualLoop();
        return true;
    }

    private void StartVirtualLoop()
    {
        StopVirtualLoop();
        if (!_worker34.IsRunning) return;
        var cts = new CancellationTokenSource();
        _virtualLoopCts = cts;
        _ = RunVirtualLoopAsync(cts.Token);
    }

    private void StopVirtualLoop()
    {
        var cts = _virtualLoopCts;
        _virtualLoopCts = null;
        if (cts is not null)
        {
            try { cts.Cancel(); } catch { }
            cts.Dispose();
        }
        _hasVirtualFrame = false;
        _lastVirtualFrame = null;
    }

    private async Task RunVirtualLoopAsync(CancellationToken ct)
    {
        try
        {
            while (!ct.IsCancellationRequested && _worker34.IsRunning)
            {
                var vf = await _worker34.RunSlotsFrameAsync(5, ct).ConfigureAwait(false);
                if (vf is not null)
                    _ = Dispatcher.BeginInvoke(() => ApplyVirtual7951Frame(vf));
                await Task.Delay(90, ct).ConfigureAwait(false);
            }
        }
        catch (OperationCanceledException) { }
        catch (Exception ex)
        {
            _ = Dispatcher.BeginInvoke(() =>
            {
                _hasVirtualFrame = false;
                PlantStateText.Text = $"UNAVAILABLE · VIRTUAL_7951_12MHZ остановлен: {ex.Message}";
            });
        }
    }

    private void ApplyVirtual7951Frame(MotronicStudio.Wpf.Services.Worker12All34JobsBridge.Virtual7951Frame vf)
    {
        if (!IsVirtualSource || _virtualLoopCts is null) return;
        _lastVirtualFrame = vf;
        _hasVirtualFrame = true;

        // 1. Derive approximate cycle load (ms) only while engine is turning; keep IGN/Target honestly unavailable if not emitted by FRAME.
        double loadMs = vf.Rpm > 50 && double.IsFinite(vf.AirGs)
            ? Math.Clamp((vf.AirGs / Math.Max(vf.Rpm, 1.0)) * 420.0, 0.5, 12.0)
            : 0.0;
        int tr = 0, tc = 0;
        if (_demoMapsForSim.Count > 0)
        {
            tr = NearestAxisIndex(_demoMapsForSim[0].YAxis, loadMs);
            tc = NearestAxisIndex(_demoMapsForSim[0].XAxis, vf.Rpm);
        }
        double ignVal = (vf.Rpm > 50 && double.IsFinite(vf.IgnDeg)) ? vf.IgnDeg : double.NaN;
        var tf = new TelemetryFrame(
            vf.Rpm, loadMs, ignVal, vf.Afr, double.NaN, vf.EctC, vf.TpsPct, vf.Vbatt,
            tr, tc, "VIRTUAL_7951_12MHZ", DateTime.UtcNow)
        {
            ModelTimeSeconds = vf.Cycles / 12_000_000.0,
            ModelCombustionValuesValid = vf.Rpm > 50
        };
        _lastFrame = tf;

        // 2. Feed GaugeStrip directly from the single shared frame.
        if (_gaugeValues.Length >= 9)
        {
            _gaugeValues[0].Text = $"{vf.Rpm:0}";
            _gaugeValues[1].Text = vf.Rpm > 50 ? $"{loadMs:F2} мс" : "—";
            _gaugeValues[2].Text = double.IsFinite(ignVal) ? $"{ignVal:F1}°" : "—";
            _gaugeValues[3].Text = (_aem.IsOpen && _aem.LastAfr is double aemAfr) ? $"{aemAfr:F2}" : (double.IsFinite(vf.Afr) ? $"{vf.Afr:F2}" : "—");
            _gaugeValues[4].Text = "—";
            _gaugeValues[5].Text = "—";
            _gaugeValues[6].Text = double.IsFinite(vf.EctC) ? $"{vf.EctC:0}°C" : "—";
            _gaugeValues[7].Text = double.IsFinite(vf.TpsPct) ? $"{vf.TpsPct:0}%" : "—";
            _gaugeValues[8].Text = double.IsFinite(vf.Vbatt) ? $"{vf.Vbatt:F1} В" : "—";
        }
        PlantStateText.Text = $"VIRTUAL_7951_12MHZ · idx={vf.SlotIndex} · {vf.Rpm:0} об/мин · {vf.AirGs:F2} г/с · {vf.TorqueNm:F1} Н·м · 0x6040={vf.EcuCmd}/c{vf.EcuCyl}/{vf.EcuWordLe} · resets={vf.Resets}";
        if (_hasVisibleMap && vf.Rpm > 50 && Surface3D is not null && _activeMap is not null)
            Surface3D.UpdateState(_activeMap, _actR, _actC, tr, tc, "VIRTUAL_7951_12MHZ");

        // 3. Feed ViewLog (rolling buffer) from the exact same frame.
        _log.Add(tf);
        if (_log.Count > 240) _log.RemoveAt(0);
        if (ViewLog.Visibility == Visibility.Visible) RefreshLogView();

        // 4. Feed EngineWindow from the exact same frame.
        if (_engineWindow is { } panel)
        {
            panel.ApplySnapshot(new EnginePanelSnapshot(
                true, true, true, false, vf.Rpm > 50,
                vf.TpsPct, null, null, null, null,
                tf, null, vf.TorqueNm, null)
            {
                SelectedSourceMode = "VIRTUAL"
            }, _engineTrendHistory.ToArray());
        }

        // 5. Feed NamedDiagnosticRows from the exact same frame.
        var rows = new List<NamedDiagnosticRow>
        {
            new("STATUS_MOTORDREHZAHL", "Обороты двигателя", $"{vf.Rpm:0} об/мин", vf.RawLine, true),
            new("STATUS_DKP_VOLT", "Дроссель (TPS)", $"{vf.TpsPct:F1} %", "VIRTUAL_7951_12MHZ", true),
            new("STATUS_LMM_AIR", "Расход воздуха (ДМРВ)", $"{vf.AirGs:F2} г/с", "VIRTUAL_7951_12MHZ", true),
            new("STATUS_FUEL_RATE", "Подача топлива", $"{vf.FuelGs:F3} г/с", "VIRTUAL_7951_12MHZ", true),
            new("STATUS_L_SONDE", "Смесь (AFR)", double.IsFinite(vf.Afr) ? $"{vf.Afr:F2}" : "—", "VIRTUAL_7951_12MHZ", double.IsFinite(vf.Afr)),
            new("STATUS_TORQUE", "Крутящий момент", $"{vf.TorqueNm:F1} Н·м", "VIRTUAL_7951_12MHZ", true),
            new("STATUS_MOTORTEMPERATUR", "Температура ОЖ", $"{vf.EctC:F1} °C", "VIRTUAL_7951_12MHZ", true),
            new("STATUS_UBATT", "Напряжение бортсети", $"{vf.Vbatt:F2} В", "VIRTUAL_7951_12MHZ", true),
            new("ECU_0X6040_5B", "0x6040 (5 Б · ram44d8)", $"{vf.EcuCmd} · cyl {vf.EcuCyl} · {vf.EcuWordLe}", "VM59_Frame_Audit_09 (live)", true),
            new("ECU_STREAM", "Кадры / поток UART", $"{vf.EcuFrames} / {vf.EcuStream}", $"fuel_word={vf.EcuFuelWord} resets={vf.Resets} wd={vf.WdResets}", true)
        };
        NamedDiagnosticStatusText.Text = $"LIVE · VIRTUAL_7951_12MHZ · idx={vf.SlotIndex} · resets={vf.Resets} · wd_resets={vf.WdResets}";
        NamedDiagnosticRows.ItemsSource = rows;
    }

    private static int NearestAxisIndex(double[] axis, double value)
    {
        if (axis.Length == 0 || !double.IsFinite(value)) return 0;
        int best = 0;
        double bestDist = Math.Abs(axis[0] - value);
        for (int i = 1; i < axis.Length; i++)
        {
            double d = Math.Abs(axis[i] - value);
            if (d < bestDist) { bestDist = d; best = i; }
        }
        return best;
    }

    private async void RunAll34Jobs_Click(object sender, RoutedEventArgs e)
    {
        try
        {
            if (!EnsureWorker34Started()) return;
            JobStatusHeader.Text = "RUNNING · опрос 34 функций DME31 по чистому UART KW71...";
            var results = await _worker34.RunAll34JobsAsync();
            var rows = new List<LiveJobGridRow>(results.Count);
            foreach (var r in results)
                rows.Add(new LiveJobGridRow($"{r.Id} {r.Name}", r.Status, r.RawLine, "DME31 UART 12 MHz"));
            JobStatusGrid.ItemsSource = rows;
            JobStatusHeader.Text = $"LIVE · получено {results.Count}/34 ответов от worker_12mhz_coupled_m50";
            Kw71IdText.Text = string.Join("\n", results.Select(r => $"{r.Id} {r.Name}: {r.Status}"));
            if (IsVirtualSource && _virtualLoopCts is null) StartVirtualLoop();
        }
        catch (Exception ex)
        {
            JobStatusHeader.Text = $"UNAVAILABLE · {ex.Message}";
        }
    }

    private async void StopVirtualEngine_Click(object sender, RoutedEventArgs e)
    {
        try
        {
            if (!EnsureWorker34Started()) return;
            var reply = await _worker34.StopEngineAsync();
            var reopen = await _worker34.SendCommandAsync("KW71_OPEN");
            Kw71IdText.Text = $"{reply}\n{reopen}\nГотово к тесту STEUERN_* (09–17) и UPROG_AUS (29) при rpm=0.";
        }
        catch (Exception ex)
        {
            Kw71IdText.Text = "UNAVAILABLE · " + ex.Message;
        }
    }

    private void ExportCurrentLogCsv_Click(object sender, RoutedEventArgs e)
    {
        var frames = DisplayedLog;
        if (frames.Count == 0)
        {
            RefreshLogPresentation("Нет кадров для экспорта CSV.");
            return;
        }
        var dlg = new SaveFileDialog
        {
            Title = "Экспорт лога в CSV (Excel / MegaLogViewer)",
            Filter = "CSV (*.csv)|*.csv",
            FileName = $"motronic_log_{DateTime.Now:yyyyMMdd_HHmmss}.csv"
        };
        if (dlg.ShowDialog() != true) return;
        try
        {
            var sb = new System.Text.StringBuilder();
            sb.AppendLine("timestamp_utc,source,rpm,load_ms,ign_deg,afr,target_afr,ect_c,tps_pct,vbat,trace_row,trace_col");
            static string F(double v) => double.IsFinite(v) ? v.ToString("F3", CultureInfo.InvariantCulture) : "";
            foreach (var f in frames)
            {
                sb.AppendLine(string.Join(",",
                    f.TimestampUtc.ToString("O", CultureInfo.InvariantCulture),
                    f.SourceTag, F(f.Rpm), F(f.LoadMs), F(f.IgnDeg), F(f.Afr),
                    F(f.TargetAfr), F(f.EctC), F(f.TpsPct), F(f.Vbat), f.TraceRow, f.TraceCol));
            }
            File.WriteAllText(dlg.FileName, sb.ToString(), System.Text.Encoding.UTF8);
            RefreshLogPresentation($"CSV сохранён: {frames.Count} кадров → {Path.GetFileName(dlg.FileName)}");
        }
        catch (Exception ex)
        {
            RefreshLogPresentation($"Ошибка экспорта CSV: {ex.Message}");
        }
    }

    private void FreezeFrameSnapshot_Click(object sender, RoutedEventArgs e)
    {
        if (_lastVirtualFrame is { } vf)
        {
            DtcStatusText.Text =
                $"FREEZE VIRTUAL_7951_12MHZ · {DateTime.Now:HH:mm:ss}\n" +
                $"rpm={vf.Rpm:0} · tps={vf.TpsPct:F1}% · air={vf.AirGs:F2} г/с · fuel={vf.FuelGs:F3} г/с\n" +
                $"afr={vf.Afr:F2} · ign={vf.IgnDeg:F1}° · nm={vf.TorqueNm:F1} · ect={vf.EctC:F1}°C · vbat={vf.Vbatt:F2} В\n" +
                $"0x6040={vf.EcuCmd} cyl={vf.EcuCyl} wle={vf.EcuWordLe} · resets={vf.Resets} wd={vf.WdResets}";
            return;
        }
        if (_hasModelFrame)
        {
            DtcStatusText.Text =
                $"FREEZE PLANT_ONLY · {DateTime.Now:HH:mm:ss}\n" +
                $"rpm={_lastFrame.Rpm:0} · load={_lastFrame.LoadMs:F2} мс · ign={_lastFrame.IgnDeg:F1}° · afr={_lastFrame.Afr:F2} · ect={_lastFrame.EctC:0}°C · tps={_lastFrame.TpsPct:0}%";
            return;
        }
        DtcStatusText.Text = "UNAVAILABLE · нет активного кадра для стоп-кадра.";
    }

    private void ToggleAemWideband_Click(object sender, RoutedEventArgs e)
    {
        if (_aem.IsOpen)
        {
            _aem.Close();
            AemToggleBtn.Content = "ШДК AEM";
            Kw71IdText.Text = "AEM 30-0300 отключён.";
            return;
        }
        try
        {
            string? port = AemPortCombo.SelectedItem?.ToString();
            if (string.IsNullOrWhiteSpace(port) || port.Contains("не найден", StringComparison.OrdinalIgnoreCase))
            {
                Kw71IdText.Text = "AEM 30-0300 · выбери отдельный COM-порт.";
                return;
            }
            if (!_aemWired)
            {
                _aemWired = true;
                _aem.SampleReceived += (afr, _ts) => _ = Dispatcher.BeginInvoke(() =>
                {
                    if (_gaugeValues.Length >= 4) _gaugeValues[3].Text = $"{afr:F2}";
                    string atNote = "";
                    if (double.IsFinite(afr) && afr >= 9.0 && afr <= 22.0 && (_hasVirtualFrame || _hasModelFrame))
                    {
                        double rpm = _hasVirtualFrame ? _lastVirtualFrame!.Rpm : _lastFrame.Rpm;
                        if (rpm > 50.0)
                        {
                            int rows = _atHits.GetLength(0);
                            int cols = _atHits.GetLength(1);
                            int tr = Math.Clamp(_lastFrame.TraceRow, 0, rows - 1);
                            int tc = Math.Clamp(_lastFrame.TraceCol, 0, cols - 1);
                            double target = double.IsFinite(_lastFrame.TargetAfr) && _lastFrame.TargetAfr > 8.0
                                ? _lastFrame.TargetAfr
                                : 14.7;
                            _atHits[tr, tc]++;
                            _atErrSum[tr, tc] += (afr - target) / target * 100.0;
                            atNote = $" · AutoTune [{tr},{tc}] n={_atHits[tr, tc]} (цель {target:F1})";
                            RefreshAutoTunePresentation(notice: $"AEM 30-0300 LIVE → [{tr},{tc}] AFR={afr:F2}", refreshRowsImmediately: false);
                        }
                    }
                    Kw71IdText.Text = $"AEM 30-0300 LIVE ({_aem.PortName}): {afr:F2} AFR (λ {afr / 14.7:F3}){atNote}";
                });
            }
            _aem.Open(port, 9600);
            AemToggleBtn.Content = "AEM: ВКЛ";
            Kw71IdText.Text = $"AEM 30-0300 открыт ({port} @ 9600), ожидание AFR...";
            _faultJournal.Add("AEM_30_0300", "OPEN", port);
        }
        catch (Exception ex)
        {
            Kw71IdText.Text = $"AEM 30-0300 UNAVAILABLE · {ex.Message}";
        }
    }

    private async void RunDisShortTest_Click(object sender, RoutedEventArgs e)
    {
        try
        {
            if (!EnsureWorker34Started()) return;
            string[] coreJobs = { "01", "07", "18", "19", "20", "21", "22", "23", "24", "25" };
            JobStatusHeader.Text = "RUNNING · короткий тест DIS (10 ключевых заданий)...";
            var rows = new List<LiveJobGridRow>(coreJobs.Length);
            foreach (var id in coreJobs)
            {
                var r = await _worker34.RunJobAsync(id);
                rows.Add(new LiveJobGridRow($"{r.Id} {r.Name}", r.Status, r.RawLine, "DIS Short Test"));
                _faultJournal.Add($"{r.Id} {r.Name}", r.Status, r.RawLine);
            }
            JobStatusGrid.ItemsSource = rows;
            JobStatusHeader.Text = $"DIS SHORT TEST · выполнено {rows.Count}/10 заданий";
            DtcStatusText.Text = _faultJournal.FormatRecent(6);
        }
        catch (Exception ex)
        {
            DtcStatusText.Text = $"DIS SHORT TEST UNAVAILABLE · {ex.Message}";
        }
    }

    private void ShowDisSymptomPlans_Click(object sender, RoutedEventArgs e)
    {
        Kw71IdText.Text = MotronicStudio.Wpf.Services.DisSymptomPlan.FormatAllPlans();
        _faultJournal.Add("DIS_SYMPTOM_PLAN", "READ", $"{MotronicStudio.Wpf.Services.DisSymptomPlan.Plans.Count} plans");
    }

    private void ShowEcuPassport_Click(object sender, RoutedEventArgs e)
    {
        string mode = (SourceCombo?.SelectedItem as ComboBoxItem)?.Tag as string ?? "UNKNOWN";
        string text = MotronicStudio.Wpf.Services.EcuExplorerSnapshot.BuildPassportText(_maps.Count, _loadedBinPath, mode);
        Kw71IdText.Text = text;
        _faultJournal.Add("ECU_PASSPORT", "READ", $"maps={_maps.Count} mode={mode}");
    }

    private void ExportAutoTuneReport_Click(object sender, RoutedEventArgs e)
    {
        var dlg = new SaveFileDialog
        {
            Title = "Сохранить отчёт AutoTune (HTML)",
            Filter = "HTML (*.html)|*.html",
            FileName = $"autotune_report_{DateTime.Now:yyyyMMdd_HHmmss}.html"
        };
        if (dlg.ShowDialog() != true) return;
        try
        {
            int minHits = int.TryParse(AtMinHitsBox.Text, out var mh) ? Math.Max(1, mh) : 4;
            double gain = double.TryParse(AtGainBox.Text, NumberStyles.Float, CultureInfo.InvariantCulture, out var g) ? g : 35.0;
            string mode = (SourceCombo?.SelectedItem as ComboBoxItem)?.Tag as string ?? "PLANT_ONLY";
            string html = MotronicStudio.Wpf.Services.AutoTuneQualityReport.BuildHtml(_atHits, _atErrSum, minHits, gain, mode);
            File.WriteAllText(dlg.FileName, html, System.Text.Encoding.UTF8);
            AtStatsText.Text = $"Отчёт AutoTune сохранён → {Path.GetFileName(dlg.FileName)}";
        }
        catch (Exception ex)
        {
            AtStatsText.Text = $"Ошибка отчёта AutoTune: {ex.Message}";
        }
    }

    private async void ClearDtc34_Click(object sender, RoutedEventArgs e)
    {
        try
        {
            if (!EnsureWorker34Started()) return;
            var r = await _worker34.RunJobAsync("08");
            DtcStatusText.Text = $"{r.Status} · {r.RawLine}";
        }
        catch (Exception ex)
        {
            DtcStatusText.Text = "UNAVAILABLE · " + ex.Message;
        }
    }

    private CancellationTokenSource? _bootwinCts;

    private int SelectedBootwinBaud()
    {
        var txt = (BootwinBaudCombo?.SelectedItem as ComboBoxItem)?.Content?.ToString();
        return txt == "2400"
            ? MotronicStudio.Wpf.Services.BootwinZeroCalClient.FallbackBaud
            : MotronicStudio.Wpf.Services.BootwinZeroCalClient.DefaultBaud;
    }

    private async void BootwinEnter_Click(object sender, RoutedEventArgs e)
    {
        _bootwinCts?.Cancel();
        _bootwinCts = new CancellationTokenSource();
        try
        {
            string? port = KlinePortCombo.SelectedItem?.ToString();
            if (string.IsNullOrWhiteSpace(port) || port.Contains("не найден", StringComparison.OrdinalIgnoreCase))
            {
                ModeReadOnlyStatusText.Text = "UNAVAILABLE · выбери COM-порт K-line";
                return;
            }
            _kw71.Disconnect();
            int baud = SelectedBootwinBaud();
            ModeReadOnlyStatusText.Text = $"ОЖИДАНИЕ KL15 · шлю 0xA5 в {port} ({baud}), включи зажигание (30 с)...";
            _bootwin.Open(port, baud);
            bool entered = await _bootwin.EnterMode1Async(30000, _bootwinCts.Token);
            if (!entered) _bootwin.Close();
            ModeReadOnlyStatusText.Text = entered
                ? $"MODE_1 · OK ({port} @ {baud}, AA 55 SUM8)"
                : $"TIMEOUT · за 30 с окно 0xA5 не поймано на {port}";
        }
        catch (OperationCanceledException)
        {
            _bootwin.Close();
            ModeReadOnlyStatusText.Text = "ОТМЕНЕНО · ожидание KL15 остановлено";
        }
        catch (Exception ex)
        {
            _bootwin.Close();
            ModeReadOnlyStatusText.Text = "UNAVAILABLE · " + ex.Message;
        }
    }

    private void BootwinCancel_Click(object sender, RoutedEventArgs e) => _bootwinCts?.Cancel();

    private void BootwinBank1_Click(object sender, RoutedEventArgs e)
    {
        try { _bootwin.SetMemoryBank(1); ModeReadOnlyStatusText.Text = "MODE_1 · активен банк 1 (RAM)"; }
        catch (Exception ex) { ModeReadOnlyStatusText.Text = "UNAVAILABLE · " + ex.Message; }
    }

    private void BootwinBank2_Click(object sender, RoutedEventArgs e)
    {
        try { _bootwin.SetMemoryBank(2); ModeReadOnlyStatusText.Text = "MODE_1 · активен банк 2 (ROM)"; }
        catch (Exception ex) { ModeReadOnlyStatusText.Text = "UNAVAILABLE · " + ex.Message; }
    }

    private async void BootwinBackup_Click(object sender, RoutedEventArgs e)
    {
        var dlg = new SaveFileDialog { Title = "Сохранить резервную копию RAM (3790 Б)", Filter = "Binary (*.bin)|*.bin", FileName = "ram_backup.bin" };
        if (dlg.ShowDialog() != true) return;
        _bootwinCts?.Cancel();
        _bootwinCts = new CancellationTokenSource();
        try
        {
            var prog = new Progress<double>(p => ModeReadOnlyStatusText.Text = $"BACKUP · чтение 0x5000..0x5ECD ({p * 100:0}%)...");
            byte[] data = await _bootwin.BackupRamAsync(prog, _bootwinCts.Token);
            await File.WriteAllBytesAsync(dlg.FileName, data);
            ModeReadOnlyStatusText.Text = $"BACKUP · OK ({data.Length} Б) → {Path.GetFileName(dlg.FileName)}";
        }
        catch (OperationCanceledException) { ModeReadOnlyStatusText.Text = "ОТМЕНЕНО · backup остановлен"; }
        catch (Exception ex) { ModeReadOnlyStatusText.Text = "UNAVAILABLE · " + ex.Message; }
    }

    private async void BootwinRestore_Click(object sender, RoutedEventArgs e)
    {
        var dlg = new OpenFileDialog { Title = "Выбери ram_backup.bin (3790 Б)", Filter = "Binary (*.bin)|*.bin" };
        if (dlg.ShowDialog() != true) return;
        byte[] data = await File.ReadAllBytesAsync(dlg.FileName);
        if (data.Length != MotronicStudio.Wpf.Services.BootwinZeroCalClient.RamBackupSize)
        {
            ModeReadOnlyStatusText.Text = $"ОШИБКА · размер {data.Length} Б ≠ {MotronicStudio.Wpf.Services.BootwinZeroCalClient.RamBackupSize} Б";
            return;
        }
        if (MessageBox.Show($"Перезаписать 3790 байт RAM (0x5000..0x5ECD) из {Path.GetFileName(dlg.FileName)}?",
                "Подтверждение Restore RAM", MessageBoxButton.YesNo, MessageBoxImage.Warning) != MessageBoxResult.Yes)
            return;
        _bootwinCts?.Cancel();
        _bootwinCts = new CancellationTokenSource();
        try
        {
            var prog = new Progress<double>(p => ModeReadOnlyStatusText.Text = $"RESTORE · запись 0x5000..0x5ECD ({p * 100:0}%)...");
            await _bootwin.RestoreRamAsync(data, prog, _bootwinCts.Token);
            ModeReadOnlyStatusText.Text = $"RESTORE · OK ({data.Length} Б)";
        }
        catch (OperationCanceledException) { ModeReadOnlyStatusText.Text = "ОТМЕНЕНО · restore остановлен"; }
        catch (Exception ex) { ModeReadOnlyStatusText.Text = "UNAVAILABLE · " + ex.Message; }
    }

    private static ushort ParseHexU16(string text)
    {
        string s = text.Trim();
        if (s.StartsWith("0x", StringComparison.OrdinalIgnoreCase)) s = s[2..];
        return Convert.ToUInt16(s, 16);
    }

    private static byte ParseHexU8(string text)
    {
        string s = text.Trim();
        if (s.StartsWith("0x", StringComparison.OrdinalIgnoreCase)) s = s[2..];
        return Convert.ToByte(s, 16);
    }

    private async void BootwinRead_Click(object sender, RoutedEventArgs e)
    {
        try
        {
            ushort addr = ParseHexU16(BootwinAddrBox.Text);
            var b = await _bootwin.ReadRamAsync(addr, 1);
            BootwinValBox.Text = $"0x{b[0]:X2}";
            ModeReadOnlyStatusText.Text = $"READ · 0x{addr:X4} = 0x{b[0]:X2}";
        }
        catch (Exception ex) { ModeReadOnlyStatusText.Text = "UNAVAILABLE · " + ex.Message; }
    }

    private async void BootwinWrite_Click(object sender, RoutedEventArgs e)
    {
        try
        {
            ushort addr = ParseHexU16(BootwinAddrBox.Text);
            byte val = ParseHexU8(BootwinValBox.Text);
            await _bootwin.WriteRamByteAsync(addr, val);
            ModeReadOnlyStatusText.Text = $"WRITE · OK 0x{addr:X4} = 0x{val:X2} (verified)";
        }
        catch (Exception ex) { ModeReadOnlyStatusText.Text = "UNAVAILABLE · " + ex.Message; }
    }

    private void DisconnectKw71_Click(object sender, RoutedEventArgs e)
    {
        _bootwinCts?.Cancel();
        StopVirtualLoop();
        _aem.Close();
        if (AemToggleBtn is not null) AemToggleBtn.Content = "ШДК AEM";
        _kw71.Disconnect();
        _worker34.Stop();
        _bootwin.Close();
        Kw71IdText.Text = "Отключено.\nKeepalive: 900 мс (ниже порога 1,32 с на 7951 @ 12 МГц).";
        RenderDtc();
    }

}
