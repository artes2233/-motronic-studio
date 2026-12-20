#!/usr/bin/env python3
"""Install the additive F482 backend into a new directory, never over the active app."""
import argparse,hashlib,io,json,re,stat,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
APP_ZIP="fd9e0259833da45e8bff2bc029fdba2505c96f37b1653eb207d3ba21bbd2956b"
APP_HTML="467e226de83f4ae07c9347dd0a59bea53fce3d25db6ab2feeb7d0e2549db8830"
APP_HOST="7aa85b15bd0a2a6f4e27326d63786e0ce4c644784c02b9e7db20fa7c9ada33c1"
PAUSED_RELEASE_ZIP="a9e74d861abaedeee85409dea782a34dd3273c6c36d1ab7932ad43aac99426ff"
PAUSE_CANDIDATE_HOST="cdae0a7ba05a5d6523d9e547e5ae8a997a38c245742311794653282718fdbd10"
PAUSE_CANDIDATE_HTML="276b2b14f8a1c03bd321079755e00ba08cb9d1363b0a3b6f84ae726d32332328"
RAW_ZIP="46a27a9cb3e91200e7e1a30afac321456d44d88a4bed3a744503eeb8c90dfa29"
QUAL_ZIP="58130cc5bc7ec06f77a8fcd77de7b71574947a370052137cf0b74211095b7c21"
M14_RECEIPT="3f86638d6916e79eca18528f53981573c653f22b039d4b6fc2f2c3214a6b9535"
M14_CHECKER="bdd36c096b856050d29bb9d554f4ffaa6854cddd7170eb1170eb721e25cb7353"
WORKER="503b20ebf51950c12f95d2f62798cca2184774986e141c73601fba49a6514bf4"
TAPE="2b8a3db9e3339c1a85cd49ac5b6057bce3eac80b3a1aa60201700376ca65fc45"
MODULE="2baebabad96e9917afe1e8ce99da69c2d43ab02968951050eb46874aa2bfb4f7"
NAMES={"native_steps.csv","native_access.csv","windows.csv","applied_inputs.csv","summary.txt",
       "view_events.csv","view_reads.csv","ad_chain.csv","ad_compare_steps.csv"}
EXISTING_EXEC={"observer","f20a_material/map_qualified","f8ca_material/f8ca_vm_fixed","f13a_material/f13a_observer","paused_worker"}
NEW_EXEC="f482_material/f482_fixed_observer"
def need(ok,why):
    if not ok:raise ValueError(why)
def sha(x):return hashlib.sha256(x).hexdigest()
def seal(p,cap,expected):
    p=Path(p)
    need(stat.S_ISREG(p.lstat().st_mode),"EXACT_REGULAR_INPUT:"+p.name)
    with p.open("rb") as f:b=f.read(cap+1)
    need(0<len(b)<=cap and sha(b) in ((expected,) if isinstance(expected,str) else expected),"EXACT_INSTALL_INPUT_SHA:"+p.name)
    return b
def item(x):return {"bytes":len(x),"sha256":sha(x)}
def once(s,a,b):
    need(s.count(a)==1,"EXACT_HOST_PATCH_ANCHOR:"+a)
    return s.replace(a,b,1)
def inventory(d):return {n:item(b) for n,b in sorted(d.items())}
def j(b):return json.loads(b)
def safe_zip(path,cap,pin):
    raw=seal(path,cap,pin)
    out={};unc=0
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for i in z.infolist():
            n=i.filename;parts=n.split("/")
            need(n not in out and 0<len(n)<=128 and all(x not in ("",".","..") for x in parts) and
                 re.fullmatch(r"[A-Za-z0-9_.\-/]+",n) and not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16)
                 and not i.flag_bits&1 and i.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED),
                 "EXACT_RELATIVE_ZIP_ROLE:"+n)
            unc+=i.file_size;need(i.file_size<=4*1024*1024 and unc<=16*1024*1024,"EXACT_ZIP_MEMBER_CAP")
            with z.open(i) as f:b=f.read(i.file_size+1)
            need(len(b)==i.file_size,"EXACT_ZIP_MEMBER_SIZE")
            out[n]=b
    return out

