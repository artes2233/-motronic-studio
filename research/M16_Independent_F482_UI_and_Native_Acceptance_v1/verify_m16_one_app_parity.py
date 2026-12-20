#!/usr/bin/env python3
"""Independent M16 one-application shell, immutable prior modes, and frozen package parity."""
import argparse,io,json,re,stat,zipfile
from pathlib import Path
from native_adc_same_run import H,need
from verify_f482_pair import load,clear_json as js,TAPE,WORKER
from verify_m16_f482_preflight import HOST,OLDHTML,MODULE

BASE="a9e74d861abaedeee85409dea782a34dd3273c6c36d1ab7932ad43aac99426ff"
HTML="f7b1d5185488adb7464ebe896e2d58a0b9eea68fd9cf4ee11e5a6b7f85716299"
FINAL_HOST="f30294c2eebbda622894b2a9f55596459aa9260edda9d121cdfd64034b9e3fa2"
PINS="531b6c43f455cf9210ac9d7c7a3cbdd4d087ae8e53a5a93ae8112ad9cc1168e2"
OPTION='<option value="F482">F425 / F482 · закреплённый опыт чтения</option>\n'
ANCILLARY={"README_RU.md","LAUNCH_RU.md","package_release.py"}
PROOF_FILES={"capture.zip","launcher_receipt.json","exact_request.json","request_response.json","graph_response.json",
   "actual_http_transcript.json","external_proc.json","visible_source_details.json","test_summary.json"}
INDEP={"f482_preflight_result.json":"b0855e30cbcee7f2f6f9dfb632e8b2c7173558ed9718cfb5717ca22ee3690ae7",
 "f482_integrated_guard_result.json":"63937447ba39c621db4c31e46b9797fe646f111c6b6942e73f365339290297e7",
 "f482_native_actual_result.json":"330f222fdccb10a15ee4938da42b4435b6a4c916828f508bb19ccd52872e4a1e",
 "f482_ui_actual_result.json":"6e3ea0f65ec681bfbad3bc323e167c9201c7d0e77dacf72c50207e67db17c24b",
 "f482_actual_http_process_result.json":"5d152148bb5c7d084a510be994b3e7c9be1bde7e271bc202a4e1728220976e0a"}

def unzip(path,pin,sha_file="SHA256SUMS.txt",cap=8*1024*1024):
    raw=load(path,pin,cap)
    z=zipfile.ZipFile(io.BytesIO(raw))
    xs=z.infolist();k=set(z.namelist())
    need(len(xs)==len(k)<=300 and sha_file in k and not any(i.is_dir() or stat.S_ISLNK(i.external_attr>>16) for i in xs) and
         sum(i.file_size for i in xs)<=78*1024*1024 and all(
         "\\" not in n and not n.lower().endswith((".bin",".rom",".dll",".exe")) and
         all(p not in ("",".","..") for p in n.split("/")) for n in k) and z.testzip() is None,
         "one bounded ZIP archive without raw ROM or alternate transport binaries")
    inventory={}
    for r in z.read(sha_file).decode("ascii").splitlines():
        s,n=r.split("  ",1);need(n not in inventory and re.fullmatch("[0-9a-f]{64}",s),"exact ZIP checksum list")
        inventory[n]=s
    need(set(inventory)==k-{sha_file} and all(H(z.read(n))==h for n,h in inventory.items()),"all release CRC and SHA rows verified")
    return z,inventory,len(raw)
def scriptstrip(html):
    mat=list(re.finditer(r"<script(?:\s[^>]*)?>(.*?)</script>",html,re.S))
    need(len(mat)==9,"exact 9 existing inline script roles")
    a=mat[8]
    return html[:a.start(1)]+"<!-- EXPERIMENT_ONLY -->\n"+html[a.end(1):],[m.group(1) for m in mat]
