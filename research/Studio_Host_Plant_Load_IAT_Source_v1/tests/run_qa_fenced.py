"""QA-only fence around the exact user entry; forbids subprocesses and device access."""
import runpy
from pathlib import Path
import socket
import sys

selected = Path(sys.argv[1]).resolve(strict=True)

def audit(event, args):
    if event.startswith(("subprocess.", "ctypes.")) or event in {"os.fork","os.exec","os.posix_spawn","os.system"}:
        raise PermissionError("model QA does not start a guest or a utility")
    if event == "socket.__new__" and args[1] != socket.AF_INET:
        raise PermissionError("model QA only permits numeric IPv4 loopback")
    if event in {"socket.bind","socket.connect"}:
        addr = args[1]
        if not (type(addr) is tuple and len(addr)==2 and addr[0]=="127.0.0.1"):
            raise PermissionError("model QA sockets are loopback only")
    if event in {"socket.getaddrinfo","socket.gethostbyname","socket.gethostbyaddr","socket.getnameinfo"}:
        raise PermissionError("model QA does not resolve hosts")
    if event == "open" and isinstance(args[0],(str,bytes)):
        name = args[0].decode() if isinstance(args[0],bytes) else args[0]
        if name.startswith(("/dev/","/sys/","/proc/")):
            raise PermissionError("model QA never reads devices")

sys.addaudithook(audit)
sys.argv = [str(selected)]
runpy.run_path(str(selected),run_name="__main__")
