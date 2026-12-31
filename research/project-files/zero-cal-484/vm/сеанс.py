import sys
from lib import *
import cat,random
from multiprocessing import Pool
rom=open(SRC,'rb').read();BY={t['idx']:t for t in cat.T}
F=[0x3E,0x3C,0x7E,0x74,0x88]
def over(e,add=0):
    assert e.mode(2);p=SLOT
    for i in F:
        t=BY[i];assert e.copy(p,t['addr'],t['size']) and e.ptr(i,p);p+=t['size']
    if add:
        t=BY[0x7E];a=SLOT+sum(BY[i]['size'] for i in F[:2])+t['data']-t['addr'];assert e.wr(a,bytes(min(255,x+add) for x in rom[t['data']:t['addr']+t['size']]))
    return p
mb=lambda e:e.cmd([6])
def st(e):
    r=mb(e);return 'нет связи' if r is None else 'режим %d, перезапусков %d'%(r[-2],r[-1])
def cnt(e):
    e('romclr');e('run 1500');rr=[int(q.split(':')[0],16) for q in e('rom').split()]
    return sum(any(BY[i]['addr']<=q<BY[i]['addr']+BY[i]['size'] for i in F) for q in rr)
def T_proto(b):
    e=Ecu(IMG%b,b);e('run 500');o=[f'протокол {b}'];assert e.enter()==b'ZCAL484-R1'
    end=0x1FFC;assert e.mode(2)
    N=lambda p:e.cmd(p)==b'\1'
    W=lambda a,n:[3,a&255,a>>8]+[0x55]*n
    bad=[('запись ниже окна',W(SLOT-1,1)),('запись через верх окна',W(end-3,4)),('запись в 1000',W(0x1000,2)),('запись в регистры',W(0x40,2)),('запись в ПЗУ',W(0xE4C1,2)),
      ('PTR 0',[5,0,0,SLOT&255,SLOT>>8]),('PTR нечётный',[5,3,0,SLOT&255,SLOT>>8]),('PTR 0104',[5,4,1,SLOT&255,SLOT>>8]),('PTR чужой адрес',[5,0x3E,0,0,0x18]),('PTR 0200 не влезает',[5,0,2,0xE2,0x1E]),('PTR 0202 не влезает',[5,2,2,0xF0,0x1C]),
      ('COPY из-за калибровок',[4,SLOT&255,SLOT>>8,0x50,0xED,0x20,0]),('COPY слишком длинный',[4,SLOT&255,SLOT>>8,0,0xDC,0xff,0x7f]),('COPY 0 байт',[4,SLOT&255,SLOT>>8,0,0xDC,0,0]),('READ портов',[2,0x40,4,2]),('READ 33',[2,0,0xdc,33]),('MODE 3',[7,3]),('команда 9',[9])]
    f=[n for n,p in bad if not N(p)];o.append('отказы: %d из %d%s'%(len(bad)-len(f),len(bad),' НЕ ОТКАЗАНО: '+str(f) if f else ''))
    ok=[e.ok(W(SLOT,1)),e.ok(W(end-1,1)),e.ok([5,2,1,SLOT&255,SLOT>>8]),e.ok([5,2,1,rom[0xED5E],rom[0xED5F]]),e.ok([5,0,2,0xE0,0x1E]),e.ok([5,0,2,0,0xdc]),e.ok([5,2,2,0xD2,0x1C]),e.ok([5,2,2,0xac,0xde]),e.ok([4,SLOT&255,SLOT>>8,0x62-32,0xED,32,0])]
    o.append('границы разрешены: %s'%all(ok))
    random.seed(b);n0=e.retries;good=0
    for i in range(60):
        if i%3==0:e.send(bytes(random.randrange(256) for _ in range(random.randrange(1,50))));e('run 80')
        a=random.choice([0xDC00,0x2100,0xEC00])+random.randrange(200);n=random.randrange(1,33);good+=e.rd(a,n)==rom[a:a+n]
    o.append('чтения с мусором на линии: %d/60, повторов %d'%(good,e.retries-n0));o.append('сбросы %s'%(e('rst') or 'нет'));return '; '.join(o)
def T_stop(_):
    e=Ecu(IMG%2400,2400);e('run 500');e.enter();over(e,10);a=st(e);e('run 9000');x=e.cmd([1],tries=1);e('run 12000');y=e.cmd([1],tries=1);z=e.enter()
    return f'стоящий мотор 2400: {a}; ответ через 9 с: {x is not None}, через 12 с тишины сеанс закрыт: {y is None}, повторный вход: {z}, {st(e)}, сбросы {e("rst") or "нет"}'
def T_sens(_):
    e=Ecu(IMG%FAST,FAST);e('run 500');e.enter();over(e,10);start(e);e.cmd([1]) or e.enter();o=['отказы датчиков: '+st(e)];bad=0
    for ch in (0,1,2,3,5,6,4,7):
        for x in (0,1023):
            e(f'adc {ch} {x}')
            for _ in range(3):e('run 250');bad+=mb(e) is None
            q=cnt(e);
            if q:o.append(f'АЦП{ch}={x}: чтений ПЗУ {q}')
        e(f"adc {ch} {[200,560,100,800,512,512,360,512][ch]}")
    for n,a,b in (('нет распредвала','cam 0','cam 1'),('нет коленвала 1,5 с','crank 0','crank 1')):
        e(a);e('run 1500');r=e.cmd([6]) is not None;e(b);e('run 2500');r2=e.enter() is not None or e.cmd([6]) is not None;o.append(f'{n}: связь {r}/{r2}, {st(e)}, чтений ПЗУ {cnt(e)}')
    return '; '.join(o+[f'пропало ответов {bad}','сбросы '+(e('rst') or 'нет')])
