import subprocess
from pathlib import Path
H=str(Path(__file__).resolve().parent)
class VM:
    def __init__(s,img=H+'/img/S.bin'):
        s.p=subprocess.Popen([H+'/vm413',img],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    def __call__(s,x): s.p.stdin.write(x+'\n');s.p.stdin.flush();return s.p.stdout.readline().strip()
    def b(s,a,n=1): return bytes.fromhex(s(f'r {a:x} {n}'))
    def w(s,a): d=s.b(a,2);return d[0]|d[1]<<8
