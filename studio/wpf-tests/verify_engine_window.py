#!/usr/bin/env python3
"""Static checks + independent transition specification for native EngineWindow.
Run after both UI patches: python verify_engine_window.py --root <repo>.
Does not execute WPF, model backend, devices, network or firmware.
"""
import argparse,json,pathlib,re,xml.etree.ElementTree as ET
ap=argparse.ArgumentParser();ap.add_argument("--root",required=True,type=pathlib.Path);ns=ap.parse_args()
root=ns.root/"studio"/"wpf"
cs=(root/"MainWindow.xaml.cs").read_text();x=(root/"MainWindow.xaml").read_text()
win=(root/"EngineWindow.xaml.cs").read_text();view=(root/"EngineWindow.xaml").read_text()
contract=(root/"Models/EnginePanelSnapshot.cs").read_text()
chart=(root/"Controls/EngineTrendControl.cs").read_text()
theme=(root/"Themes/InstrumentPaper.xaml").read_text()
model=(root/"Models/M50B25PlantSource.cs").read_text();telem=(root/"Models/TelemetrySource.cs").read_text()
checks={}
def check(k,ok):
    if not ok:raise AssertionError(k)
    checks[k]="PASS"
w=ET.fromstring(view);m=ET.fromstring(x)
xns="{http://schemas.microsoft.com/winfx/2006/xaml}"
names=[e.get(xns+"Name") for e in w.iter() if e.get(xns+"Name")]
check("native WPF XAML and unique names",w.tag.endswith("Window") and len(names)==len(set(names)))
check("all new view named controls referenced exist",set(re.findall(r"\b(?:OriginText|EngineStateText|FrameTimeText|RpmText|CoolantText|FanText|TorqueText|LoadText|IacText|AfrText|TargetAfrText|SparkText|TpsText|BatteryText|AmbientText|IgnitionControl|StarterControl|AdvanceControl|PedalValueText|BrakeValueText|PedalControl|BrakeControl|ResetCoolantValueText|ResetAmbientValueText|ResetCoolantControl|ResetAmbientControl|ModelActionsPanel|Trend|TrendStatusText)\b",win))<=set(names))
resources=set(re.findall(r'x:Key="([^"]+)"',theme+view));refs=set(re.findall(r'\{StaticResource ([^}]+)\}',view))
check("existing shared and local styles resolve",refs<=resources)
handlers={e.attrib[k] for e in w.iter() for k in ("Click","ValueChanged","PreviewMouseLeftButtonDown","PreviewMouseLeftButtonUp","PreviewKeyDown","PreviewKeyUp") if k in e.attrib}
check("each window action is bound to declared handler",all(re.search(r"\bvoid\s+"+re.escape(h)+r"\s*\(",win) for h in handlers))
check("open button bound once",x.count('Click="OpenEngineWindow_Click"')==1 and cs.count("private void OpenEngineWindow_Click(")==1)
check("open button outside disabled MODEL panel",x.index('x:Name="OpenEngineWindowBtn"')<x.index('x:Name="ModelControls"'))
check("single owner plant and sample call",cs.count("M50B25PlantSource _plant = new()")==1 and cs.count("_plant.Sample(")==1)
check("no second plant or timer in child",not any(v in win+contract+chart for v in ["M50B25PlantSource","DispatcherTimer","_plant.Sample(","new TelemetryFrame("]))
check("model tick guarded by source and existing pause", "if (!_running) return;" in cs and "if (IsModelSource) TickModelPresentation();" in cs)
check("one window creation and duplicate prevention",cs.count("new EngineWindow(")==1 and "_engineWindow is { } existing" in cs and "existing.Activate();" in cs)
check("child Owner and closed reference cleanup","Owner = this" in cs and "ReferenceEquals(_engineWindow, panel)" in cs and "_engineWindow = null" in cs)
check("child receives exact latest frame only if available","bool fresh = model && _hasModelFrame;" in cs and "fresh ? _lastFrame : null" in cs and "var frame = _modelAvailable ? s.Frame : null" in win)
check("child history fed from owner model buffer","_log.Where(f => f.ModelTimeSeconds.HasValue)" in cs and "new EngineTrendPoint(f.ModelTimeSeconds!.Value, f.Rpm, f.EctC)" in cs and "Array.Empty<EngineTrendPoint>()" in cs and "Trend.UpdatePoints(frame is not null ? history" in win)
check("no second graph data generator","new EngineTrendPoint(" not in win+chart and "Random" not in win+chart)
check("model UI updated after actual tick","RefreshEngineWindow();" in cs[cs.index("private void TickModelPresentation()"):cs.index("private void TickSim()")])
check("source switch updates child","RefreshEngineWindow();" in cs[cs.index("private void ApplySourcePresentation()"):cs.index("private void RamSyncBtn_Click")])
check("owner pause shared direct action","=> ToggleModelAdvance();" in cs and "ToggleModelAdvance))" in cs)
check("ignition and cold start share existing owner actions","=> ToggleModelIgnition();" in cs and "=> ResetModelColdStart();" in cs and "ToggleModelIgnition," in cs and "ResetModelColdStart," in cs)
check("owner controls through existing slider route","PedalSlider.Value = pedal" in cs and "LoadSlider.Value = brake" in cs and "if (IsModelSource)" in cs)
check("snapshot application cannot send input callbacks","private bool CanAct => _ready && !_applying && _modelAvailable;" in win and "if (CanAct) _actions.SetPedal" in win and "if (CanAct) _actions.SetBrake" in win)
check("disabled and unavailable explicit","ModelActionsPanel.IsEnabled = _modelAvailable" in win and "FrameEvidencePresentation.Describe(selectedMode, frame is not null" in win and '"UNAVAILABLE"' in contract)
check("missing frame rendered as dash","double.IsFinite(n)" in win and '+ unit : "—"' in win and "frame?.Rpm" in win)
check("paused-without-frame honest","Пауза MODEL · нет кадра" in win and "Пауза MODEL · последний кадр" in win)
check("model source and model clock gate cockpit values", 'candidate.SourceTag != "MODEL"' in win and 'candidate.ModelTimeSeconds is not double clock' in win and 'observation.ModelTimeSeconds == frameClock' in win and 's.SelectedSourceMode is null or "MODEL"' in win)
check("typed motion state is last sample; no guessed phase from legacy running bool", all(v in win+contract for v in ["EngineCockpitPhase.Stopped","EngineCockpitPhase.Cranking","EngineCockpitPhase.Running","EngineCockpitPhase.Coasting"]) and "s.EngineRunning ?" not in win)
check("owner supplies typed observations only with current MODEL frame", "Observation = fresh ? new EngineCockpitObservation(" in cs and "_plant.MotionState switch" in cs and "_plant.ModelTimeSeconds," in cs and "SelectedSourceMode = (SourceCombo?.SelectedItem as ComboBoxItem)?.Tag as string" in cs)
component_names=["IdleTargetRpm","CombustionTorqueNm","StarterTorqueNm","FrictionTorqueNm","BrakeTorqueNm","ConstraintTorqueNm","NetShaftTorqueNm","ThermostatOpenPct"]
check("cockpit displays only received observations and no local torque recomputation", all("_plant."+n in cs and "observed?."+n in win for n in component_names) and "TorqueText.Text = Format(observed?.NetShaftTorqueNm" in win)
check("new model-only gauges all have named native fields", all(n in names and n in win for n in ["IdleTargetText","IdleControlText","CombustionTorqueText","StarterTorqueText","FrictionTorqueText","BrakeTorqueText","ConstraintTorqueText","ThermostatText"]))
check("unqualified source retains explicit unavailable label","FrameEvidencePresentation.Describe(selectedMode, frame is not null" in win and '"VIRTUAL" => "VIRTUAL_7951_12MHZ"' in contract and '"KW71" => "HW_KW71"' in contract and 'mode == "MODEL" && acceptedLocalFrame ? "PLANT_ONLY" : "UNAVAILABLE"' in contract and "_modelAvailable ? s.Frame : null" in win)
check("starter mouse path acquires verified pointer capture","StarterControl.CaptureMouse()" in win and "StarterControl.IsMouseCaptured" in win and "_starterHeld = true" in win)
check("starter released on every lifecycle path",all(v in win for v in ["LostMouseCapture","IsEnabledChanged","IsVisibleChanged","Unloaded","Deactivated","Closed","Starter_Up","ReleaseStarter()"]))
check("starter release action only if held","if (held) _actions.SetStarter(false);" in win and "if (held && (!IsModelSource || !_running)) return;" in cs)
check("pause releases and disables starter in both owner and child",
      "if (!_running) StopStarterHold();" in cs and "StarterBtn.IsEnabled = _running;" in cs and
      "StarterBtn.IsEnabled = model && _running;" in cs and
      "if (!_modelAvailable || !s.Advancing) ReleaseStarter();" in win and
      "StarterControl.IsEnabled = _modelAvailable && s.Advancing;" in win)
