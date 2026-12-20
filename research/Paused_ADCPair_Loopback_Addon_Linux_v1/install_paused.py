"""Apply optional M14 paused ADC backend only to the exact accepted M13 release."""
from pathlib import Path,PurePosixPath
import argparse,hashlib,json,stat,zipfile

BASE="fd9e0259833da45e8bff2bc029fdba2505c96f37b1653eb207d3ba21bbd2956b"
HTML="467e226de83f4ae07c9347dd0a59bea53fce3d25db6ab2feeb7d0e2549db8830"
HOST="7aa85b15bd0a2a6f4e27326d63786e0ce4c644784c02b9e7db20fa7c9ada33c1"
ROOT=Path(__file__).resolve().parent
EXE={"observer","f20a_material/map_qualified","f8ca_material/f8ca_vm_fixed","f13a_material/f13a_observer","paused_worker"}

def h(b):return hashlib.sha256(b).hexdigest()
def need(ok,why):
    if not ok:raise ValueError(why)
def one(s,a,b):
    need(s.count(a)==1,"PAUSE_HOST_ANCHOR:"+repr(a[:80]))
    return s.replace(a,b,1)

def host(old):
    need(h(old)==HOST,"PAUSE_EXACT_HOST")
    s=old.decode()
    s=one(s,"import fresh_bridge\n","import fresh_bridge\nimport paused_runtime\nimport paused_contract\n")
    at="class LocalServer(HTTPServer):\n"
    s=one(s,at,at+'''    paused_lab=None
    def service_actions(self):
        if self.paused_lab:self.paused_lab.expire()
''')
    s=one(s,"        try:self.wfile.write(body)\n        except (BrokenPipeError,ConnectionResetError,TimeoutError):pass",
             "        try:self.wfile.write(body);return True\n        except (BrokenPipeError,ConnectionResetError,TimeoutError):return False")
    s=one(s,"        self.send_data(status,data)\n","        return self.send_data(status,data)\n")
    at="        if self.path not in FRESH_ROUTES+LESSON_ROUTES+F8CA_ROUTES+F13A_ROUTES:self.fail(404,'Нет такого ресурса.');return"
    s=one(s,at,'''        extra=tuple(paused_contract.PREFIX+x for x in paused_contract.ROUTES) if self.server.paused_lab else ()
        if self.path not in FRESH_ROUTES+LESSON_ROUTES+F8CA_ROUTES+F13A_ROUTES+extra:self.fail(404,'Нет такого ресурса.');return''')
    at="        if self.headers.get_all('Transfer-Encoding')"
    s=one(s,at,'''        if self.server.paused_lab:
            self.server.paused_lab.expire()
            if self.server.paused_lab.active and self.path not in extra and self.path.endswith('/run'):
                self.fail(409,'PAUSE_RELEASE_BEFORE_SWITCHING');return
'''+at)
    at="        if self.path in F13A_ROUTES:\n"
    s=one(s,at,'''        if self.path in extra:
            try:
                op=self.path.rsplit('/',1)[-1]
                clear=(lambda:retire(self.server.fresh,self.server.lesson,self.server.f8ca,self.server.f13a)) if op=='start' else None
                out=self.server.paused_lab.request(op,config,clear)
                if isinstance(out,bytes):sent=self.send_data(200,out,'application/zip')
                else:sent=self.json(200,out)
                if sent is False:self.server.paused_lab.close()
            except ValueError as exc:self.fail(409,str(exc))
            except (subprocess.TimeoutExpired,TimeoutError):self.fail(504,'PAUSE_WORKER_TIMEOUT')
            except (BrokenPipeError,ConnectionResetError):
                self.server.paused_lab.close()
            except (OSError,RuntimeError,OverflowError):self.fail(503,'PAUSE_WORKER_OR_PROOF_FAILED')
            return
'''+at)
    at="    a=ap.parse_args(argv)\n"
    s=one(s,at,"    ap.add_argument('--paused-lab',action='store_true',help='optional bounded no-UI paused ADC proof')\n"+at)
    at="                print('http://'+s.host+'/',flush=True)\n"
    s=one(s,at,'''                if a.paused_lab:
                    s.paused_lab=paused_runtime.Lab(Path(td),ROOT/'paused_worker',a.rom,a.mask)
'''+at)
    at="                    retire(s.f13a,s.f8ca,s.lesson,s.fresh)\n"
    s=one(s,at,"                    if s.paused_lab:s.paused_lab.close()\n"+at)
    compile(s,"serve.py","exec")
    return s.encode()

def install(base,out):
    need(base.stat().st_size==2827208 and h(base.read_bytes())==BASE,"PAUSE_EXACT_BASE_ZIP")
    with zipfile.ZipFile(base) as z:
        names=z.namelist()
        need(len(names)==len(set(names))==161,"PAUSE_BASE_INVENTORY")
        p={}
        for x in z.infolist():
            n=PurePosixPath(x.filename)
            need(not x.is_dir() and not stat.S_ISLNK(x.external_attr>>16) and not n.is_absolute() and
                 '..' not in n.parts and n.as_posix()==x.filename and x.file_size<8*1024*1024,"PAUSE_SAFE_BASE_MEMBER")
            p[x.filename]=z.read(x)
    sums=p.pop("SHA256SUMS.txt").decode().splitlines()
    need(dict(s.split("  ",1)[::-1] for s in sums)=={k:h(v) for k,v in p.items()} and
         h(p["START_RU.html"])==HTML,"PAUSE_M13_BASE_CHECKSUMS")
    p["serve.py"]=host(p["serve.py"])
    for n in ("paused_runtime.py","paused_contract.py","paused_proof.py"):
        p[n]=(ROOT/n).read_bytes()
    path=ROOT/"paused_worker"
    if (ROOT/"paused_worker.final").is_file():path=ROOT/"paused_worker.final"
    binary=path.read_bytes()
    # Executable pin comes from exact literal in the addon contract; worker modules
    # authenticate it again before Popen. Do not import code from the archive.
    import re
    w=re.search(rb'^WORKER="([a-f0-9]{64})"$',p["paused_contract.py"],re.M)
    need(w is not None and h(binary)==w[1].decode(),"PAUSE_ADDON_WORKER_PIN")
    p["paused_worker"]=binary
    p["pause_install_receipt.json"]=(json.dumps({"schema":"motronic405-paused-addon-install.v1","upstream_sha256":BASE,
          "html_unchanged_sha256":HTML,"patched_host_sha256":h(p["serve.py"]),"worker_sha256":h(binary),
          "only_optional_lab_routes":True,"new_gui":False,"single_loopback_host":True},sort_keys=True,indent=2)+"\n").encode()
    p["SHA256SUMS.txt"]="".join(f"{h(b)}  {n}\n" for n,b in sorted(p.items())).encode()
    out.mkdir(mode=0o700,exist_ok=False)
    for n,b in p.items():
        f=out/n;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b)
        if n in EXE:f.chmod(0o755)
    return {"members":len(p),"files":{k:h(p[k]) for k in ("START_RU.html","serve.py","paused_worker","paused_runtime.py","paused_contract.py","paused_proof.py")}}

if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__);a.add_argument("base",type=Path);a.add_argument("out",type=Path)
    x=a.parse_args();print(json.dumps(install(x.base,x.out),sort_keys=True,indent=2))

