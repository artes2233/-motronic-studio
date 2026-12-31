from vm import VM
from lib import *
class KW:
    def __init__(s,e):s.e=e;s.cnt=0;s.q=[]
    def get(s,ms=400):
        for _ in range(int(ms/1)):
            if s.q:return s.q.pop(0)
            s.e('run 1')
            for x in s.e('tx').split():
                f=x.split(':');s.q.append((int(f[0]),int(f[1],16),f[2]+':'+f[3]))
        return None
    def init(s,addr=0x10):
        e=s.e;e('echo 0');e('tx');bits=[0]+[addr>>i&1 for i in range(8)]+[1]
        for b in bits:
            e('in 1 '+('ff' if b else 'fd'));e('in 0 '+('bb' if b else 'b9'));e('run 200')
        r=[s.get(1500),s.get(300),s.get(300)]
        if None in r:return r
        s.port=r[0][2]
        e('run 20');e('rx 100 %02x'%(r[2][1]^255));return [x[1] for x in r]
    def rblk(s):
        b=[];n=None
        while n is None or len(b)<=n:
            x=s.get(900)
            if x is None:return ('обрыв',bytes(b))
            b.append(x[1])
            if n is None:n=x[1]
            if len(b)<=n:s.e('run 1');s.e('rx 200 %02x'%(x[1]^255))
        s.cnt=b[1];return bytes(b)
    def sblk(s,title,data=()):
        c=(s.cnt+1)&255;b=[len(data)+3,c,title,*data,3]
        for i,v in enumerate(b):
            s.e('run 3');s.e('rx 100 %02x'%v)
            if i<len(b)-1:
                x=s.get(600)
                if x is None or x[1]!=v^255:return 'нет подтверждения %d %s'%(i,x)
        return None
    def talk(s,title,data=()):
        r=s.sblk(title,data)
        if r:return r
        o=[]
        while 1:
            b=s.rblk();o.append(b)
            if type(b) is tuple or b[2]==9 or len(o)>12:return o
            s.sblk(9)
            if title not in(0,7) or b[2]==0xA:pass
def full(e):
    k=KW(e);o=[k.init()]
    if None in o[0]:return o
    while 1:
        b=k.rblk();o.append(b)
        if type(b) is tuple or b[2]==9 or len(o)>12:break
        k.sblk(9)
    return k,o
if __name__=='__main__':
    e=VM(SRC);e('run 700');r=full(e);print(r)
