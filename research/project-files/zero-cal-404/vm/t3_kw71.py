from kw import *
from multiprocessing import Pool
from сеанс import *
def sess(e):
    e('run 1500');r=full(e)
    if type(r) is not tuple:return ['нет входа',r]
    k,o=r;o=[o]
    for t,d in ((7,()),(1,(4,0x14,0xCC)),(1,(2,0,0xD7)),(3,(8,0xC7,0xF3)),(8,(0,)),(8,(3,)),(5,()),(7,()),(2,(1,0x14,0x00,0))): o.append((t,k.talk(t,d)))
    o.append(k.sblk(6));e('run 300');e('in 1 ff');e('in 0 bb');e('echo 1' if hasattr(e,'us') else 'echo 0');return o
def f(j):
    img,mode,run=j
    if img=='сток':
        e=VM(SRC);e('run 700')
        if mode:e('run 12000')   # тот же простой с включённым зажиганием, что в проверке «после 10 с тишины»
    else:
        e=Ecu(IMG%img,img);e('run 700')
        if mode!='без сеанса':
            assert e.enter();over(e,0);
            if mode=='после выхода командой':assert e.cmd([8])==b'\0'
            else:e('run 12000')
    if run:start(e);e('run 3000')
    a=sess(e);b=None;tail=''
    if img!='сток':
        e('run 3000');tail=str(e.enter())+' '+st(e)
    return j,a,tail,e('rst')
if __name__=='__main__':
    J=[('сток',w,r) for w in ('','простой') for r in (0,1)]+[(b,m,r) for b in (2400,10400) for m in ('без сеанса','после выхода командой','после 10 с тишины') for r in (0,1)]
    with Pool(4) as p:R=p.map(f,J,chunksize=1)
    ref={(j[1]=='простой',j[2]):a for j,a,_,_ in R[:4]}
    for k in ref:print('сток',k,ref[k])
    def same(x,y): # обороты в ответах живые: разница на единицу допустима
        if x==y:return True
        try:
            if x[0]!=1:return False
            p,q=x[1][0],y[1][0];return p[:3]==q[:3] and all(abs((p[i]|p[i+1]<<8)-(q[i]|q[i+1]<<8))<=2 for i in (3,5)) and x[1][1:]==y[1][1:]
        except Exception:return False
    for j,a,t,r in R[4:]:
        f=ref[(j[1]=='после 10 с тишины',j[2])];d=[(x,y) for x,y in zip(f,a) if not same(x,y)]
        print(j,'совпадает со стоком' if not d and len(a)==len(f) else 'ОТЛИЧИЯ '+str(d)[:300],'| потом вход в онлайн:',t,'| сбросы',r or 'нет')
