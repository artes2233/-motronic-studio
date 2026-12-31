import subprocess,os
class VM:
    def __init__(s,img,exe=os.path.join(os.path.dirname(os.path.abspath(__file__)),'vm404')):
        s.p=subprocess.Popen([exe,img],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    def __call__(s,x): s.p.stdin.write(x+'\n');s.p.stdin.flush();return s.p.stdout.readline().strip()
    def b(s,a,n=1): return bytes.fromhex(s(f'r {a:x} {n:x}'))
    def w(s,a): d=s.b(a,2);return d[0]|d[1]<<8
