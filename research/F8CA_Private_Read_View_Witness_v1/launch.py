#!/usr/bin/env python3
"""Run the exact F8CA no-UART model proof in separate bounded Linux processes."""
from pathlib import Path
from datetime import datetime, timezone
import argparse, csv, hashlib, io, json, os, platform, resource, secrets, stat, subprocess, tempfile, time
BASE=Path(__file__).resolve().parent
PINS={
 "rom":"57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822",
 "mask":"5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8",
 "worker":"d1e086eacdf974ee1c032e0d2908d95d8449b1e926119367073a33959c93486a",
 "reference":"ccdd7761bd94b1a430c5d22aa7ac3ba4156a0273ab73e37d56ba2d9ebcef8416",
 "scenario":"813a9ee06c980d51a2dd8e4d65b61332a67bd8c52c25639a1ae78b5d04b03040",
 "tape":"8c68b6caeb9afcd67b4daacebca1e3602f65203ad78bbd6a3f867be791ee2098",
 "semantic_delta":"08664b427b149193f8d59be4039662b78ef3d90428455120905b4d996978a8a4",
}
STOP=2654321
NATIVE=frozenset(("adc_conversions.csv","adc_lifecycle.csv","adc_ram_access.csv","adc_result_reads.csv",
                  "bus_outputs.csv","diagnostics.csv","engine_status.csv","exchange.csv","maps.csv",
                  "speed.csv","summary.txt","trace.csv"))
EXTRAS=frozenset(("f8c4_access.csv","f8c4_phases.csv","f8c4_view.csv"))
CAP=4*1024*1024
def sha(b):return hashlib.sha256(b).hexdigest()
def expect(ok,reason):
    if not ok:raise ValueError(reason)
def within(p,n=CAP,expected=None,exact=None):
    with p.open("rb") as handle:b=handle.read(n+1)
    expect(len(b)<=n and (exact is None or len(b)==exact) and
           (expected is None or sha(b)==expected),"PIN_OR_LENGTH:"+p.name)
    return b
def writing(p,b):
    with p.open("xb") as f:f.write(b)
def canon(obj):
    return (json.dumps(obj,sort_keys=True,separators=(",",":"))+"\n").encode()
def inventory(b):return {"bytes":len(b),"sha256":sha(b)}
def rows(data):
    return list(csv.DictReader(io.StringIO(data.decode("ascii")),delimiter=";"))
def limits():
    for k,b in ((resource.RLIMIT_AS,768*1024*1024),(resource.RLIMIT_CPU,12),
                (resource.RLIMIT_FSIZE,CAP),(resource.RLIMIT_CORE,0)):
        resource.setrlimit(k,(b,b))
def run(stage,capture,name,mode,program_role):
    o=capture/name;o.mkdir()
    nonce=secrets.token_hex(24)
    trace=capture/(name+".stdout.log")
    physical=False
    file_p=stage/program_role
    within(file_p,CAP,PINS[program_role])
    within(stage/"rom",32768,PINS["rom"],32768)
    within(stage/"mask",8192,PINS["mask"],8192)
    within(stage/"tape",65536,PINS["tape"])
    arg=[str(file_p),str(stage/"rom"),str(stage/"mask"),str(stage/"tape"),str(o),str(STOP)]
    if mode!="accepted_passive_reference":arg.append(mode)
    start=datetime.now(timezone.utc).isoformat(timespec="microseconds")
    mono_start=time.monotonic_ns()
    outlog={}
    with trace.open("xb") as fd:
        with subprocess.Popen(arg,cwd=stage,stdin=subprocess.DEVNULL,stdout=fd,stderr=subprocess.STDOUT,
          close_fds=True,start_new_session=True,preexec_fn=limits,env={"LC_ALL":"C","LANG":"C"}) as p:
            outlog["pid_observed_by_launcher"]=p.pid
            try: ret=p.wait(timeout=16)
            except subprocess.TimeoutExpired:
                p.kill();p.wait();raise
    mono_end=time.monotonic_ns()
    finish=datetime.now(timezone.utc).isoformat(timespec="microseconds")
    expect(ret==0,"NATIVE_EXIT_"+str(ret)+":"+within(trace,8192).decode(errors="replace"))
    names=NATIVE if mode=="accepted_passive_reference" else NATIVE|EXTRAS
    expect({x.name for x in o.iterdir()}==names,"NATIVE_MEMBER_SET_MISMATCH")
    files={}
    for n in sorted(names):
        f=o/n;expect(stat.S_ISREG(f.lstat().st_mode),"NON_REGULAR_NATIVE_MEMBER")
        files[n]=inventory(within(f))
    stdout=within(trace,8192)
    expect(stdout==within(o/"summary.txt",8192),"NATIVE_STDOUT_SUMMARY_MISMATCH")
    expect(sum(x["bytes"] for x in files.values())<=32*1024*1024,"NATIVE_TOTAL_SIZE")
    for role,n,e in (("rom",32768,32768),("mask",8192,8192),("tape",65536,None),(program_role,CAP,None)):
        within(stage/role,n,PINS[role],e)
    return {"case":name,"mode":mode,"run_id":"m8-"+name.lower()+"-"+nonce,"launcher_nonce":nonce,
             "started_utc":start,"finished_utc":finish,"monotonic_start_ns":mono_start,
             "monotonic_finish_ns":mono_end,"exit":ret,"worker_sha256":PINS[program_role],
             "stdout":inventory(stdout),"members":files,**outlog,"physical":physical}
