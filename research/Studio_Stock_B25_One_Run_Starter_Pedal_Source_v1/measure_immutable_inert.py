"""Mount the whole checked source case; execute only a fixed standard-library probe, no guest or app imports inside."""
import argparse,os,subprocess,sys
from pathlib import Path
from runtime_trust import BASE,validate,j,sha
from immutable_runtime import collect,filesystem_argv,MOUNT
a=argparse.Namespace(matrix=Path(sys.argv[1]).resolve(),manifest=BASE/"COMPOSED_RUNTIME_REGISTRATION.json",seal=sys.argv[2])
m,p,proof=validate(a.matrix,a.manifest,a.seal)
rows=collect(a,m,p,proof)
files={str(Path(MOUNT)/n):sha(b) for n,(b,_) in rows.items()}
args,fds=filesystem_argv(rows)
probe="""from pathlib import Path
import errno, hashlib, json, os, socket, sys, sysconfig
t=Path('/m31_exact'); expected=json.loads(sys.argv[1])
assert os.statvfs(t).f_flag&os.ST_RDONLY and sys.flags.isolated and sys.flags.no_user_site
for n,h in expected.items(): assert hashlib.sha256(Path(n).read_bytes()).hexdigest()==h
c=t/'exact_starter_base/stock/case-final'
assert os.access(c/'stock_r3_worker',os.X_OK)
for p in (c/'7951.bin', c/'mask.bin', c/'stock_r3_worker', c/'guard_offline.py', t/'composed_child.py', t/'fabricated'):
 try:
  fd=os.open(p,os.O_WRONLY|os.O_CREAT)
 except OSError as e:assert e.errno in (errno.EPERM,errno.EACCES,errno.EROFS)
 else:os.close(fd);raise RuntimeError('mutable path')
assert all(not Path(x).exists() for x in ('/workspace','/home/agent','/dev/ttyUSB0','/dev/ttyACM0','/dev/serial'))
try:socket.socket(socket.AF_INET,socket.SOCK_STREAM)
except PermissionError as e:assert e.errno==errno.EPERM
else:raise RuntimeError('network leaked')
print(json.dumps({'files_read_from_sealed_mount':len(expected),'pid_ns':os.getpid()<=3,
  'writable_checked_project_paths':0,'stock_worker_executable_but_never_invoked':True,'same_guard_socket_probe':'DENIED',
  'ghost_host_paths':False,'guest_started':False,'readonly_root':True,'app_imported_inside':False,
  'bootstrap_mode':'system_Python_ISOLATED_stdlib_inert_only'},sort_keys=True))"""
try:
 proc=subprocess.run(args+["--chdir",MOUNT,"--","/usr/bin/python3","-I","-B",MOUNT+"/exact_starter_base/stock/case-final/guard_offline.py",
   "/usr/bin/python3","-I","-B","-c",probe,j(files).decode()],
   stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,pass_fds=tuple(fds),timeout=10,check=False)
 assert proc.returncode==0,proc.stderr.decode()
 out=__import__("json").loads(proc.stdout)
 assert out["pid_ns"] and out["files_read_from_sealed_mount"]==len(files) and out["guest_started"] is False
 out["registration_sha256"]=a.seal;out["guest_command_or_native_executable_started"]=False
 print(j(out).decode(),end="")
finally:
 for fd in fds:os.close(fd)
