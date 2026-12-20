"""Observe only the loopback server's fixed f482 worker, before any native POST."""
import argparse,hashlib,json,os,select,time
from pathlib import Path
PIN="503b20ebf51950c12f95d2f62798cca2184774986e141c73601fba49a6514bf4"
ARGS=["worker","rom","mask","tape","observed","f482"]
def stat(p):
    s=(p/"stat").read_text().rsplit(")",1)[1].split()
    return int(s[1]),int(s[19])
def process(p,parent):
    pp,birth=stat(p)
    if pp!=parent:return None
    args=(p/"cmdline").read_bytes().rstrip(b"\0").split(b"\0")
    roles=[Path(i.decode("ascii")).name for i in args]
    if roles!=ARGS:return None
    sha=hashlib.sha256((p/"exe").read_bytes()).hexdigest()
    if sha!=PIN:return None
    fd=os.pidfd_open(int(p.name))
    try:
        if stat(p)!=(pp,birth) or select.select([fd],[],[],0)[0]:return None
        info={"pid":int(p.name),"parent_pid":pp,"kernel_start_ticks":birth,
              "exe_sha256":sha,"argv_roles":roles,"pidfd_observed_live":True}
        # Send the observation as soon as it is known, independent of HTTP.
        print(json.dumps({"event":"observed",**info}),flush=True)
        ok=bool(select.select([fd],[],[],17)[0])
        print(json.dumps({"event":"exited","pid":int(p.name),"pidfd_observed_exit":ok}),flush=True)
        return info
    finally:os.close(fd)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("parent_pid",type=int);a=p.parse_args()
    assert a.parent_pid>0
    print('READY',flush=True)
    end=time.monotonic()+15
    while time.monotonic()<end:
        for p in Path("/proc").iterdir():
            if not p.name.isascii() or not p.name.isdecimal():continue
            try:
                if process(p,a.parent_pid) is not None:return
            except (OSError,ValueError,UnicodeError):pass
        time.sleep(.002)
    print(json.dumps({"event":"unsampled","reason":"short child not captured by external observer"}),flush=True)
if __name__=="__main__":main()

