# заводской DS2 (8E1, 9868 бод): ответы прошивки против стока до сеанса, после выхода, после тишины и после помех на линии
from сеанс import *
from functools import reduce
Q=[(0x00,),(0x04,1),(0x0B,3),(0x06,0,0,0xDC,0x10),(0x06,0,0x16,0x1A,2),(0x05,),(0x04,1),(0x9F,),(0xEE,)]
def ds2(e,cmd):
    b=[0x12,len(cmd)+3,*cmd];b.append(reduce(lambda x,y:x^y,b));e('tx');e('rxb 104.17 e '+bytes(b).hex());e('run 500')
    return [int(x.split(':')[1],16) for x in e('tx').split()]
def f(j):
    img,m,run=j
    if img=='сток':e=VM(SRC);e('run 700')
    else:
        e=Ecu(IMG%img,img);e('run 700')
        if m!='без сеанса':
            assert e.enter();over(e,0)
            if m=='после выхода':e.cmd([8]);e('run 100')
            elif m=='после тишины':e('run 12000')
            else:e.cmd([8]);e('run 100');e('rxb 416 n a5');e('run 500')
    if run:start(e);e('run 9000')
    e('echo 0');r=[ds2(e,q) for q in Q];e('echo 1');z=''
    if img!='сток':e('run 200');z=str(e.enter())+' '+st(e)
    return j,r,z,e('rst')
def norm(run,r):
    # на работающем моторе ошибки 32, 34 и 0F в самом стоке появляются или нет в зависимости от фазы пуска, а ячейки ОЗУ живые
    o=[]
    for q,x in zip(Q,r):
        if run and q[0]==4:x=x[:1]+sorted(set(x[4:-1:5])-{0x32,0x34,0x0F})
        if run and q[0]==0x0B:x=x[:3]+[len(x)]
        o.append(x)
    return o
if __name__=='__main__':
    J=[('сток','',0),('сток','',1)]+[(b,m,r) for b in (2400,10400) for m in ('без сеанса','после выхода','после тишины','после одиночного A5') for r in (0,1)]
    with Pool(4) as p:R=p.map(f,J,chunksize=1)
    ref={j[2]:r for j,r,_,_ in R[:2]}
    for k in ref:print('сток','мотор работает' if k else 'мотор стоит',[bytes(x).hex() for x in ref[k]])
    for j,r,z,s in R[2:]:
        d=[(bytes(a).hex(),bytes(b).hex()) for a,b in zip(norm(j[2],ref[j[2]]),norm(j[2],r)) if a!=b];print(j,'совпадает со стоком' if not d else 'ОТЛИЧИЯ '+str(d),'| вход в онлайн:',z,'| сбросы',s or 'нет')
