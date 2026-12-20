import hashlib,sys,zipfile,subprocess,resource,shutil
from pathlib import Path
here=Path(__file__).resolve().parent
src,rom,mask,d=map(lambda x:Path(x).resolve(),sys.argv[1:])
def check(p,h):assert hashlib.sha256(p.read_bytes()).hexdigest()==h
check(src,"500f7b7acfc50fabc7f4dc3598d88916b7b283607549f53f3689fd10f55dff30")
check(rom,"57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822")
check(mask,"5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8")
d.mkdir(exist_ok=False,parents=True)
with zipfile.ZipFile(src) as z:
    for n in ("core58.inc","board.inc","bounded.inc","base.csv","aba.csv"):
        (d/n).write_bytes(z.read(n))
shutil.copyfile(rom,d/"B25.bin");shutil.copyfile(mask,d/"mask.bin")
shutil.copyfile(here/"fuel_observer.cpp",d/"fuel_observer.cpp")
subprocess.run(["g++","-O2","-std=c++17","-I",str(d),str(d/"fuel_observer.cpp"),"-o",str(d/"fuel_observer")],check=True,timeout=120)
def limits():
    resource.setrlimit(resource.RLIMIT_CPU,(12,12))
    resource.setrlimit(resource.RLIMIT_AS,(768*1024*1024,768*1024*1024))
    resource.setrlimit(resource.RLIMIT_FSIZE,(4*1024*1024,4*1024*1024))
for case in ("base","aba"):
    o=d/case;o.mkdir()
    p=subprocess.run([str(d/"fuel_observer"),str(d/"B25.bin"),str(d/"mask.bin"),str(d/(case+".csv")),str(o),"36000000"],capture_output=True,text=True,timeout=16,preexec_fn=limits)
    (d/(case+".log")).write_text(p.stdout+p.stderr);p.check_returncode()
subprocess.run([sys.executable,str(here/"verify.py"),str(d),str(src)],check=True,timeout=30)
assert (d/"report.json").read_bytes()==(here/"report.json").read_bytes()
print("Exact report replay PASS")
