# случайная фаза пуска, выходы при отказах датчиков, запас стека: сток против прошивки с картами в ОЗУ
from сеанс import *
def mk(k,add=0):
    if k=='сток':e=VM(SRC);e('run 900')   # столько же ждёт прошивка с картами: обогащение после пуска зависит от времени с включения
    else:
        e=Ecu(IMG%FAST,FAST);e('run 500')
        if k=='карты в ОЗУ':e.enter();over(e,add);e.cmd([8]);e('run 50')
    return e
def phase(j):
    k,i=j;e=mk(k);n=len(e('rst').split());e(f'run {100+i*13.7}');e(f'rpm {200+i*10}');e('run 1200');e('ramp 850 500');e('run 1200');return k,e('rst')
def sens(j):
    k,ch,x=j;e=mk(k);start(e);e('adc 2 300');e('adc 0 400');e('ramp 2500 300');e('run 700')
    if ch<8:e(f'adc {ch} {x}')
    else:e('cam 0')
    e('run 2500');return out(e)
def stack(_):
    e=mk('карты в ОЗУ');start(e);e.enter();e('w e4 '+' '.join(['a7']*0xe))
    for r,m,t in PTS:
        e(f'adc 0 {m}');e(f'adc 2 {t}');e(f'ramp {r} 200')
        for i in range(25):assert e.rd(0xDC00+i,32) and e.cmd([6]) and e.wr(0x1F00,[i]*20)
    b=e.b(0xe4,14);return 'стек: под обменом до 5500 об/мин нетронуто байт над занятыми ячейками: %d'%(len(b)-len(b.lstrip(b'\xa7')))
if __name__=='__main__':
    K=('сток','без сеанса','карты в ОЗУ')
    S=[(c,x) for c in (0,1,2,3,5,6,4,7) for x in (0,1023)]+[(8,0)]
    with Pool(4) as p:
        P=p.map(phase,[(k,i) for k in K for i in range(12)],chunksize=1);A=p.map(sens,[(k,c,x) for k in (K[0],K[2]) for c,x in S],chunksize=1);t=p.map(stack,[0])[0]
    for k in K:print('пуск в разной фазе,',k,': перезапуски при прокрутке в',sum(bool(r) for q,r in P if q==k),'из 12',set(x.split(':')[1] for q,r in P if q==k for x in r.split()))
    for i,(c,x) in enumerate(S):print('отказ','нет распредвала' if c==8 else f'АЦП{c}={x}','сток',A[i],'карты в ОЗУ',A[i+len(S)])
    print(t)
