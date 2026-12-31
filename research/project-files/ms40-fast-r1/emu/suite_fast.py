#!/usr/bin/env python3
"""Проверки быстрого обмена MS40: python3 suite_fast.py СТОК.bin БЫСТРАЯ_СКОРОСТЬ.bin"""
import sys,random,os
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','src'))
from steady import *
from fast import *
from build_ms40_fast import patch,div
S,O=sys.argv[1:3];BD=int(O.rsplit('_',1)[1][:-4]);DV=div(BD);src=open(S,'rb').read();img,rep=patch(src,BD);T=rep['tables'];m0=rep['variant']=='MS40.0';res=[]
def ok(n,c,note=''):res.append(bool(c));print(('ДА  ' if c else 'НЕТ ')+n+(' | '+str(note) if note!='' else ''),flush=True)
ok('сборка повторяется байт в байт',img==open(O,'rb').read())
fuel=[t for t in T if t['group']==2 and (t['rows'],t['cols'],t['width'])==(12,16,2)][0];fa=fuel['ram'];fb=src[fuel['rom']:fuel['rom']+384]
lo_,hi_=rep['window'];n84=int(rep['const_84'][1],16);r84=int(rep['const_84'][0],16);cells=0x5c8 if m0 else 0x5d8;nc=rep['ncells'];P=lambda *w:b''.join(struct.pack('<H',x) for x in w)
def start(f=O,rpm=900,air=40,ram=None,al=0):
    e=boot(f,ram) if not al else None
    if al:
        e=ECU(open(f,'rb').read(),((0x200,0x1fff if m0 else 0x1bff),),0x2000 if m0 else 0x1c00)
        for i in range(8):L.emu_adc(e.e,i,0x100)
        L.emu_alias(e.e,al);e.run(28);asic(e,img);e.run(472)
    return e,Engine(e,rpm,air)
# 1. вход
def ackd(k):
    for _ in range(12):
        if k.ask(9)[0]==9:return True
    return False
def sess(e):return L.emu_mem(e.e)[0x26]&1
okn=[]
for k in range(12):
    e,g=start(rpm=[0,900,6200][k%3] or 900,air=[40,40,700][k%3]);g.on=k%3>0
    e.run(400+k*7.3);q=Fast(e,DV);r,n=q.enter();okn.append((r,n))
ok('вход: мотор стоит, 900 и 6200 об/мин, разные моменты',all(x==(rep['ident'].encode(),1) for x in okn),okn[0])
e,g=start();e.run(500);q=Fast(e,DV);q.byte(0xa5);e.run(700);a=sess(e);e.run(700);ok('одиночный A5 без кадра: через секунду ЭБУ свободен',a and not sess(e))
q.enter();e.run(9500);a=sess(e);e.run(1200);ok('10 с тишины: сеанс закрыт',a and not sess(e))
k=Kwp(e);k.init();a=k.ask(9);q=Fast(e,DV);L.emu_echo(e.e,0)
bad=q.byte(0xa5);b=sess(e);ok('после быстрого сеанса работает обычный KW71, A5 внутри него не мешает входу',not b and L.emu_baud(e.e)==0x804d)
e.run(6000);q=Fast(e,DV);r,n=q.enter();ok('после KW71 быстрый вход снова работает',r==rep['ident'].encode(),'попыток %d'%n);q.ask([8]);e.run(200);ok('LEAVE закрывает сеанс',not sess(e))
k=Kwp(e);L.emu_echo(e.e,0);k.init();ok('KW71 сразу после LEAVE',ackd(k))
# чужой обмен на линии на 9600
e,g=start();e.run(500);q=Fast(e,DV);rnd=random.Random(2);fe=0
for _ in range(400):q.byte(rnd.randrange(256),77)
e.run(1300);ok('чужие байты на 9600: ложного сеанса нет или он закрылся за секунду',not sess(e));
def tryk(e):
    k=Kwp(e)
    try:k.init();return ackd(k)
    except KwpErr:return False
r=tryk(e);e2,_=start(S);e2.run(500);q2=Fast(e2,DV);rnd=random.Random(2)
for _ in range(400):q2.byte(rnd.randrange(256),77)
e2.run(1300);ok('после чужих байтов KW71 входит',r,'сток в тех же условиях: %s'%('входит' if tryk(e2) else 'не входит'))
# 2. кадры с ошибками
e,g=start();e.run(500);q=Fast(e,DV);q.enter();bad=0
def silent(b,ms=60):
    q.i=L.emu_txn(e.e);q.send(b);return q.reply(ms) is None
