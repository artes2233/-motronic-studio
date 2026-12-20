import hashlib, pathlib, sqlite3, subprocess, sys, tempfile, zipfile
from pathlib import Path
assert len(sys.argv)==6, 'usage: reproduce.py DOT09.zip VM59.zip KB16.sqlite B20.bin B25.bin'
paths=[Path(x).resolve() for x in sys.argv[1:]]
expected=['99a9999995528f776ddddd9f32197f7f109cc09c0608af610c8da3ad9a767f94','48f50faad553fffb80f69ef9824a63e45e120ea25f0af8bbb6fa52a2ebcf85b3','346ca1426e646b8bf2207ca73d997e6479f9bdb52e847f3b8550ca691ac01f2a','e211d46693c03002f74ff6abf4e817d5052e3d758e60141bd312881912644c44','57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822']
for p,h in zip(paths,expected):
 got=hashlib.sha256(p.read_bytes()).hexdigest(); print(p.name,got,flush=True); assert got==h
with sqlite3.connect(paths[2].as_uri()+'?mode=ro',uri=True) as c:
 assert c.execute('PRAGMA integrity_check').fetchall()==[('ok',)]
 assert not c.execute('PRAGMA foreign_key_check').fetchall()
 print('KB16 integrity and foreign keys OK',flush=True)
with tempfile.TemporaryDirectory(prefix='fuel59_09_') as d:
 d=Path(d)
 with zipfile.ZipFile(paths[0]) as z:
  for n,h in [('core58.inc','b9aa4d3c9cfd55e37d5bda422890faa5042046c8385f3c193d998844861b1308'),('board.inc','43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b')]:
   b=z.read(n); assert hashlib.sha256(b).hexdigest()==h;(d/n).write_bytes(b)
 for name in ['test','link']:
  (d/(name+'.cpp')).write_bytes(Path(__file__).with_name(name+'.cpp').read_bytes())
  cmd=['g++','-std=c++17','-O2',str(d/(name+'.cpp')),'-o',str(d/name)]
  print('BUILD',name,flush=True);subprocess.run(cmd,check=True)
  for rom in paths[3:]:
   print('RUN',name,rom.name,flush=True);subprocess.run([str(d/name),str(rom)],check=True)
