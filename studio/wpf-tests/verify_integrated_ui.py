#!/usr/bin/env python3
"""Static checks of integrated WPF UI; no application, worker or device started."""
import sys, re, xml.etree.ElementTree as ET
from pathlib import Path
p=Path(__file__).resolve().parent.parent/"wpf"
x=ET.parse(p/"MainWindow.xaml").getroot()
theme=ET.parse(p/"Themes/InstrumentPaper.xaml").getroot()
app=ET.parse(p/"App.xaml").getroot()
cs=(p/"MainWindow.xaml.cs").read_text(); crash=(p/"App.xaml.cs").read_text()
log=(p/"Models/SessionLogger.cs").read_text(); lay=(p/"WorkspaceLayout.cs").read_text()
ns={"w":"http://schemas.microsoft.com/winfx/2006/xaml/presentation","x":"http://schemas.microsoft.com/winfx/2006/xaml"}
xm="{"+ns["x"]+"}Name"; key="{"+ns["x"]+"}Key"; w="{"+ns["w"]+"}"
nodes={e.get(xm):e for e in x.iter() if e.get(xm)}
checks=[]
def ok(name,val):
    assert val,name
    checks.append(name)
ok("all named XAML controls unique",len(nodes)==sum(xm in e.attrib for e in x.iter()))
events={"Click","PreviewKeyDown","PreviewMouseLeftButtonDown","PreviewMouseLeftButtonUp","ValueChanged","SelectionChanged","TextChanged"}
handlers={v for e in x.iter() for k,v in e.attrib.items() if k in events}
for e in sorted(handlers): ok("declared handler "+e, bool(re.search(r"\b(?:void|Task)\s+"+re.escape(e)+r"\s*\(",cs)))
buttons=list(x.iter(w+"Button"))
ok("every native button has handler or documented layout subscription",all(any(k in e.attrib for k in ("Click","PreviewMouseLeftButtonDown","PreviewMouseLeftButtonUp")) or (e.get(xm)=="LayoutButton" and "LayoutButton" in lay) for e in buttons))
ok("startup badge guard and explicit initialization","if (RamSyncBtn == null) return;" in cs and re.search(r"UpdateRamBadge\(\);\s*_timer.Start\(\);",cs))
ok("source selection waits for initialized UI", "if (!_sourceUiReady) return;" in cs and "_sourceUiReady = true;" in cs and "ApplySourcePresentation();" in cs)
ok("map list early-event guards","if (MapListBox == null || _activeMap == null) return;" in cs and "if (MapListBox == null || _activeMap == null || CalTableGrid == null) return;" in cs)
ok("support log excludes exception message and stack","DispatcherUnhandledException += OnFatalUiException;" in crash and "e.Exception.HResult" in crash and "e.Exception.Message" not in crash and "e.Exception.StackTrace" not in crash)
ok("fatal startup exit code preserved","Shutdown(1);" in crash)
ok("unavailable sync status (disabled, explicit draft)",nodes["RamSyncBtn"].get("IsEnabled")=="False" and "Черновик:" in cs and "_ramSynced" not in cs and "ОЗУ синхр." not in cs and "не подключена" in nodes["RamSyncBtn"].get("ToolTip",""))
ok("source picker reflects four actual UI modes", [e.get("Tag") for e in nodes["SourceCombo"]] == ["MODEL","KW71","ZEROCAL","VIRTUAL"] and "недоступны" in nodes["SourceCombo"].get("ToolTip","") and "IsModelSource" in cs)
ok("DTC unavailable unless actual provider supplied","UNAVAILABLE" in nodes["DtcStatusText"].get("Text","") and "_dtcSim" not in cs and "DtcSim_Click" not in cs)
ok("model and unavailable gauge source distinguished by persistent chips",nodes["SelectedSourceChip"].get("Text")=="Цель · PLANT_ONLY" and nodes["GaugeOrigin"].get("Text")=="Приборы · UNAVAILABLE" and nodes["NamedSourceChip"].get("Text")=="Именованные · UNAVAILABLE" and nodes["NamedSourceChipBorder"].get("Visibility")=="Collapsed" and "FrameEvidencePresentation.Describe(mode, accepted, _running)" in cs and "LogViewPresentation.IsCurrentSample(_lastFrame)" in cs and "SourceStatusChips.Instrument" in cs and "SourceStatusChips.Named" in cs and "instrument.HasAcceptedDisplay" in cs and "if (!accepted)" in cs)
ok("source choice labels distinguish model, virtual and hardware without changing internal tags",all(code in ''.join(e.get("Content","") for e in nodes["SourceCombo"]) for code in ("PLANT_ONLY","VIRTUAL_7951_12MHZ","HW_KW71")))
ok("starter pointer acquired and all loss hooks",all(t in cs for t in ["StarterBtn.CaptureMouse()","StarterBtn.LostMouseCapture","StarterBtn.IsEnabledChanged","StarterBtn.IsVisibleChanged","StarterBtn.Unloaded","Deactivated += (_, _) => StopStarterHold()","Closed += (_, _) => StopStarterHold()","StarterBtn.ReleaseMouseCapture()","_plant.Starter = false;"]))
ok("log provenance labels are presentation-only and distinct", all(v in log for v in ('IMPORTED_LOG','RECORDED_PLANT_ONLY','PLANT_ONLY · текущий MODEL')) and '· {pt.SourceTag} ·' not in cs)
ok("logger source and current/recorded switch bound",nodes["LogViewModeBtn"].get("Click")=="LogViewMode_Click" and nodes["LogViewModeBtn"].get("IsEnabled")=="False" and "DisplayedLog" in cs and "RefreshLogView" in cs)
ok("resource dictionary merged", any("InstrumentPaper.xaml" in e.get("Source","") for e in app.iter()))
ident=lambda e:e.get(key) or (e.get("TargetType") if e.tag==w+"Style" else None)
keys={ident(e) for e in theme if ident(e)}
ok("resource keys unique",len(keys)==sum(bool(ident(e)) for e in theme))
refs=set(re.findall(r"\{StaticResource ([^}]+)\}",(p/"Themes/InstrumentPaper.xaml").read_text()))
ok("theme static refs resolve",refs<=keys)
for target in ("ComboBox","ContextMenu","MenuItem","DataGrid","Slider"):
    st=next(e for e in theme if e.tag==w+"Style" and e.get("TargetType")==target and not e.get(key))
    ok("native template "+target,not any(e.get("Property")=="Template" for e in st.findall("w:Setter",ns)))
