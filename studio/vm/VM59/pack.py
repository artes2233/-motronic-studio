from pathlib import Path as P
import zipfile
z='Motronic_405_VM59_backup.zip'
with zipfile.ZipFile(z,'x',zipfile.ZIP_DEFLATED) as a:
 for pat in ['*.py','*.md','*.csv','*.cpp','*.exe','*.txt','*/diagnostics.csv','*/memory.bin','*/exchange.csv','*/coverage.csv','*/bus.csv','retest/**/*','../VM58/checked/1500-32-0.csv','../VM58/checked/3000-32-2.csv','../VM58/*.inc','../VM56/*.inc','../VM56/input6.bin','../Studio7951/Banks/7951 CFAF.dat','../Studio7951/MotronicStudio43.exe','../Studio7951/Simulator59.cs','../Studio7951/build43.py','../Studio7951/test43.txt']:
  for f in P('.').glob(pat):
   if f.is_file():a.write(f,f.resolve().relative_to(P.cwd().parent))
with zipfile.ZipFile(z) as a:assert a.testzip() is None
for f,p in [('../README.md',''),('../docs/VERIFY_405.md','../')]:
 a=P(f);b=a.read_bytes();i=b.index(b'\n')+1
 a.write_bytes(b[:i]+f'\n[VM59 · диагностика HSI и RST]({p}VM59/MASTER59.md) · [Studio 4.3]({p}Studio7951/MotronicStudio43.exe)\n'.encode()+b[i:])
print('OK')
