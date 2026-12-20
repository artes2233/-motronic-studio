"""Construct the one verified stock case as a read-only mount from sealed buffers."""
from pathlib import Path,PurePosixPath
import errno,fcntl,os
from runtime_trust import BASE,CASE,OLD,pin,sha,j,dec,require,STARTER_SEAL,WORKER,GUARD
MOUNT="/m31_exact"
MATRIX_SHA="b23f7b7919959330cc9d405a494cbde6deb833bc4cdbed1756d0b7a12882528a"
APP_CHILD="composed_child.py"
STARTER_CASE_PRE="2f6f5e5facc8e1ba9cc142322dea609ca732afafaaca79891ed2b8ee84aa1cac"
def sealed_buffer(name,data):
 fd=os.memfd_create(name,flags=os.MFD_ALLOW_SEALING|os.MFD_CLOEXEC)
 try:
  with os.fdopen(os.dup(fd),"wb",closefd=True) as w:w.write(data)
  os.lseek(fd,0,os.SEEK_SET)
  F_ADD_SEALS=getattr(fcntl,"F_ADD_SEALS",1033);F_GET_SEALS=getattr(fcntl,"F_GET_SEALS",1034)
  bits=sum(getattr(fcntl,n,k) for n,k in (("F_SEAL_SEAL",1),("F_SEAL_SHRINK",2),("F_SEAL_GROW",4),("F_SEAL_WRITE",8)))
  fcntl.fcntl(fd,F_ADD_SEALS,bits);require(fcntl.fcntl(fd,F_GET_SEALS)&bits==bits,"FD_IS_NOT_IMMUTABLE")
  try:os.pwrite(fd,b"x",0)
  except OSError as e:require(e.errno==errno.EPERM,"UNEXPECTED_MEMFD_WRITE_FAILURE")
  else:raise ValueError("MEMFD_COULD_BE_CHANGED_AT_USE")
  return fd
 except BaseException:os.close(fd);raise

def collect(a,m,p,proof):
 rows={}
 def add(path,d,source=None,perm="0400"):
  pp=PurePosixPath(path);require(not pp.is_absolute() and len(pp.parts)>=1 and len(pp.parts)<=8 and not set(pp.parts)&{"..","."} and path not in rows,
   "BAD_PRIVATE_IMMUTABLE_MEMBER")
  rows[path]=(pin(source or BASE/path,d),perm)
 for k,d in m["files"].items():add(k,d)
 add("COMPOSED_RUNTIME_REGISTRATION.json",a.seal,a.manifest)
 add("Engine_One_Run_Preflight.json",m["preflight_sha256"])
 for k,d in p["diagnostic_chooser"]["original_files"].items():add("original_chooser/"+k,d)
 add("verified_matrix.zip",MATRIX_SHA,a.matrix)
 add("exact_starter_base/Starter_Local_Runtime_Seal.json",STARTER_SEAL)
 so=dec(rows["exact_starter_base/Starter_Local_Runtime_Seal.json"][0])
 add("exact_starter_base/Starter_Exact_Registration_Preflight.json",so["registration_sha256"])
 for k,d in so["application_sources"].items():add("exact_starter_base/"+k,d)
 add("exact_starter_base/stock/case-final/PREFLIGHT.json",STARTER_CASE_PRE)
 for k,d in proof["candidate_members"].items():add("exact_starter_base/stock/"+k,d)
 for k,d in proof["stock_members"].items():add("exact_starter_base/stock/case-final/"+k,d)
 add("exact_starter_base/stock/case-final/derived_bridge.py",proof["derived_sha256"])
 add("exact_starter_base/stock/case-final/stock_r3_worker",WORKER,perm="0500")
 return rows

def filesystem_argv(rows):
 require(0<len(rows)<=80,"BOUNDED_STOCK_SNAPSHOT")
 args=["/usr/bin/bwrap","--die-with-parent","--unshare-pid","--ro-bind","/usr","/usr","--ro-bind","/lib","/lib",
       "--ro-bind-try","/lib64","/lib64","--symlink","usr/bin","/bin","--proc","/proc","--dev","/dev","--tmpfs",MOUNT]
 dirs=set()
 for n in rows:
  p=PurePosixPath(n)
  require(not p.is_absolute() and len(p.parts)<=8 and n==str(p) and not(set(p.parts)&{"..","."}),"UNSAFE_SNAPSHOT_NAME")
  for d in p.parents:
   if str(d)!=".":dirs.add(str(d))
 for d in sorted(dirs,key=lambda k:(k.count("/"),k)):args+=["--dir",MOUNT+"/"+d]
 fds=[]
 try:
  for n,(b,perm) in sorted(rows.items()):
   require(type(b) is bytes and 0<len(b)<=4194304 and perm in ("0400","0500"),"BOUNDED_READ_ONLY_STOCK_FILE")
   fd=sealed_buffer("m31-exact-byte-buffer",b);fds.append(fd)
   args+=["--perms",perm,"--ro-bind-data",str(fd),MOUNT+"/"+n]
  args+=["--remount-ro",MOUNT]
  return args,fds
 except BaseException:
  for fd in fds:os.close(fd)
  raise

def launch_spec(rows,evidence,seal):
 args,fds=filesystem_argv(rows)
 guard=MOUNT+"/exact_starter_base/stock/case-final/guard_offline.py"
 require("exact_starter_base/stock/case-final/guard_offline.py" in rows and sha(rows["exact_starter_base/stock/case-final/guard_offline.py"][0])==GUARD,
   "UNCHANGED_OFFLINE_GUARD_BYTES_IN_SNAPSHOT_REQUIRED")
 args+=["--dir","/evidence","--bind",str(evidence),"/evidence","--chdir",MOUNT,"--","/usr/bin/python3","-I","-B",guard,
        "/usr/bin/python3","-I","-B",MOUNT+"/boot_verified_child.py",seal]
 return args,fds