def patch_host(host):
    pin=sha(host)
    need(pin in (APP_HOST,PAUSE_CANDIDATE_HOST),"F482_EXACT_HOST_PREIMAGE_NO_GUESS_REBASE")
    paused=pin==PAUSE_CANDIDATE_HOST
    kind="PAUSED_UI_EXACT" if paused else "STABLE_CONFIGURABLE_EXACT"
    s=host.decode("utf-8")
    s=once(s,"import f13a_lesson\n","import f13a_lesson\nimport f482_lesson\n")
    a='F13A_ROUTES=tuple(f13a_lesson.URI_PREFIX+x for x in f13a_lesson.ROUTES)\n'
    s=once(s,a,a+'F482_ROUTES=tuple(f482_lesson.URI_PREFIX+x for x in f482_lesson.ROUTES)\n')
    if paused:
        s=once(s,'+F13A_ROUTES+extra:', '+F13A_ROUTES+F482_ROUTES+extra:')
        s=once(s,"retire(self.server.fresh,self.server.lesson,self.server.f8ca,self.server.f13a)) if op=='start'",
                 "retire(self.server.fresh,self.server.lesson,self.server.f8ca,self.server.f13a,self.server.f482)) if op=='start'")
        need(s.count("self.fail(409,'PAUSE_RELEASE_BEFORE_SWITCHING');return")==1,"F482_EXACT_PAUSE_SWITCH_GATE")
    else:
        s=once(s,'+F13A_ROUTES:self.fail(404','+F13A_ROUTES+F482_ROUTES:self.fail(404')
    a='        if self.path in F13A_ROUTES:\n'
    s=once(s,a,'''        if self.path in F482_ROUTES:
            try:
                end=self.path.rsplit('/',1)[-1]
                def clear():
                    pause=getattr(self.server,'paused_lab',None)
                    if pause is not None and pause.active is not None:
                        raise ValueError('PAUSE_RELEASE_BEFORE_SWITCHING')
                    retire(self.server.fresh,self.server.lesson,self.server.f8ca,self.server.f13a)
                out=self.server.f482.request(end,config,clear if end=='run' else None)
                if isinstance(out,bytes):self.send_data(200,out,'application/zip')
                else:self.json(200,out)
            except subprocess.TimeoutExpired:self.fail(504,'Фиксированная F482 VM не уложилась в лимит.')
            except ValueError as exc:self.fail(409,str(exc))
            except (OSError,RuntimeError,OverflowError):self.fail(503,'Фиксированный опыт F482 не подтверждён.')
            return
'''+a)
    s=once(s,"retire(self.server.fresh,self.server.lesson,self.server.f8ca)) if end=='run'",
             "retire(self.server.fresh,self.server.lesson,self.server.f8ca,self.server.f482)) if end=='run'")
    s=once(s,"retire(self.server.fresh,self.server.lesson,self.server.f13a)) if end=='run'",
             "retire(self.server.fresh,self.server.lesson,self.server.f13a,self.server.f482)) if end=='run'")
    s=once(s,"retire(self.server.fresh,self.server.f8ca,self.server.f13a)) if end=='run'",
             "retire(self.server.fresh,self.server.f8ca,self.server.f13a,self.server.f482)) if end=='run'")
    a="                        self.server.fresh.preflight_engine(config) # reject invalid/replayed plans before retirement\n"
    s=once(s,a+"                    retire(self.server.lesson,self.server.f8ca,self.server.f13a)",
      a+'''                    elif self.server.f482.current is not None:
                        fresh_bridge.render(config) # reject invalid legacy plans before retiring an active F482 lane
                    retire(self.server.lesson,self.server.f8ca,self.server.f13a,self.server.f482)''')
    x="                s.f13a=f13a_lesson.Lesson(Path(td),a.rom,a.mask)\n"
    s=once(s,x,x+"                s.f482=f482_lesson.Lesson(Path(td),a.rom,a.mask)\n")
    s=once(s,"retire(s.f13a,s.f8ca,s.lesson,s.fresh)","retire(s.f482,s.f13a,s.f8ca,s.lesson,s.fresh)")
    return s.encode("utf-8"),kind

