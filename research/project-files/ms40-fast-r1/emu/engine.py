from boot import *
class Engine:
    """Простейший мотор: раз в 120 градусов ведомые МК кладут период, воздух и номер цилиндра, затем EXTINT"""
    def __init__(s,e,rpm=900,air=60,ect=0x60,iat=0x70,tps=0x20):
        s.e=e;s.rpm=rpm;s.air=air;e.cyl=0;s.n=0;s.on=True
        e.segment=s.seg;e.next_seg=e.now+1000;s.hook=None
    def seg(s):
        e=s.e
        if not s.on:
            e.next_seg=e.now+60000
            for a in range(0x128,0x12c):e.m[a]=0
            return
        us=20e6/s.rpm;p=int(us/20)
        for a in(0x128,0x12a):e.sw(a,p)
        e.m[0x127]^=1;e.cyl=(e.cyl+1)%6;e.m[0x1a6]=e.cyl
        c=max(1,min(255,int(us/500)));sm=min(65535,s.air*c)
        e.m[0x1a7]^=1
        for o in(0x1a8,0x1ab):e.m[o]=c;e.m[o+1]=sm&255;e.m[o+2]=sm>>8
        L.emu_extint(e.e);s.n+=1
        e.next_seg=e.now+int(us*6)
        if s.hook:s.hook(s)
