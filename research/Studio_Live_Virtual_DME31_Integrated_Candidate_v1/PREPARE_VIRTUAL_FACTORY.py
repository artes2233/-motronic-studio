#!/usr/bin/env python3
"""Prepare the same exact, isolated three-read VM provider for this Studio copy."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import runpy
import subprocess
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parent
REFS={
 "archive":"982f58ec9521581c1c0721b0af1cc8267af83a7a3a10832aebf193a6fc699f18",
 "page":"f1644d9acfe2116d1602d32bb872068d4401bb40a98920570b97735c4a2b87d2",
 "controller":"46d9cf158b39c08012f35d4d0439b77de4c4346b5e0f148815245fc514c15736",
 "worker":"11d6164d0d1b0674a4ec7131b81ea9c1da6a63ab21048fc10cb1b5a7f751deb4",
 "core":"310f70a410221ac1e85f99863751246ea4eaf622f34eeb5e2c1ac9d65772da9f",
 "fixture":"8e6e373ad501cf9d3489d56da611cdde9ecd6b4b83f82f6171d079f1ca653cf8"
}
PROJECT={
 "stock25/b25/7951.bin":"57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822",
 "Motronic_405_Workbench_Engine_Mode_Matrix_v1.zip":"b23f7b7919959330cc9d405a494cbde6deb833bc4cdbed1756d0b7a12882528a",
 "Motronic_405_B25_C4_Sealed_Standard_DME31_Witness_v1.zip":"193270934402e0fb756286337bb7351fecfbb02e49eb53b99fc5e7399933f855"
}
ZERO={
 "7951_B25_DUAL_KLINE_BOOTWIN_ZERO_CAL.bin":"f0ddb26d396827a4e8e8911abcc824057a2149f74b69284499ce6bb1d63f88fb",
 "7951_B25_DUAL_KLINE_BOOTWIN_ZERO_CAL_2400.bin":"e62e9639cb24aa6c75d82a887851bebdf4169a388ce93aae2631c212c6382184"
}
GUARDED_SOURCE=("late_read_only.py","late_kernel_fragment.txt","attest.py")
def h(data):return sha256(data).hexdigest()
def need(condition,reason):
 if not condition:raise ValueError(reason)
def take(p,d):
 need(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<(2<<20),"BAD_INPUT_FILE:"+p.name)
 b=p.read_bytes();need(h(b)==d,"INPUT_SHA:"+p.name);return b
def write(p,d):
 p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
 with p.open("xb") as f:f.write(d)
 p.chmod(0o400)

def main():
 a=ArgumentParser(description=__doc__)
 a.add_argument("--source-zip",required=True,type=Path)
 a.add_argument("--workspace",required=True,type=Path)
 a.add_argument("--zero-input-dir",required=True,type=Path)
 a.add_argument("--out",required=True,type=Path)
 a.add_argument("--inspect-only",action="store_true")
 opt=a.parse_args()
 page=take(ROOT/"START_RU.html",REFS["page"])
 ctl=take(ROOT/"RUN_VIRTUAL_FACTORY.py",REFS["controller"])
 take(opt.source_zip,REFS["archive"])
 project={n:take(opt.workspace/n,hx) for n,hx in PROJECT.items()}
 zero={n:take(opt.zero_input_dir/n,hx) for n,hx in ZERO.items()}
 need(all(len(b)==32768 for b in zero.values()),"ZERO_FORMAT")
 with ZipFile(opt.source_zip) as z:
  need(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),"SOURCE_ZIP_CRC")
  sums={row.split(maxsplit=1)[1]:row.split(maxsplit=1)[0] for row in z.read("SHA256SUMS.txt").decode().splitlines()}
  need(set(sums)==set(z.namelist())-{"SHA256SUMS.txt"} and all(h(z.read(n))==hx for n,hx in sums.items()),"SOURCE_MEMBER_PINS")
  source={k:z.read(k) for k in GUARDED_SOURCE}
  build=z.read("build_receipt.json")
  prior=json.loads(build)
  need(prior["worker_sha256"]==REFS["worker"] and prior["source_sha256"]==REFS["core"] and
       prior["fixture_sha256"]==REFS["fixture"],"PUBLISHED_PROFILE_PINS")
 if opt.inspect_only:
  print(json.dumps({"result":"EXACT_PROVISION_INPUTS","no_files_changed":True,"no_vm_started":True}))
  return
 compiler=subprocess.check_output(["/usr/bin/g++","-dumpfullversion"],env={"PATH":"/usr/bin:/bin","LC_ALL":"C"},timeout=5)
 need(compiler.strip()==b"14.2.0","QUALIFIED_COMPILER_REQUIRED")
 d=opt.out.resolve()
 d.mkdir(mode=0o700)
 for path,b in (("START_RU.html",page),("RUN_VIRTUAL_FACTORY.py",ctl),("control/Published_Build_Receipt.json",build)):
  write(d/path,b)
 for n,b in project.items():write(d/"project"/n,b)
 for n,b in zero.items():write(d/"zero-input"/n,b)
 for n,b in source.items():
  write(d/"sealed-source"/n,b);write(d/"preflight"/n,b)
 # This is only the earlier isolated compiler gate, no guest, no file with firmware is bound to it.
 m=runpy.run_path(str(d/"preflight"/"late_read_only.py"),run_name="qualified_build_only")
 base,rom,r3,tape,expected,wire=m["baselines"](d/"project")
 code=m["gen_cpp"](r3,tape)
 need(h(code)==REFS["core"] and h(m["jsonstr"](tape).encode())==REFS["fixture"],"SEALED_SOURCE_AND_TAPE")
 worker=m["build_case"](base,code,tape)
 need(h(worker)==REFS["worker"] and json.loads((d/"preflight"/"build_receipt.json").read_bytes())==prior,"EXACT_NATIVE_WORKER_REQUIRED")
 print(json.dumps({"result":"PREPARED_VIRTUAL_READ_ONLY","worker_sha256":h(worker),"guest_started":False}))

if __name__=="__main__":main()