check("pause/input guards before new starter hold",
      "e.IsRepeat || !IsModelSource || !_running" in cs and
      "_plant.Starter = IsModelSource && _running && StarterBtn.IsEnabled" in cs)
reset_section=cs[cs.index("private void ResetModelColdStart()"):cs.index("private void PedalSlider_ValueChanged")]
check("reset preserves explicitly labelled imported A when selected",
      "_importedA=null" not in reset_section.replace(" ", "") and
      "_importedA is not null" in cs and
      "LogViewPresentation.Select(IsModelSource,_importedA is not null" in cs and
      "RefreshLogPresentation(" in reset_section and "импорт и предыдущая запись сохранены" in reset_section)
check("model rejects non-finite/out-of-bounds local controls",all(t in model for t in
      ["ValidateControl(value, MaximumPedalPct","ValidateControl(value, MaximumBrakeNm","!double.IsFinite(value) || value < 0 || value > maximum"]))
check("model values use existing named contract",all(re.search(r"\b"+p+r"\b",telem) for p in ["Rpm","EctC","LoadMs","Afr","TargetAfr","IgnDeg","TpsPct","Vbat","TimestampUtc"]))
check("owner model input and outputs exist",all(re.search(r"\b"+p+r"\b",model) for p in ["PedalPct","BrakeNm","AmbientC","IacvPct","TorqueNm","FanOn","Running","Ignition","Starter"]))
check("local model provenance visible, no diagnostic assertion","FrameEvidencePresentation.Describe" in win and "PLANT_ONLY" in contract and "Это не показания" in view)
check("source evidence uses actual model frame for status and color, not selection", 'FindResource(frame is not null ? "EmeraldBrush" : "AmberBrush")' in win and "FrameEvidencePresentation.Describe(selectedMode, frame is not null" in win)
check("main gauge evidence is centralized and rejects absent external frame", "FrameEvidencePresentation.Describe(mode, accepted, _running)" in cs and "IsModelSource && _hasModelFrame && LogViewPresentation.IsCurrentSample(_lastFrame)" in cs and 'if (!accepted)\n            foreach (var gauge in _gaugeValues) gauge.Text = "—";' in cs and cs.count("GaugeOrigin.Text =")==1)
check("graph elapsed actual MODEL times, disconnected gaps","p.ModelTimeSeconds - start" in chart and "gap > 0.5" in chart and "double.IsFinite(value)" in chart)
check("empty and unavailable chart clear","Array.Empty<EngineTrendPoint>()" in win and "Нет кадров MODEL" in chart and "ClipToBounds = true" in chart)
check("model clock is fixed and separate from observation time","M50B25PlantSource.SamplePeriodMilliseconds" in cs and "SamplePeriodMilliseconds / 1000.0" in model and "ModelTimeSeconds = ModelTimeSeconds" in model and "DateTime.UtcNow" in model and "Время модели:" in win)
check("reset temperatures selectable in MODEL only",all(n in names for n in ["ResetCoolantControl","ResetAmbientControl"]) and "_actions.SetResetCoolant" in win and "_actions.SetResetAmbient" in win and "_plant.SetColdStart(_pendingModelCoolantC, _pendingModelAmbientC)" in cs)
end_history_section=cs[cs.index("private void EndLocalLogHistory()"):cs.index("private void RefreshLogPresentation")]
check("reset stops recording and clears current model history",
      all(t in reset_section.replace(" ", "") for t in ["EndLocalLogHistory();","_showRecordedSession=false","RefreshLogView(resetCursor:true)"]) and
      all(t in end_history_section for t in ["_logger.Stop()","_log.Clear()","_localModelRunId=Guid.NewGuid()"]))
