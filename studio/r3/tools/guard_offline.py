"""Linux no-network, clean-environment wrapper for audited offline tests."""
import ctypes, errno, os, resource, socket, sys
lib=ctypes.CDLL("libseccomp.so.2",use_errno=True)
lib.seccomp_init.argtypes=[ctypes.c_uint32];lib.seccomp_init.restype=ctypes.c_void_p
lib.seccomp_syscall_resolve_name.argtypes=[ctypes.c_char_p];lib.seccomp_syscall_resolve_name.restype=ctypes.c_int
lib.seccomp_rule_add.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_int,ctypes.c_uint];lib.seccomp_rule_add.restype=ctypes.c_int
lib.seccomp_load.argtypes=[ctypes.c_void_p];lib.seccomp_load.restype=ctypes.c_int
ctx=lib.seccomp_init(0x7fff0000)
if not ctx: raise SystemExit("seccomp_init")
for name in b"socket socketpair bind listen accept accept4 connect getsockname getpeername sendto sendmsg sendmmsg recvfrom recvmsg recvmmsg shutdown setsockopt getsockopt io_uring_setup".split():
    nr=lib.seccomp_syscall_resolve_name(name)
    if nr>=0 and lib.seccomp_rule_add(ctx,0x00050000|errno.EPERM,nr,0)!=0: raise SystemExit("seccomp rule")
if lib.seccomp_load(ctx)!=0: raise SystemExit("seccomp_load")
try: socket.socket(socket.AF_INET,socket.SOCK_STREAM)
except PermissionError as e:
    if e.errno!=errno.EPERM: raise
else: raise SystemExit("network was not blocked")
resource.setrlimit(resource.RLIMIT_FSIZE,(16*2**20,16*2**20))
os.execvpe(sys.argv[1],sys.argv[1:],{'PATH':'/usr/bin:/bin','LC_ALL':'C','PYTHONDONTWRITEBYTECODE':'1'})