ok("map controls still distinct",all(n in nodes for n in ("Surface3D","Curve2D","CalTableGrid","MapGroupTabs","GroupMapPicker")))
ok("layout zoom controls present","Zoom" in lay)
ok("MODEL correction controls disabled outside MODEL","AtApplyBtn.IsEnabled = model;" in cs and "ModeAtBtn.IsEnabled = model;" in cs and "if (!IsModelSource || _readOnlyMode) return;" in cs)
ok("separate engine opener bound",nodes["OpenEngineWindowBtn"].get("Click")=="OpenEngineWindow_Click" and "RefreshEngineWindow();" in cs)
ok("topbar active navigation styles", all(nodes[n].get("Style")=="{StaticResource NavButtonStyle}" for n in ("TabTuneBtn","TabLogBtn","TabDiagBtn","TabDiffBtn")))
ok("map display mode reflects actual value", "RefreshMapModeVisual();" in cs and "MapModeSelectedStyle" in cs)
ok("model engine controls wrap while opener remains independent",nodes["ModelControls"].tag==w+"WrapPanel" and nodes["OpenEngineWindowBtn"] not in list(nodes["ModelControls"].iter()))
print(f"PASS: {len(checks)} integrated static checks, {len(buttons)} native buttons, {len(handlers)} unique handlers")
