#!/usr/bin/env python3
"""Проверки онлайн-прошивки MS40 на виртуальном ЭБУ: python3 suite.py СТОК.bin ОНЛАЙН.bin"""
import sys,random,os
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','src'))
from steady import *
from build_ms40_online import build,VARIANTS
S,O=sys.argv[1:3];src=open(S,'rb').read();res=[]
img,rep=build(src)
if b'MS40-FA1' in open(O,'rb').read():
    from build_ms40_fast import patch
    img,rep=patch(src,int(O.rsplit('_',1)[1][:-4]))
T=rep['tables'];m0=rep['variant']=='MS40.0'
def ok(n,c,note=''):res.append(bool(c));print(('ДА  ' if c else 'НЕТ ')+n+(' | '+str(note) if note!='' else ''),flush=True)
ok('сборка повторяется байт в байт',img==open(O,'rb').read())
hx=lambda a:bytes([a>>8,a&255])
def rd(k,a,n,t=1):
    o=b''
    while n:
        c=min(n,32);r=k.ask(t,bytes([c])+hx(a));assert r[0] in(0xfe,0xfd),r;o+=r[1];a+=c;n-=c
    return o
def wr(k,a,b):
    r=k.ask(2,bytes([len(b)])+hx(a)+bytes(b));return r[0]==9
fuel=[t for t in T if t['group']==2 and (t['rows'],t['cols'],t['width'])==(12,16,2)][0]
spk=[t for t in T if t['group']==2 and (t['rows'],t['cols'],t['width'])==(12,16,1)]
rlo,rhi=[int(x,16) for x in rep['ram'].split('-')];n84=int(rep['const_84'][1],16)
# 1. сетка режимов: сток против онлайн
def grid(seed,n):
    q=random.Random(seed);return [(q.randrange(500,6600),q.randrange(15,1400)) for _ in range(n)]
A=[boot(S),boot(O)];G=[Engine(e,900,40) for e in A];bad=[];loads=set()
for rpm,air in PTS+grid(1,60):
    k=[key(meas(e,g,rpm,air,1500,250)) for e,g in zip(A,G)];loads.add(A[0].m[0x9f])
    if k[0]!=k[1]:bad.append((rpm,air,k))
ok('впрыск и угол как у стока, %d режимов'%(len(PTS)+60),not bad,'нагрузка %d..%d; отличий %d %s'%(min(loads),max(loads),len(bad),bad[:1]))
w=L.emu_wr(A[0].e);r=L.emu_rd(A[0].e);hi=[hex(a) for a in range(rlo,(0x2000 if m0 else 0x1c00)) if w[a] or r[a]]
ok('сток не трогает %04x..%04x'%(rlo,rhi),not hi,hi[:5])
ok('чужих обращений к памяти нет, стек и сторожевой таймер в норме',all(L.emu_badr(e.e)+L.emu_badw(e.e)==0 for e in A) and L.emu_minsp(A[1].e)==L.emu_minsp(A[0].e) and L.emu_wdt(A[1].e)/MS<10.9,'стек %x/%x, сброс таймера до %.2f мс'%(L.emu_minsp(A[0].e),L.emu_minsp(A[1].e),L.emu_wdt(A[1].e)/MS))
# 2. штатная диагностика: одинаковые ответы
def session(f):
    e=boot(f);g=Engine(e,900,40);e.run(1500);k=Kwp(e);o=[k.init()]
    for _ in range(6):o.append(k.ask(9))
    o.append(k.ask(3,bytes([16])+hx(0xfd38)));o.append(k.ask(7));o.append(k.ask(5));o.append(k.ask(7))
    o.append([len(x[1]) if x[0]!=9 else x for x in[k.ask(0x12),k.ask(0x14),k.ask(8,b'\x04')]]);o.append(k.ask(0xb));o.append(k.ask(0x1f))
    return o
