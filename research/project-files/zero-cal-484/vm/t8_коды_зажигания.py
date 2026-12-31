# список ошибок после пуска: сток и карты в ОЗУ, без подтверждения искры (HSI.0) и с ним
from сеанс import *
import random,collections;random.seed(5)
def codes(e):
    n=(e.w(0x11DC)-0x1038)//6;b=e.b(0x1038,6*n) if n>0 else b'';return tuple(sorted(b[6*i] for i in range(n)))
def g(a):
    ram,fb,w=a;e=Ecu(IMG%FAST,FAST) if ram else VM(SRC);e(f'fb {fb}');e('run 700')
    if ram:assert e.enter();over(e,0);e.cmd([8])
    e(f'run {w}');start(e);e('run 4500');return (ram,fb),codes(e)
if __name__=='__main__':
    W=[round(random.uniform(0,3000),2) for _ in range(40)]
    with Pool(4) as p:R=p.map(g,[(r,f,w) for f in(0,1) for r in(0,1) for w in W],chunksize=1)
    for k in((0,0),(1,0),(0,1),(1,1)):
        print('карты в ОЗУ' if k[0] else 'сток','с подтверждением искры' if k[1] else 'без подтверждения',[(' '.join('%02X'%x for x in a),n) for a,n in collections.Counter(l for q,l in R if q==k).most_common()])
