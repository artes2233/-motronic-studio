"""Влияние карт: каждую по очереди +20 % и сравнение с исходной прошивкой.
T=A|U python3 scan.py <номер части> <всего частей>  ->  scan_<T>_<часть>.json"""
import json,sys
from t8 import *
from t12a import coil
LAST=0x12C if M3 else 0x12A
L=[(o,w(DIRROM+o)) for o in range(2,LAST+1,2)]
ps=sorted(p for _,p in L)+[DIRROM-8]
def info(o,p):
    """размер, тип, где начинаются данные"""
    sz=ps[ps.index(p)+1]-p;k=o-2 if M3 and o>0x86 else o    # номера кода 0701
    if k in(0x100,0x110,0x112): return sz,'ось',sz
    if 0x102<=k<=0x10E or 0x114<=k<=0x122: return sz,'строка',0
    n=ROM[p+1]
    if sz==2+2*n: return sz,'1D',2+n
    y=ROM[p+3+n]
    if sz==4+n+y+n*y: return sz,'2D',4+n+y
    return sz,'?',0
# режим: АЦП антифриза, точки (обороты, расходомер, дроссель, мс)
MODES={'холодный':(800,[(1000,200,100,900),(2500,350,250,700)]),
       'горячий':(180,[(850,200,100,1200),(2000,350,250,700),(4500,750,800,600),(3000,60,95,500)]),
       'полный газ':(180,[(2500,500,960,1300),(4200,650,960,700),(5500,700,960,700)]),
       'VANOS':(512,[(3500,500,600,1500),(4200,700,800,800)])}
def run(f,sh=0,reads=None):
    out=[];e=None
    for md,(ect,pts) in MODES.items():
        if md!='полный газ':
            if e: e.p.kill()
            e=VM(f);e(f'adc 5 {ect}');e('run 500');e('rpm 250');e(f'run {1300+sh}');e('ramp 850 500')
            if md!='холодный': e('ramp 1500 300');e('run 9500')
        elif not M3: e('w 127c 0 0')
        if reads is not None: e('romclr')
        for r,maf,tps,t in pts:
            e(f'adc 2 {tps}');e(f'adc 0 {maf}');e(f'ramp {r} 200');e(f'run {t}');e('hso');inj=ae=0;lat=[]
            for _ in range(16): e('run 9');inj+=e.w(0x1568)/16;ae+=e.b(0xAE)[0]/16;lat.append(e.b(0x1886)[0]>>3&1)
            h=[x.split(',') for x in e('hso').split()]
            out+=[('впрыск',md,r,inj),('угол',md,r,ae*.75),('накопление',md,r,coil(e)[1]),('клапан ХХ',md,r,float(h[2][1])),('клапан адсорбера',md,r,float(e.b(0x1573)[0])),('VANOS',md,r,1-sum(lat)/16)]
        if reads is not None:
            for x in e('rom').split(): reads.setdefault(int(x.split(':')[0],16),set()).add(md)
        out.append(('перезапуски',md,0,float(len(e('rst')))))
    e.p.kill();return out
LIM={'впрыск':10,'угол':.6,'накопление':250,'клапан ХХ':2,'клапан адсорбера':3,'VANOS':.4,'перезапуски':.5}
if __name__=='__main__':
    k,N=int(sys.argv[1]),int(sys.argv[2]);rd={};base=run(SRC[T],0,rd);noise=[0]*len(base)
    for sh in (3,11,29): noise=[max(n,abs(a[3]-b[3])) for n,a,b in zip(noise,base,run(SRC[T],sh))]
    res={}
    for o,p in L[k::N]:
        sz,ty,h=info(o,p);use=sorted({m for a in range(p,p+sz) for m in rd.get(a,())});ef=[]
        if ty!='ось' and use:
            d=bytearray(ROM)
            for i in range(p+h,p+sz): d[i]=min(255,max(d[i]+1,round(d[i]*1.2)))
            f=f'{H}/tmp_{T}{k}.bin';open(f,'wb').write(d)
            ef=[(a[0],a[1],a[2],round(a[3],2),round(b[3],2)) for a,b,n in zip(base,run(f),noise) if abs(a[3]-b[3])>max(LIM[a[0]],1.5*n,.008*a[3] if a[0]=='впрыск' else 0)]
        res[o]=dict(use=use,effect=ef);json.dump(res,open(f'{H}/scan_{T}_{k}.json','w'),ensure_ascii=False)
