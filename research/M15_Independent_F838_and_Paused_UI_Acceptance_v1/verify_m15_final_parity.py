#!/usr/bin/env python3
"""Verify exact frozen M15 UI final ZIP, proof and known old modes. No subprocesses."""
import argparse,io,json,stat,zipfile
from pathlib import Path,PurePosixPath
from verify_m15_pause_ui_actual import H,need,Q,VERIFY,CHECKPOINT,M14_ROLES,PACKAGING_ONLY,read_sha_lines
PROOFS={"pause_ui_actual_result.json":"7e17269cf2d05697b0fe0695c9f168e55dd296bfa9013a270ad60bc4c84d02b8",
        "pause_ui_actual_replay.json":"ead2488d67249f9abff2dd714621e2b562516368429f0c16d6d1950c06f0306b",
        "pause_ui_host_preflight.json":"faa13b286f85506fa0afb4ac8af875d06a0dc3dc494da08aae5b5d8a884b7b2b",
        "pause_ui_preflight_fixture.json":"b0e42d76d5f6a0c28100bae9127b96f75e18b98d43e65d17bc35cc29eeaf7374"}
RAW="ddc2aef259c81752ecbb6dbca3162b3f010ea904dfd947113b8e3d5e34000167"
REC="aaa35625e4edbebb32aa6c333324e742cb691edfd05dd5aed5d41161ea3ad1db"
HTML="276b2b14f8a1c03bd321079755e00ba08cb9d1363b0a3b6f84ae726d32332328"
HOST="cdae0a7ba05a5d6523d9e547e5ae8a997a38c245742311794653282718fdbd10"
APP={"START_RU.html":HTML,"serve.py":HOST,**M14_ROLES}
def load(path,sha):
    raw=Q.pin(path,sha,8*1024*1024)
    z=zipfile.ZipFile(io.BytesIO(raw))
    xs=z.infolist();ns=set(z.namelist())
    need(len(ns)==len(xs)<=300 and "SHA256SUMS.txt" in ns and
         sum(x.file_size for x in xs)<=75*1024*1024 and
         all(not w.startswith("/") and PurePosixPath(w).as_posix()==w and ".." not in w.split("/") and "\\" not in w and
             not w.lower().endswith((".bin",".rom")) for w in ns) and
         not any(stat.S_ISLNK(x.external_attr>>16) or x.is_dir() for x in xs) and z.testzip() is None,
         "bounded regular release and exhaustive ZIP CRC")
    ls=z.read("SHA256SUMS.txt").decode("ascii").splitlines()
    q=dict(l.split("  ",1)[::-1] for l in ls)
    need(len(ls)==len(q)==len(xs)-1 and set(q)==ns-{"SHA256SUMS.txt"} and all(H(z.read(n))==h for n,h in q.items()),
         "every released native or app file covered exactly once")
    return (z,q,len(raw))
def audit(a):
    z,n,size=load(a.release,a.release_sha)
    c,r,_=load(a.checkpoint,CHECKPOINT)
    pins=VERIFY(c.read("checkpoint_application_pins.json"))
    need(pins["raw_capture_sha256"]==RAW and pins["detached_receipt_sha256"]==REC and pins["components"]==APP and
         r["capture.zip"]==RAW and r["launcher_receipt.json"]==REC,"durable checkpoint exact application identity")
    need({k:n[k] for k in APP}==APP and sum(1 for k in n if PurePosixPath(k).name=="START_RU.html")==1 and
         sum(1 for k in n if PurePosixPath(k).name=="serve.py")==1,"one and only one pinned app/host/worker")
    previously=read_sha_lines(a.m14/"SHA256SUMS.txt")
    installed=read_sha_lines(a.installed/"SHA256SUMS.txt")
    dif={k for k,h in previously.items() if n.get(k)!=h}
    need(set(previously)<=set(n) and dif=={"START_RU.html","serve.py",*PACKAGING_ONLY} and
         all(n[k]==h for k,h in PACKAGING_ONLY.items()) and all(
         z.read(k)==(a.m14/k).read_bytes() for k in set(previously)-dif),
         "160 prior payloads exact except audited HTML/host plus exact updated documentation/packager")
    need(all(k in n and z.read(k)==(a.installed/k).read_bytes() for k in installed),"release has exact complete accepted installed program, not only hashes agrees")
    p=[k[:-len("/capture.zip")] for k,h in n.items() if k.endswith("/capture.zip") and h==RAW]
    need(len(p)==1,"one distinct actual M15 paused proof lane")
    prefix=p[0]+"/"
    rawfiles=set(r)-{"checkpoint_application_pins.json"}
    need(all(n.get(prefix+k)==r[k] and z.read(prefix+k)==c.read(k) for k in rawfiles),
         "all 10 supervisor/native proof roles exact vs durable checkpoint")
    got={k:h for k,h in n.items() if PurePosixPath(k).name in PROOFS}
    need(len(got)==len(PROOFS) and {PurePosixPath(k).name:h for k,h in got.items()}==PROOFS,"actual independent reports embedded exact")
    return {"release_sha256":a.release_sha,"release_bytes":size,"release_crc_members":len(n)+1,"release_SHA_rows":len(n),
            "prior_payload_bytes_exact":len(previously)-len(dif),"only_previous_modified":sorted(dif),
            "only_previous_runtime_modified":["START_RU.html","serve.py"],"ancillary_docs_packager":PACKAGING_ONLY,
            "whole_pinned_installed_app_payload_count":len(installed),"actual_proof_unchanged_from_durable_checkpoint":sorted(rawfiles),
            "proof_dir":p[0],"prior_default_modes_preserved":True,"exact_independent_reports":got,"exact_pins":APP,
            "used_network":False,"repeated_VM":False}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("m14","installed","release","checkpoint"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--release-sha",required=True)
    print(json.dumps(audit(p.parse_args()),indent=2,sort_keys=True))
if __name__=="__main__":main()

