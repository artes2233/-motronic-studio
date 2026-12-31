"""Тестер быстрого обмена: байты идут по битам, K-line общая (ЭБУ видит и свою передачу)"""
import struct
from kwp import *
class FastErr(Exception):pass
def frame(d):
    x=len(d)
    for b in d:x^=b
    return bytes([0x3c,len(d)])+bytes(d)+bytes([(len(d)+sum(d))&255,x])
class Fast:
    """turn: задержка программы после ответа, мс (0.2 = драйвер без задержки, 16 = FTDI по умолчанию)"""
    def __init__(s,ecu,div,turn=0.2):
        s.u=ecu;s.div=div;s.bit=(div+1)*8;s.turn=turn;s.i=L.emu_txn(ecu.e);s.retry=0;s.lat=[];L.emu_echo(ecu.e,1)
    def go(s,states):
        r=s.u.run(states=states)
        if r:raise FastErr('останов ЭБУ %d @%04x'%(r,L.emu_stop_pc(s.u.e)))
    def byte(s,b,div=None):
        bit=((s.div if div is None else div)+1)*8;t=s.u.now
        for k,v in enumerate([0]+[b>>i&1 for i in range(8)]+[1]):
            L.emu_port2(s.u.e,0xff if v else 0xef)
            if k==9:
                s.go(max(1,t+int(9.5*bit)-s.u.now));L.emu_rxd(s.u.e,b,s.div if div is None else div,0)
            s.go(max(1,t+(k+1)*bit-s.u.now))
    def send(s,data):
        for b in data:s.byte(b)
    def reply(s,timeout=400):
        end=s.u.now+timeout*MS;o=[];t0=s.u.now
        while s.u.now<end:
            while L.emu_txn(s.u.e)>s.i:
                if not o:s.lat.append((L.emu_txt(s.u.e,s.i)-t0)/MS)
                o.append(L.emu_txb(s.u.e,s.i));s.i+=1
            if len(o)>1 and len(o)==o[1]+4:
                d=L.emu_txend(s.u.e)-s.u.now
                if d>0:s.go(d)
                n=o[1];x=n
                for b in o[2:2+n]:x^=b
                if o[0]!=0xc3 or o[-2]!=(n+sum(o[2:2+n]))&255 or o[-1]!=x:raise FastErr('ответ испорчен')
                return bytes(o[2:2+n])
            s.go(300)
        return None
    def ask(s,d,tries=6,timeout=400):
        for k in range(tries):
            s.go(int(s.turn*MS));s.i=L.emu_txn(s.u.e);s.send(frame(d));r=s.reply(timeout)
            if r is not None:
                if r[0]!=d[0]|0x80:raise FastErr('ответ на другую команду')
                return r[1:]
            s.retry+=1
        raise FastErr('нет ответа')
    def enter(s):
        for k in range(6):
            s.byte(0xa5);s.go(60*MS);s.i=L.emu_txn(s.u.e);s.send(frame([1]));r=s.reply()
            if r:return r[1:],k+1
        raise FastErr('вход не удался')
    def rd(s,a,n):
        o=b''
        while n:
            c=min(n,32);o+=s.ask([2,a&255,a>>8,c]);a+=c;n-=c
        return o
    def wr(s,a,b):
        for i in range(0,len(b),31):
            r=s.ask([3,(a+i)&255,(a+i)>>8]+list(b[i:i+31]))
            if r!=b'\0':return False
        return True
