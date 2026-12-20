#!/usr/bin/env python3
"""One fixed stock sensor-only process. The observation receipt is separate from native files."""
import argparse,json,os,platform,resource,secrets,stat,subprocess,tempfile,time
from pathlib import Path
from prepare import DOT49,FUEL,STEP,PREFIX,STOP,fixed,need,sha
HERE=Path(__file__).resolve().parent
ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
WORKER="b61b3d64ce5902f0fdabd7c69b202fc686ff277ab8974f4ef402938ab2bd2284"
IGNITION="b3838331456071a80d2e1c496c17cc955d4e6b6b9883d61f3848451e5cd367ea"
TRACE="bf3e889a25d05bf407ef9e997f251c415e6203e3550ed3830ff95e83fa044136"
PROFILE="B25_7951_F425_STOCK_V3_STEP_ONLY"
SCHEMA="motronic405-f425-stock-read-only-receipt.v1"
ROLE_CAP={"native_steps.csv":3*1024*1024,"native_access.csv":3*1024*1024,"windows.csv":4096,
          "applied_inputs.csv":512*1024,"summary.txt":2048}
TAPE_LEN=73195
def caps():
    for k,v in [(resource.RLIMIT_CPU,12),(resource.RLIMIT_AS,768*1024*1024),
                (resource.RLIMIT_FSIZE,3*1024*1024),(resource.RLIMIT_CORE,0)]:
        resource.setrlimit(k,(v,v))
def canon(r):return (json.dumps(r,indent=2,sort_keys=True,ensure_ascii=True)+"\n").encode("ascii")
def item(b):return {"bytes":len(b),"sha256":sha(b)}
def write(p,b):
    with p.open("xb") as f:f.write(b)
def reg(p,cap,pin=None):
    s=p.lstat();need(stat.S_ISREG(s.st_mode) and s.st_size<=cap,"REGULAR_BOUNDED_FILE:"+p.name)
    return fixed(p,cap,pin)
def launch(rom_path,mask_path,out):
    need(platform.system()=="Linux" and platform.machine()=="x86_64","PINNED_LINUX_X86_64")
    files={"rom":reg(rom_path,32768,ROM),"mask":reg(mask_path,8192,MASK),
           "sensor_tape":reg(HERE/"input_tape.csv",TAPE_LEN,PREFIX),
           "worker":reg(HERE/"f425_observer",512*1024,WORKER)}
    out.mkdir(exist_ok=False,mode=0o700);out=out.resolve(strict=True)
    native=out/"native"
    with tempfile.TemporaryDirectory(prefix=".f425-private-",dir=out) as tmp:
        p=Path(tmp)
        for k,v in files.items():write(p/k,v)
        (p/"worker").chmod(0o500)
        job="f425job-"+secrets.token_hex(16);run="f425run-"+secrets.token_hex(16);nonce=secrets.token_hex(24)
        started=time.time_ns();m0=time.monotonic_ns()
        with (out/"worker.stdout").open("xb") as f:
            with subprocess.Popen([*(str(p/k) for k in ("worker","rom","mask","sensor_tape")),str(native)],
                                  cwd=p,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,
                                  env={"LANG":"C","LC_ALL":"C"},preexec_fn=caps) as q:
                pid=q.pid
                try:code=q.wait(timeout=25)
                except subprocess.TimeoutExpired:q.kill();q.wait();raise ValueError("WORKER_TIMEOUT")
        elapsed=time.monotonic_ns()-m0;finished=time.time_ns()
        for k,b in files.items():need(reg(p/k,len(b))==b,"SANDBOX_INPUT_CHANGED:"+k)
    need(reg(rom_path,32768,ROM)==files["rom"] and reg(mask_path,8192,MASK)==files["mask"],"ORIGINAL_IMAGE_CHANGED")
    std=reg(out/"worker.stdout",4096)
    if code not in (0,3):raise ValueError("ONE_STOCK_WORKER_FAILED:"+str(code)+":"+std.decode("ascii","replace"))
    need({p.name for p in native.iterdir()}==set(ROLE_CAP),"EXACT_OUTPUT_ROLE_NAMES")
    members={n:reg(native/n,c) for n,c in ROLE_CAP.items()}
    need(members["summary.txt"]==std,"NATIVE_STDOUT_MISMATCH")
    summary={k:v for k,v in (x.split("=",1) for x in std.decode("ascii").strip().split())}
    need((slots:=summary.get("windows")) is not None and summary.get("status")==
         ("complete" if code==0 else "no_complete_two_context_witness") and (code!=0 or slots=="2"),
         "EXPECTED_PROCESS_EXIT_STATUS")
    lead={"schema":SCHEMA,"mode_at_capture":"FRESH_STOCK_VM_READ_ONLY","profile":PROFILE,
          "job_id":job,"run_id":run,"launcher_nonce":nonce,"created_by":"SEPARATE_FIXED_HOST_LAUNCHER",
          "one_spawn":True,"pid":pid,"exit_code":code,"started_at_ns":started,"finished_at_ns":finished,
          "elapsed_monotonic_ns":elapsed,"target_tick":STOP,"input_identities":{k:item(b) for k,b in files.items()},
          "historical_archive_sha256":IGNITION,"historical_trace_member_sha256":TRACE,
          "dot49_base_sha256":DOT49,"fuel_source_tape_sha256":FUEL,"full_v3_step_tape_sha256":STEP,
          "original_images_after":{"rom":item(files["rom"]),"mask":item(files["mask"])},
          "capture_members":{n:item(b) for n,b in sorted(members.items())},
          "worker_stdout":item(std),"terminal":summary,"scope":{
              "read_only_stock_model":True,"originals_unchanged":True,"virtual_sensor_input_only":True,
              "physical_ecu":False,"kline_or_uart_client":False,"view_or_mutation":False,"arbitrary_writer":False}}
    receipt=canon(lead);write(out/"receipt.json",receipt)
    print(sha(receipt),out/"receipt.json")
    print(std.decode("ascii"),end="")
    return code
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("rom","mask","out"):p.add_argument(k,type=Path)
    a=p.parse_args();raise SystemExit(launch(a.rom,a.mask,a.out))
