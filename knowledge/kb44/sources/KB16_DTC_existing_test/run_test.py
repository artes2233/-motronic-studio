import pathlib,hashlib,subprocess,sys,json,zipfile,tempfile
p=pathlib.Path; H=lambda b:hashlib.sha256(b).hexdigest();w=p(__file__).parent;f=p(sys.argv[1]); hashes=json.loads((w/'input_hashes.json').read_text());
for name,h in hashes.items():assert H((f/name).read_bytes())==h
with tempfile.TemporaryDirectory() as td:
 t=p(td); z=zipfile.ZipFile(f/'Motronic_405_VM59_backup.zip');z.extract('VM58/core58.inc',t);z.extract('VM58/board.inc',t);assert H((t/'VM58/core58.inc').read_bytes())=='d5ed971dea3aaf550b9787de79f3905cb1513ae0d2ce756218e0a3844b987c50';assert H((t/'VM58/board.inc').read_bytes())=='43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b';subprocess.run(['g++','-O2','-std=c++17','-I',str(t/'VM58'),str(w/'existing_dtc.cpp'),'-o',str(t/'test')],check=True)
 for name in hashes:
  if name.endswith('.bin'):subprocess.run([str(t/'test'),str(f/name)],check=True)
