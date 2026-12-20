#!/usr/bin/env python3
"""Create an additive F13A host from exact RPM A/B/A and M11 ZIPs."""
import argparse,hashlib,io,json,re,stat,zipfile
from pathlib import Path,PurePosixPath
BASE=Path(__file__).resolve().parent
RPM="4f220c4b0649b497b3d439e264df88e732ca1234f66cb83ecc411c43b49476f1"
HOST="b7a0bb338efd38189af7077050334362c7838b33d9be6382bacdb07e56dc56c4"
HTML="b14e4f63d589f479bf856335b7d82d1d6e9f65473d4ec6be8c6b5e555d122079"
M11="4b8014dda96c0eb2d73d4628848545f4c275f8f8653de566dfb2132776c01501"
OLD_RECEIPT="9b4ed6ad01dc475a2352cf3d32d7d09ff26be27d5b70261aa3893a8bbf219555"
CAP=4*1024*1024
ASSET_ROLES=("f13a_observer","input_tape.csv")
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
    want(sha(data)==HOST,"RPM_ABA_EXACT_HOST_SOURCE")
    s=data.decode("utf-8")
    s=once(s,"import f8ca_lesson\n","import f8ca_lesson\nimport f13a_lesson\n")
    s=once(s,"F8CA_ROUTES=tuple(f8ca_lesson.URI_PREFIX+x for x in f8ca_lesson.ROUTES)\n",
           "F8CA_ROUTES=tuple(f8ca_lesson.URI_PREFIX+x for x in f8ca_lesson.ROUTES)\n"+
           "F13A_ROUTES=tuple(f13a_lesson.URI_PREFIX+x for x in f13a_lesson.ROUTES)\n")
    s=once(s,"self.path not in FRESH_ROUTES+LESSON_ROUTES+F8CA_ROUTES:",
             "self.path not in FRESH_ROUTES+LESSON_ROUTES+F8CA_ROUTES+F13A_ROUTES:")
    s=once(s,"        if self.path in F8CA_ROUTES:",'''        if self.path in F13A_ROUTES:
            try:
                end=self.path.rsplit('/',1)[-1]
                clear=(lambda:retire(self.server.fresh,self.server.lesson,self.server.f8ca)) if end=='run' else None
                out=self.server.f13a.request(end,config,clear)
                if isinstance(out,bytes):self.send_data(200,out,'application/zip')
                else:self.json(200,out)
            except subprocess.TimeoutExpired:self.fail(504,'Фиксированная F13A VM не уложилась в лимит.')
            except ValueError as exc:self.fail(409,str(exc))
            except (OSError,RuntimeError,OverflowError):self.fail(503,'Фиксированный опыт F13A не подтверждён.')
            return
        if self.path in F8CA_ROUTES:''')
    s=once(s,"clear=(lambda:retire(self.server.fresh,self.server.lesson)) if end=='run' else None",
              "clear=(lambda:retire(self.server.fresh,self.server.lesson,self.server.f13a)) if end=='run' else None")
    s=once(s,"(lambda:retire(self.server.fresh,self.server.f8ca)) if end=='run' else None)",
             "(lambda:retire(self.server.fresh,self.server.f8ca,self.server.f13a)) if end=='run' else None)")
    s=once(s,"if endpoint=='run':retire(self.server.lesson,self.server.f8ca)",
             "if endpoint=='run':retire(self.server.lesson,self.server.f8ca,self.server.f13a)")
    s=once(s,"s.f8ca=f8ca_lesson.Lesson(Path(td),a.rom,a.mask)\n",
             "s.f8ca=f8ca_lesson.Lesson(Path(td),a.rom,a.mask)\n                s.f13a=f13a_lesson.Lesson(Path(td),a.rom,a.mask)\n")
    s=once(s,"retire(s.f8ca,s.lesson,s.fresh)","retire(s.f13a,s.f8ca,s.lesson,s.fresh)")
    compile(s,"serve.py","exec")
    return s.encode("utf-8")

def install(base_zip,proof_zip,out):
    base=files_from_zip(base_zip,3*1024*1024,RPM)
    p=files_from_zip(proof_zip,1024*1024,M11)
    manifest(base,"SHA256SUMS.txt");manifest(p,"SHA256SUMS")
    want(sha(base["START_RU.html"])==HTML,"ORIGINAL_RPM_ABA_HTML_PIN")
    b=p["capture/receipt.json"]
    want(sha(b)==OLD_RECEIPT,"F13A_QUALIFICATION_ARCHIVE_RECEIPT_PIN")
    a=next(x for x in json.loads(b)["runs"] if x["case"]=="A")
    want(a["mode"]=="stock" and a["exit_code"]==0 and len(a["members"])==10,"F13A_EXACT_CONTROL_ROLE")
    new={"f13a_lesson.py":(BASE/"f13a_lesson.py").read_bytes(),
         "f13a_material/qualification_receipt.json":b,
         "f13a_material/qualified_native_checker.py":p["f13a_native.py"]}
    for n in ASSET_ROLES:new["f13a_material/"+n]=p[n]
    for n in a["members"]:
        raw=p["capture/A/"+n]
        want(inventory({n:raw})[n]==a["members"][n],"F13A_CONTROL_ARCHIVE_MEMBER_PIN")
        new["f13a_material/archived_control/"+n]=raw
    want(not set(base)&set(new),"ADD_ONLY_ASSET_ROLES")
    dst={**base,**new,"serve.py":patch_host(base["serve.py"])}
    report={"schema":"motronic405-f13a-rpm-aba-host-addon-install.v1","upstream_rpm_aba_zip_sha256":RPM,
       "f13a_qualification_zip_sha256":M11,"original_serve_sha256":HOST,
       "patched_serve_sha256":sha(dst["serve.py"]),"unchanged_html_sha256":HTML,
       "unchanged_original_files":len(base)-2,"added_native_recipe_material":len(new),
       "no_gui_added":True,"no_active_hardware_route":True,"changed_existing":["serve.py","SHA256SUMS.txt"],
       "new_files":inventory(new)}
    dst["f13a_install_receipt.json"]=(json.dumps(report,sort_keys=True,indent=2)+"\n").encode()
    dst["SHA256SUMS.txt"]="".join(h+"  "+n+"\n" for n,h in sorted(
        (n,sha(b)) for n,b in dst.items() if n!="SHA256SUMS.txt")).encode()
    out.mkdir(exist_ok=False)
    for n,b in dst.items():
        k=out/n;k.parent.mkdir(parents=True,exist_ok=True)
        with k.open("xb") as f:f.write(b)
        if n in ("observer","f20a_material/map_qualified","f8ca_material/f8ca_vm_fixed","f13a_material/f13a_observer"):
            k.chmod(0o500)
    return report
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("rpm-aba-zip","qualification-zip","out"):p.add_argument("--"+key,type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(install(a.rpm_aba_zip,a.qualification_zip,a.out),sort_keys=True,indent=2))