def material(raw,qual):
    f=safe_zip(raw,1024*1024,RAW_ZIP);q=safe_zip(qual,256*1024,QUAL_ZIP)
    rb=f["pair_receipt.json"];checker=q["verify_f482.py"]
    need(sha(rb)==M14_RECEIPT and sha(checker)==M14_CHECKER and sha(f["f482_fixed_observer"])==WORKER and
         sha(f["input_tape.csv"])==TAPE and len(f["input_tape.csv"])==73195,"M14_MATERIAL_SOURCE_PINS")
    r=j(rb);A,B=r["runs"]
    need(A["case"]=="A" and A["mode"]=="stock" and A["exit_code"]==0 and B["case"]=="B" and
         B["mode"]=="f482" and B["exit_code"]==0 and set(A["native"])==set(B["native"])==NAMES,"EXACT_M14_CONTROL_ROLE")
    new={"f482_lesson.py":seal(HERE/"f482_lesson.py",128*1024,MODULE),
         "f482_material/input_tape.csv":f["input_tape.csv"],NEW_EXEC:f["f482_fixed_observer"],
         "f482_material/qualification_receipt.json":rb,"f482_material/qualified_native_checker.py":checker}
    for n,v in A["native"].items():
        b=f["A/native/"+n];need(item(b)==v,"M14_ARCHIVED_A_MEMBER:"+n)
        new["f482_material/archived_control/"+n]=b
    need({"f482_material/archived_control/"+n for n in NAMES}=={n for n in new if "/archived_control/" in n} and
         all("/B/" not in n and not n.endswith(".bin") for n in new),"F482_NO_INSTALLED_B_OR_ROM")
    return new

def build(base_zip,raw,qual,out):
    src=safe_zip(base_zip,4*1024*1024,(APP_ZIP,PAUSED_RELEASE_ZIP))
    before=sha(src["serve.py"]);html=sha(src["START_RU.html"])
    need((len(src),html,before) in ((161,APP_HTML,APP_HOST),(192,PAUSE_CANDIDATE_HTML,PAUSE_CANDIDATE_HOST)),
         "EXACT_CONFIGURABLE_OR_PAUSED_PREIMAGE")
    base_pin=APP_ZIP if before==APP_HOST else PAUSED_RELEASE_ZIP
    new=material(raw,qual);need(not set(src)&set(new),"NO_OVERWRITE_EXISTING_APP_PATHS")
    host,kind=patch_host(src["serve.py"])
    dst={**src,**new,"serve.py":host}
    rep={"schema":"motronic405-f482-host-addon-install.v1","preimage_kind":kind,
         "base_app_sha256":base_pin,"base_host_before_sha256":before,"host_after_sha256":sha(host),
         "html_unchanged_sha256":html,"M14_raw_sha256":RAW_ZIP,"M14_qualification_sha256":QUAL_ZIP,
         "existing_roles_unchanged":len(src)-2,"modified_existing":["serve.py","SHA256SUMS.txt"],
         "added_roles":inventory(new),"ui_changed":False,"B_trace_installed":False,"pause_eviction_allowed":False}
    dst["f482_install_receipt.json"]=(json.dumps(rep,sort_keys=True,indent=2)+"\n").encode("ascii")
    dst["SHA256SUMS.txt"]="".join(f"{sha(b)}  {n}\n" for n,b in sorted(dst.items()) if n!="SHA256SUMS.txt").encode()
    out.mkdir(exist_ok=False,mode=0o700)
    for n,b in dst.items():
        p=out/n;p.parent.mkdir(exist_ok=True,parents=True)
        with p.open("xb") as f:f.write(b)
        if n in EXISTING_EXEC|{NEW_EXEC}:p.chmod(0o500)
    return rep

def rebase_host(before,out):
    raw=seal(before,128*1024,PAUSE_CANDIDATE_HOST)
    host,kind=patch_host(raw)
    with out.open("xb") as f:f.write(host)
    return {"preimage_kind":kind,"before":PAUSE_CANDIDATE_HOST,"after":sha(host),
            "html_before_and_after":PAUSE_CANDIDATE_HTML,"does_not_change_active_host":True}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    x=p.add_subparsers(dest="op",required=True)
    b=x.add_parser("install")
    for n in ("base-zip","raw-zip","qualification-zip","out"):b.add_argument("--"+n,type=Path,required=True)
    rb=x.add_parser("rebase-host")
    for n in ("before","out"):rb.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    out=build(a.base_zip,a.raw_zip,a.qualification_zip,a.out) if a.op=="install" else rebase_host(a.before,a.out)
    print(json.dumps(out,sort_keys=True,indent=2))
