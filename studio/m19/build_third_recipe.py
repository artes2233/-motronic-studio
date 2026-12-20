"""Compose exact F13A addon into the existing Full Online panel and bind the graph payload."""
from pathlib import Path
from importlib import util
import argparse,json,sys,zipfile
import build_f0fc_archive_card as E
from f0fc_archive import H,canon,need
from wire_f13a_panel import wire

ROOT=Path(__file__).resolve().parent
M11="4b8014dda96c0eb2d73d4628848545f4c275f8f8653de566dfb2132776c01501"
M11_REC="9b4ed6ad01dc475a2352cf3d32d7d09ff26be27d5b70261aa3893a8bbf219555"
M11_LIB="libfile_fde3_f-0d07adae831481919cbf082cd3ad2555_95bc02ee52f081919164aa33f980b9a6"
TEST_DIGEST_IDS={"job_id":"f13ajob-"+"0"*32,"run_id":"f13arun-"+"1"*32,"launcher_nonce":"2"*48}

def opened(path,pin,cap):
    need(path.is_file() and not path.is_symlink() and path.stat().st_size<=cap,"EXACT_SOURCE_SIZE_OR_TYPE:"+str(path.name))
    b=path.read_bytes()
    need(H(b)==pin,"EXACT_SOURCE_SHA:"+str(path.name))
    return b

def pinned_import(root,name):
    sys.path.insert(0,str(root.resolve()))
    spec=util.spec_from_file_location(name,root/(name+".py"))
    mod=util.module_from_spec(spec)
    sys.modules[name]=mod
    spec.loader.exec_module(mod)
    return mod

def static_bindings(installed,m11,rom,mask,scope,module_pin):
    # Pure processing of qualified stored observations. This never calls worker,
    # run(), uses no network, and never supplies archived bytes to production.
    x=pinned_import(installed,"f13a_lesson")
    need(H((installed/"f13a_lesson.py").read_bytes())==module_pin,"ADAPTER_MODULE_MISMATCH")
    with zipfile.ZipFile(m11) as z:
        rr=z.read("capture/receipt.json")
        need(H(rr)==M11_REC,"QUALIFICATION_RECEIPT_PIN")
        records={r["case"]:r for r in json.loads(rr)["runs"]}
        archived_A=records["A"]
        benchmark_B=records["B"]["members"]
        f={k:z.read("capture/B/"+k) for k in benchmark_B}
        need(all(len(v)==benchmark_B[k]["bytes"] and H(v)==benchmark_B[k]["sha256"] for k,v in f.items()),
             "F13A_QUALIFICATION_B_FILE_HASH")
    q=x.snapshot(installed/"f13a_material",rom,mask)
    b,t=x.live_pair(q,f)
    g=x.graph(q,f,b,TEST_DIGEST_IDS)
    ev=x.evidence_summary(q,b)
    need(g["lanes"][0]["lane_id"]==archived_A["run_id"] and g["lanes"][1]["lane_id"]==TEST_DIGEST_IDS["run_id"],
         "F13A_QUALIFICATION_GRAPH_LANES")
    flags={"guest_rom_changed":False,"guest_mask_changed":False,"whole_state_rollback":False,
           "physical_measurement":False,"physical_units":"UNKNOWN","transport":"NONE","export_contains_rom":False,
           "fresh_run":True,"worker_executions":1,"allowed_device_write":False,"catalog_editable":False,
           "original_files_verified_unchanged_after":True,
           "treatment_kind":"ONE_FIXED_PRIVATE_DATA_READ_VIEW","source_qualification_matched_by_hash_only":True}
    return {"scope":scope,"manifest_pins":x.pins(),"scope_flags":flags,"terminal":t,
            "evidence_sha256":H(canon(ev)),"digest_identity":TEST_DIGEST_IDS,
            "graph_payload_sha256":H(canon(g)),"archived_lane":archived_A["run_id"],"treatment_members":benchmark_B,
            "qualification_zip_sha256":M11,"qualification_receipt_sha256":M11_REC,"qualification_library_id":M11_LIB}

def build(base,m10,m11,installed,rom,mask,out,adapter_sha,host_sha,scope):
    d,stored,pre,parent,p=E.take(base,m10)
    opened(m11,M11,1024*1024)
    need(H(parent)==E.HOST,"CURRENT_BASE_HOST")
    m=opened(installed/"f13a_lesson.py",adapter_sha,128*1024)
    s=opened(installed/"serve.py",host_sha,128*1024)
    pins=static_bindings(installed,m11,rom,mask,scope,adapter_sha)
    js=E.one((ROOT/"f13a_contract.js").read_text(encoding="utf-8"),
              "__COMPILED_F13A_RUNTIME_PINS__",canon(pins).decode().strip())
    h=wire(pre,js)
    host=E.one(s.decode("utf-8"),f'HTML_SHA="{E.HTML}"',f'HTML_SHA="{H(h)}"').encode("utf-8")
    source=installed/"f13a_material"
    mat=[k for k in source.rglob("*") if k.is_file()]
    need(8<=len(mat)<=40,"F13A_ASSET_ROLE_LIMIT")
    for k in mat:
        need(not k.is_symlink() and k.stat().st_size<=2*1024*1024,"F13A_ASSET_SIZE")
        p[k.relative_to(installed).as_posix()]=k.read_bytes()
    att=installed/"f13a_install_receipt.json"
    if att.is_file():p[att.name]=att.read_bytes()
    p.update({"START_RU.html":h,"serve.py":host,"f13a_lesson.py":m,"f0fc_archive/evidence.json":canon(d),
         "f13a_contract_pins.json":canon(pins)})
    p.update({"f0fc_archive/"+k:v for k,v in stored.items()})
    for k in ("build_third_recipe.py","build_f0fc_archive_card.py","f0fc_archive.py","f0fc_archive_card.js","wire_f13a_panel.py",
              "f13a_contract.js","f13a_graph_source.js"):
        p[k]=(ROOT/k).read_bytes()
    E.write(out,p)

if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    for k in ("base","m10","m11","installed","rom","mask","destination"):a.add_argument(k,type=Path)
    for k in ("adapter-sha","host-sha","scope"):a.add_argument("--"+k,required=True)
    o=a.parse_args();build(o.base,o.m10,o.m11,o.installed,o.rom,o.mask,o.destination,o.adapter_sha,o.host_sha,o.scope)
