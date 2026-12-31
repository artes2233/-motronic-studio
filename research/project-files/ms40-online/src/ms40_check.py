#!/usr/bin/env python3
"""Проверка связи и онлайн-правка MS40 по K-line (KWP71, 5 бод, адрес 10h, 9600). Нужен pyserial.

  py ms40_check.py --port COM12 id                     кто на связи
  py ms40_check.py --port COM12 ram                    есть ли ОЗУ выше 0E00 (можно на стоке, только чтение)
  py ms40_check.py --port COM12 status --map online_tables_MS40.0.json
  py ms40_check.py --port COM12 read 0x0E00 16
  py ms40_check.py --port COM12 log run.csv --seconds 60
  py ms40_check.py --port COM12 apply новая.bin --base залитая.bin --map online_tables_MS40.0.json

apply записывает в ОЗУ только отличия новой.bin от той, что стоит в ЭБУ, и читает их назад.
Проверено только на виртуальном ЭБУ, с настоящим кабелем не запускалось.
"""
import argparse,csv,json,sys,time

class Err(Exception):pass

class SerialLine:
    """Кабель K-line: свой байт возвращается эхом, адрес 5 бод передаётся сигналом break"""
    def __init__(s,port):
        import serial
        s.p=serial.Serial(port,9600,bytesize=8,parity='N',stopbits=1,timeout=0.3)
    def five_baud(s,bits):
        t=time.perf_counter()
        for i,b in enumerate(bits):
            s.p.break_condition=not b
            while time.perf_counter()<t+0.2*(i+1):time.sleep(0.001)
        s.p.break_condition=False;s.p.reset_input_buffer()
    def read(s,timeout):
        s.p.timeout=timeout;b=s.p.read(1)
        if not b:raise Err('ЭБУ не отвечает')
        return b[0]
    def write(s,b):
        s.p.write(bytes([b]));s.p.timeout=0.1;e=s.p.read(1)
        if e and e[0]!=b:raise Err('эхо %02X вместо %02X: помехи на линии'%(e[0],b))
    def sleep(s,t):time.sleep(t)
    now=staticmethod(time.perf_counter)

class Kwp71:
    def __init__(s,line):s.l=line;s.cnt=0;s.ids=[]
    def connect(s):
        a=0x10;d=[a>>k&1 for k in range(7)]
        s.l.five_baud([0]+d+[1^(sum(d)&1),1])
        k=[s.l.read(3),s.l.read(0.5),s.l.read(0.5)]
        if k[0]!=0x55:raise Err('нет синхробайта 55h, пришло %02X'%k[0])
        s.l.sleep(0.025);s.l.write(k[2]^255);r=s._recv()
        while r[0]==0xF6:s.ids.append(r[1].decode('latin1'));r=s.ask(9)
        return s.ids
    def _recv(s):
        n=s.l.read(1);s.l.write(n^255);o=[]
        for _ in range(n-1):b=s.l.read(0.3);o.append(b);s.l.write(b^255)
        if s.l.read(0.3)!=3:raise Err('блок без конца 03h')
        if len(o)<2:raise Err('короткий блок')
        s.cnt=o[0];return o[1],bytes(o[2:])
    def ask(s,title,data=b''):
        s.cnt=(s.cnt+1)&255;s.l.sleep(0.005)
        for b in [len(data)+3,s.cnt,title,*data]:
            s.l.write(b);a=s.l.read(0.3)
            if a!=b^255:raise Err('ЭБУ подтвердил %02X вместо %02X'%(a,b^255))
        s.l.write(3);return s._recv()
    def read(s,a,n,rom=False):
        o=b''
        while n:
            c=min(n,32);t,d=s.ask(3 if rom else 1,bytes([c,a>>8,a&255]))
            if t not in(0xFE,0xFD) or len(d)!=c:raise Err('чтение %04X отвергнуто'%a)
            o+=d;a+=c;n-=c
        return o
    def online(s):
        if s.ask(0xFF,b'\x01')[0]!=9:raise Err('режим записи не включился')
    def write(s,a,b):
        for i in range(0,len(b),32):
            c=bytes(b[i:i+32])
            if s.ask(2,bytes([len(c),(a+i)>>8,(a+i)&255])+c)[0]!=9:raise Err('запись %04X отвергнута'%(a+i))
            if s.read(a+i,len(c))!=c:raise Err('по адресу %04X прочиталось не то, что записано'%(a+i))
    def watch(s,adr):
        if s.ask(4,b''.join(bytes([a&255,a>>8]) for a in adr))[0]!=9:raise Err('список адресов отвергнут')

