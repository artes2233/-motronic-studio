#!/usr/bin/env python3
"""Проверка быстрой связи MS40 (нужен pyserial). Карты не меняет.

  py ms40_fast_check.py --port COM12 --baud 10400 id      ответ ЭБУ и режим карт
  py ms40_fast_check.py --port COM12 --baud 10400 log     телеметрия, пока не нажать Ctrl+C
  py ms40_fast_check.py --port COM12 --baud 10400 test    прочитать карту топлива, записать её же, сверить, замерить время
"""
import argparse,struct,time
FUEL={b'ZCAL400-R1':0xe220,b'ZCAL401-R1':0xd196}
RAM={b'ZCAL400-R1':lambda a:a-0xddfe+0xe00,b'ZCAL401-R1':lambda a:a-0xcdd8+0xe00}
class Link:
    def __init__(s,ser):s.s=ser;s.bad=0
    def _get(s,n):
        b=s.s.read(n)
        if len(b)<n:raise TimeoutError
        return b
    def frame(s,d):
        x=len(d)
        for b in d:x^=b
        return bytes([0x3c,len(d)])+bytes(d)+bytes([(len(d)+sum(d))&255,x])
    def once(s,d):
        s.s.reset_input_buffer();f=s.frame(d);s.s.write(f)
        if s._get(len(f))!=f:raise TimeoutError                 # свои байты возвращаются по K-line
        h=s._get(2)
        if h[0]!=0xc3 or not 1<=h[1]<=33:raise TimeoutError
        r=s._get(h[1]+2);p=r[:-2];x=h[1]
        for b in p:x^=b
        if r[-2]!=(h[1]+sum(p))&255 or r[-1]!=x or p[0]!=d[0]|0x80:raise TimeoutError
        return p[1:]
    def ask(s,d):
        for _ in range(6):
            try:return s.once(d)
            except TimeoutError:s.bad+=1;time.sleep(.03)
        raise SystemExit('ЭБУ не отвечает')
    def enter(s):
        for _ in range(6):
            s.s.write(b'\xa5');time.sleep(.06)
            try:return s.once([1])
            except TimeoutError:pass
        raise SystemExit('Нет ответа. Проверьте кабель, зажигание и скорость: она должна совпадать с числом в имени прошивки')
    def rd(s,a,n):
        o=b''
        while n:c=min(n,32);o+=s.ask([2,a&255,a>>8,c]);a+=c;n-=c
        return o
def main(ser=None,argv=None):
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);p.add_argument('--port',required=True);p.add_argument('--baud',type=int,default=10400);p.add_argument('cmd',choices=['id','log','test']);p.add_argument('--count',type=int,default=0,help='сколько кадров лога, 0 = без конца')
    a=p.parse_args(argv)
    if ser is None:
        import serial;ser=serial.Serial(a.port,a.baud,timeout=.4)
    k=Link(ser);i=k.enter();t=k.ask([6]);print('ЭБУ:',i.decode('ascii','replace'));print('карты:','в ОЗУ, правка доступна' if t[22] else 'из ПЗУ')
    if i not in FUEL:raise SystemExit('Это не MS40')
    if a.cmd=='log':
        n=0;t0=time.time()
        try:
            while not a.count or n<a.count:
                w=struct.unpack('<11H2B',k.ask([6]));n+=1
                print('%5d об/мин  нагрузка %5d  воздух %5d  впрыск %5d  угол(сырой) %3d  антифриз(сырой) %3d  воздух(сырой) %3d'%(w[0],w[1],w[2],w[3],w[4]>>8,w[6]&255,w[5]>>8))
        except KeyboardInterrupt:pass
        print('кадров %d, %.1f в секунду, повторов %d'%(n,n/max(time.time()-t0,1e-6),k.bad))
    if a.cmd=='test':
        if not t[22]:raise SystemExit('Карты из ПЗУ: на этой плате запись недоступна')
        m=RAM[i](FUEL[i]);t0=time.time();b=k.rd(m,384);t1=time.time()
        for j in range(0,384,31):
            c=b[j:j+31]
            if k.ask([3,(m+j)&255,(m+j)>>8]+list(c))!=b'\0':raise SystemExit('ЭБУ отказал в записи')
        t2=time.time();same=k.rd(m,384)==b
        print('карта топлива 384 байта: чтение %.2f с, запись %.2f с, сверка %s, повторов %d'%(t1-t0,t2-t1,'сошлась' if same else 'НЕ СОШЛАСЬ',k.bad))
    k.ask([8])
if __name__=='__main__':main()