f=frame([1])
ok('кадр с неверной суммой, XOR, длиной 0 и 35: молчит',all(silent(x) for x in(f[:3]+b'\x03'+f[4:],f[:4]+b'\x01',bytes([0x3c,0,0,0]),bytes([0x3c,35])+bytes(37))) and q.ask([1])==rep['ident'].encode())
q.send(f[:3]);e.run(45);ok('оборванный кадр не мешает следующему',q.ask([1])==rep['ident'].encode())
q.send(f[:3]);e.run(15);q.i=L.emu_txn(e.e);q.send(f[3:]);ok('пауза 15 мс внутри кадра допустима',q.reply() is not None)
for _ in range(300):q.byte(rnd.randrange(256))
e.run(60);ok('300 случайных байт в сеансе: потом отвечает',q.ask([1])==rep['ident'].encode())
# 3. границы
m=lambda a,n:bytes(e.m[a+i] for i in range(n))
no=lambda d:q.ask(d)==b'\1'
ok('READ: регистры, ОЗУ, ПЗУ',q.rd(0x84,2)==P(n84) and q.rd(cells,64)==m(cells,64) and q.rd(0xffe0,32)==img[0xffe0:] and q.rd(0xe000,300)==img[0xe000:0xe000+300])
ok('READ вне разрешённого и неверной длины отклоняется',all(no([2]+list(P(a))+[n]) for a,n in((0,4),(0x18,4),(0xf0,17),(0x100,4),(0x1b0,2),(0x1ff,1),(0xfff0,17),(0x300,0),(0x300,33))) and no([2,0,3]))
sn=m(0x200,0x1a00 if not m0 else 0x1e00)
def same():return [hex(0x200+i) for i,(x,y) in enumerate(zip(sn,m(0x200,len(sn)))) if x!=y and lo_<=0x200+i<=hi_]
ok('WRITE вне окна карт отклоняется',all(no([3]+list(P(a))+[0xaa]*n) for a,n in((0x84,1),(cells,2),(lo_-1,1),(lo_-1,2),(hi_,2),(hi_+1,1),(hi_-29,31),(0xe220,4))) and no([3,0,0x10]) and not same())
ok('WRITE у краёв окна проходит',q.ask([3]+list(P(hi_-30))+list(m(hi_-30,31)))==b'\0' and q.ask([3]+list(P(lo_))+list(m(lo_,1)))==b'\0')
c=fuel['rom'];cal=(0xddd0,0xf3a0) if m0 else (0xcda2,0xe2de)
ok('COPY: из калибровок в окно, чужие адреса отклоняются',q.wr(fa,bytes(range(200))) and q.ask([4]+list(P(fa,c,384)))==b'\0' and m(fa,384)==fb and all(no([4]+list(P(*x))) for x in((fa,c,0),(fa,c,513),(hi_-10,c,12),(lo_-2,c,4),(0x300,c,4),(fa,cal[0]-1,4),(fa,cal[1]-2,3),(fa,0xfffe,4))) and not same())
# 4. указатели и режимы
num=lambda t:t['cell']-cells+2
ok('PTR: топливо на ПЗУ и обратно, чужой адрес отклоняется',q.ask([5]+list(P(num(fuel),fuel['rom'])))==b'\0' and e.w(fuel['cell'])==fuel['rom'] and no([5]+list(P(num(fuel),fa+2))) and q.ask([5]+list(P(num(fuel),fa)))==b'\0' and e.w(fuel['cell'])==fa and all(no([5]+list(P(*x))) for x in((0,fa),(3,fa),(2*nc+2,fa),(0x200,lo_+2),(0x204,n84))) and q.ask([5]+list(P(0x200,r84)))==b'\0' and e.w(0x84)==r84 and q.ask([5]+list(P(0x200,n84)))==b'\0')
ptr=lambda:[e.w(cells+2*i) for i in range(nc)];p1=ptr();rom=[t['rom'] for t in T]
a=q.ask([7,0])==b'\0' and ptr()==rom and e.w(0x84)==r84 and q.ask([6])[22]==0
b=q.ask([7,1])==b'\0' and ptr()==p1 and e.w(0x84)==n84 and q.ask([6])[22]==1;ok('MODE 0 и 1 переключают все %d указателей и константы'%nc,a and b)
q.wr(fa,b'\x55'*384);good=m(fa,384)==b'\x55'*384;t=e.now;r=q.ask([7,2]);dt=(e.now-t)/MS
ok('MODE 2 возвращает заводскую копию целиком',good and r==b'\0' and not same() and ptr()==p1,'за %.0f мс'%dt)
# 5. правка на ходу
def hold(e,g,q,rpm,air,ms=2500):
    g.rpm=rpm;g.air=air;t=e.now
    while e.now-t<ms*MS:q.ask([6])
    L.emu_logclr(e.e);L.emu_log(e.e,1,0x100,0x1ff);t=e.now
    while e.now-t<250*MS:q.ask([6])
    L.emu_log(e.e,0,0,0);w={};la,lv=L.emu_la(e.e),L.emu_lv(e.e)
    for i in range(L.emu_logn(e.e)):w.setdefault(la[i],[]).append(lv[i])
    return key(w)
