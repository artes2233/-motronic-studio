#!/usr/bin/env python3
"""Замер скоростей обмена на модели. Запуск: speed.py <vm c KSEQ> <mask> <патч> <бод> <ОЗУ-адрес карты топлива> [--b20]"""
import subprocess,sys
from functools import reduce
VM,M,P,B,FA=sys.argv[1],sys.argv[2],sys.argv[3],int(sys.argv[4]),int(sys.argv[5],16); CLK=12e6; bt=CLK*10/B
img=open(P,'rb').read(); fuel=img[FA+0x9A00-0x8000:][:192]
def go(rpm,gapms):
    p=subprocess.Popen([VM,'--rom',P,'--mask',M]+sys.argv[6:],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    def c(x): p.stdin.write(x+'\n');p.stdin.flush();return p.stdout.readline().strip()
    c('RUN_SLOTS 20')
    if rpm: c('START_ENGINE'); c('RUN_SLOTS 200')
    if rpm==2: c('SET_PEDAL 100'); c('SET_LOAD 150'); c('RUN_SLOTS 200')
    g=gapms*CLK/1000; T=0; ev=[]
    def seq(ev,slots): r=c(f'KSEQ {slots} '+' '.join(f'{int(t)}:{b:02x}' for t,b in ev)).split()[1:]; return [(int(x.split(':')[0]),int(x.split(':')[1])) for x in r]
    for i in range(10): c(f'KSEQ 3 {int(bt)+37000*i+9000}:a5')
    c('KLINE - 1 0 8')
    X=lambda q:q+[reduce(lambda a,b:a^b,q)]
    def cmd(t,q):                      # возвращает время конца последнего байта
        for b in X(q): t+=bt; ev.append((t,b)); t+=g
        return t-g
    def rd(a,n): return [0x52,a&255,a>>8,n]
    def chk(o,a,d): s=bytes(b for _,b in o); h=bytes([0x5B,a&255,a>>8,len(d)]); w=h+d; w+=bytes([sum(w[1:])&255]); return s.count(w)
    # задержка ответа
    ev=[]; e=cmd(0,rd(0x5000,1)); o=seq(ev,12); lat=(o[0][0]-e)/CLK*1000; n1=(o[-1][0]+bt-o[0][0])/CLK*1000
    ev=[]; e=cmd(0,rd(0x5000,32)); o=seq(ev,20); n32=(o[-1][0]+bt-o[0][0])/CLK*1000
    res={}
    TA=CLK*.003                        # 3 мс на раздумья ПК после ответа
    for name,k,rep in (('ячейка',1,40),('карта 192',32,6)):
        for slack in (4,6,8,12,16,24,40,60):          # запас на задержку ответа, мс
            ev=[]; t=0; N=n1 if k==1 else n32; val=[]
            for i in range(rep):
                a=FA+i*k; d=bytes(v^(1+slack%7) for v in fuel[i*k:i*k+k]); val.append((a,d))
                t=cmd(t+TA if i else 0,([0x57,a&255,a>>8]+list(d)) if k==1 else [0x42,a&255,a>>8,k]+list(d)); t=cmd(t+g,rd(a,k)); t+=(N+slack)*CLK/1000
            o=seq(ev,int(t/480000)+6); ok=sum(chk(o,a,d)>=1 for a,d in val)
            if ok==rep: res[name]=(round(t/CLK/rep*1000,1) if k==1 else round(t/CLK,2),slack); break
        else: res[name]=('сбой',ok,rep)
    ev=[]; cmd(0,[0x43,3,40]); o=seq(ev,int(40*30*bt/480000)+60); s=[b for _,b in o]; idx=[i for i in range(len(s)-25) if s[i]==0xAA and s[i+1]==0x55 and sum(s[i+2:i+25])&255==s[i+25]]
    fps=(len(idx)-1)/((o[idx[-1]][0]-o[idx[0]][0])/CLK) if len(idx)>1 else 0
    r=c('RUN_SLOTS 1'); c('BYE'); return r.split('rpm=')[1].split()[0],f'пауза {gapms} мс; ответ через {lat:.1f} мс; ячейка запись+проверка мс',res['ячейка'],'карта с',res['карта 192'],f'кадров {len(idx)}/40, {fps:.1f} в секунду'
for rpm in (0,1,2):
    for g in ((0,) if B==2400 else ((0,) if b'R4' in img[0x7F9D:0x7FA4] else (4,))): print(B,('стоит','ХХ','полный газ')[rpm],*go(rpm,g),flush=True)
