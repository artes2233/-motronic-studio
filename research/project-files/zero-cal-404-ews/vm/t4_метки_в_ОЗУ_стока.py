import sys
from lib import *
from multiprocessing import Pool
def diff(v,ref,a):
    b=v.b(a,len(ref));d=[a+i for i in range(len(ref)) if b[i]!=ref[i]]
    return '%d изменено%s'%(len(d),(' %X..%X'%(d[0],d[-1])) if d else '')
def fill(v):
    v('w 1a04 '+' '.join(['a7']*(0x1FFC-0x1A04)));v('w 34 a7 a7');v('w 99 a7');v('w a7 a7')
def stk(v): # самая глубокая точка стека
    b=v.b(0xc8,0x38)
    return b.hex()
def f(k):
    v=VM(SRC);o=[k];L=0x1FFC-0x1A04;ref=bytes([0xa7]*L)
    chk=lambda n:o.append(f"{n}: ОЗУ {diff(v,ref,0x1A04)}, рег 34-35 {v.b(0x34,2).hex()} 99 {v.b(0x99).hex()} A7 {v.b(0xa7).hex()} E4 {v.b(0xe4,4).hex()}, сбросы {v('rst')[-60:] or '-'}")
    v('w 34 a7 a7');v('w 99 a7');v('w a7 a7');fill(v);v('run 300');chk('после включения');fill(v);v('w e4 a7 a7 a7 a7')

    if k=='езда':
        for x in ('run 200','w 1630 1c 16','rpm 250','run 1200','ramp 850 500','run 1500'):v(x)
        meas(v);chk('езда');v('rpm 0');v('run 3000');chk('заглох 3 с');crank(v);v('run 1000');v('ramp 850 300');v('run 1000');chk('повторный пуск')
    if k=='датчики':
        start(v);
        for ch in (0,1,2,3,5,6,4,7):
            for x in (0,1023):
                v(f'adc {ch} {x}');v('run 900')
            v(f"adc {ch} {[200,560,100,800,512,512,360,512][ch]}");v('run 300')
        v('cam 0');v('run 1500');v('cam 1');v('run 500');v('crank 0');v('run 1500');v('crank 1');v('run 1500');chk('отказы')
    if k=='зажигание после езды':
        start(v);v('p2in 10');v('rpm 0')
        for t in (200,1000,3000,6000,10000):v(f'run {t}');chk(f'выкл, +{t} мс')
        o.append('CC %s'%v('run 1'));v('p2in 0');v('run 1000');chk('снова вкл')
    if k=='зажигание без пуска':
        v('run 1000');v('p2in 10')
        for t in (200,1000,3000,6000):v(f'run {t}');chk(f'выкл, +{t} мс')
        v('p2in 0');v('run 1000');chk('снова вкл')
    b=v.b(0xe4,0x1c);o.append('стек E4..FF '+b.hex());return '\n  '.join(o)
if __name__=='__main__':
    with Pool(4) as p:print('\n'.join(p.map(f,['езда','датчики','зажигание после езды','зажигание без пуска'])))
