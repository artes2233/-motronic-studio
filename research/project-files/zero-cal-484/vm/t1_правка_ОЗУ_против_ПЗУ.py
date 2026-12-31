# правка в ОЗУ должна дать то же, что та же правка в ПЗУ; чтений ПЗУ внутри перенесённых карт быть не должно
import sys
from lib import *
import cat
from multiprocessing import Pool
rom=open(SRC,'rb').read();BY={t['idx']:t for t in cat.T}
F={0x3E:1.1,0x3C:1.1,0x7E:.9,0x74:.9,0x88:1.05,0xA6:1.1,0x4C:1.1,0x22:1.05}
def ed(i):
    t=BY[i];n=len(t['x']['bp'])*(len(t['y']['bp']) if t['y'] else 1);b=bytearray(rom[t['addr']:t['addr']+t['size']]);o=t['data']-t['addr']
    for k in range(o,o+n):b[k]=min(255,round(b[k]*F[i]))
    return bytes(b)
def overlay(e,edit):
    assert e.mode(2);p=SLOT
    for i in F:
        t=BY[i];assert e.copy(p,t['addr'],t['size']) and e.ptr(i,p) and e.rd(p,8)==rom[t['addr']:t['addr']+8]
        if edit:assert e.wr(p,ed(i)[:]) and b''.join(e.rd(p+k,min(32,t['size']-k)) for k in range(0,t['size'],32))==ed(i)
        p+=t['size']
    return p-SLOT
def run(k):
    if k=='stock':e=VM(SRC);
    if k=='rom':
        d=bytearray(rom)
        for i in F:d[BY[i]['addr']:BY[i]['addr']+BY[i]['size']]=ed(i)
        open(f'/tmp/edr_{CAL}.bin','wb').write(d);e=VM(f'/tmp/edr_{CAL}.bin')
    x=''
    if k in('ov','oved'):
        e=Ecu(IMG%FAST,FAST);e('run 500');assert e.enter();x='окно %d байт'%overlay(e,k=='oved');assert e.cmd([8])==b'\0';e('run 50')
    start(e);e('romclr');r=meas(e)
    if k in('ov','oved'):
        rr=[int(q.split(':')[0],16) for q in e('rom').split()]
        x+='; чтений ПЗУ внутри перенесённых карт: %d, таблицы указателей: %d'%(sum(any(BY[i]['addr']<=q<BY[i]['addr']+BY[i]['size'] for i in F) for q in rr),sum(0xEC5C<=q<0xED60 for q in rr))
    return k,r,e('rst'),x
if __name__=='__main__':
    with Pool(4) as p:
        R=p.map(run,['stock','ov','rom','oved'])
    for q in zip(*[r[1] for r in R]):print(*q)
    for r in R:print(r[0],'сбросы',r[2] or 'нет',r[3])
