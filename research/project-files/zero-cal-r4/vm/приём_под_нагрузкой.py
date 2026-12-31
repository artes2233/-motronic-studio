#!/usr/bin/env python3
"""Нагрузка на приём без пауз между байтами. Запуск: stress.py <vm> <mask> <патч> <бод> [--b20]"""
import subprocess,sys,random
from functools import reduce
VM,M,P=sys.argv[1:4]; B=int(sys.argv[4]); CLK=12e6; bt=CLK*10/B
img=open(P,'rb').read()
def go(name,pre,n=150):
    p=subprocess.Popen([VM,'--rom',P,'--mask',M]+sys.argv[5:],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    def c(x): p.stdin.write(x+'\n');p.stdin.flush();return p.stdout.readline().strip()
    c('RUN_SLOTS 20')
    if pre: c('START_ENGINE'); c('RUN_SLOTS 200'); c(f'SET_PEDAL {pre[0]}'); c(f'SET_LOAD {pre[1]}'); c('RUN_SLOTS 150')
    for i in range(16):
        c(f'KSEQ 3 {int(bt)+37000*i+9000}:a5')
        if c('PEEK 4814 1')[4:]=='01': break
    c('RUN_SLOTS 5'); c('UART'); R=random.Random(3); ev=[]; t=9000; want=[]; cur=bytearray(img[0x6A00:0x6A00+3700])
    def cmd(q):
        nonlocal t
        for b in q+[reduce(lambda a,b:a^b,q)]: t+=bt; ev.append(f'{int(t)}:{b:02x}')
    for i in range(n):
        a=0x20+R.randrange(114)*32; d=bytes(cur[a:a+32]); x=a+0x5000        # пишем те же значения: мотор не меняется
        cmd([0x42,x&255,x>>8,32]+list(d)); cmd([0x52,x&255,x>>8,32]); t+=39*bt+CLK*(.004+R.random()*.006)
        h=bytes([0x5B,x&255,x>>8,32])+d; want.append(h+bytes([sum(h[1:])&255]))
    r=c(f'KSEQ {int(t/480000)+4} '+' '.join(ev)).split()[1:]; s=bytes(int(x.split(':')[1]) for x in r); pos=0; ok=0
    for w in want:
        q=s.find(w,pos)
        if q>=0: ok+=1; pos=q+len(w)
    u=c('UART'); z=c('RUN_SLOTS 1'); c('BYE'); f=dict(x.split('=') for x in u.split()[1:])
    print(P.split('/')[-1][:16],B,name,z.split('rpm=')[1].split()[0],f'верных {ok}/{n}, потерь приёма {f["overruns"]}, ожидание байта до {int(f["late"])/12:.0f} мкс (байт {bt/12:.0f}), дно стека {f["min_sp"]}',flush=True)
for a in (('стоит',None),('ХХ',(0,0)),('полный газ',(100,150))): go(*a)
