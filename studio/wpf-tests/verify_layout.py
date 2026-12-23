#!/usr/bin/env python3
"""Validate real XAML-to-controller wiring. --sta additionally compiles/runs an isolated view on Windows.
No application binary, source provider, backend project, data file or serial API is loaded."""
import argparse, hashlib, os, pathlib, re, shutil, subprocess, sys, tempfile, xml.etree.ElementTree as ET
P=pathlib.Path
source=P(__file__).resolve().parent.parent/'wpf'
x=source/'MainWindow.xaml'; code=(source/'MainWindow.xaml.cs').read_text(encoding='utf-8-sig')
controller=(source/'WorkspaceLayout.cs').read_text(encoding='utf-8-sig')
tree=ET.parse(x); doc=tree.getroot()
name='{http://schemas.microsoft.com/winfx/2006/xaml}Name'; w='{http://schemas.microsoft.com/winfx/2006/xaml/presentation}'
nodes={e.get(name):e for e in doc.iter() if e.get(name)}
checks=[]
def ok(label, test):
    if not test: raise AssertionError(label)
    checks.append(label)
ok('unique WPF names',len(nodes)==sum(name in n.attrib for n in doc.iter()))
ok('layout wired immediately after InitializeComponent',bool(re.search(r'InitializeComponent\(\);\s*WorkspaceLayout\.Attach\(this\);',code)))
for typ,n in re.findall(r'Find<(\w+)>\("(\w+)"\)',controller):
    ok('actual XAML element '+n,n in nodes and (typ=='FrameworkElement' or nodes[n].tag==w+typ))
for n,col in [('CatalogGrip',1),('ChartGrip',3),('LogGrip',1)]:
    e=nodes[n];ok('splitter direction and neighbor '+n,e.get('Grid.Column')==str(col) and e.get('ResizeBehavior')=='PreviousAndNext' and e.get('ResizeDirection')=='Columns' and e.get('Focusable')=='True')
for n,tag in [('TabTuneBtn','0'),('TabLogBtn','1'),('TabDiagBtn','2'),('TabDiffBtn','3')]:
    ok('existing native route '+n,nodes[n].get('Tag')==tag and nodes[n].get('Click')=='Tab_Click')
for n in ('DtcStatusText','Kw71IdText','KlinePortCombo','AemPortCombo','SourceCombo','MapListBox','GaugeStrip'):
    ok('production control retained '+n,n in nodes)
ok('layout switch always reachable',not any(nodes['LayoutButton'] in e.iter() for e in [nodes['CatalogPane'],nodes['ChartPane'],nodes['ViewTune'],nodes['ViewLog'],nodes['ViewDiag']]))
ok('unavailable in the initial native view',nodes['DtcStatusText'].get('Text','').startswith('UNAVAILABLE'))
ok('no simulated diagnosis buttons',all(e.get('Click')!='DtcSim_Click' and e.get('Tag') not in ('READ','VERIFIED_EMPTY','UNAVAILABLE') for e in doc.iter()))
ok('no simulated diagnosis or raw result rendering','_dtcSim' not in code and 'DtcSim_Click' not in code and 'snap.RawFrameHex' not in code)
assign=[l.strip() for l in code.splitlines() if 'DtcStatusText.Text =' in l]
ok('only same-engine unavailable message can be displayed',len(assign)==1 and '"UNAVAILABLE' in assign[0] and 'ошибок нет' in assign[0])
ok('existing diagnostic actions remain callable',all(any(e.get('Click')==s for e in doc.iter()) for s in ['ConnectKw71Worker_Click','DisconnectKw71_Click','RefreshPorts_Click']))
ok('layout module does not depend on an ECU, process, transport, or project model',not re.search(r'Kw71|SerialPort|Socket|ProcessStart|\.Models|_plant|_maps|DllImport',controller))
ok('group tabs central and reachable while side panels closed',nodes['MapGroupTabs'] in nodes['ViewTune'].iter() and not any(nodes['MapGroupTabs'] in nodes[k].iter() for k in ('CatalogPane','ChartPane','LogOptionsPane')))
ok('group picker central, keyboard searchable',nodes['GroupMapPicker'] in nodes['ViewTune'].iter() and nodes['GroupMapPicker'].get('IsTextSearchEnabled')=='True')
ok('production group bar connects only after real loaded XDF','_mapGroups?.Refresh(_loadedXdfPath != null, MapListBox.Items.' in code)
ok('source names and groups, original post-search items only','.Select(m => new MapChoice<CalibrationMap>(m, m.Name, m.Group?' in code)
ok('choose original row by object identity','ReferenceEquals(x.Tag, map)' in code and 'if (item != null) MapListBox.SelectedItem = item;' in code)
ok('follow existing side-list selection','_mapGroups?.Highlight(m)' in code)
ok('map keys are restricted to a focusable map table',nodes['CalTableScroll'].get('Focusable')=='True' and 'CalTableScroll.IsKeyboardFocusWithin' in code and 'MapTable_PreviewMouseDown' in code)
ok('logger preset leaves controls accessible','Show = new[] { false, true, true }' in controller and 'if (i == 1) pages[i].Show[2] = true;' in controller and nodes['LogOptionsPane'].find(w+'ScrollViewer') is not None)
ok('model instruments carry permanent distinct target and accepted-evidence chips',nodes['SelectedSourceChip'].get('Text')=='Цель · PLANT_ONLY' and nodes['GaugeOrigin'].get('Text')=='Приборы · UNAVAILABLE' and nodes['GaugeOrigin'].get('Visibility','Visible')=='Visible' and all(nodes[n] not in nodes['ViewTune'].iter() for n in ('SelectedSourceChip','GaugeOrigin','NamedSourceChipBorder')) and nodes['NamedSourceChipBorder'].get('Visibility')=='Collapsed' and 'FrameEvidencePresentation.Describe' in code and 'SourceStatusChips.Instrument' in code)
print(f'PASS: {len(checks)} structural/entry checks',flush=True)
if '--sta' not in sys.argv and '--build' not in sys.argv: sys.exit(0)
if '--sta' in sys.argv and os.name!='nt': sys.exit('STA requires an isolated Windows runner; --build cross-compiles instead.')
dotnet=shutil.which('dotnet')
if not dotnet: sys.exit('NOT_RUN: .NET SDK unavailable')
smoke=source.parent/'tests'/'WpfUiSmoke'/'WpfUiSmoke.csproj'
if '--sta' in sys.argv:
    subprocess.run([dotnet,'run','-c','Release','--project',str(smoke)],check=True)
else:
    subprocess.run([dotnet,'build','-c','Release',str(smoke),'-p:EnableWindowsTargeting=true'],check=True)
