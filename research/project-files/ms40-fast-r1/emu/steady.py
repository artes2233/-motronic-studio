from engine import *
import sys
PTS=[(700,30),(900,40),(1500,80),(2500,150),(3500,220),(5000,255),(6000,300)]
def meas(e,g,rpm,air,ms=2500,win=200):
    g.rpm=rpm;g.air=air;e.run(ms)
    L.emu_logclr(e.e);L.emu_log(e.e,1,0x100,0x1ff);e.run(win);L.emu_log(e.e,0,0,0)
    la,lv=L.emu_la(e.e),L.emu_lv(e.e);n=L.emu_logn(e.e);w={}
    for i in range(n):w.setdefault(la[i],[]).append(lv[i])
    return w
def key(w):
    o={}
    for a in(0x12d,0x1af,0x135,0x136,0x137,0x138,0x1e4,0x1e5):o[hex(a)]=sorted(set(w.get(a,[])))
    p=[x|y<<8 for x,y in zip(w.get(0x1b1,[]),w.get(0x1b2,[]))]
    o['inj']=(min(p),max(p)) if p else None
    return o
