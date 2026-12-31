import sys,json;from pathlib import Path;H=str(Path(__file__).resolve().parent);sys.path.insert(0,H)
from vm import VM
from t12a import coil
from tabs import parse,m as ROM
SRC=H+'/img/U.bin'
ROM=open(SRC,'rb').read()
L=[(o,p) for o,p in parse() if 2<=o<=0x12A]
ps=sorted(p for _,p in L)+[0xE676]
def info(o,p):
    sz=ps[ps.index(p)+1]-p
    if o==0x100: return sz,'ось',sz
    if o==0x110 or o==0x112: return sz,'ось',sz
    if 0x102<=o<=0x10E or 0x114<=o<=0x122: return sz,'строка',0
    n=ROM[p+1]
    if sz==2+2*n: return sz,'1D',2+n
    k=ROM[p+3+n]
    if sz==4+n+k+n*k: return sz,'2D',4+n+k
    return sz,'?',0
def drive(e,ect,s=0):
    e(f'adc 5 {ect}');e('run 500');e('rpm 250');e(f'run {1300+s}');e('ramp 1500 500');e('run 9500')
PT=[(2500,350,450,2500),(3500,500,600,900),(4200,700,800,900),(5500,900,1000,900)]
def meas(e):
    out=[]
    for r,maf,tps,t in PT:
        e(f'adc 2 {tps}');e(f'adc 0 {maf}');e(f'ramp {r} 200');e(f'run {t}');e('hso')
        inj=[];lat=[]
        for _ in range(20): e('run 9');inj.append(e.w(0x1568));lat.append(e.b(0x421)[0]);
        h=[x.split(',') for x in e('hso').split()]
        a,d=coil(e);out+=[('inj',r,sum(inj)/20),('ign',r,a),('dwell',r,d),('idle',r,float(h[2][1])),('h4',r,float(h[4][1])),('vanos',r,sum(x>>3&1 for x in lat)/20)]
    return out
if __name__=='__main__':
    k,N=int(sys.argv[1]),int(sys.argv[2]);res={}
    base={}
    noise={}
    for ect in (512,):
        rs=[]
        for sh in (0,3,7,13,29,41): e=VM(SRC);drive(e,ect,sh);rs.append(meas(e));x=e('rst');e.p.kill();base.setdefault(('rst',ect),x)
        base[ect]=rs[0];noise[ect]=[max(abs(r[i][2]-rs[0][i][2]) for r in rs) for i in range(len(rs[0]))]
    if k==0: print({e:[(b[0],b[1],round(b[2],1),round(n,2)) for b,n in zip(base[e],noise[e])] for e in noise})
    for o,p in L[k::N]:
        sz,ty,h=info(o,p)
        if ty=='ось': continue
        d=bytearray(ROM)
        for i in range(p+h,p+sz): d[i]=min(255,max(d[i]+1,round(d[i]*1.2)))
        f=f'{H}/sv{k}.bin';open(f,'wb').write(d);ef=[]
        for ect in (512,):
            e=VM(f);drive(e,ect);r=meas(e)
            for a,b,nz in zip(base[ect],r,noise[ect]):
                lim={'inj':max(15,a[2]*.006),'ign':.7,'dwell':60,'idle':3,'h4':3,'vanos':.4}[a[0]]
                if abs(a[2]-b[2])>max(lim,1.5*nz): ef.append((a[0],a[1],ect,round(a[2],2),round(b[2],2)))
            x=e('rst')
            if x!=base['rst',ect]: ef.append(('сброс',0,ect,base['rst',ect],x))
            e.p.kill()
        res[o]=ef
    json.dump(res,open(f'{H}/scv{k}.json','w'))
