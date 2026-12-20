#!/usr/bin/env python3
"""Run the one qualified F20A experiment on four isolated, offline Linux VM processes."""
from pathlib import Path
from datetime import datetime, timezone
import argparse, hashlib, json, platform, resource, secrets, stat, subprocess, tempfile, time

BASE=Path(__file__).resolve().parent
PINS={"rom":"57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822",
      "mask":"5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8",
      "worker":"c8d428dca36c036c26e8546e168f307450a45bbf4de107d5c7f76c398a627cb4",
      "input_tape":"aca734a2da6c0c5f12b56b9bf787ec0dc6c7c0c116a029734afc8ea21225cde2",
      "scenario":"06b506c39856141e0244eed6055dcc5a602d0f4a3c46fda816302ed952c4e973"}
OLD_WORKER="ccdd7761bd94b1a430c5d22aa7ac3ba4156a0273ab73e37d56ba2d9ebcef8416"
NATIVE={"adc_conversions.csv","adc_lifecycle.csv","adc_ram_access.csv","adc_result_reads.csv",
        "bus_outputs.csv","diagnostics.csv","engine_status.csv","exchange.csv","maps.csv","speed.csv","summary.txt","trace.csv"}
EXTRAS={"fallback_io.csv","map_reads.csv","map_calls.csv","vm_transactions.csv"}
def sha(b): return hashlib.sha256(b).hexdigest()
def write(p,b):
    with p.open("xb") as f: f.write(b)
def canonical(o):return (json.dumps(o,sort_keys=True,separators=(",",":"))+"\n").encode()
def must(ok,m):
    if not ok:raise ValueError(m)
def read(p,cap,pin=None,exact=None):
    with p.open("rb") as f: b=f.read(cap+1)
    must(len(b)<=cap and (exact is None or len(b)==exact) and (pin is None or sha(b)==pin),p.name+" rejected")
    return b
def limits():
    for k,v in ((resource.RLIMIT_CPU,12),(resource.RLIMIT_AS,768*1024*1024),
               (resource.RLIMIT_FSIZE,4*1024*1024),(resource.RLIMIT_CORE,0)):
        resource.setrlimit(k,(v,v))
def exec_once(stage,outs,label,mode,worker_hash):
    official=mode=="passive_reference"
    folder=outs/label;folder.mkdir()
    nonce=secrets.token_hex(24)
    base=stage/("passive" if official else "worker")
    read(base,4*1024*1024,worker_hash)
    read(stage/"rom",32768,PINS["rom"],32768)
    read(stage/"mask",8192,PINS["mask"],8192)
    read(stage/"input_tape",65536,PINS["input_tape"])
    argv=[str(base),str(stage/"rom"),str(stage/"mask"),str(stage/"input_tape"),
          str(folder),"8164539"]+([] if official else [mode])
    log=outs/(label+".external_stdout.log")
    start=datetime.now(timezone.utc).isoformat()
    t0=time.monotonic_ns()
    with log.open("xb") as out:
        with subprocess.Popen(argv,cwd=stage,stdin=subprocess.DEVNULL,stdout=out,
                stderr=subprocess.STDOUT,close_fds=True,preexec_fn=limits,start_new_session=True,
                env={"LC_ALL":"C","LANG":"C"}) as p:
            pid=p.pid
            try: ret=p.wait(timeout=16)
            except subprocess.TimeoutExpired:
                p.kill();p.wait();raise
    t1=time.monotonic_ns();finish=datetime.now(timezone.utc).isoformat()
    must(ret==0,"native process did not complete; no accepted receipt")
    names=NATIVE if official else NATIVE|EXTRAS
    must({x.name for x in folder.iterdir()}==names,"native member set")
    files={}
    for n in names:
        f=folder/n;must(stat.S_ISREG(f.lstat().st_mode),"native member file")
        b=read(f,4*1024*1024);files[n]={"sha256":sha(b),"bytes":len(b)}
    must(sum(x["bytes"] for x in files.values())<=32*1024*1024,"native outputs limit")
    stdout=read(log,8192);must(stdout==read(folder/"summary.txt",8192),"stdout and native summary mismatch")
    return {"label":label,"mode":mode,"launcher_nonce":nonce,"pid_observed_by_launcher":pid,
            "start_utc":start,"end_utc":finish,"elapsed_monotonic_ns":t1-t0,"exit":ret,
            "worker_sha256":worker_hash,"stdout_sha256":sha(stdout),"files":files}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rom",type=Path,required=True);p.add_argument("--mask",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--worker",type=Path,default=BASE/"map_qualified")
    p.add_argument("--passive",type=Path)
    a=p.parse_args()
    must(platform.system()=="Linux" and platform.machine()=="x86_64","Linux x86-64 only")
    tape=read(BASE/"input_tape.csv",65536,PINS["input_tape"])
    read(BASE/"scenario.json",16384,PINS["scenario"])
    prod={"rom":(a.rom,32768,32768),"mask":(a.mask,8192,8192),"worker":(a.worker,4*1024*1024,None)}
    outputs=a.out.resolve();outputs.mkdir(exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="m405-private-input-") as td:
        stage=Path(td).resolve()
        for k,(p,c,e) in prod.items():
            b=read(p,c,PINS[k],e);write(stage/k,b)
            (stage/k).chmod(0o500 if k=="worker" else 0o400)
        write(stage/"input_tape",tape);(stage/"input_tape").chmod(0o400)
        if a.passive:
            write(stage/"passive",read(a.passive,4*1024*1024,OLD_WORKER));(stage/"passive").chmod(0o500)
        rec=[]
        for label,mode in (("A","read_only"),("B","one_cell"),("Restock","read_only"),("B_repeat","one_cell")):
            rec.append(exec_once(stage,outputs,label,mode,PINS["worker"]))
        if a.passive:rec.append(exec_once(stage,outputs,"baseline_passive","passive_reference",OLD_WORKER))
        for k,(p,c,e) in prod.items():
            read(stage/k,c,PINS[k],e);read(p,c,PINS[k],e)
        read(stage/"input_tape",65536,PINS["input_tape"])
    must(len({r["launcher_nonce"] for r in rec})==len(rec),"process nonce collision")
    by={r["label"]:r for r in rec}
    must(by["A"]["files"]==by["Restock"]["files"] and by["B"]["files"]==by["B_repeat"]["files"],
         "repeated capture drift")
    if a.passive:
        must({k:by["A"]["files"][k] for k in NATIVE}==by["baseline_passive"]["files"],
             "observer-only differential changed native capture")
    envelope={"scope":"LINUX_VM_ONLY_PROCESS_RECORD_NOT_SIGNATURE","original_input_hashes":PINS,
             "input_tape_rows":tape.count(b"\n"),"requested_model_cycles":8164539,
             "runs":rec,"original_hashes_rechecked_after_all":True}
    write(outputs/"launch_receipts.json",canonical(envelope))
    print(sha(canonical(envelope)),outputs/"launch_receipts.json")
    print("PASS separate bounded processes and deterministic same-mode outputs")
if __name__=="__main__":main()

