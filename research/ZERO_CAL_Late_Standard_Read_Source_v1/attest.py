"""Same-process isolation evidence before exec of the exact passive 405 worker."""
from pathlib import Path
import errno
import hashlib
import json
import os
import resource
import socket
import stat
import sys

def need(ok, code):
    if not ok:
        raise ValueError(code)

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
    need(len(sys.argv)==8,"FIXED_ARGUMENTS")
    tag,nonce,rom_h,mask_h,tape_h,worker_h,host_namespaces= sys.argv[1:]
    need(tag in ("B25","ZERO_CAL_14400","ZERO_CAL_2400","OBS_B25","OBS_ZERO_CAL_14400","OBS_ZERO_CAL_2400"),"EXACT_CASE_TAG")
    need(len(nonce)==32 and all(x in "0123456789abcdef" for x in nonce),"FIXED_PRIVATE_NONCE")
    for name,size,expected in (("rom.bin",32768,rom_h),("mask.bin",8192,mask_h),("model_input.csv",None,tape_h),("worker",None,worker_h)):
        p=Path("/case")/name
        st=p.lstat()
        need(stat.S_ISREG(st.st_mode) and (size is None or st.st_size==size) and sha(p)==expected,"CASE_PIN_"+name.upper())
    need(Path.cwd()==Path("/case"),"CASE_CWD")
    props=dict((a.strip(),b.strip().split()[0]) for a,b in 
               (line.split(":",1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line) if b.strip())
    need(props.get("Seccomp")=="2" and props.get("NoNewPrivs")=="1","SECCOMP_NO_NEW_PRIVS_REQUIRED")
    need(all(int(props.get(k,"1"),16)==0 for k in ("CapEff","CapPrm","CapBnd","CapAmb")),"ZERO_CAPABILITIES_REQUIRED")
    host=json.loads(host_namespaces)
    ns={}
    for n in ("mnt","pid","ipc","uts"):
        ns[n]=os.readlink("/proc/self/ns/"+n)!=host[n]
    need(all(ns.values()),"NAMESPACES_NOT_ISOLATED")
    mount_lines=[x.split() for x in Path("/proc/self/mountinfo").read_text().splitlines()]
    def ro(target): return any(x[4]==target and "ro" in x[5].split(",") for x in mount_lines)
    need(ro("/case") and ro("/usr"),"READONLY_MOUNTS_REQUIRED")
    hidden=tuple(x for x in ("/workspace","/home","/run","/sys","/mnt","/host","/out") if Path(x).exists())
    need(not hidden,"HOST_ROOTS_VISIBLE")
    need(not list(Path("/dev").iterdir()),"DEVICE_TREE_NOT_EMPTY")
    need(not any(os.isatty(n) for n in range(3)),"NO_HOST_TTY")
    fds=[]
    for s in os.listdir("/proc/self/fd"):
        q=int(s)
        try: st=os.fstat(q)
        except OSError as err:
            if err.errno==errno.EBADF: continue
            raise
        need(not stat.S_ISSOCK(st.st_mode),"INHERITED_SOCKET")
        fds.append(q)
    need(sorted(fds)==[0,1,2] and stat.S_ISFIFO(os.fstat(0).st_mode),"INHERITED_FDS")
    # No contact with endpoints: test only that creation is denied after the stock guard.
    sockets={}
    for name,make in (
        ("AF_INET",lambda:socket.socket(socket.AF_INET,socket.SOCK_STREAM)),
        ("AF_INET6",lambda:socket.socket(socket.AF_INET6,socket.SOCK_STREAM)),
        ("AF_UNIX",lambda:socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)),
        ("socketpair",socket.socketpair),
    ):
        try: res=make()
        except OSError as err:
            need(err.errno==errno.EPERM,"NETWORK_ERRNO_"+name); sockets[name]="EPERM"
        else:
            for item in res if isinstance(res,tuple) else (res,): item.close()
            raise ValueError("NETWORK_CREATION_NOT_BLOCKED_"+name)
    limits={}
    for n,cap in (("CPU",42),("AS",640<<20),("CORE",0),("FSIZE",16<<20)):
        ab=resource.getrlimit(getattr(resource,"RLIMIT_"+n))
        need(0<=ab[0]<=ab[1]<=cap,"RESOURCE_LIMIT_"+n)
        limits[n]=list(ab)
    need(set(os.environ)<=set(("PATH","LC_ALL","PYTHONDONTWRITEBYTECODE")),"UNCLEAN_ENV")
    note={"schema":"motronic405.emulated_stock_reads_isolation.v1","case":tag,"run_id":nonce,"rom_sha256":rom_h,
          "mask_sha256":mask_h,"input_tape_sha256":tape_h,
          "native_worker_sha256":worker_h,"seccomp_mode":2,"no_new_privs":True,"caps_all_zero":True,
          "namespaces_separate":ns,"network_creation_blocked":sockets,"workspace_visible":False,
          "exposed_device_nodes":[],"readonly_case_and_usr":True,"fds":sorted(fds),"host_tty":False,
          "resource_limits":limits,"native_exec":"same_process_already_guarded","external_client_bytes":0,"within_guest_model_only":True}
    print("ISOLATION_JSON,"+json.dumps(note,sort_keys=True,separators=(",",":")),file=sys.stderr,flush=True)
    os.execv("/case/worker",["/case/worker"])

if __name__=="__main__":
    try: main()
    except (OSError,ValueError,KeyError) as e:
        print("ISOLATION_REFUSED,"+str(e),file=sys.stderr,flush=True)
        raise SystemExit(124)

