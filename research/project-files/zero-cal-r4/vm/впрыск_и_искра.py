#!/usr/bin/env python3
"""Мешает ли обмен впрыску и искре: сток, патч молчит, патч при непрерывном обмене. Запуск: jitter.py <vm> <mask> <сток> <патч> <бод> [--b20]"""
import subprocess,sys,statistics as S
from functools import reduce
from concurrent import futures
VM,M,ST,PT=sys.argv[1:5]; B=int(sys.argv[5]); CLK=12e6; bt=CLK*10/B; img=open(PT,'rb').read()
def go(j):
    who,pd,ld=j; p=subprocess.Popen([VM,'--rom',ST if who==0 else PT,'--mask',M]+sys.argv[6:],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    def c(x): p.stdin.write(x+'\n');p.stdin.flush();return p.stdout.readline().strip()
    c('RUN_SLOTS 20'); c('SET_FAULT lambda 1'); c('START_ENGINE'); c('RUN_SLOTS 200'); c(f'SET_PEDAL {pd}'); c(f'SET_LOAD {ld}'); c('RUN_SLOTS 150')
    for i in range(16):
        c(f'KSEQ 3 {int(bt)+37000*i+9000}:a5')
        if who!=2 or c('PEEK 4814 1')[4:]=='01':
            if who==2: break
    c('RUN_SLOTS 100'); o=[]; ex=0
    for i in range(130):
        ev=[]; t=3000
        if who==2:
            while t<430000:
                a=0x20+(i*7+len(ev))%110*32; d=img[0x6A00+a:0x6A20+a]; q=[0x42,a&255,(a>>8)+0x50,32]+list(d); r=[0x52,a&255,(a>>8)+0x50,32]
                for f in (q,r):
                    for b in f+[reduce(lambda x,y:x^y,f)]: t+=bt; ev.append(f'{int(t)}:{b:02x}')
                t+=39*bt+30000; ex+=1
            n=int(t/480000)+1
        else: n=2
        c(f'KSEQ {n} '+' '.join(ev)); r=c('RUN_SLOTS 1'); v={x.split('=')[0]:x.split('=')[1] for x in r.split() if '=' in x}; o.append((float(v['rpm']),float(v['ign']),float(v['ecu_fuel_word']),float(v['afr']) if 'afr' in v else 0,int(v['resets'])+int(v['wd_resets'])))
    c('BYE'); z=list(zip(*o)); return [(round(S.mean(x),2),round(S.pstdev(x),2),min(x),max(x)) for x in z[:4]]+[z[4][-1],ex]
J=[(w,p,l) for p,l in ((0,0),(15,50),(40,120),(100,200)) for w in (0,1,2)]
with futures.ThreadPoolExecutor(4) as x: R=list(x.map(go,J))
for j,r in zip(J,R): print(j[1:],('сток','R4 молчит','R4 обмен')[j[0]],'об/мин',r[0],'угол',r[1],'впрыск',r[2],'смесь',r[3],'сбросов',r[4],'обменов',r[5],flush=True)