def stock_gate(a):
    calls=rows(within(a/"f8c4_phases.csv"));access=rows(within(a/"f8c4_access.csv"))
    by=lambda n,p:[x for x in calls if x["call_id"]==str(n) and x["phase"]==p]
    (arm,)=by(3,"LOOKUP_CALL");(out,)=by(3,"PUBLISH_R54");(after,)=by(3,"PUBLISH_FILTER_HIGH")
    exact=[x for x in access if x["call_id"]=="3" and x["kind"]=="R" and x["cpu_addr"] in ("f8ca","f8cb","f8cc","f8cd")]
    expect((arm["pc"],arm["next_pc"],arm["tick_before"],arm["step"],arm["c9"],arm["r1a"],arm["rw6e"],
            arm["filter_before_or_after"],arm["d2"],arm["cd"],out["r54"],after["filter_before_or_after"])==
           ("935b","363d","571280","45283","3","33482","63694","4178842","12","53","9472","6257908"),
           "STOCK_NATIVE_ANCHOR_NOT_PROVEN")
    expect(len(exact)==1 and tuple(exact[0][k] for k in
          ("pc","cpu_addr","stock_raw","effective_raw","cycle","step","active_view"))==
          ("36f0","f8ca","37","37","571830","45329","0"),"STOCK_EXACT_CELL_READ_NOT_PROVEN")
    expect(not rows(within(a/"f8c4_view.csv")),"STOCK_VIEW_NONEMPTY")
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("rom","mask","out"):
        p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--reference",type=Path,help="optional previously accepted passive observer")
    a=p.parse_args()
    expect(platform.system()=="Linux" and platform.machine()=="x86_64","LINUX_X86_64_ONLY")
    scenario=within(BASE/"scenario.json",8192,PINS["scenario"])
    tape=within(BASE/"input_tape.csv",65536,PINS["tape"])
    expect(tape.count(b"\n")==1346 and json.loads(scenario)["duration_model_cycles"]==STOP,"FIXED_STIMULUS_ONLY")
    args={"rom":(a.rom,32768,32768),"mask":(a.mask,8192,8192),
          "worker":(BASE/"f8ca_vm_fixed",CAP,None)}
    if a.reference:args["reference"]=(a.reference,CAP,None)
    origin={role:within(path,maxbytes,PINS[role],n) for role,(path,maxbytes,n) in args.items()}
    capture=a.out.resolve();capture.mkdir(exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="motronic-read-view-") as t:
        stage=Path(t).resolve()
        for role,b in {**origin,"tape":tape}.items():
            writing(stage/role,b)
            (stage/role).chmod(0o500 if role in ("worker","reference") else 0o400)
        receipt=[]
        if a.reference:receipt.append(run(stage,capture,"PassiveReference","accepted_passive_reference","reference"))
        receipt.append(run(stage,capture,"A","stock","worker"))
        stock_gate(capture/"A")  # must run before any treated process is constructed
        for lab,mode in (("B","fixed_view"),("Restock","stock"),("B_repeat","fixed_view")):
            receipt.append(run(stage,capture,lab,mode,"worker"))
        for role,(path,maxbytes,n) in args.items():
            within(path,maxbytes,PINS[role],n);within(stage/role,maxbytes,PINS[role],n)
        within(stage/"tape",65536,PINS["tape"])
    for l in ("run_id","launcher_nonce","pid_observed_by_launcher"):
        expect(len({r[l] for r in receipt})==len(receipt),"UNEXPECTED_SAME_PROCESS_IDENTITY")
    by={r["case"]:r for r in receipt}
    expect(by["A"]["members"]==by["Restock"]["members"] and
           by["B"]["members"]==by["B_repeat"]["members"],"NONDETERMINISTIC_SAME_MODE_CAPTURE")
    if a.reference:
        expect(by["PassiveReference"]["members"]=={k:by["A"]["members"][k] for k in NATIVE},
               "OBSERVER_MODIFIED_STOCK_BEHAVIOR")
    raw=canon({"schema":"motronic405-f8ca-process-evidence.v1","scope":"private-linux-vm-not-hardware",
      "inputs_sha256":PINS,"requested_model_tick":STOP,"input_tape_events":1346,
      "qualified_stock_gate_completed_before_B":True,"original_files_rehashed_after_all":True,
      "receipt_is_local_supervisor_observation_not_signature":True,
      "transport":False,"whole_state_rollback":False,"write_hardware":False,"runs":receipt})
    writing(capture/"receipt.json",raw)
    print("receipt SHA256",sha(raw))
    print("PASS separate A/B/stock-restart/repeat with bounded native outputs and exact stock gate")
if __name__=="__main__":main()
