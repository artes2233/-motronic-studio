import sys;from pathlib import Path;H=str(Path(__file__).resolve().parent);sys.path.insert(0,H)
from t8 import *
k=sys.argv[1];t=sys.argv[2]
def coil(e):
    c=[x.split(':') for x in e('coil 60').split()]
    d=[(float(x[1])%120) for x in c if int(x[3])==0]
    on={};dw=[]
    for x in c:
        if x[3]!='0': on[x[2]]=int(x[0])
        elif x[2] in on: dw.append(int(x[0])-on[x[2]])
    return round(sum(d)/max(len(d),1),2),round(sum(dw)/max(len(dw),1))
def meas2(e):
    o=[];st=[]
    for r,maf,tps in PTS:
        e(f'adc 2 {tps}');e(f'adc 0 {maf}');e(f'ramp {r} 400');e('run 1000')
        inj=[]
        for _ in range(16): e('run 11');inj.append(e.w(0x1568))
        st.append((e.b(0xE2)[0]>>2&3,e.b(0x1886)[0]>>3&1));o.append((round(sum(inj)/16),coil(e)))
    print('E2',st);return o
maps6=maps[:6]
F=dict(zip([a for _,a,_ in maps],(1.1,1.1,.9,.9,1.1,1.1)))
def edit(rom,a,n):
    nx=rom[a+1];ny=rom[a+3+nx];h=4+nx+ny
    return bytes(rom[a:a+h])+bytes(min(255,round(v*F[a])) for v in rom[a+h:a+n])
PTS=[(2500,350,450),(3500,500,600),(4200,700,800),(5500,900,1000),(3000,60,90)]
_st=start
def start(e): _st(e);e('ramp 1500 500');e('run 9500')
base=open(SRC[t],'rb').read()
if k=='stock': e=VM(SRC[t]);start(e)
if k=='rom':
    d=bytearray(base)
    for _,a,n in maps6: d[a:a+n]=edit(base,a,n)
    open(f'{H}/edv{t}.bin','wb').write(d);e=VM(f'{H}/edv{t}.bin');start(e)
if k in('ov','oved'):
    e=Ecu(img(t));e('run 500');e.enter();p=overlay(e)
    if k=='oved':
        q=SLOT
        for _,a,n in maps6: assert e.wr(q,edit(base,a,n));q+=n
    e.cmd([8]);e('run 50')
    # same crank phase as the others: start from a stopped engine
    start(e);e('romclr')
r=meas2(e)
print(k,t,r,'rst',e('rst'))
if k=='ov' or k=='oved':
    rr=[int(x.split(':')[0],16) for x in e('rom').split()]
    print('  rom reads inside overlaid maps:',sum(any(a<=x<a+n for _,a,n in maps) for x in rr),'dir',sum(DIRROM<=x<DIRROM+0x12a for x in rr))