def ram_verdict(k):
    """Только чтение. Сток держит данные в 0200-0D6F, зеркало A12 повторило бы их в 1200-1D6F."""
    hi=[k.read(a,32) for a in(0x0E00,0x1000,0x1200,0x1400,0x1600,0x1800,0x1A00)]
    if all(len(set(b))==1 for b in hi) and len({b[0] for b in hi})==1:return 'НЕТ: выше 0E00 читается один и тот же байт %02X'%hi[0][0]
    same=n=0
    for a in range(0x0B00,0x0C00,32):
        x,y=k.read(a,32),k.read(a+0x1000,32);same+=sum(p==q for p,q in zip(x,y));n+=32
    if same>n*0.9:return 'ЗЕРКАЛО: 1B00-1BFF повторяет 0B00-0BFF (%d из %d байт)'%(same,n)
    if k.read(0x1000,32)!=hi[1]:return 'НЕЯСНО: повторное чтение 1000h отличается'
    return 'ПОХОЖЕ, ЕСТЬ: данные устойчивы и не повторяют нижнюю область. Точно ответит сама онлайн-прошивка при старте'

def is_online(k,m):
    v=int(m['const_84'][1],16);r=k.read(0x84,2);return r[0]|r[1]<<8==v

def changes(base,new,m):
    """Отличия новой калибровки -> [(адрес ОЗУ, байты)], список отличий вне онлайна"""
    if len(base)!=65536 or len(new)!=65536:raise Err('нужны файлы по 64 КБ')
    ro=set()
    for t in m['tables']:                      # адреса осей перед таблицами трогать нельзя
        ro|={t['rom']-2,t['rom']-1}|({t['rom']-4,t['rom']-3} if t['axis1'] else set())
    ch=[[int(x,16) for x in c[0].split('-')]+[int(c[1],16)] for c in m['chunks']]
    sums={int(x,16)+i for x in m['sum_cells'] for i in(0,1)};o=[];out=[]
    for a in range(65536):
        if base[a]==new[a] or a in sums:continue
        r=next((c[2]+a-c[0] for c in ch if c[0]<=a<=c[1]),None)
        if r is None or a in ro:out.append(a);continue
        if o and o[-1][0]+len(o[-1][1])==r:o[-1][1].append(new[a])
        else:o.append((r,bytearray([new[a]])))
    return o,out

def apply(k,m,base,new,say=print):
    ch,out=changes(base,new,m)
    if not is_online(k,m):raise Err('карты не в ОЗУ: стоит другая прошивка или память не прошла проверку')
    if k.read(m['chk_rom'],64,rom=True)!=base[m['chk_rom']:m['chk_rom']+64]:raise Err('в ЭБУ другой файл, чем --base')
    if out:say('Не применяются онлайн (%d байт), первые адреса: %s'%(len(out),' '.join('%04X'%a for a in out[:8])))
    k.online()
    for a,b in ch:k.write(a,b)
    say('Записано %d байт в %d местах, прочитано назад без ошибок'%(sum(len(b) for _,b in ch),len(ch)))
    return ch,out

LOG=[('rpm',0x9A,2,lambda v:v),('load',0x9E,2,lambda v:round(v/256,2)),('air_raw',0x296,2,lambda v:v),('maf_raw',0x23E,1,lambda v:v)]
def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--port',required=True);q=p.add_subparsers(dest='c',required=True)
    q.add_parser('id');q.add_parser('ram');x=q.add_parser('status');x.add_argument('--map',required=True)
    x=q.add_parser('read');x.add_argument('addr',type=lambda v:int(v,0));x.add_argument('n',type=int)
    x=q.add_parser('log');x.add_argument('file');x.add_argument('--seconds',type=float,default=60)
    x=q.add_parser('apply');x.add_argument('new');x.add_argument('--base',required=True);x.add_argument('--map',required=True)
    a=p.parse_args();k=Kwp71(SerialLine(a.port));print('ЭБУ:',' | '.join(k.connect()))
    if a.c=='ram':print('ОЗУ выше 0E00:',ram_verdict(k))
    elif a.c=='status':print('карты в ОЗУ: '+('ДА' if is_online(k,json.load(open(a.map,encoding='utf-8'))) else 'НЕТ, ЭБУ работает по картам из ПЗУ'))
    elif a.c=='read':print(k.read(a.addr,a.n,rom=a.addr>=0x2000).hex(' '))
    elif a.c=='apply':apply(k,json.load(open(a.map,encoding='utf-8')),open(a.base,'rb').read(),open(a.new,'rb').read())
    elif a.c=='log':
        k.online();k.watch([b+i for _,b,n,_ in LOG for i in range(n)]);t=time.time()
        with open(a.file,'w',newline='') as f:
            w=csv.writer(f);w.writerow(['t']+[x[0] for x in LOG])
            while time.time()-t<a.seconds:
                d=k.ask(8)[1];o=0;r=[round(time.time()-t,2)]
                for _,_,n,fn in LOG:r.append(fn(int.from_bytes(d[o:o+n],'little')));o+=n
                w.writerow(r);print(*r)
if __name__=='__main__':
    try:main()
    except Err as e:sys.exit('ОШИБКА: %s'%e)
