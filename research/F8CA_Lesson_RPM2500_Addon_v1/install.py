#!/usr/bin/env python3
"""Create an additive F8CA host in a fresh directory from exact RPM and M8 ZIPs."""
import argparse,hashlib,io,json,re,stat,zipfile
from pathlib import Path,PurePosixPath
BASE=Path(__file__).resolve().parent
RPM="d342571d2b480f7450bc9c865f422ceeb7bb6d0a893c2d380bcb55008bc58f12"
HOST="6b436f93ce68b79b78626a3e0cddc89c4ee0f38851597a75668dfa13ea2a90be"
HTML="baeefb8d3ca746c53903a3ea15c2492ec52d39a2fc1170623de2cb95b39c7eb6"
M8="b28849479a23b99c734a998658d496b5fc37af6df525e3b8584b7e1df58dbab8"
OLD_RECEIPT="671fb3a28b8c78cf5481bab0d455a28e900835eceedb3f5445a81ac2b614d29d"
CAP=4*1024*1024
ASSET_ROLES=("f8ca_vm_fixed","scenario.json","input_tape.csv")
def want(ok,m):
    if not ok:raise ValueError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def inventory(blobs):
    return {k:{"bytes":len(b),"sha256":sha(b)} for k,b in sorted(blobs.items())}
def files_from_zip(path,cap,pin):
    with path.open("rb") as f:data=f.read(cap+1)
    want(len(data)<=cap and sha(data)==pin,"EXACT_INPUT_ZIP_REQUIRED:"+path.name)
    out={}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        infos=z.infolist()
        want(0<len(infos)<=256 and sum(i.file_size for i in infos)<=16*1024*1024,"ZIP_TOTAL_OR_ROLE_LIMIT")
        for i in infos:
            n=i.filename
            pure=PurePosixPath(n)
            want(not (n in out or i.is_dir() or i.flag_bits&1 or pure.is_absolute() or
                      ".." in pure.parts or n!=pure.as_posix() or "\\" in n or
                      i.file_size>CAP or stat.S_ISLNK(i.external_attr>>16)),"EXACT_SAFE_ZIP_MEMBER")
            with z.open(i) as f:b=f.read(CAP+1)
            want(len(b)==i.file_size,"MEMBER_SIZE")
            out[n]=b
    return out
def manifest(data,k):
    txt=data[k].decode("ascii")
    parsed={}
    for line in txt.splitlines():
        h,n=line.split("  ",1)
        n=n.removeprefix("./")
        want(re.fullmatch("[0-9a-f]{64}",h) and n not in parsed,"UPSTREAM_MANIFEST_LINE")
        parsed[n]=h
    want(parsed=={n:sha(b) for n,b in data.items() if n!=k},"UPSTREAM_MANIFEST_MISMATCH")
def once(s,a,b):
    want(s.count(a)==1,"HOST_PATCH_ANCHOR:"+a)
    return s.replace(a,b,1)