a,b=session(S),session(O);ok('штатные команды диагностики отвечают одинаково',a==b,'%d ответов'%len(a) if a==b else [x for x in zip(a,b) if x[0]!=x[1]][:2])
# 3. правка на ходу
def hold(e,g,rpm,air):
    # как meas, но сеанс поддерживается пустыми блоками, как делает любой тестер
    g.rpm=rpm;g.air=air
    for on,ms in((0,2500),(1,250)):
        L.emu_logclr(e.e);L.emu_log(e.e,on,0x100,0x1ff);t=e.now
        while e.now-t<ms*MS:k.ask(9)
    L.emu_log(e.e,0,0,0);w={};la,lv=L.emu_la(e.e),L.emu_lv(e.e)
    for i in range(L.emu_logn(e.e)):w.setdefault(la[i],[]).append(lv[i])
    return w
e=boot(O);g=Engine(e,900,40);e.run(1500);k=Kwp(e);k.init()
while k.ask(9)[0]!=9:pass
ok('признак «карты в ОЗУ» читается',e.w(0x84)==n84 and rd(k,0x84,2)==bytes([n84&255,n84>>8]))
z=(e.m[0x1b1]|e.m[0x1b2]<<8)
ok('режим онлайн включается',k.ask(0xff,b'\x01')[0]==9)
fa=fuel['ram'];fb=bytes(src[fuel['rom']:fuel['rom']+384]);ok('карта топлива в ОЗУ равна ПЗУ',rd(k,fa,384)==fb)
st=[fb[i]|fb[i+1]<<8 for i in range(0,384,2)]
nw=b''.join(min(65535,int(x*1.2)).to_bytes(2,'little') for x in st)
# контрольный ЭБУ проходит тот же сценарий, но пишет исходную карту: так видна только правка, без самоадаптации
e_=e;k_=k
def scen(new):
    global k
    e=boot(O);g=Engine(e,900,40);e.run(1500);k=Kwp(e);k.init()
    while k.ask(9)[0]!=9:pass
    k.ask(0xff,b'\x01');o=[key(hold(e,g,2500,400))['inj'][1]];t=e.now
    good=all(wr(k,fa+i,new[i:i+48]) for i in range(0,384,48));dt=(e.now-t)/MS;good=good and rd(k,fa,384)==new
    o.append(key(hold(e,g,2500,400))['inj'][1])
    for i in range(0,384,48):wr(k,fa+i,fb[i:i+48])
    o.append(key(hold(e,g,2500,400))['inj'][1]);return o,good,dt
c_,gc,_=scen(fb);x_,gx,dt=scen(nw)
ok('запись карты топлива на ходу',gc and gx,'384 байта за %.1f с'%(dt/1000))
ok('+20% в карте меняют впрыск',c_[0]==x_[0] and 1.1<x_[1]/c_[1]<1.25,'с правкой %d, без неё %d, x%.3f'%(x_[1],c_[1],x_[1]/c_[1]))
ok('возврат карты возвращает впрыск',abs(x_[2]/c_[2]-1)<0.01,'%d и %d'%(x_[2],c_[2]))
e,k=e_,k_;k.i=L.emu_txn(e.e);b0=key(hold(e,g,2500,400))
ch=[]
for t_ in spk:
    pa=t_['ram'];pb=src[t_['rom']:t_['rom']+192];nb=bytes(min(255,x+8) for x in pb)
    for i in range(0,192,48):wr(k,pa+i,nb[i:i+48])
    b3=key(hold(e,g,2500,400));ch.append((hex(t_['rom']),b0['0x12d'],b3['0x12d']))
    for i in range(0,192,48):wr(k,pa+i,pb[i:i+48])
