"""Reproduce offline VM calibration observation in a new empty directory."""
import sys,hashlib,zipfile,subprocess,shutil,json
from pathlib import Path
root=Path(__file__).resolve().parent
if len(sys.argv)!=3:raise SystemExit("python replay.py REV21_WARM.zip NEW_DIRECTORY")
source=Path(sys.argv[1]).resolve();dest=Path(sys.argv[2]).resolve()
assert hashlib.sha256(source.read_bytes()).hexdigest()=="87ad7e33a8ed575811a4f5a6c641c2abc37a485c3100f492a39b3c28154dc689"
dest.mkdir(parents=True,exist_ok=False)
with zipfile.ZipFile(source) as z:
    for n in ("observe.cpp","core58.inc","board.inc","scenario.csv","B20.bin","B25.bin","CFAF.bin","mask.bin"):
        (dest/n).write_bytes(z.read(n))
for n in ("trace_maps.cpp","core_map_observer.inc","commands.txt"):
    shutil.copyfile(root/n,dest/n)
for src,name in (("observe.cpp","original"),("trace_maps.cpp","trace_maps")):
    subprocess.run(["g++","-O2","-std=c++17","-fwrapv","-I",str(dest),str(dest/src),"-o",str(dest/name)],check=True,timeout=120)
for v in ("B20","B25","CFAF"):
    for exe in ("original","trace_maps"):
        d=dest/v/exe;d.mkdir(parents=True)
        p=subprocess.run([str(dest/exe),str(dest/(v+".bin")),str(dest/"mask.bin"),str(dest/"scenario.csv"),str(d),"48000000"],input=(dest/"commands.txt").read_text(),capture_output=True,text=True,timeout=60)
        (d/"receipts.jsonl").write_text(p.stdout);(d/"worker.log").write_text(p.stderr)
        p.check_returncode()
subprocess.run([sys.executable,str(root/"verify_maps.py"),str(source),str(dest),str(dest/"active_maps.json")],check=True,timeout=60)
assert (dest/"active_maps.json").read_bytes()==(root/"active_maps.json").read_bytes(),"report mismatch"
print("Exact report replay PASS")
