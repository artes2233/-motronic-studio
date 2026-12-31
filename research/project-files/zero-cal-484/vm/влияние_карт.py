import sys,json,re
from lib import *
import cat,os
from multiprocessing import Pool
import xml.etree.ElementTree as E
rom=open(SRC,'rb').read()
SC=[('пуск',None),('ХХ',(850,200,80)),('частичная',(2500,400,300)),('полный газ',(4000,800,900)),('сброс газа',(3000,60,80)),('разгон',(3000,600,600)),('ХХ холодный',(1000,220,80))]
def drive(img,trk=False):
    v=VM(img);R=[];V=[]
    v('run 500');v('romclr');crank(v);v('run 900');v('ramp 850 500')
    if trk:R.append(set(int(x.split(':')[0],16) for x in v('rom').split()))
    V.append(None);v('run 1200')
    for n,(rpm,maf,tps) in SC[1:]:
        if 'холод' in n:v('adc 5 850');v('adc 1 800')
        v(f'adc 2 {tps}');v(f'adc 0 {maf}');v(f'ramp {rpm} 300');v('romclr');v('run 1500');v('hso');v('run 500')
        if trk:R.append(set(int(x.split(':')[0],16) for x in v('rom').split()))
        h=[tuple(map(float,x.split(','))) for x in v('hso').split()]
        V.append(out(v)+(round(100*h[2][1]/max(1,h[2][1]+h[3][1]),1),))
    rst=v('rst');v('bye');return V,R,rst
def one(t):
    if t['type']is None and t['idx'] in(0xD2,0xE4):return None
    n=len(t['x']['bp'])*(len(t['y']['bp']) if t['y'] else 1) if t['type'] else t['size']
    a=t['data'] or t['addr'];b=bytearray(rom)
    for i in range(a,a+n):b[i]=min(255,round(b[i]*1.2+.4))
    f=f"/tmp/m484_{CAL}_{t['idx']:x}.bin";open(f,'wb').write(b);r=drive(f);os.unlink(f);return r
if __name__=='__main__':
    T=cat.T
    for t in T:
        i=t['idx']
        if i in(0xD2,0xE4):t['type']='ось'
        elif 0xD4<=i<=0xFA:t['type']=None
    base,R,rst=drive(SRC,True);print(base,rst)
    with Pool(4) as p:res=p.map(one,T,chunksize=1)
    for t,r in zip(T,res):
        a=t['data'] or t['addr'];t['read_in']=[SC[k][0] for k in range(len(SC)) if any(t['addr']<=x<t['addr']+t['size'] for x in R[k])]
        ef=[]
        if r:
            for k in range(1,len(SC)):
                x,y=base[k],r[0][k];d=[]
                if abs(y[0]-x[0])>=.7:d.append('искра %+.1f° коленвала'%(y[0]-x[0]))
                if x[1] and abs(y[1]/x[1]-1)>.02:d.append('накопление %+.0f %%'%(100*(y[1]/x[1]-1)))
                if x[2] and abs(y[2]/x[2]-1)>.01:d.append('впрыск %+.1f %%'%(100*(y[2]/x[2]-1)))
                if abs(y[3]-x[3])>=.7:d.append('клапан ХХ %+.1f'%(y[3]-x[3]))
                if d:ef.append(SC[k][0]+': '+', '.join(d))
            if r[2]!=rst:ef.append('сброс ЭБУ '+r[2])
        t['effect']='; '.join(ef) or 'не замечено'
        print('%04X %04X %s %s | %s'%(t['idx'],t['addr'],t['type'],','.join(t['read_in']),t['effect'][:200]))
    json.dump(T,open(f'/tmp/maps_484_{CAL}.json','w'),ensure_ascii=False)
