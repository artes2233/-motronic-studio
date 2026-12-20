"""Full exact ABA immutable source tree; only stock guard and a fixed inert stdlib probe execute."""
import argparse,os,subprocess,json
from pathlib import Path
from aba_runtime_guard import BASE,MOUNT,verify,frozen_argv,sha,j
p=argparse.ArgumentParser()
p.add_argument("--matrix",required=True,type=lambda x:Path(x).resolve());p.add_argument("--seal",required=True);a=p.parse_args()
m,_,_,rows=verify(a.matrix,BASE/"ABA_RUNTIME_REGISTRATION.json",a.seal)
argv,fds=frozen_argv(rows)
code="""from pathlib import Path
import errno,hashlib,json,os,socket,sys
tree=Path('/m31_exact')
assert os.statvfs(tree).f_flag&os.ST_RDONLY
assert sys.flags.isolated and sys.flags.no_user_site
sec=dict(q.split(':',1) for q in Path('/proc/self/status').read_text().splitlines() if ':' in q)
assert sec['Seccomp'].strip()=='2' and sec['NoNewPrivs'].strip()=='1'
files=json.loads(sys.argv[1])
for f,h in files.items():assert hashlib.sha256((tree/f).read_bytes()).hexdigest()==h
case=tree/'stock/case-final'
for f in (case/'7951.bin',case/'mask.bin',case/'guard_offline.py',case/'stock_r3_worker',tree/'aba_native_child.py',tree/'new_file'):
 try: k=os.open(f,os.O_WRONLY|os.O_CREAT)
 except OSError as e:assert e.errno in (errno.EACCES,errno.EPERM,errno.EROFS)
 else:os.close(k);raise AssertionError("AT_USE_PATH_MUTABLE")
assert os.access(case/'stock_r3_worker',os.X_OK)
assert all(not Path(z).exists() for z in ('/workspace','/home/agent','/dev/ttyUSB0','/dev/ttyACM0','/dev/serial'))
assert os.getpid()<=3
try:socket.socket(socket.AF_INET,socket.SOCK_STREAM)
except PermissionError as e:assert e.errno==errno.EPERM
else:raise AssertionError("NETWORK_NOT_DENIED")
print(json.dumps({"immutable_files":len(files),"readonly_case":True,"unmodified_guard_denies_network":True,
 "stock_worker_executable_never_run":True,"guest_started":False,"unknown_host_paths_absent":True,"pid_namespace":True}))"""
try:
 r=subprocess.run(argv+["--chdir",MOUNT,"--","/usr/bin/python3","-I","-B",MOUNT+"/stock/case-final/guard_offline.py",
  "/usr/bin/python3","-I","-B","-c",code,j({n:sha(b) for n,(b,_) in rows.items()}).decode()],
  pass_fds=tuple(fds),stdin=subprocess.DEVNULL,capture_output=True,timeout=10)
 assert r.returncode==0,r.stderr.decode()
 print(j({"registration_sha256":a.seal,**json.loads(r.stdout)}).decode(),end="")
finally:
 for fd in fds:os.close(fd)