check("model reset covers stale filter, valve and clock",all(t in model[model.index("public void SetColdStart"):model.index("public TelemetryFrame Sample")] for t in ["_afrFiltered = 14.7","IacvPct =","_stepCount = 0","AmbientC = ambientC"]))
check("new module no process/network/device code",not any(v in win+contract+chart for v in ["System.Net","Process.Start","SerialPort","Socket","TcpClient","UdpClient","HttpClient","MemoryMappedFile","File.ReadAllBytes"]))
# Independent behavioral specification, no production code execution.
class Owner:
    def __init__(self):self.plant=object();self.window=None;self.source="MODEL";self.pedal=0;self.brake=0;self.starter=False;self.running=True;self.frame=None;self.samples=0
    def open(self):
        if self.window is None:self.window=object()
        return self.window
    def close(self):self.starter=False;self.window=None
    def choose(self,source):
        self.source=source
        if source!="MODEL":self.starter=False;self.frame=None
    def command(self,field,value):
        if self.source!="MODEL":return
        if field=="starter" and value and not self.running:return
        if field=="running" and not value:self.starter=False
        setattr(self,field,value)
    def tick(self):
        if self.source=="MODEL" and self.running:self.samples+=1;self.frame=(self.pedal,self.brake,self.samples)
    def snapshot(self):return self.frame if self.source=="MODEL" else None
