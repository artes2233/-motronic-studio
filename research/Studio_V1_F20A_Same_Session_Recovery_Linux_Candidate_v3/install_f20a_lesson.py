#!/usr/bin/env python3
"""Install the exact F20A sidecar into a fresh copy of merged MVP03, never in place."""
from pathlib import Path
import argparse, hashlib, io, stat, zipfile
import f20a_lesson as lesson

HERE=Path(__file__).resolve().parent
SERVE_SHA="f5726a7f64ffd5871d84e6686febba79c595228a4dfca02d30f5f34d5b9a6831"
PAGE_SHA="d5225fd0754adece20ae2722fd629d6ad1f4638e30c79ed60e01012f3891532b"
ADAPTER_SHA="fd916af8d4adbc3caa8de0d7e602e12ebceb046023e3cd16914220939f193bce"
BASE_MEMBERS=("START_RU.html","observer","fresh_bridge.py","full_journal_shared.py",
              "native_ui_window_shared.py","run405.py")
def fixed_zip(p,pin):
    b=lesson.sealed(p,4*1024*1024,pin)
    z=zipfile.ZipFile(io.BytesIO(b))
    names=[i.filename for i in z.infolist()]
    if len(set(names))!=len(names) or z.testzip() is not None:raise ValueError("upstream ZIP validity")
    return z
def read_member(z,n,cap=4*1024*1024):
    i=z.getinfo(n)
    if i.file_size>cap or stat.S_ISLNK(i.external_attr>>16) or i.flag_bits&1:
        raise ValueError("invalid member "+n)
    with z.open(i) as f:b=f.read(cap+1)
    if len(b)!=i.file_size:raise ValueError("unexpected ZIP size "+n)
    return b
def swap(s,a,b):
    if s.count(a)!=1:raise ValueError("exact server anchor missing")
    return s.replace(a,b,1)
def wiring(serve):
    if lesson.sha(serve)!=SERVE_SHA:raise ValueError("merged host SHA mismatch")
    s=serve.decode("utf-8")
    s=swap(s,"import fresh_bridge\n","import fresh_bridge\nimport f20a_lesson\n")
    s=swap(s,"class LocalServer(HTTPServer):",
        "LESSON_ROUTES=tuple(f20a_lesson.URI_PREFIX+x for x in f20a_lesson.ROUTES)\n\nclass LocalServer(HTTPServer):")
    s=swap(s,"if self.path not in FRESH_ROUTES:","if self.path not in FRESH_ROUTES+LESSON_ROUTES:")
    # This dispatch runs only after the original exact localhost, Origin,
    # token, Content-Type, length and duplicate-free JSON checks.
    s=swap(s,"        if self.path in FRESH_ROUTES:",
    '''        if self.path in LESSON_ROUTES:
            try:
                end=self.path.rsplit('/',1)[-1]
                out=self.server.lesson.request(end,config,self.server.fresh.close if end=='run' else None)
                if isinstance(out,bytes):
                    self.send_data(200,out,'application/zip')
                else:
                    self.json(200,out)
            except subprocess.TimeoutExpired:self.fail(504,'Фиксированный F20A VM не уложился в лимит.')
            except ValueError as exc:self.fail(409,str(exc))
            except (OSError,RuntimeError,OverflowError):self.fail(503,'Фиксированный урок F20A не подтверждён.')
            return
        if self.path in FRESH_ROUTES:''')
    s=swap(s,"                if endpoint=='release':",
        "                if endpoint=='run':self.server.lesson.close()\n                if endpoint=='release':")
    s=swap(s,"                print('http://'+s.host+'/',flush=True)",
        "                s.lesson=f20a_lesson.Lesson(Path(td),a.rom,a.mask)\n                print('http://'+s.host+'/',flush=True)")
    s=swap(s,"                    s.fresh.close()","                    s.lesson.close()\n                    s.fresh.close()")
    return s.encode("utf-8")
def install(a,out):
    adapter=lesson.sealed(HERE/"f20a_lesson.py",128*1024,ADAPTER_SHA)
    with fixed_zip(a.merged,lesson.ORIGIN_MERGED_SHA) as old, fixed_zip(a.qualification,lesson.PROOF_SHA) as proof:
        base={n:read_member(old,n) for n in BASE_MEMBERS}
        if lesson.sha(base["START_RU.html"])!=PAGE_SHA:raise ValueError("merged page SHA mismatch")
        base["serve.py"]=read_member(old,"serve.py")
        base["serve_with_f20a_lesson.py"]=wiring(base["serve.py"])
        base["f20a_lesson.py"]=adapter
        pinned={n:read_member(proof,n) for n in ("verify_experiment.py","scenario.json","input_tape.csv","map_qualified")}
        pinned["qualification_launch_receipts.json"]=read_member(proof,"evidence/launch_receipts.json")
        for n in lesson.NATIVE_FILES:
            pinned["archived_control/"+n]=read_member(proof,"evidence/A/"+n)
    out.mkdir(mode=0o700,exist_ok=False)
    root=out/"f20a_material";root.mkdir(mode=0o700);(root/"archived_control").mkdir(mode=0o700)
    for k,b in base.items():
        p=out/k;lesson.write(p,b);p.chmod(0o500 if k=="observer" else 0o400)
    for k,b in pinned.items():
        p=root/k;lesson.write(p,b);p.chmod(0o500 if k=="map_qualified" else 0o400)
    report=lesson.describe({**base,**{"f20a_material/"+n:b for n,b in pinned.items()}})
    lesson.write(out/"installed_files.json",lesson.canon(report))
    print("PASS exact merged server copy with additive one-cell F20A endpoints")
    print("Original merged HTML",PAGE_SHA)
    print("Patched local host",lesson.sha(base["serve_with_f20a_lesson.py"]))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--merged",required=True,type=Path);p.add_argument("--qualification",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args();install(a,a.out)

