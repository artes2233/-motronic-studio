"""Join the exact F8CA backend addon with one existing Full Online experiment panel."""
import argparse,hashlib,json,zipfile
from pathlib import Path
import build_experiment_registry as E
from f8ca_evidence import H,canonical,need,load

ROOT=Path(__file__).resolve().parent
ADAPTER="8dba3e61b9d6d744e7afd783ee3d2a32d827a1d3534fa60608b8a17be50d16b7"
HOST="7ec439f1ea941eda51b5ff8a1ea05b79a865b7faa938b202af3a5d8001a13750"
VERIFY="e6b46aca9e64bf241e54018bf3caf2a9269472b95660dee6c8c55c8e9d2ebeff"
PIN_FIELDS={"rom_sha256":"rom","mask_sha256":"mask","worker_sha256":"worker",
            "scenario_sha256":"scenario","input_tape_sha256":"tape"}
LIB_M8="libfile_fde3_f-a7424c2c46f08191828de2903eda0bb3_95bc02ee52f081919164aa33f980b9a6"

def module_pins(d,q):
    ab={x["case"]:x for x in q["runs"]}
    return {"manifest_pins":{
        **{k:d["pins"][v] for k,v in PIN_FIELDS.items()},
        "qualification_zip_sha256":d["qualification_zip_sha256"],
        "qualification_receipt_sha256":d["receipt_sha256"],"qualification_verifier_sha256":VERIFY,
        "historical_rpm_base_zip_sha256":E.BASE,"historical_rpm_base_host_sha256":E.HOST,
        "launcher_module_sha256":ADAPTER},
        "archived_lane":ab["A"]["run_id"],"archived_members":ab["A"]["members"],
        "treatment_members":ab["B"]["members"],"archived_library_id":LIB_M8}

def final_html(h,d,r):
    text=h.decode("utf-8")
    old="(() => {\n  const $=id=>document.getElementById(id);\n  const text=(id,x)=>{$(id).textContent=x;};\n  const api=F20ALessonContract;"
    need(text.count(old)==1,"OLD_LESSON_ANCHOR")
    i=text.index(old); j=text.index("</script>",i)
    fragment=E.one((ROOT/"f8ca_contract.js").read_text(encoding="utf-8"),"__COMPILED_F8CA_RUNTIME_PINS__",
        canonical(module_pins(d,r)).decode("ascii").strip())
    ctl=(ROOT/"experiment_runtime_ui.js").read_text(encoding="utf-8")
    result=text[:i]+fragment+"\n"+ctl+"\n"+text[j:]
    result=E.one(result,'<option value="F8CA">F8C4 / F8CA · архивные доказательства</option>',
                  '<option value="F8CA">F8C4 / F8CA · закреплённый опыт чтения</option>')
    return result.encode("utf-8")

def directed_asset(path,maxlen,pin):
    need(path.is_file() and not path.is_symlink() and path.stat().st_size<=maxlen,"F8CA_EXACT_ASSET_TYPE:"+path.name)
    b=path.read_bytes();need(H(b)==pin,"F8CA_EXACT_ASSET_SHA:"+path.name);return b

def build(base,proof,sidecar,dest):
    need(base.stat().st_size<=4*1024*1024 and H(base.read_bytes())==E.BASE,"NEED_EXACT_RPM2500_ZIP")
    data,arc=load(proof);rec=json.loads(arc["capture/receipt.json"])
    with zipfile.ZipFile(base) as z:
        evidence_html,_=E.decorate(z.read("START_RU.html"),z.read("serve.py"),data)
        material=[k for k in z.namelist() if k.startswith(("f20a_material/","rpm_reference_2000/")) and not k.endswith("/")]
        need(len(material)==28,"CURRENT_MATERIAL_SET")
        payload={k:z.read(k) for k in (*E.CURRENT_FILES,*material)}
    h=final_html(evidence_html,data,rec)
    a=directed_asset(sidecar/"f8ca_lesson.py",128*1024,ADAPTER)
    s=directed_asset(sidecar/"serve.py",128*1024,HOST)
    s=E.one(s.decode("utf-8"),f'HTML_SHA="{E.HTML}"',f'HTML_SHA="{H(h)}"').encode("utf-8")
    install_receipt=(sidecar/"f8ca_install_receipt.json").read_bytes()
    ir=json.loads(install_receipt)
    need(ir["original_serve_sha256"]==E.HOST and ir["patched_serve_sha256"]==HOST and
         ir["unchanged_html_sha256"]==E.HTML and ir["upstream_rpm_zip_sha256"]==E.BASE and
         ir["f8ca_qualification_zip_sha256"]==data["qualification_zip_sha256"],"F8CA_INSTALL_RECEIPT")
    expected={"f8ca_lesson.py":ADAPTER,"f8ca_material/qualification_receipt.json":data["receipt_sha256"],
      "f8ca_material/scenario.json":data["pins"]["scenario"],"f8ca_material/input_tape.csv":data["pins"]["tape"],
      "f8ca_material/f8ca_vm_fixed":data["pins"]["worker"],"f8ca_material/verify_m8_exact.py":VERIFY}
    for m,d in next(r for r in rec["runs"] if r["case"]=="A")["members"].items():
        expected["f8ca_material/archived_control/"+m]=d["sha256"]
    need(set(ir["new_files"])==set(expected),"F8CA_INSTALL_MEMBER_SET")
    for k,v in expected.items():
        d=ir["new_files"][k]
        need(d["sha256"]==v,"F8CA_INSTALL_MEMBER_PIN:"+k)
        b=directed_asset(sidecar/k,4*1024*1024,v)
        need(len(b)==d["bytes"],"F8CA_INSTALL_MEMBER_LENGTH:"+k)
        payload[k]=b
    payload.update({"START_RU.html":h,"serve.py":s,"f8ca_lesson.py":a,
                    "f8ca_archive/evidence.json":canonical(data),"f8ca_install_receipt.json":install_receipt})
    payload.update({"f8ca_archive/"+k:b for k,b in arc.items()})
    for k in ("build_experiment_registry.py","experiments_evidence.js","f8ca_evidence.py",
              "build_combined_experiments.py","experiment_runtime_ui.js","f8ca_contract.js"):
        payload[k]=(ROOT/k).read_bytes()
    dest.mkdir(exist_ok=False)
    for k,b in payload.items():
        path=dest/k;path.parent.mkdir(exist_ok=True,parents=True);path.write_bytes(b)
        if k in ("observer","f20a_material/map_qualified","f8ca_material/f8ca_vm_fixed"):path.chmod(0o755)
    print(json.dumps({"status":"PASS","runtime_members":len(payload),"sha256":{k:H(b) for k,b in sorted(payload.items())}},indent=2))

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    for k in ("base","proof","sidecar","destination"):ap.add_argument(k,type=Path)
    a=ap.parse_args();build(a.base,a.proof,a.sidecar,a.destination)
