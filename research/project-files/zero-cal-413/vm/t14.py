import sys;from pathlib import Path;H=str(Path(__file__).resolve().parent);sys.path.insert(0,H)
from t8 import *
class K:
    def __init__(s,e): s.e=e;s.buf=[];s.seq=0
    def get(s,ms=400):
        for _ in range(int(ms)):
            if s.buf: return s.buf.pop(0)
            s.e('run 1');s.buf+=[int(x.split(':')[1],16) for x in s.e('tx').split()]
    def put(s,b): s.e('run 1');s.e(f'rx 1000 {b:02x}');s.e('run 1.2')
    def open(s,addr=0x10):
        s.e('tx');par=bin(addr&0x7f).count('1')%2==0
        fr=[0]+[addr>>i&1 for i in range(7)]+[int(par)]+[1]
        for b in fr: s.e('in 0 %x'%(0xB9|b<<1));s.e('in 1 %x'%(0xFD|b<<1));s.e('run 200')
        s.e('in 0 bb');s.e('in 1 ff');r=[s.get(1500),s.get(),s.get()]
        if None in r: return r,None
        s.put(~r[2]&255);out=[]
        for _ in range(12):
            b=s.block()
            if b is None: break
            out.append(b)
            if b[2]==9: break
            s.cmd(9)
        return bytes(r).hex(),[x.hex() for x in out]
    def block(s):
        L=s.get(1500)
        if L is None: return None
        o=[L];s.put(~L&255)
        for i in range(L-1):
            b=s.get()
            if b is None: return None
            o.append(b);s.put(~b&255)
        o.append(s.get());s.seq=o[1];return bytes(x if x is not None else 0 for x in o)
    def cmd(s,c,data=()):
        f=[3+len(data),(s.seq+1)&255,c,*data];s.seq=f[1]
        for b in f: s.put(b);s.get(60)
        s.put(3)
    def ask(s,c,data=()): s.cmd(c,data);r=s.block();return r and r.hex()
def session(e):
    k=K(e);r=k.open();a=[k.ask(9),k.ask(7),k.ask(1,(4,0x14,0xCC)),k.ask(3,(4,0xD0,0x02)),k.ask(8,(1,))]
    k.cmd(6);return r,a
if __name__=='__main__':
    k=sys.argv[1]
    if k=='s': e=VM(SRC[T])
    else: e=Ecu(img(T))
    e('run 500')
    if k=='z2': e.enter();overlay(e);e.cmd([8]);e('run 100')
    run=len(sys.argv)>2
    if run: start(e)
    print(k,run,session(e),e('rst'))
    if k!='s': e('run 6000');print('  A5 after KW71',e.enter())
