# usage: fast.py <S|U|A|M|G> <baud> ; run-time copies only
import sys,os
from functools import reduce
k,b=sys.argv[1],int(sys.argv[2])
echo=int(sys.argv[3]) if len(sys.argv)>3 else 1
os.environ['T']=k;sys.path.insert(0,'/tmp/g/vm');os.chdir('/tmp/g/vm')
import t8,cfg;from cl import Ecu;from t12a import coil
IM=cfg.img(k,b);SLOT=cfg.SLOT;start=t8.start;F=cfg.maps[0][1];ROM=cfg.ROM;SRC=cfg.SRC[k];idx,sz=cfg.maps[0][0],cfg.maps[0][2];D=4+ROM[F+1]+ROM[F+3+ROM[F+1]];N=sz-D
def phys(e): return (e.w(0x14cc),e.b(0xAE)[0])+tuple(coil(e))+(e.w(0x1568),)
from vm import VM
fr=lambda p:bytes([0x3C,len(p)])+bytes(p)+bytes([(sum(p)+len(p))&255,reduce(lambda a,b:a^b,p,len(p))])
class Q(Ecu):
    T=2 # host turnaround, ms
    def cmd(s,p,tries=6,wait=400):
        p=bytes(p);f=fr(p)
        for t in range(tries):
            if t:s.retries+=1
            s.tx();s.send(f);buf=b''
            for _ in range(int(150+(len(f)+40)*s.us/1000)):
                s('run 1');s.ms+=1;buf+=s.tx();i=buf.find(b'\xc3')
                if i>=0 and len(buf)>=i+2 and len(buf)>=i+4+buf[i+1]:
                    n=buf[i+1];q=buf[i+2:i+2+n]
                    if buf[i:i+4+n]==bytes([0xC3,n])+q+bytes([(sum(q)+n)&255,reduce(lambda a,b:a^b,q,n)]) and q[0]==p[0]|128:
                        s('run %d'%s.T);s.ms+=s.T;return q[1:]
            s('run 30');s.ms+=30
    ms=0
def T(q): return int(q('run 0.01').split(' t ')[1].split()[0])
def sync(p,e):
    d=T(e)-T(p)
    if d>0:p('run %d'%d)
    elif d<0:e('run %d'%-d)
def speed(e,tag):
    e.ms=0;n=20
    for i in range(n):assert e.ok([3,(SLOT+D+i)&255,(SLOT+D+i)>>8,ROM[F+D+i]])
    cell=e.ms/n;e.ms=0
    for i in range(0,N,31):
        a=SLOT+D+i;assert e.ok([3,a&255,a>>8]+list(ROM[F+D+i:F+D+min(N,i+31)]))
    w=e.ms;r=b''
    for i in range(0,N,32): r+=e.rd(SLOT+D+i,min(32,N-i))
    tot=e.ms;assert r==ROM[F+D:F+D+N];e.ms=0
    for _ in range(30): assert e.cmd([6])
    print(k,b,tag,f'cell {cell:.1f} ms  map{N}: write {w} +read = {tot} ms  log {30000/e.ms:.1f} fr/s','retries',e.retries,'lat',e('lat'),flush=True)
e=Q(IM,b,echo);e('run 500');r=e.enter();PH=float(os.environ.get('PH','0'));e(f'run {PH}') if PH else 0;print(k,b,'enter',r,e('lat'),flush=True)
if not r: sys.exit('NO SESSION')
assert e.mode(2) and e.copy(SLOT,F,sz) and e.ptr(idx,SLOT)
speed(e,'stop');start(e);e.cmd([1]) or e.enter()
# load: dense traffic (31-byte writes, 32-byte reads, log) against the same image without a session
p=VM(IM);start(p)
import random;R=random.Random(1)
for rpm,maf,tps in ((850,200,100),(3000,500,500),(6500,850,900)):
    res=[]
    sync(p,e)
    for q in(p,e):
        q(f'adc 2 {tps}');q(f'adc 0 {maf}');q(f'ramp {rpm} 500');q('run 1000')
    if rpm!=850: speed(e,str(rpm))
    else:e('lat')
    e.retries=0;t0=e.ms;n=0
    while e.ms-t0<1500:
        i=R.randrange(N-32);a=SLOT+D+i;c=n%3;n+=1
        x=e.ok([3,a&255,a>>8]+list(ROM[F+D+i:F+D+i+31])) if c==0 else e.rd(a,32)==ROM[F+D+i:F+D+i+32] if c==1 else e.cmd([6]) is not None
        assert x
        res.append(1)
    sync(p,e)
    print(k,b,'load',rpm,'frames',n,'retries',e.retries,'lat',e('lat'),'no session',phys(p),'session',phys(e),'resets',p('rst'),'|',e('rst'),flush=True)
