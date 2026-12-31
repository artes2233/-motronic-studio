import subprocess
from pathlib import Path
H=str(Path(__file__).resolve().parent)
import os;AUTH=not os.environ.get('NOAUTH')
class VM:
    def __init__(s,img=H+'/img/S.bin'):
        s.p=subprocess.Popen([H+'/vm413',img],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        # 0800: признак «противоугонный код принят» ставим сами, сигнал сигнализации модель не подаёт
        if AUTH and b'0800' in open(img,'rb').read()[0xFFBE:0xFFCE]: s('auth 1')
    def __call__(s,x): s.p.stdin.write(x+'\n');s.p.stdin.flush();return s.p.stdout.readline().strip()
    def b(s,a,n=1): return bytes.fromhex(s(f'r {a:x} {n}'))
    def w(s,a): d=s.b(a,2);return d[0]|d[1]<<8
