from сеанс import *
from multiprocessing import Pool
def f(k):
    if k=='сток':e=VM(SRC);e('run 500')
    else:
        e=Ecu(IMG%FAST,FAST);e('run 500')
        if k=='онлайн без правок':
            e.enter();over(e,0);e.cmd([8]);e('run 50')
    t0=0;start(e);r=[out(e)]
    for i in range(3):e('rpm 0');e('run 3000');crank(e);e('run 1200');e('ramp 850 500');e('run 4000');r.append(out(e))
    return k,r,e('rst')
if __name__=='__main__':
    with Pool(3) as p:
        for x in p.map(f,['сток','прошивка без сеанса','онлайн без правок']):print(*x)
