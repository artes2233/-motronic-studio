#!/usr/bin/env python3
"""Static checks of the WPF UI repair at source level; no application, model, provider, or hardware is launched."""
from pathlib import Path
import xml.etree.ElementTree as ET, re
ROOT=Path(__file__).resolve().parent.parent/'wpf'
main=(ROOT/'MainWindow.xaml.cs').read_text(encoding='utf-8-sig')
engine=(ROOT/'EngineWindow.xaml.cs').read_text(encoding='utf-8-sig')
layout=(ROOT/'WorkspaceLayout.cs').read_text(encoding='utf-8-sig')
W='{http://schemas.microsoft.com/winfx/2006/xaml/presentation}'
N='{http://schemas.microsoft.com/winfx/2006/xaml}Name'
checks=[]
def ok(name, value):
    assert value,name
    checks.append(name)
def nodes(file):
    doc=ET.parse(ROOT/file).getroot()
    found={node.attrib[N]:node for node in doc.iter() if N in node.attrib}
    ok(file+' unique names',len(found)==sum(N in n.attrib for n in doc.iter()))
    return found
m=nodes('MainWindow.xaml'); e=nodes('EngineWindow.xaml')
for view,code,button in [(m,main,'StarterBtn'),(e,engine,'StarterControl')]:
    for attr in ['PreviewMouseLeftButtonDown','PreviewMouseLeftButtonUp','PreviewKeyDown','PreviewKeyUp']:
        handler=view[button].get(attr)
        ok(button+' '+attr,bool(handler and re.search(r'private void '+handler+r'\(',code)))
    ok(button+' lifecycle release',all(x in code for x in [button+'.LostKeyboardFocus','_starterKeyHeld','e.IsRepeat','Key.Space','Deactivated']))
ok('map keyboard routing is scoped to the table',m['CalTableScroll'].get('Focusable')=='True' and m['CalTableScroll'].get('IsTabStop')=='True' and 'CalTableScroll.IsKeyboardFocusWithin' in main)
ok('pointer gives focus to table only',m['CalTableGrid'].get('PreviewMouseLeftButtonDown')=='MapTable_PreviewMouseDown' and 'CalTableScroll.Focus();' in main)
ok('search queries catalog identity and displayed location only','x.Id.Contains(q, StringComparison.OrdinalIgnoreCase)' in main and '$"@0x{x.BinOffset.Value:X4}".Contains(q, StringComparison.OrdinalIgnoreCase)' in main)
ok('legacy built-in logger preset retains controls','Show = new[] { false, true, true }' in layout and 'if (i == 1) pages[i].Show[2] = true;' in layout)
ok('logger action panel can scroll',m['LogOptionsPane'].find(W+'ScrollViewer') is not None)
ok('named layout deletion protects built-ins','index < Profiles.Length || index >= pages.Count' in layout and 'pages.RemoveAt(index);' in layout and 'names.RemoveAt(index);' in layout and 'current == index ? 2' in layout)
ok('deletion has explicit confirmation and saves','MessageBoxResult.No' in layout and 'DeleteProfile(current);' in layout and 'deleteProfileMenu.IsEnabled = current >= Profiles.Length' in layout and 'RebuildProfileMenu();\n        Apply(); Save();' in layout)
ok('close guards dirty local draft','Closing += (_, e) => { if (!ConfirmReplaceLocalDraft()) e.Cancel = true; };' in main)
ok('draft baseline compares saved local values','map.CloneValues()' in main and 'map.Values[r, c].Equals(saved.Values[r, c])' in main)
ok('save/continue/cancel branches explicit','MessageBoxButton.YesNoCancel' in main and 'answer == MessageBoxResult.No || (answer == MessageBoxResult.Yes && SaveDraftJson())' in main)
ok('cancelled file dialog leaves draft intact',main.count('dlg.ShowDialog(this) != true || !ConfirmReplaceLocalDraft()')==2)
ok('failed incompatible XDF retains prior local project','RestoreUnreplacedCatalog();' in main and 'if (ReferenceEquals(oldMaps, _maps))' in main)
save=main[main.index('private bool SaveDraftJson()'):main.index('private void ResetAll_Click')]
ok('cancel/fail save does not set clean baseline','if (dlg.ShowDialog(this) != true) return false;' in save and save.index('File.WriteAllText')<save.index('CaptureSavedDraft();')<save.index('return true;') and 'return false;' in save[save.index('catch (Exception ex)'):])
print('PASS:',len(checks),'static UI repair checks')
for check in checks: print('  -',check)