o=Owner();original=o.plant;first=o.open();spec={}
def spec_check(k,ok):
    if not ok:raise AssertionError(k)
    spec[k]="PASS"
spec_check("duplicate open returns existing window",o.open() is first)
o.command("pedal",30);o.command("brake",45);o.tick()
spec_check("child command changes owner once, both views same frame",o.snapshot()==(30,45,1))
o.command("starter",True);o.command("running",False);o.tick()
spec_check("pause freezes owner frame and releases starter",o.snapshot()==(30,45,1) and o.samples==1 and not o.starter)
o.command("starter",True)
spec_check("paused start attempt is ignored",not o.starter)
o.command("running",True)
spec_check("resume does not reapply starter hold",not o.starter)
o.command("starter",True);o.close()
spec_check("closing releases starter",not o.starter)
o.command("running",False)
second=o.open()
spec_check("reopening new view keeps original plant",second is not first and o.plant is original)
o.choose("VIRTUAL");o.command("pedal",100);o.command("starter",True);o.tick()
spec_check("unavailable source blocks new actions/current frame",o.pedal==30 and not o.starter and o.snapshot() is None)
o.choose("MODEL");o.tick()
spec_check("return to paused model does not fabricate a frame",o.snapshot() is None)
o.command("running",True);o.tick()
spec_check("return after actual next model frame",o.snapshot()==(30,45,2) and o.plant is original)
print(json.dumps({"static":checks,"spec_model":spec,"limit":"Static inspection and independent transition spec only; not WPF executable acceptance."},ensure_ascii=False,indent=2))