def T_stall(_):
    e=Ecu(IMG%FAST,FAST);e('run 500');e.enter();over(e,10);start(e);e.enter();a=out(e)[0];o=[f'заглох и снова пуск: угол {a}, '+st(e)]
    for k in range(5):
        e('rpm 0');e('run 3000');e.enter();o.append('стоит: '+st(e));crank(e);e('run 1200');e('ramp 850 500');e('run 4000');e.cmd([1]) or e.enter();o.append(f'идёт: угол {out(e)[0]}, {st(e)}, чтений ПЗУ {cnt(e)}')
    return '; '.join(o+['сбросы '+e('rst')])
def T_off(run):
    e=Ecu(IMG%FAST,FAST);e('run 500');e.enter();over(e,10)
    if run:start(e);e.enter()
    e('p2in 10');e('rpm 0');o=[('после езды' if run else 'без пуска')+', зажигание выключено: ']
    for t in (300,1500,4000,6000):e(f'run {t}');o.append(f'+{t} мс '+('связь есть' if e.cmd([1],tries=1) else 'нет связи'))
    e('p2in 0');e('run 1500');r=e.enter();o.append(f'снова включено: {r}, {st(e)}');e.cmd([8]);e('run 50');start(e);e('run 500');e.enter();o.append(f'пуск: угол {out(e)[0]}, {st(e)}')
    return '; '.join(o+['сбросы '+e('rst')])
def T_corr(_):
    e=Ecu(IMG%FAST,FAST);e('run 500');e.enter();over(e,10);o=[]
    e('w 1c00 ee');e('rpm 0');e('reset');e('run 600');e.enter();o.append('испорчен байт в окне + сброс: '+st(e))
    over(e,10)
    for k in range(5):e('reset');e('run 300');e.enter();o.append(f'сброс {k+1}: '+st(e))
    o.append('MODE 1: %s, %s'%(e.mode(1),st(e)));return '; '.join(o)
def T_base(_):
    e=Ecu(IMG%FAST,FAST);e('run 500');e.enter();assert e.mode(2);o=['перенос блоков целиком'];start(e);e.enter();e('adc 5 512');a=out(e)
    n=0xDD1C-0xDC00;assert e.copy(SLOT,0xDC00,n) and e.ptr(0x200,SLOT);e('run 1500');e('romclr');e('run 1500')
    rr=[int(q.split(':')[0],16) for q in e('rom').split()];o.append('константы: чтений ПЗУ DC00..DD1B %d, угол %s -> %s'%(sum(0xDC00<=q<0xDD1C for q in rr),a[0],out(e)[0]))
    v=rom[0xDC5A];assert e.wr(SLOT+0x5A,[v+8]);e('run 1500');o.append('DC5A +8: угол %s'%out(e)[0]);assert e.wr(SLOT+0x5A,[v]);e('run 1000')
    assert e.ptr(0x200,0xDC00);b=out(e);assert e.copy(SLOT,0xDEAC,0x32A) and e.ptr(0x202,SLOT);e('run 1500');e('romclr');e('run 1500')
    rr=[int(q.split(':')[0],16) for q in e('rom').split()];m0=e.w(0x8a);o.append('кривые: чтений ПЗУ DEAC..E1D5 %d'%sum(0xDEAC<=q<0xE1D6 for q in rr))
    d=b''.join(e.rd(SLOT+2+i,32) for i in range(0,512,32));assert d==rom[0xDEAE:0xE0AE]
    w=[min(65535,round((d[i]|d[i+1]<<8)*1.1)) for i in range(0,512,2)];assert e.wr(SLOT+2,bytes(x for q in w for x in (q&255,q>>8)));e('run 1000');o.append('кривая ДМРВ x1,1: расход %d -> %d'%(m0,e.w(0x8a)))
    return '; '.join(o+['сбросы '+(e('rst') or 'нет')])
def T_long(_):
    e=Ecu(IMG%FAST,FAST);e('run 500');e.enter();over(e,5);start(e);e.enter();n=b=0;t=BY[0x3E]
    import itertools
    for i,(r,m,tp) in enumerate(PTS*4):
        e(f'adc 0 {m}');e(f'adc 2 {tp}');e(f'ramp {r} 250')
        for j in range(10):
            a=SLOT+(t['data']-t['addr'])+(i*10+j)%120;v=(i+j*3)%60+100;b+=not e.wr(a,[v]) or e.rd(a,1)!=bytes([v]);b+=mb(e) is None;n+=3
    return f'обмен на ходу до 5500 об/мин: команд {n}, ошибок {b}, повторов {e.retries}, чтений ПЗУ {cnt(e)}, {st(e)}, сбросы {e("rst") or "нет"}'
def go(j):
    try:return j[0].__name__+' | '+j[0](j[1])
    except Exception as x:import traceback;return j[0].__name__+' ОШИБКА '+traceback.format_exc()[-400:]
if __name__=='__main__':
    J=[(T_base,0),(T_sens,0),(T_long,0),(T_stall,0),(T_proto,2400),(T_proto,FAST),(T_stop,0),(T_off,1),(T_off,0),(T_corr,0)]
    with Pool(4) as p:
        for r in p.imap(go,J,chunksize=1):print(r,flush=True)
