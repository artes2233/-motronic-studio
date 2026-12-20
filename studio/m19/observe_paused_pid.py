"""External observer of only one child of the test localhost server."""
import argparse,hashlib,json,os,re,select,sys
from pathlib import Path

EXE="db7896492b7f4e5bfc1406010757b331cf8a4181e8b28330407b36f51babed29"
ROLES=["stock-paused-observer","stock-b25-rom","stock-b25-mask","initial_tape.csv","observed","4321019"]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("pid","server-pid","start-ticks"):p.add_argument("--"+k,type=int,required=True)
    a=p.parse_args()
    if min(a.pid,a.server_pid,a.start_ticks)<=0:raise ValueError("invalid PID identity")
    proc=Path("/proc")/str(a.pid)
    def check():
        raw=(proc/"stat").read_text()
        fields=raw.rsplit(")",1)[1].split()
        result={"pid":a.pid,"parent_pid":int(fields[1]),"kernel_start_ticks":int(fields[19]),
                "exe_sha256":hashlib.sha256((proc/"exe").read_bytes()).hexdigest()}
        if result!={"pid":a.pid,"parent_pid":a.server_pid,"kernel_start_ticks":a.start_ticks,"exe_sha256":EXE}:
            raise ValueError("external parent/start/worker identity mismatch")
        argv=(proc/"cmdline").read_bytes().rstrip(b"\0").split(b"\0")
        if [Path(x.decode("ascii")).name for x in argv]!=ROLES:raise ValueError("external argv roles")
        return result,fields[0]
    first,_=check()
    fd=os.pidfd_open(a.pid)
    try:
        if check()[0]!=first or select.select([fd],[],[],0)[0]:raise ValueError("external pidfd not bound to live child")
        for line in sys.stdin:
            if len(line)>256:raise ValueError("external observer cap")
            x=json.loads(line)
            if x=={"op":"exited"}:
                ok=bool(select.select([fd],[],[],1.0)[0])
                print(json.dumps({"pidfd_exited":ok,"process":first}),flush=True)
                if not ok:raise ValueError("expected sealed exit")
                return
            if set(x)!={"op","revision","cycle","native_seq","steps","snapshot"} or x["op"]!="snap":raise ValueError("external observer fields")
            if select.select([fd],[],[],0)[0]:raise ValueError("early child exit")
            identity,state=check()
            print(json.dumps({"revision":x["revision"],"cycle":x["cycle"],"steps":x["steps"],"native_seq":x["native_seq"],
                       "snapshot":x["snapshot"],"process":identity,"pidfd_alive":True,"proc_state":state,"argv_roles":ROLES}),flush=True)
    finally:os.close(fd)
if __name__=="__main__":main()

