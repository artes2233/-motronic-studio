from ms40 import *
class KwpErr(Exception):pass
class Kwp:
    """Тестер KWP71 против виртуального ЭБУ. gap: задержка тестера перед ответным байтом, мс"""
    BIT=78*8     # тактов на бит (12 МГц, BAUD=804D -> 9615 бод)
    def __init__(s,ecu,gap=1.0,line=0x10):
        s.u=ecu;s.gap=gap;s.line=line;s.i=0;s.cnt=0;s.log=[]
    def _rx(s,timeout=300):
        end=s.u.now+timeout*MS
        while s.u.now<end:
            if L.emu_txn(s.u.e)>s.i:
                b=L.emu_txb(s.u.e,s.i);t=L.emu_txt(s.u.e,s.i);s.i+=1
                d=t+s.BIT*11-s.u.now
                if d>0:s.u.run(states=d)
                return b
            r=s.u.run(0.2)
            if r:raise KwpErr('останов ЭБУ %d @%04x'%(r,L.emu_stop_pc(s.u.e)))
        raise KwpErr('нет байта от ЭБУ')
    def _tx(s,b):
        s.u.run(s.gap);s.u.run(states=s.BIT*10)
        for k in range(40):
            if L.emu_rxd(s.u.e,b,77,0):return
            s.u.run(0.25)
        raise KwpErr('приёмник ЭБУ закрыт')
    def init(s,addr=0x10):
        s.i=L.emu_txn(s.u.e);L.emu_echo(s.u.e,0)
        bits=[0]+[addr>>k&1 for k in range(7)]
        p=1
        for k in range(7):p^=addr>>k&1
        bits+=[p,1]
        prev=1
        for b in bits:
            L.emu_port2(s.u.e,0xff if b else 0xff&~s.line)
            if not b and prev:s.u.run(1);L.emu_rxd(s.u.e,0,77,1);s.u.run(199)      # долгий ноль приёмник видит как 00 с ошибкой стоп-бита
            else:s.u.run(200)
            prev=b
        k=[s._rx(3000),s._rx(),s._rx()];s.u.run(25);s._tx(k[2]^0xff);s.key=k
        return s.recv()
    def recv(s,timeout=1000):
        n=s._rx(timeout);s._tx(n^255);o=[]
        for k in range(n-1):
            b=s._rx();o.append(b);s._tx(b^255)
        e=s._rx()
        if e!=3:raise KwpErr('конец блока %02x'%e)
        s.cnt=o[0];return o[1],bytes(o[2:])
    def send(s,title,data=b''):
        s.cnt=(s.cnt+1)&255;p=[len(data)+3,s.cnt,title]+list(data)
        s.u.run(5)
        for b in p:
            s._tx(b);a=s._rx()
            if a!=b^255:raise KwpErr('подтверждение %02x вместо %02x'%(a,b^255))
        s._tx(3)
    def ask(s,title,data=b''):
        s.send(title,data);return s.recv()