def scen(new):
    e,g=start();e.run(1500);q=Fast(e,DV);q.enter();o=[hold(e,g,q,2500,400)['inj'][1]];assert q.wr(fa,new) and q.rd(fa,384)==new;o.append(hold(e,g,q,2500,400)['inj'][1]);q.ask([7,0]);o.append(hold(e,g,q,2500,400)['inj'][1]);return o
nw=b''.join(min(65535,int((fb[i]|fb[i+1]<<8)*1.2)).to_bytes(2,'little') for i in range(0,384,2));c_,x_=scen(fb),scen(nw)
ok('+20% в карте топлива меняют впрыск, MODE 0 сразу возвращает заводской',1.1<x_[1]/c_[1]<1.25 and abs(x_[2]/c_[2]-1)<.01,'x%.3f, затем x%.3f'%(x_[1]/c_[1],x_[2]/c_[2]))
# 6. полная загрузка линии при высоких оборотах: рядом сток без связи
def pair(rpm,air,sec):
    A,gA=start(S);B,gB=start(O);q=Fast(B,DV,0.2)
    for x in(A,B):x.run(300)
    q.enter();d=B.now-A.now;A.run(states=d)
    for g in(gA,gB):g.rpm=rpm;g.air=air
    # одинаковая фаза моторов
    for x in(A,B):x.next_seg=max(A.now,B.now)+3000
    def talk(ms):
        t=B.now;n=0
        while B.now-t<ms*MS:
            k=rnd.randrange(3)
            if k==0:q.ask([6])
            elif k==1:i=rnd.randrange(0,354);q.wr(fa+i,fb[i:i+31])
            else:i=rnd.randrange(0,353);x=q.rd(fa+i,32);n+=x!=fb[i:i+32]
        return n
    er=talk(2500);A.run(states=B.now-A.now);out=[]
    for x in(A,B):L.emu_logclr(x.e);L.emu_log(x.e,1,0x1b1,0x1b4);x.ext=[]
    for x,g in((A,gA),(B,gB)):g.hook=(lambda x:lambda g:x.ext.append(x.now))(x)
    er+=talk(sec*1000);A.run(states=B.now-A.now)
    for x in(A,B):
        la,lv,lt=L.emu_la(x.e),L.emu_lv(x.e),L.emu_lt(x.e);w=[(la[i],lv[i],lt[i]) for i in range(L.emu_logn(x.e))]
        val=sorted({(w[i][1]|w[i+1][1]<<8) for i in range(len(w)-1) if w[i][0] in(0x1b1,0x1b3) and w[i+1][0]==w[i][0]+1});tt=[t for a,_,t in w if a in(0x1b2,0x1b4)]
        import bisect
        lag=[(t-x.ext[bisect.bisect(x.ext,t)-1])/MS for t in tt if bisect.bisect(x.ext,t)];out.append((val,len(tt),max(lag),sum(lag)/len(lag),len(x.ext)))
    return out,er,q,B
for rpm,air in((900,40),(6500,700)):
    (a,b),er,q,B=pair(rpm,air,4)
    tol=max(2,int(a[0][-1]*.004))
    ok('непрерывный обмен при %d об/мин: впрыск как у стока, байты не теряются'%rpm,er==0 and q.retry==0 and L.emu_rxov(B.e)==0 and abs(a[1]-b[1])<=1 and abs(a[0][0]-b[0][0])<=tol and abs(a[0][-1]-b[0][-1])<=tol and L.emu_wdt(B.e)/MS<10.9,
      'впрыск %d..%d / %d..%d; расчётов %d / %d; задержка расчёта до %.2f / %.2f мс, средняя %.2f / %.2f; повторов %d; потеряно байт %d; таймер %.2f мс; стек %x'%(a[0][0],a[0][-1],b[0][0],b[0][-1],a[1],b[1],a[2],b[2],a[3],b[3],q.retry,L.emu_rxov(B.e),L.emu_wdt(B.e)/MS,L.emu_minsp(B.e)))
# 7. плохая память
for nm,ram,al in(('памяти выше 0DFF нет',((0x200,0xdff),),0),('память до 17FF',((0x200,0x17ff),),0),('зеркало через 4 КБ',None,0x1000)):
    e,g=start(ram=ram,al=al);e.run(500);q=Fast(e,DV);r,_=q.enter()
    ok(nm+': связь и телеметрия есть, правки запрещены, карты из ПЗУ',r==rep['ident'].encode() and q.ask([6])[22]==0 and e.w(0x84)==r84 and no([3]+list(P(fa))+[1,2]) and no([7,1]) and no([7,2]) and no([5]+list(P(num(fuel),fa))) and no([4]+list(P(fa,c,4))) and ptr()==rom)
print('ИТОГ %d из %d'%(sum(res),len(res)));sys.exit(not all(res))
