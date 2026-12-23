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
ok('group keys do not edit active table','MapGroupTabs.IsKeyboardFocusWithin' in code and 'GroupMapPicker.IsDropDownOpen' in code)
ok('model instruments carry a permanent source label',nodes['GaugeOrigin'].get('Text')=='Приборы: модель · не измерение автомобиля' and nodes['GaugeOrigin'].get('Visibility','Visible')=='Visible' and nodes['GaugeOrigin'] not in nodes['ViewTune'].iter())
print(f'PASS: {len(checks)} structural/entry checks',flush=True)
if '--sta' not in sys.argv and '--build' not in sys.argv: sys.exit(0)
if '--sta' in sys.argv and os.name!='nt': sys.exit('STA requires an isolated Windows runner; --build cross-compiles instead.')
dotnet=shutil.which('dotnet') or (str(P(os.environ['ProgramFiles'])/'dotnet'/'dotnet.exe') if os.name=='nt' else 'dotnet')
with tempfile.TemporaryDirectory(prefix='MotronicWpfLayoutQA-') as tmp:
    d=P(tmp)
    for n in ('MainWindow.xaml','App.xaml','WorkspaceLayout.cs','MapGroupBar.cs','MapGroupIndex.cs'): shutil.copyfile(source/n,d/n)
    shutil.copytree(source/'Themes',d/'Themes')
    events={v for e in doc.iter() for k,v in e.attrib.items() if k in ('Click','PreviewKeyDown','PreviewMouseLeftButtonDown','PreviewMouseLeftButtonUp','ValueChanged','SelectionChanged','TextChanged')}
    # Unrelated handlers do nothing; include the actual new indicator and original navigation code.
    def method(prefix,next_prefix): return code[code.index(prefix):code.index(next_prefix,code.index(prefix))]
    methods='\n'.join('private void '+n+'(object sender, RoutedEventArgs e) {}' for n in sorted(events-{'Tab_Click'}))
    methods+='\n'+method('    private void RenderDtc()', '    private void Tab_Click')+method('    private void Tab_Click','    private void SourceCombo_SelectionChanged')
    (d/'IsolatedWindow.cs').write_text('using System.Windows; using System.Windows.Controls; namespace MotronicStudio.Wpf { public partial class MainWindow:Window { public MainWindow(){ InitializeComponent(); RenderDtc(); } private void RenderDiff() {} private void RefreshLogView() {} '+methods+' } } namespace MotronicStudio.Wpf.Controls { public sealed class Surface3DControl:FrameworkElement{} public sealed class Curve2DControl:FrameworkElement{} public sealed class LogViewerControl:FrameworkElement{} }',encoding='utf-8')
    (d/'Smoke.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net11.0-windows</TargetFramework><UseWPF>true</UseWPF><EnableWindowsTargeting>true</EnableWindowsTargeting><OutputType>Exe</OutputType><StartupObject>MotronicStudio.Wpf.LayoutSmoke</StartupObject><Nullable>enable</Nullable><LangVersion>12</LangVersion><ImplicitUsings>enable</ImplicitUsings><NuGetAudit>false</NuGetAudit></PropertyGroup></Project>')
    (d/'NuGet.Config').write_text('<configuration><packageSources><clear/></packageSources></configuration>')
    shutil.copyfile(P(__file__).with_name('LayoutSmoke.cs.txt'), d/'LayoutSmoke.cs')
    env=dict(os.environ,DOTNET_CLI_HOME=tmp,DOTNET_NOLOGO='1',DOTNET_SKIP_FIRST_TIME_EXPERIENCE='1',DOTNET_CLI_TELEMETRY_OPTOUT='1',LAYOUT_TEST_DIR=tmp)
    subprocess.run([dotnet,'restore','--configfile','NuGet.Config'],cwd=d,env=env,check=True)
    subprocess.run([dotnet,('run' if '--sta' in sys.argv else 'build'),'--no-restore'],cwd=d,env=env,check=True)
