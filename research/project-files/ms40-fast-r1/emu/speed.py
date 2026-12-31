#!/usr/bin/env python3
"""Замер скоростей: python3 speed.py ПРОШИВКА.bin [задержка программы, мс]. Мотор 6200 об/мин."""
import sys,json,os
from steady import *
from fast import *
O=sys.argv[1];turn=float(sys.argv[2]) if len(sys.argv)>2 else 1.0;m1='MS40.1' in O;tab=json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','tables','online_tables_%s.json'%('MS40.1' if m1 else 'MS40.0'))))
T=tab if isinstance(tab,list) else tab['tables'];fa=[t for t in T if t['group']==2 and (t['rows'],t['cols'],t['width'])==(12,16,2)][0]['ram']
fa=fa if isinstance(fa,int) else int(fa,16);e=boot(O);g=Engine(e,900,40);e.run(1500);rom=bytes(e.m[fa+i] for i in range(384))
def tm(f,n=1):
    t=e.now
    for i in range(n):f(i)
    return (e.now-t)/MS/n
if 'FAST' in O:
    q=Fast(e,round(750000/int(O.rsplit('_',1)[1][:-4]))-1,turn);t_in=tm(lambda i:q.enter());g.rpm=6200;g.air=700
    cell=tm(lambda i:q.wr(fa+2*(i%192),rom[2*(i%192):][:2]),40);cv=tm(lambda i:(q.wr(fa+2*i,rom[2*i:2*i+2]),q.rd(fa+2*i,2)),40)
    w=tm(lambda i:q.wr(fa,rom));r=tm(lambda i:q.rd(fa,384));L1=tm(lambda i:q.ask([6]),100);n=24
else:
    k=Kwp(e,turn);t=e.now;k.init()
    while k.ask(9)[0]!=9:pass
    k.ask(0xff,b'\x01');t_in=(e.now-t)/MS;g.rpm=6200;g.air=700;hx=lambda a:bytes([a>>8,a&255])
    W=lambda a,b:k.ask(2,bytes([len(b)])+hx(a)+b);R=lambda a,n:k.ask(1,bytes([n])+hx(a))
    cell=tm(lambda i:W(fa+2*i,rom[2*i:2*i+2]),10);cv=tm(lambda i:(W(fa+2*i,rom[2*i:2*i+2]),R(fa+2*i,2)),10)
    w=tm(lambda i:[W(fa+j,rom[j:j+48]) for j in range(0,384,48)]);r=tm(lambda i:[R(fa+j,32) for j in range(0,384,32)])
    k.ask(4,b''.join(hx(a)[::-1] for a in (0x9a,0x9b,0x9e,0x9f,0x296,0x297,0x21e,0x21f,0x2d2,0x2d3,0x23c,0x23d,0x23e,0x23f,0x240,0x241,0x242,0x243,0x2a6,0x2a7,0x8a,0x8b,0x9d,0x9c)))
    L1=tm(lambda i:k.ask(8),20);n=24
print('%-24s зад. %4.1f мс | вход %5.0f мс | ячейка %6.1f мс, с чтением назад %6.1f | карта 384 Б: запись %5.0f, чтение %5.0f, вместе %5.0f мс | лог %5.1f кадр/с по %d байт'%(O.split('/')[-1],turn,t_in,cell,cv,w,r,w+r,1000/L1,n))