ok('правка карты угла меняет угол',any(x[1]!=x[2] for x in ch),ch)
# 4. границы записи
c0=bytes(e.m[a] for a in range(0x5c0,0x700))
rej=[a for a in(0x0200,0x05c8,0x0a80,0x0d00,rlo-2,rhi+1,0x2000,0xe220) if wr(k,a,b'\xaa\x55')]
ok('запись вне окон отвергается',not rej,[hex(x) for x in rej])
wr(k,rhi-1,b'\x00\x00\x99\x99\x99');ok('блок через край не выходит за окно',e.m[rhi+1]!=0x99 and bytes(e.m[a] for a in range(0x5c0,0x700))[8:0x118]==c0[8:0x118])
ok('штатное окно 0B00 пишется как раньше',wr(k,0x0b00,bytes([e.m[0xb00]])))
# 5. телеметрия списком адресов
L_=b''.join(hx(a)[::-1] for a in(0x9a,0x9b,0x9e,0x9f,0x23d,0x23e,0x296,0x297));ok('список адресов принят',k.ask(4,L_)[0]==9)
r=k.ask(8);t=e.now
for _ in range(20):r=k.ask(8)
f=20/((e.now-t)/MS/1000);ok('лог на ходу',r[1][0]|r[1][1]<<8 in range(2400,2600) or abs((r[1][0]|r[1][1]<<8)-2500)<20,'обороты %d, %.1f кадра/с по 8 байт'%(r[1][0]|r[1][1]<<8,f))
# 6. связь под нагрузкой
g.rpm,g.air=6200,900;q=random.Random(5);n=0
for _ in range(150):
    i=q.randrange(0,336);blk=bytes(fb[i:i+48])
    if not(wr(k,fa+i,blk) and rd(k,fa+i,32)==blk[:32]):n+=1
ok('150 записей с чтением назад при 6200 об/мин',n==0 and L.emu_wdt(e.e)/MS<10.9,'сбоев %d, таймер %.2f мс'%(n,L.emu_wdt(e.e)/MS))
# 7. нет памяти или зеркало: прошивка обязана остаться на картах из ПЗУ
def fresh(f,ram=None,al=0):
    rom=open(f,'rb').read();e2=ECU(rom,ram or((0x200,0x1fff if m0 else 0x1bff),),0x2000 if m0 else 0x1c00)
    for i in range(8):L.emu_adc(e2.e,i,0x100)
    L.emu_alias(e2.e,al);e2.run(28);asic(e2,rom);e2.run(472);g2=Engine(e2,900,40)
    x=[key(meas(e2,g2,rr,aa)) for rr,aa in PTS];g2.rpm=900;e2.run(500);return e2,x
x0=fresh(S)[1]
for nm,ram,al in(('памяти выше 0DFF нет',((0x200,0xdff),),0),('память до 0FFF',((0x200,0xfff),),0),('память до 17FF',((0x200,0x17ff),),0),('зеркало через 4 КБ (A12)',None,0x1000)):
    try:
        e2,x=fresh(O,ram,al);ok(nm+': работает как сток',e2.w(0x84)==int(rep['const_84'][0],16) and x==x0)
        k2=Kwp(e2);k2.init()
        while k2.ask(9)[0]!=9:pass
        k2.ask(0xff,b'\x01');ok(nm+': запись карт запрещена',not wr(k2,rlo,b'\x00\x00'))
    except KwpErr as x:ok(nm,False,x)
# 8. суммы при выключении и повторный старт
def sums(f):
    e=boot(f);sp=e.m[0x18]|e.m[0x19]<<8;e.m[0x76]=0;a=0x56ed if m0 else 0x5797
    L.emu_setpc(e.e,a);e.m[8]=0;end=0x574c if m0 else 0x57e3
    r=e.run(3000,bp=end);return r,e.m[0x76]&7
ok('суммы программы и калибровок сходятся',sums(O)==(1,0),'исходный файл: код ошибки %d'%sums(S)[1])
L.emu_reset(e.e);e.next_seg=None;e.run(28);asic(e,img);e.run(400);ok('после перезапуска карты снова из ПЗУ',e.w(0x84)==n84 and bytes(e.m[fa+i] for i in range(384))==fb)
print('ИТОГ %d из %d'%(sum(res),len(res)));sys.exit(not all(res))