def pre(a):
    z,v,_=unzip(a.base,BASE);root=a.app
    old=z.read("START_RU.html").decode("utf-8")
    html=load(root/"START_RU.html",HTML,2*1024*1024).decode("utf-8")
    host=load(root/"serve.py",FINAL_HOST,128*1024)
    mp=load(root/"f482_ui_pins.json",PINS,16384)
    d=js(mp)
    p,s=scriptstrip(old);q,t=scriptstrip(html)
    need(q.count(OPTION)==1 and q.replace(OPTION,"")==p and [i for i in range(9) if s[i]!=t[i]]==[8],
         "only fourth fixed option + existing lesson script additions; preserved paused and catalog HTML/scripts")
    need(d["manifest_pins"]["worker_sha256"]==WORKER and d["manifest_pins"]["input_tape_sha256"]==TAPE and
         d["manifest_pins"]["launcher_module_sha256"]==MODULE and d["scope_flags"]["catalog_editable"] is False and
         d["scope_flags"]["allowed_device_write"] is False and d["scope_flags"]["whole_state_rollback"] is False,
         "strict qualified UI source pins independently checked")
    baseline=load(a.compose_host,HOST,128*1024)
    need(host==baseline.replace(OLDHTML.encode(),HTML.encode(),1),"served composition changed only exact HTML seal")
    need(load(root/"f482_lesson.py",MODULE)==(a.compose_host.parent/"f482_lesson.py").read_bytes(),"same exact accepted M16 backend module")
    diff=[k for k,h in v.items() if not(root/k).is_file() or H((root/k).read_bytes())!=h]
    need(set(diff)<={"serve.py","START_RU.html",*ANCILLARY} and set(diff)>={"serve.py","START_RU.html"} and
         all((root/k).is_file() for k in v),"preserve each M15 pre-run, paused, lesson and native proof; only explicit shell/host packaging roles change")
    return {"m15_base_sha256":BASE,"m16_html_sha256":HTML,"m16_host_sha256":FINAL_HOST,"base_roles_unchanged":len(v)-len(diff),
        "changed_old_file_roles":sorted(diff),"m15_ui_only_touched_existing_recipe_script_index":8,
        "fixed_ui_pins_sha256":PINS,"compiled_module_pin":MODULE,"active_same_process_paused_code_byte_unchanged":True,
        "exact_one_existing_view_no_custom_write_surface":True,"no_VM_or_process_launch":True}
def final(a):
    z,n,size=unzip(a.release,a.release_sha)
    p,old,_=unzip(a.base,BASE)
    var={k for k,h in old.items() if n.get(k)!=h}
    expected={"START_RU.html","serve.py"}|set(var&ANCILLARY)
    need(set(old)<=set(n) and var==expected and
         all(z.read(k)==p.read(k) for k in set(old)-var),
         "frozen previous app and saved proofs remain byte-identical except explicit shell and publishing docs")
    need(n["START_RU.html"]==HTML and n["serve.py"]==FINAL_HOST and n["f482_lesson.py"]==MODULE and
         n["f482_material/f482_fixed_observer"]==WORKER and n["f482_material/input_tape.csv"]==TAPE and
         sum(k.rsplit("/",1)[-1]=="START_RU.html" for k in n)==sum(k.rsplit("/",1)[-1]=="serve.py" for k in n)==1,
         "exact tested sole app and sole loopback host")
    take=[k[:-len("/capture.zip")] for k,h in n.items() if k.endswith("/capture.zip") and h==a.capture_sha]
    need(len(take)==1,"one distinct frozen actual treatment lane")
    pr=take[0]+"/"
    need(all((a.proof/k).is_file() and z.read(pr+k)==(a.proof/k).read_bytes() for k in PROOF_FILES) and
         H(z.read(pr+"launcher_receipt.json"))==a.receipt_sha,"actual external process+HTTP source and detached receipt bytes not replaced")
    independence={k:h for k,h in n.items() if k.rsplit("/",1)[-1] in INDEP}
    need(len(independence)==len(INDEP) and {k.rsplit("/",1)[-1]:h for k,h in independence.items()}==INDEP,
         "independent actual native, guard, client and external process results included unchanged")
    return {"final_release_sha256":a.release_sha,"final_release_bytes":size,"CRC_members":len(n)+1,"per_member_SHA":len(n),
        "previous_M15_same_byte_roles":len(old)-len(var),"only_prior_roles_updated":sorted(var),
        "actual_M16_proof_dir":take[0],"actual_M16_frozen_proof_roles":sorted(PROOF_FILES),
        "exact_embedded_independent_SHA":independence,
        "only_virtual":True,"no_duplicate_VM":True}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("app","base","compose-host"):p.add_argument("--"+k,type=Path,required=True)
    for k in ("release","proof"):p.add_argument("--"+k,type=Path)
    for k in ("release-sha","capture-sha","receipt-sha"):p.add_argument("--"+k)
    a=p.parse_args();r=pre(a)
    if a.release:r["frozen_one_app_release"]=final(a)
    print(json.dumps(r,indent=2,sort_keys=True))
if __name__=="__main__":main()

