#!/usr/bin/env python3
"""Offline exact parity for M14 actual checkpoint and additive final app."""
import argparse,io,json,re,stat,zipfile,importlib.util,tempfile
from pathlib import Path
from unittest.mock import patch
from native_adc_same_run import H,need
from verify_pause_actual import strict_json,pin

CHECKPOINT="7bbba70cf62a0be636809f5b8922135115782147d810195742185ec0e6d99bf7"
CAPTURE="59463be8ef3fbeb0cbb24caa4983c27a92e48a45ca56ede7e4c8764eae1c10e8"
RECEIPT="4717c1228eb4ac094b62723bad984cf428c525e1d24f333cd19ab8e71805619c"
BASE="fd9e0259833da45e8bff2bc029fdba2505c96f37b1653eb207d3ba21bbd2956b"
APPPINS={
 "START_RU.html":"467e226de83f4ae07c9347dd0a59bea53fce3d25db6ab2feeb7d0e2549db8830",
 "serve.py":"9a5ba3f9e09f2f4db65337eb037fac4b771ed6b3b8b6af05ebd913f0242e72e6",
 "paused_contract.py":"daadde178b094a044cdbba316648fb8f27d91b7b41a55a2b25d8759febfe3195",
 "paused_proof.py":"31b88a08844783d17fea8097c56e8e1f48588a59e80bb608f074c919e44ae941",
 "paused_runtime.py":"4ed9d1a4e4c37722da7d31280a57334eb783fcaf8541984fc8b1b6eae76bda7c",
 "paused_worker":"db7896492b7f4e5bfc1406010757b331cf8a4181e8b28330407b36f51babed29"}
SHA_FILE="SHA256SUMS.txt"
CHECKROLES={"actual_http_transcript.json","actual_postpause_choice.json","actual_ready.json","actual_seal_response.json",
 "capture.zip","checkpoint_application_pins.json","external_proc.json","launcher_receipt.json","test_summary.json"}
INDEPENDENT={
 "pause_actual_result.json":"bf5c56204007fded6c7070a7d9172a01beccc119e615a5b87564aea6bb221cef",
 "pause_gate_result.json":"c7ed1966b4dd9f5d6d8df8f6e326991bf3cbd49a8c1a923c5c74547e449d993b",
 "pause_preflight.json":"917a3576de7093123be81f854bc3a4d7a69d3d137d5b383b109d6711a79bb66c"}

def zipped(path,sha,cap,entries):
    b=pin(path,sha,cap)
    z=zipfile.ZipFile(io.BytesIO(b))
    xs=z.infolist();names={i.filename for i in xs}
    need(len(names)==len(xs) and len(xs)<=entries and SHA_FILE in names,"exact ZIP roles, no duplicate entry")
    need(sum(i.file_size for i in xs)<=64*1024*1024 and all(
         not i.filename.startswith("/") and "\\" not in i.filename and
         all(w not in ("",".","..") for w in i.filename.split("/")) and
         not i.filename.lower().endswith(".bin") and not stat.S_ISLNK(i.external_attr>>16)
         for i in xs),"bounded regular release files, no ROM binaries or path alias")
    inv={}
    for x in z.read(SHA_FILE).decode("ascii").splitlines():
        m=re.fullmatch(r"([0-9a-f]{64}) [ *](.+)",x)
        need(m is not None and m[2] not in inv,"closed checksum inventory")
        inv[m[2]]=m[1]
    need(set(inv)==names-{SHA_FILE} and z.testzip() is None and
         all(H(z.read(key))==val for key,val in inv.items()),"exact ZIP CRC and manifest hashes for every payload")
    return z,inv,len(b)

def checkpoint(a):
    z,s,size=zipped(a.checkpoint,CHECKPOINT,512*1024,12)
    need(set(s)==CHECKROLES and s["capture.zip"]==CAPTURE and s["launcher_receipt.json"]==RECEIPT,
         "exact frozen detached checkpoint roles")
    pins=strict_json(z.read("checkpoint_application_pins.json"))
    need(pins["components"]==APPPINS and pins["upstream_app_sha256"]==BASE and
         pins["detached_receipt_sha256"]==RECEIPT and pins["raw_capture_sha256"]==CAPTURE,
         "checkpoint pins exactly correspond to independently reviewed installed backend")
    for n in CHECKROLES-{"checkpoint_application_pins.json"}:
        need(pin(a.proof/n,s[n],1024*1024)==z.read(n),"loose imported supervisor/VM evidence parity: "+n)
    for n,h in APPPINS.items(): pin(a.installed/n,h,6*1024*1024)
    t=strict_json(z.read("actual_http_transcript.json"))
    ready=[x for x in t if x["op"]=="start" and x["status"]==200]
    need(len(ready)==1 and next(x for x in t if x["status"]==200)==ready[0] and
         ready[0]["response"]==strict_json(z.read("actual_ready.json")),"exact first READY return, single accepted start")
    result={"checkpoint_sha256":CHECKPOINT,"bytes":size,"crc_members":len(s)+1,"payload_sha256_checks":len(s),
         "same_loose_supervisor_and_capture_roles":sorted(CHECKROLES-{"checkpoint_application_pins.json"}),
         "capture_sha256":CAPTURE,"receipt_sha256":RECEIPT,"installed_runtime_pins":APPPINS,
         "proof_reopened_no_new_worker":True}
    return result,s

