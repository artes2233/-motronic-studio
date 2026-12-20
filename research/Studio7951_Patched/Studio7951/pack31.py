from pathlib import Path
import zipfile,tempfile,subprocess
intro=Path('mode31.md').read_text('utf-8-sig')
Path('README31.md').write_text(Path('README3.md').read_text().replace('MotronicStudio3.exe','MotronicStudio31.exe').replace('## Что проверить',intro+'\n## Что проверить'))
p=Path('../docs/UDK_GATES.md')
if '## Studio 3.1' not in p.read_text():p.write_text(p.read_text()+'\n'+intro)
p=Path('../README.md')
if '## Motronic Studio 3.1' not in p.read_text():p.write_text(p.read_text().replace('## Motronic Studio 3\n','## Motronic Studio 3.1\n\n[УДК и накопление](Studio7951/README31.md) · [Архив Windows](Studio7951/MotronicStudio31_7951.zip)\n\n## Motronic Studio 3\n',1))
out='MotronicStudio31_7951.zip'
with zipfile.ZipFile('MotronicStudio3_7951.zip') as old,zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as new:
 for n in old.namelist():
  if n.startswith('ENG7951/'):new.writestr(n,old.read(n))
 for f in [*Path('Banks').glob('*.dat'),*map(Path,['README31.md','MotronicStudio31.exe','Studio31.xaml','Catalog3.json','scalar_reads.csv'])]:new.write(f,'Studio7951/'+f.as_posix())
with zipfile.ZipFile(out) as z,tempfile.TemporaryDirectory() as t:
 assert z.testzip() is None
 z.extractall(t)
 p=Path(t)/'Studio7951'
 subprocess.run([p/'MotronicStudio31.exe','--test'],cwd=p,check=True,timeout=30)
 print((p/'test.txt').read_text())
