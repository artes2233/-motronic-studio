"""Reproduce using the existing accepted Rev21 archive, Linux Python + g++."""
import hashlib,shutil,subprocess,sys,zipfile
from pathlib import Path
here=Path(__file__).resolve().parent
src=Path(sys.argv[1]).resolve();d=Path(sys.argv[2]).resolve()
assert hashlib.sha256(src.read_bytes()).hexdigest()=="87ad7e33a8ed575811a4f5a6c641c2abc37a485c3100f492a39b3c28154dc689"
d.mkdir(parents=True,exist_ok=False)
with zipfile.ZipFile(src) as z:
    for n in ("observe.cpp","core58.inc","board.inc","scenario.csv","B20.bin","B25.bin","CFAF.bin","mask.bin"):
        (d/n).write_bytes(z.read(n))
for n in ("core_map_observer.inc","ignition_observer.cpp","ignition_flow.cpp","commands.txt"):
    shutil.copyfile(here/n,d/n)
for name,cpp in (("control","observe.cpp"),("observer","ignition_observer.cpp"),("flow","ignition_flow.cpp")):
    subprocess.run(["g++","-O2","-std=c++17","-fwrapv","-I",str(d),str(d/cpp),"-o",str(d/name)],check=True,timeout=120)
for v in ("B20","B25","CFAF"):
    for name in ("control","observer","flow"):
        p=d/v/name;p.mkdir(parents=True)
        q=subprocess.run([str(d/name),str(d/(v+".bin")),str(d/"mask.bin"),str(d/"scenario.csv"),str(p),"48000000"],input=(d/"commands.txt").read_text(),capture_output=True,text=True,timeout=60)
        (p/"receipts.jsonl").write_text(q.stdout);(p/"worker.log").write_text(q.stderr);q.check_returncode()
subprocess.run([sys.executable,str(here/"verify.py"),str(d),str(src)],check=True,timeout=60)
assert (d/"report.json").read_bytes()==(here/"report.json").read_bytes()
print("Exact report replay PASS")