def release(a,s):
    z,inv,size=zipped(a.release,a.release_sha,8*1024*1024,300)
    old,b,_=zipped(a.base,BASE,8*1024*1024,230)
    need(len(inv)==33 and not {"START_RU.html","serve.py"}&set(inv),"scoped addon archive, no alternate app shell or packed host")
    components={"paused_runtime.py","paused_contract.py","paused_proof.py","paused_worker"}
    need(all(inv[n]==APPPINS[n] for n in components),"same exact scoped addon components used to collect actual proof")
    d="proof"
    needs=CHECKROLES-{"checkpoint_application_pins.json"}
    need(all(inv.get(d+"/"+n)==s[n] for n in needs),"final archive keeps full external supervisor, detached and native capture bytes")
    reports={n:h for n,h in inv.items() if n.rsplit("/",1)[-1] in INDEPENDENT}
    need(len(reports)==len(INDEPENDENT) and {n.rsplit("/",1)[-1]:h for n,h in reports.items()}==INDEPENDENT,
         "final archive embeds distinct authentic independent reports, not secondary manufacture")
    with tempfile.TemporaryDirectory(prefix="m14-offline-parity-") as w:
        work=Path(w);out=work/"clean_replay"
        for n in {"install_paused.py"}|components:(work/n).write_bytes(z.read(n))
        spec=importlib.util.spec_from_file_location("pinned_installer",work/"install_paused.py")
        module=importlib.util.module_from_spec(spec)
        with patch("subprocess.Popen",side_effect=AssertionError("no VM/process allowed for parity")),patch(
                "socket.socket",side_effect=AssertionError("no network allowed for parity")):
            spec.loader.exec_module(module)
            result=module.install(a.base,out)
        names={f.relative_to(out).as_posix() for f in out.rglob("*") if f.is_file()}
        added=components|{"pause_install_receipt.json"}
        need(names==set(b)|added|{SHA_FILE} and result["members"]==len(names)==166 and result["files"]==APPPINS,
             "fresh installer yields exactly one existing shell plus additive backend and receipt")
        built={}
        for row in (out/SHA_FILE).read_text(encoding="ascii").splitlines():
            h,n=row.split("  ",1);need(n not in built,"duplicate installed pathname");built[n]=h
        need(set(built)==names-{SHA_FILE} and all(H((out/n).read_bytes())==h for n,h in built.items()),
             "replayed installation's entire checksum list")
        need({n for n,h in b.items() if built[n]!=h}=={"serve.py"} and
             all((out/n).read_bytes()==old.read(n) for n in set(b)-{"serve.py"}),
             "the entire M13 baseline byte-identical except explicitly reviewed host addition")
        need((out/"pause_install_receipt.json").read_bytes()==z.read("proof/pause_install_receipt.json") and
             all((out/n).read_bytes()==(a.installed/n).read_bytes() for n in APPPINS),
             "exact clean-install receipt and tested app binaries, not a second runtime")
    return {"release_sha256":a.release_sha,"bytes":size,"crc_members":len(inv)+1,"payload_sha256_checks":len(inv),
         "prior_M13_non_manifest_members_exact":len(b)-1,"only_modified_prior_payload":"serve.py",
         "replayed_install_files":len(names),"replayed_install_new_components":sorted(added),
         "optional_paused_runtime_pins":APPPINS,"same_actual_pause_proof_dir":d,
         "verified_checkpoint_roles_in_release":sorted(needs),"independent_reports_exact":reports,
         "no_new_VM_executed":True,"physical_transport":False,"new_GUI":False}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("checkpoint","proof","installed"):p.add_argument("--"+name,type=Path,required=True)
    for name in ("release","base"):p.add_argument("--"+name,type=Path)
    p.add_argument("--release-sha")
    a=p.parse_args()
    n,s=checkpoint(a)
    if a.release:
        need(a.release_sha and a.base,"pin exact final release and supply the canonical M13 base")
        n["frozen_application"]=release(a,s)
    print(json.dumps(n,sort_keys=True,indent=2))
if __name__=="__main__":main()

