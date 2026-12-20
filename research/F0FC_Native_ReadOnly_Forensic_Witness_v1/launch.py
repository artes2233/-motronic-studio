"""Bounded launch of a single pinned B25 sensor-only observer. No external transport."""
from datetime import datetime,timezone
from pathlib import Path
import argparse,hashlib,json,platform,resource,secrets,stat,subprocess,tempfile,time
from prepare import DOT49,LOAD,PREFIX,STOP
HERE=Path(__file__).resolve().parent
PINS={"rom":"57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822",
      "mask":"5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8",
      "worker":"a84d2079cac7ae0721761773fe04e4065316707816ed1f36aa3102eeb2d39f07",
      "tape":PREFIX,"dot49_archive":DOT49,"archival_f0fc_result":LOAD}
N=set(("native_access.csv","native_steps.csv","natural_calls.csv","axis_publications.csv","adc_applied.csv","summary.txt"))
def need(x,msg):
    if not x:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(o):return (json.dumps(o,sort_keys=True,separators=(",",":"))+"\n").encode()
def read(p,cap,pin=None,length=None):
    with Path(p).open("rb") as f:b=f.read(cap+1)
    need(len(b)<=cap and (pin is None or sha(b)==pin) and (length is None or len(b)==length),"pin/size "+str(Path(p).name))
    return b
def record(b):return {"bytes":len(b),"sha256":sha(b)}
def guard():
    for k,n in ((resource.RLIMIT_CPU,12),(resource.RLIMIT_AS,768*1024*1024),(resource.RLIMIT_FSIZE,2*1024*1024),
                (resource.RLIMIT_CORE,0)):
        resource.setrlimit(k,(n,n))
def write(p,b):
    with p.open("xb") as f:f.write(b)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("rom","mask","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    need(platform.system()=="Linux" and platform.machine()=="x86_64","Linux x86-64 only")
    src={"rom":(a.rom,32768,32768),"mask":(a.mask,8192,8192),
         "worker":(HERE/"f0fc_observer",4*1024*1024,None),"tape":(HERE/"input_tape.csv",98573,98573)}
    for key,(path,cap,n) in src.items():read(path,cap,PINS[key],n)
    dest=a.out.resolve();dest.mkdir(exist_ok=False);native=dest/"native"
    nonce=secrets.token_hex(24)
    with tempfile.TemporaryDirectory(prefix="m405-f0fc-readonly-") as t:
        stage=Path(t)
        for k,(path,cap,n) in src.items():
            write(stage/k,read(path,cap,PINS[k],n))
            (stage/k).chmod(0o500 if k=="worker" else 0o400)
        stamp=datetime.now(timezone.utc).isoformat();m0=time.monotonic_ns()
        log=dest/"worker.stdout"
        with log.open("xb") as f:
            with subprocess.Popen([*(str(stage/k) for k in ("worker","rom","mask","tape")),str(native)],
                 cwd=stage,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,env={"LANG":"C","LC_ALL":"C"},
                 preexec_fn=guard,start_new_session=True,close_fds=True) as c:
                proc=c.pid
                try:code=c.wait(timeout=16)
                except subprocess.TimeoutExpired:
                    c.kill();c.wait();raise
        finish=datetime.now(timezone.utc).isoformat();m1=time.monotonic_ns()
        need(code in (0,3),"native did not finish: "+read(log,8192).decode("ascii",errors="replace"))
        for k,(path,cap,n) in src.items():
            read(stage/k,cap,PINS[k],n);read(path,cap,PINS[k],n)
    need({p.name for p in native.iterdir()}==N,"native output roles")
    files={}
    for n in sorted(N):
        x=native/n;need(stat.S_ISREG(x.lstat().st_mode),"unexpected native file type")
        files[n]=record(read(x,2*1024*1024))
    std=read(log,8192);need(record(std)==files["summary.txt"],"fresh stdout / summary binding")
    lead={"schema":"motronic405-f0fc-forensic-process.v1","rom_profile":"B25_7951_ONLY",
          "scope":"STOCK_SENSOR_INPUTS_READ_ONLY_VM_NO_UART_CLIENT",
          "archive_not_substituted":True,"physical":False,"permitted_write":False,
          "process_exit":code,"inputs_sha256":PINS,"host_requested_cycles":STOP,
          "input_tape_event_count":6014,"pid_observed":proc,"run_id":"f0fc-ro-"+nonce,
          "launcher_nonce":nonce,"utc_start":stamp,"utc_end":finish,"elapsed_monotonic_ns":m1-m0,
          "member_inventory":files,"worker_stdout":record(std),"original_inputs_rechecked":True}
    receipt=canon(lead);write(dest/"receipt.json",receipt)
    print(sha(receipt),str(dest/"receipt.json"));print(std.decode("ascii"),end="")
    if code:raise SystemExit(code)
if __name__=="__main__":main()