def patch_host(data):
    want(sha(data)==HOST,"RPM_EXACT_HOST_SOURCE")
    s=data.decode("utf-8")
    s=once(s,"import f20a_lesson\n","import f20a_lesson\nimport f8ca_lesson\n")
    s=once(s,"LESSON_ROUTES=tuple(f20a_lesson.URI_PREFIX+x for x in f20a_lesson.ROUTES)\n",
        "LESSON_ROUTES=tuple(f20a_lesson.URI_PREFIX+x for x in f20a_lesson.ROUTES)\n"+
        "F8CA_ROUTES=tuple(f8ca_lesson.URI_PREFIX+x for x in f8ca_lesson.ROUTES)\n\n"+
        "def retire(*active):\n    for work in active:work.close()\n")
    s=once(s,"self.path not in FRESH_ROUTES+LESSON_ROUTES:", "self.path not in FRESH_ROUTES+LESSON_ROUTES+F8CA_ROUTES:")
    s=once(s,"        if self.path in LESSON_ROUTES:",'''        if self.path in F8CA_ROUTES:
            try:
                end=self.path.rsplit('/',1)[-1]
                clear=(lambda:retire(self.server.fresh,self.server.lesson)) if end=='run' else None
                out=self.server.f8ca.request(end,config,clear)
                if isinstance(out,bytes):self.send_data(200,out,'application/zip')
                else:self.json(200,out)
            except subprocess.TimeoutExpired:self.fail(504,'Фиксированная F8CA VM не уложилась в лимит.')
            except ValueError as exc:self.fail(409,str(exc))
            except (OSError,RuntimeError,OverflowError):self.fail(503,'Фиксированный опыт F8CA не подтверждён.')
            return
        if self.path in LESSON_ROUTES:''')
    s=once(s,"out=self.server.lesson.request(end,config,self.server.fresh.close if end=='run' else None)",
        "out=self.server.lesson.request(end,config,(lambda:retire(self.server.fresh,self.server.f8ca)) if end=='run' else None)")
    s=once(s,"if endpoint=='run':self.server.lesson.close()",
        "if endpoint=='run':retire(self.server.lesson,self.server.f8ca)")
    s=once(s,"s.lesson=f20a_lesson.Lesson(Path(td),a.rom,a.mask)\n",
        "s.lesson=f20a_lesson.Lesson(Path(td),a.rom,a.mask)\n                s.f8ca=f8ca_lesson.Lesson(Path(td),a.rom,a.mask)\n")
    s=once(s,"                finally:\n                    s.lesson.close()\n                    s.fresh.close()",
        "                finally:\n                    retire(s.f8ca,s.lesson,s.fresh)")
    compile(s,"serve.py","exec")
    return s.encode("utf-8")
def install(base_zip,proof_zip,out):
    base=files_from_zip(base_zip,3*1024*1024,RPM)
    p=files_from_zip(proof_zip,1024*1024,M8)
    manifest(base,"SHA256SUMS.txt");manifest(p,"SHA256SUMS")
    want(sha(base["START_RU.html"])==HTML,"ORIGINAL_HTML_PIN")
    b=p["capture/receipt.json"]
    want(sha(b)==OLD_RECEIPT,"QUALIFICATION_ARCHIVE_RECEIPT")
    a=next(x for x in json.loads(b)["runs"] if x["case"]=="A")
    want(a["mode"]=="stock" and a["exit"]==0 and len(a["members"])==15,"EXACT_CONTROL_ROLE")
    new={"f8ca_lesson.py":(BASE/"f8ca_lesson.py").read_bytes(),
         "f8ca_material/qualification_receipt.json":b,
         "f8ca_material/verify_m8_exact.py":p["verify.py"]}
    for n in ASSET_ROLES:new["f8ca_material/"+n]=p[n]
    for n in a["members"]:
        raw=p["capture/A/"+n]
        want(inventory({n:raw})[n]==a["members"][n],"CONTROL_ARCHIVE_MEMBER_PIN")
        new["f8ca_material/archived_control/"+n]=raw
    want(not set(base)&set(new),"ADD_ONLY_ASSET_ROLES")
    dst={**base,**new,"serve.py":patch_host(base["serve.py"])}
    r={"schema":"motronic405-f8ca-rpm-host-addon-install.v1","upstream_rpm_zip_sha256":RPM,
       "f8ca_qualification_zip_sha256":M8,"original_serve_sha256":HOST,
       "patched_serve_sha256":sha(dst["serve.py"]),"unchanged_html_sha256":HTML,
       "unchanged_original_files":len(base)-2,"added_native_recipe_material":len(new),
       "no_gui_added":True,"no_active_hardware_route":True,"changed_existing":["serve.py","SHA256SUMS.txt"],
       "new_files":inventory(new)}
    dst["f8ca_install_receipt.json"]=(json.dumps(r,sort_keys=True,indent=2)+"\n").encode()
    dst["SHA256SUMS.txt"]="".join(h+"  "+n+"\n" for n,h in sorted(
       (n,sha(b)) for n,b in dst.items() if n!="SHA256SUMS.txt")).encode()
    out.mkdir(exist_ok=False)
    for n,b in dst.items():
        k=out/n;k.parent.mkdir(parents=True,exist_ok=True)
        with k.open("xb") as f:f.write(b)
        if n in ("observer","f20a_material/map_qualified","f8ca_material/f8ca_vm_fixed"):k.chmod(0o500)
    return r
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("rpm-zip","qualification-zip","out"):p.add_argument("--"+key,type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(install(a.rpm_zip,a.qualification_zip,a.out),sort_keys=True,indent=2))
