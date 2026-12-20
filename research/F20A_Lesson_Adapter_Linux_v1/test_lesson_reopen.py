#!/usr/bin/env python3
"""Read-only adversarial verification of fresh lesson evidence. Starts no VM."""
from pathlib import Path
import argparse,copy,io,sys,tempfile,zipfile
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("installed","rom","mask","proof"):p.add_argument("--"+k,required=True,type=Path)
    a=p.parse_args()
    sys.path.insert(0,str(a.installed.resolve()));import f20a_lesson as l
    first=a.proof/"capture.zip";e=l.parse((a.proof/"launcher_receipt.json").read_bytes())
    z=zipfile.ZipFile(first)
    orig={n:z.read(n) for n in z.namelist() if n!="manifest.json"}
    m=l.parse(z.read("manifest.json"))
    assert l.verify_bundle(first,e,a.rom,a.mask,a.installed/"f20a_material")["new_run"] is False
    print("PASS exact receipt-bound archived capture reopened")
    cases={}
    def make(name,fn,edited=True):
        f=dict(orig);body=copy.deepcopy(m);fn(f,body)
        body["files"]=l.describe(f)
        p=root/(name+".zip");mb=l.canon(body);l.pack(p,f,mb)
        r=e if not edited else l.expected_receipt({k:e[k] for k in l.ID_PINS},body["request"],mb,f["graph.json"],p.read_bytes())
        try:l.verify_bundle(p,r,a.rom,a.mask,a.installed/"f20a_material")
        except ValueError as exc:cases[name]=str(exc);print("PASS",name,cases[name])
        else:raise AssertionError("accepted "+name)
    def raw_graph(f,m):
        g=l.parse(f["graph.json"]);g["lanes"][1]["series"]["q8"][0]["raw"]=22689
        f["graph.json"]=l.canon(g)
    def rerole_control(f,m):
        g=l.parse(f["graph.json"]);g["lanes"][0]["role"]=l.MODE;f["graph.json"]=l.canon(g)
    def false_rollback(f,m):m["whole_state_rollback"]=True
    def wrong_restore(f,m):
        k="observed/vm_transactions.csv"
        f[k]=f[k].replace(b";f22c;86;85;0\n",b";f22c;86;86;1\n")
    def wrong_worker(f,m):m["pins"]["worker_sha256"]="0"*64
    def wrong_tape(f,m):
        f["input_tape.csv"]=f["input_tape.csv"].replace(b"2001235;ADC;0;0\n",b"2001235;ADC;0;1\n")
    with tempfile.TemporaryDirectory(prefix="m405-f20a-archive-negative-") as td:
        root=Path(td)
        make("tampered_graph_keeps_genuine_receipt",raw_graph,edited=False)
        make("tampered_graph_even_if_all_hashes_rebound",raw_graph)
        make("archive_control_relabelled_as_live",rerole_control)
        make("false_whole_state_rollback",false_rollback)
        make("missing_native_restore",wrong_restore)
        make("unrecognized_worker_claim",wrong_worker)
        make("changed_scenario_tape",wrong_tape)
    assert "TRUSTED_EXPORT_SHA_MISMATCH" in cases["tampered_graph_keeps_genuine_receipt"]
    assert "GRAPH_RECONSTRUCTION" in cases["tampered_graph_even_if_all_hashes_rebound"]
    assert "MANIFEST_RECONSTRUCTION" in cases["false_whole_state_rollback"]
if __name__=="__main__":main()

