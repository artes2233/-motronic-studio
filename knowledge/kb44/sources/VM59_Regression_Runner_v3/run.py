"""Offline VM59 v3 regression entry point. Python 3.9+, g++."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

PINS = {
    "v2": "822accdeb9d647581f44a591479fe786bb54d6287a86e050aa5b0da198bae304",
    "v30": "dfdc503ce1ac262e5307385d8a809efe04da8155f603bb413dd8d4e1a134392d",
    "dot49": "562c23131ea6e72b30d449ad5f70b9ac1956be9b29dee52c31da5fa7a4c9138b",
}
ROMS = {"b20":"stock25/b20/7951.bin","b25":"stock25/b25/7951.bin","cfaf":"temp_audit/7951.bin"}
def require(condition,message):
    if not condition:
        raise ValueError(message)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def unpack(name,path,root):
    raw=path.read_bytes()
    require(digest(raw)==PINS[name],f"archive digest differs: {name}")
    with zipfile.ZipFile(path) as z:
        require(len(z.namelist())==len(set(z.namelist())),f"duplicate member in {name}")
        for item in z.infolist():
            target=(root/item.filename).resolve()
            require(root in target.parents,"archive path outside root")
            if item.is_dir(): continue
            data=z.read(item)
            if target.exists():
                require(target.read_bytes()==data,f"conflict: {item.filename}")
            else:
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(data)

def cmd(argv,cwd=None):
    env={"PATH":os.environ["PATH"],"LC_ALL":"C","GROUP_MODE":"0","PYTHONDONTWRITEBYTECODE":"1"}
    r=subprocess.run(list(map(str,argv)),cwd=cwd,env=env,capture_output=True,timeout=600)
    require(r.returncode==0,f"{Path(argv[0]).name} exit {r.returncode}: {(r.stderr+r.stdout)[-3000:]!r}")
    return r.stdout,r.stderr

def compare(data,reference):
    require(data==reference.read_bytes(),f"byte mismatch: {reference.name}")
    return digest(data)

def one(base,pattern):
    matches=list(base.glob(pattern))
    require(len(matches)==1,f"expected one input {base}/{pattern}")
    return matches[0]

def execute(args,out,report):
    with tempfile.TemporaryDirectory() as td:
        root=Path(td)
        base=root/"legacy"
        unpack("v2",Path(__file__).with_name("v2.zip"),base)
        inputs=args.inputs.resolve()
        vm=one(inputs/"vm59_inputs","*VM59*.zip")
        py=sys.executable
        legacy=[py,base/"trusted/run.py","--vm59",vm]
        for option,pattern in [("dot47","*DOT47*.zip"),("dot48","*DOT48*.zip"),("v29","*v29.zip"),("database","*KB18*.sqlite")]:
            legacy.extend(["--"+option,one(inputs,pattern)])
        for tag in ["DOT35","DOT36","DOT37","Fuel","Online"]:
            legacy.extend(["--peer",one(inputs/"vm59_inputs","*"+tag+"*.zip")])
        cmd(legacy+["--out",out/"legacy"])
        previous=out/"legacy/results.json"
        gate=json.loads(cmd([py,base/"gate.py","accept",vm,previous])[0])
        require(gate["status"]=="PASS" and gate["test_rows"]==41,"v2 acceptance")
        report["v2"]=gate
        report["v2_controls"]=json.loads(cmd([py,base/"check_gate.py",vm,previous])[0])
        unpack("v30",one(inputs,"*v30.zip"),root)
        unpack("dot49",one(inputs,"*DOT49*.zip"),root)
        audit=root/"docs_ledger/v30"
        dot=root/"coord49"
        orig=root/"published"
        shutil.copytree(dot,orig)
        for tag in ROMS:
            for mode in ["full","ref"]:
                # Preserve golden archive outputs under published; force fresh VM directories.
                (dot/(tag+"_"+mode)).rename(root/("archived_"+tag+"_"+mode))
        mask=root/"temp_audit/mask.bin"
        flags=["g++","-std=c++17","-O2","-fwrapv"]+["-I"+str(root/f) for f in ("coord47/candidate","coord47/deps","coord47")]
        report["compiler"]=cmd(["g++","--version"])[0].decode().splitlines()[0]
        for binary,source,kind in [
            ("limits",audit/"adc6_limits.cpp","v30"),("confirm",audit/"confirm.cpp","v30"),
            ("cap",audit/"limit_cap.cpp","v30"),("checksum",audit/"checksum.cpp","v30"),
            ("load_boundary",dot/"load_boundary.cpp","dot49"),("full",dot/"main.cpp","session"),
            ("ref",root/"coord47/main.cpp","session")]:
            exe=root/binary
            cmd(flags+[source,"-o",exe])
            for tag,rom in ROMS.items():
                key=f"{binary}/{tag}"
                if kind=="session":
                    directory=tag+"_"+binary
                    dest=dot/directory
                    cmd([exe,root/rom,mask,dot/"scenario.csv",dest,5000000,0,0,16])
                    golden=orig/directory
                    require(sorted(p.name for p in golden.iterdir())==sorted(p.name for p in dest.iterdir()),"session inventory "+key)
                    report["sessions"][key]={p.name:compare(p.read_bytes(),golden/p.name) for p in sorted(dest.iterdir())}
                else:
                    stdout,stderr=cmd([exe,root/rom,mask])
                    folder=audit if kind=="v30" else orig
                    fixture=folder/(tag+"."+binary+".csv")
                    record={"csv_sha256":compare(stdout,fixture),"source_sha256":digest(source.read_bytes())}
                    log=fixture.with_suffix(".log")
                    if log.exists():record["stderr_sha256"]=compare(stderr,log)
                    if kind=="dot49": (dot/fixture.name).write_bytes(stdout)
                    rows=list(csv.DictReader(stdout.decode().splitlines()))
                    record["cases"]=sum(int(row.get("cases",1)) for row in rows)
                    report["vectors"][key]=record
        log=cmd([py,"-E",dot/"verify.py"],root)[0].decode()
        derived=json.loads((dot/"report.json").read_bytes())
        require(derived==json.loads((orig/"report.json").read_bytes()),"derived JSON mismatch")
        for tag in ROMS:
            filename=tag+".gate_verified.csv"
            compare((dot/filename).read_bytes(),orig/filename)
        report["oracle_stdout"]=log
        report["dot49"]=derived
        totals={k:sum(d["counts"][k] for d in derived.values()) for k in ("44CC","R8C","44D0")}
        require(totals=={"44CC":1417,"R8C":941,"44D0":944},"trace counts")
        require(sum(d["baseline_matches"] for d in derived.values())==57,"reference file count")
        for kind,expected in [("v30",56103),("dot49",3240)]:
            actual=sum(v["cases"] for k,v in report["vectors"].items() if (k.startswith("load_boundary/"))==(kind=="dot49"))
            require(actual==expected,f"{kind}: {actual} cases, expected {expected}")
        report["totals"]=dict(totals,v30=56103,E271=3240,neutral_files=57)
if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    report=dict(version=3,archives=PINS,vectors={},sessions={},hardware_tests=0)
    try:
        execute(args,out,report)
        report["status"]="PASS"
    except Exception as exc:
        report.update(status="FAIL",error=str(exc))
    (out/"results.json").write_text(json.dumps(report,indent=2)+"\n")
    print(report["status"],report.get("error",report.get("totals")))
    sys.exit(int(report["status"]!="PASS"))
