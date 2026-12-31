#!/usr/bin/env python3
"""Сборка быстрой опытной прошивки MS40.0 / MS40.1: карты в ОЗУ и обмен пакетами по общему протоколу (вход A5).

  python3 build_ms40_fast.py исходный.bin папка_результата [скорость ...]      (по умолчанию 10400 31250)
  python3 build_ms40_fast.py --sums правленый_быстрый.bin результат.bin

Основа та же, что у build_ms40_online.py: проверка ОЗУ, копия карт, штатная диагностика KWP71.
Проверено только на виртуальном ЭБУ. Исходный файл не меняется.
"""
import hashlib,json,struct,sys
from pathlib import Path
from build_ms40_online import build as build_online,VARIANTS,W,PW,sums

FAST={
 'MS40.0':dict(ident=b'ZCAL400-R1',buf=0x0d80,area2=None,
   vec_ti=0x3d53,vec_ri=0x3d16,states=0x3c16,idle=0x3db4,idle_take=0x3dbb,tail=0x3d0b,timer=0x563c,main_flag=0xae,
   cal=(0xddd0,0xf3a0),tele=(0x9a,0x9e,0x296,0x21e,0x2d2,0x23c,0x23e,0x240,0x242,0x2a6,0x8a)),
 'MS40.1':dict(ident=b'ZCAL401-R1',buf=0x0d60,area2=(0xe400,0xf000),
   vec_ti=0x3d11,vec_ri=0x3cd4,states=0x3bd4,idle=0x3d72,idle_take=0x3d79,tail=0x3cc9,timer=0x56ee,main_flag=0xb0,
   cal=(0xcda2,0xe2de),tele=(0x9a,0x9e,0x296,0x21e,0x2d8,0x23c,0x23e,0x240,0x242,0x2a6,0x8a)),
}
div=lambda baud:round(750000/baud)-1          # кварц 12 МГц, режим 1: 12e6/16/(BAUD+1)
lo,hi=lambda w:w&255,lambda w:w>>8&255
# регистры, которых нет в стоковой программе
FL,RXN,TXN,TXP,ACT,RXP,NEED,RXT=0x26,0x27,0x28,0x2a,0x2c,0x2e,0x65,0x66
SESS,LISTEN,RDY,VALID,TXA,FIRST,JOB,INITED=range(8)   # биты FL
A,B,C,D,E,F=0x68,0x6a,0x6c,0x6e,0x70,0x72             # рабочие слова обработчика диагностики

class Asm2:
    """Двухпроходный ассемблер: порядок операндов (куда, откуда)"""
    def __init__(s):s.i=[]
    def org(s,a):s.i.append(('org',a))
    def L(s,n):s.i.append(('lab',n))
    def b(s,*x):s.i.append(('raw',bytes(x)))
    def rel(s,op,t):s.i.append(('r',bytes(op),t))            # короткий переход, смещение последним байтом
    def far(s,op,t):s.i.append(('f',op,t))
    def imm(s,op,r,v):s.i.append(('imm',op,r,v))
    def word(s,v):s.i.append(('w',v))
    def ldi(s,r,v):s.imm(0xa1,r,v)
    def cmpi(s,r,v):s.imm(0x89,r,v)
    def addi(s,r,v):s.imm(0x65,r,v)
    def subi(s,r,v):s.imm(0x69,r,v)
    def ld(s,d,r):s.b(0xa0,r,d)
    def add(s,d,r):s.b(0x64,r,d)
    def sub(s,d,r):s.b(0x68,r,d)
    def cmp(s,d,r):s.b(0x88,r,d)
    def ldb(s,d,r):s.b(0xb0,r,d)
    def ldbi(s,r,v):s.b(0xb1,v,r)
    def cmpb(s,d,r):s.b(0x98,r,d)
    def cmpbi(s,r,v):s.b(0x99,v,r)
    def addb(s,d,r):s.b(0x74,r,d)
    def addbi(s,r,v):s.b(0x75,v,r)
    def xorb(s,d,r):s.b(0x94,r,d)
    def andb(s,r,v):s.b(0x71,v,r)
    def orb(s,r,v):s.b(0x91,v,r)
    def incb(s,r):s.b(0x17,r)
    def decb(s,r):s.b(0x15,r)
    def clr(s,r):s.b(0x01,r)
    def clrb(s,r):s.b(0x11,r)
    def ldm(s,r,a):s.b(0xa3,1,lo(a),hi(a),r)
    def stm(s,r,a):s.b(0xc3,1,lo(a),hi(a),r)
    def ldbm(s,r,a):s.b(0xb3,1,lo(a),hi(a),r)
    def stbm(s,r,a):s.b(0xc7,1,lo(a),hi(a),r)
    def ldp(s,r,p):s.b(0xa2,p|1,r)                           # ld r,[p]+
    def stp(s,r,p):s.b(0xc2,p|1,r)
    def ldbp(s,r,p):s.b(0xb2,p|1,r)
    def stbp(s,r,p):s.b(0xc6,p|1,r)
    def set(s,bit):s.orb(FL,1<<bit)
    def res(s,*bits):s.andb(FL,255&~sum(1<<x for x in bits))
    def di(s):s.b(0xfa)
    def ei(s):s.b(0xfb)
    def ret(s):s.b(0xf0)
    def je(s,t):s.rel([0xdf],t)
    def jne(s,t):s.rel([0xd7],t)
    def jc(s,t):s.rel([0xdb],t)
    def jnc(s,t):s.rel([0xd3],t)
    def jh(s,t):s.rel([0xd9],t)
    def jnh(s,t):s.rel([0xd1],t)
    def jbs(s,r,n,t):s.rel([0x38+n,r],t)
    def jbc(s,r,n,t):s.rel([0x30+n,r],t)
    def djnz(s,r,t):s.rel([0xe0,r],t)
    def ljmp(s,t):s.far(0xe7,t)
    def call(s,t):s.far(0xef,t)
    def build(s):
        lab={}
        for p in(0,1):
            pc=0;out={}
            v_=lambda t:t if isinstance(t,int) else lab.get(t,pc)
            for it in s.i:
                k=it[0]
                if k=='org':pc=it[1];continue
                if k=='lab':
                    assert p or it[1] not in lab,it
                    lab[it[1]]=pc;continue
                if k=='even':
                    if pc&1:out[pc]=0xff;pc+=1
                    continue
                if k=='raw':d=it[1]
                elif k=='w':d=struct.pack('<H',v_(it[1])&0xffff)
                elif k=='imm':d=bytes([it[1]])+struct.pack('<H',v_(it[3])&0xffff)+bytes([it[2]])
                elif k=='f':d=bytes([it[1]])+struct.pack('<H',(v_(it[2])-pc-3)&0xffff)
                else:
                    o=v_(it[2])-pc-len(it[1])-1
                    if p and not -128<=o<=127:raise SystemExit('далёкий переход %04x %s'%(pc,it))
                    d=(b'\x27' if it[1]==b'\x20' and o<0 else it[1])+bytes([o&255])
                for x in d:out[pc]=x;pc+=1
        return out,lab

def program(name,rep,baud,start,hook_next):
    v,f,CH=VARIANTS[name],FAST[name],rep['CH'];a=Asm2();a.org(start)
    dv=div(baud);RXB=f['buf'];TXB=RXB+0x2a;JS,MODEW=RXB+0x54,RXB+0x56        # буферы: запрос до 38 байт, ответ до 37
    win=(v['ram'][0],CH[-1][2]+CH[-1][1]-CH[-1][0]);cells=(v['cells'],rep['cend']);z=0
    rom84,rom86=[int(rep[k][0],16) for k in('const_84','const_86')];n84,n86=[int(rep[k][1],16) for k in('const_84','const_86')]
    a.b(*b'MS40-FA1')
    # старт: свои ячейки в ноль, дальше прежний код с проверкой ОЗУ
    a.L('INIT')
    for r in(FL,TXN,TXP,ACT,RXP):a.clr(r)
    a.clrb(NEED);a.clrb(RXT);a.stm(z,MODEW);a.ljmp(hook_next)
    # ---- приём байта. В штатном сеансе (49 не ноль) работает заводской код
    a.L('RI');a.b(0xf2);a.cmpbi(0x49,0);a.je('RI0');a.ljmp(f['vec_ri']+2)
    a.L('RI0');a.ldb(0x58,0x11);a.ldb(0x5e,0x07);a.jbs(0x58,4,'RBAD')           # ошибка стоп-бита: 5 бод или чужая скорость
    a.jbs(FL,SESS,'RS');a.cmpbi(0x5e,0xa5);a.jne('RO')
    a.set(SESS);a.set(FIRST);a.clrb(RXN);a.ld(ACT,0x8a)
    a.L('RO');a.b(0xf3);a.ret()
    a.L('RBAD');a.jbs(FL,RDY,'RO');a.clrb(RXN);a.b(0xf3);a.ret()
    a.L('RS')
    a.ldb(0x58,FL);a.andb(0x58,1<<RDY|1<<TXA);a.jne('RO')
    a.ldb(0x58,0x8a);a.b(0x78,RXT,0x58);a.cmpbi(0x58,3);a.jnc('RG');a.clrb(RXN)  # пауза в кадре больше 20 мс
    a.L('RG');a.ldb(RXT,0x8a)
    a.cmpbi(RXN,0);a.jne('RC');a.cmpbi(0x5e,0x3c);a.jne('RO');a.ldi(RXP,RXB)
    a.L('RC');a.stbp(0x5e,RXP);a.incb(RXN)
    a.cmpbi(RXN,2);a.jnc('RO');a.jne('RN')
    a.b(0x15,0x5e);a.cmpbi(0x5e,34);a.jc('RBAD');a.addbi(0x5e,5);a.ldb(NEED,0x5e);a.b(0xf3);a.ret()   # N 1..34, всего N+4
    a.L('RN');a.cmpb(RXN,NEED);a.jne('RO');a.set(RDY);a.orb(f['main_flag'],1);a.b(0xf3);a.ret()
    # ---- передача
    a.L('TI');a.b(0xf2);a.cmpbi(0x49,0);a.je('TI0');a.ljmp(f['vec_ti']+2)
    a.L('TI0');a.jbc(FL,TXA,'TO');a.decb(TXN);a.je('TL');a.ldbp(0x07,TXP)
    a.L('TO');a.b(0xf3);a.ret()
    a.L('TL');a.ldbi(0x11,0x19);a.andb(0x12,0xfd);a.res(TXA);a.clrb(RXN);a.b(0xf3);a.ret()
    # ---- покой диагностики: вызывается главным циклом раз в 50 мс и сразу после принятого кадра
    a.L('IDLE');a.jbs(FL,INITED,'I1');a.set(INITED);a.cmpi(0x84,n84);a.jne('I1');a.set(VALID);a.ldbi(A,1);a.stbm(A,MODEW)
    a.L('I1');a.jbs(FL,SESS,'JSES')
    a.jbc(FL,LISTEN,'CFG');a.jbc(0x13,1,'CFG')
    a.cmpbi(0x9d,0x3e);a.jc('TAIL');a.jbs(0x10,4,'TAIL')
    a.ldi(A,390)                                                                # низкий уровень дольше 1,15 мс: это 5 бод, а не чей-то байт
    a.L('I2');a.jbs(0x10,4,'TAIL');a.b(0x05,A);a.jne('I2')
    a.di();a.jbs(FL,SESS,'I3');a.andb(0x13,0xfc);a.ldbi(0x11,0x11);a.ldbi(0x0e,0x4d);a.ldbi(0x0e,0x80);a.res(LISTEN);a.ei();a.ljmp(f['idle_take'])
    a.L('I3');a.ei()
    a.L('TAIL');a.ljmp(f['tail'])
    a.L('CFG');a.di();a.ldbi(0x11,0x11);a.ldbi(0x0e,dv);a.ldbi(0x0e,0x80);a.ldbi(0x11,0x19);a.ldb(A,0x07);a.ldb(A,0x11)
    a.andb(0x12,0xfc);a.orb(0x13,3);a.set(LISTEN);a.clrb(RXN);a.res(RDY,TXA);a.ei();a.ljmp(f['tail'])
    a.L('JSES');a.jbs(FL,RDY,'PROC');a.jbs(FL,TXA,'TAIL')
    a.ld(A,0x8a);a.sub(A,ACT);a.jbc(FL,FIRST,'S1');a.cmpi(A,100);a.jh('OUT')     # после A5 секунда на первый кадр
    a.L('S1');a.cmpi(A,1000);a.jnh('TAIL')
    a.L('OUT');a.di();a.jbs(FL,RDY,'I3');a.res(SESS,FIRST);a.clrb(RXN);a.ei();a.ljmp(f['tail'])
    a.L('BAD');a.clrb(RXN);a.res(RDY);a.ljmp(f['tail'])
    # ---- кадр принят. E = N, F = адрес из кадра
    a.L('JJ');a.ljmp('JOBN')
    a.L('PROC');a.jbs(FL,JOB,'JJ');a.ldi(A,RXB+1);a.ldbp(E,A);a.ldb(B,E);a.ldb(B+1,E);a.ldb(C,E)
    a.L('P1');a.ldbp(D,A);a.addb(B,D);a.xorb(B+1,D);a.djnz(C,'P1')
    a.ldbp(D,A);a.cmpb(D,B);a.jne('BAD');a.ldbp(D,A);a.cmpb(D,B+1);a.jne('BAD')
    a.res(FIRST);a.ld(ACT,0x8a);a.clrb(E+1)
    a.ldbm(A,RXB+2);a.ldbm(F,RXB+3);a.ldbm(F+1,RXB+4)
    for n,(code,lab) in enumerate(((2,'READ'),(3,'WRITE'),(6,'TELE'),(1,'ID'),(4,'COPY'),(5,'PTR'),(7,'MODE'))):
        a.cmpbi(A,code);a.jne('q%d'%n);a.ljmp(lab);a.L('q%d'%n)
    a.cmpbi(A,8);a.jne('NAK');a.ldi(ACT,-1100);a.add(ACT,0x8a)                  # LEAVE: выйти, как только уйдёт ответ
    a.L('ACK');a.clrb(D);a.rel([0x20],'ST')
    a.L('NAK');a.ldbi(D,1)
    a.L('ST');a.stbm(D,TXB+3);a.ldbi(E,2);a.ljmp('SEND')
    # READ адрес, n: регистры 1A..FF и всё от 0200. Ящики ведомых контроллеров и порты не читаются
    a.L('READ');a.cmpbi(E,4);a.jne('NAK');a.ldbm(C,RXB+5);a.clrb(C+1);a.cmpbi(C,0);a.je('NAK');a.cmpbi(C,32);a.jh('NAK')
    a.ld(A,F);a.add(A,C);a.jnc('R1');a.cmpi(A,0);a.jne('NAK');a.rel([0x20],'R2')
    a.L('R1');a.cmpi(F,0x200);a.jc('R2');a.cmpi(F,0x1a);a.jnc('NAK');a.cmpi(A,0x100);a.jh('NAK')
    a.L('R2');a.ld(A,F);a.ldb(E,C);a.incb(E);a.ldi(B,TXB+3)
    a.L('R3');a.ldbp(D,A);a.stbp(D,B);a.djnz(C,'R3')
    # SEND: данные уже в TXB+3.., E = длина вместе с кодом команды
    a.L('SEND');a.ldbi(D,0xc3);a.stbm(D,TXB);a.stbm(E,TXB+1);a.ldbm(D,RXB+2);a.orb(D,0x80);a.stbm(D,TXB+2)
    a.ldb(B,E);a.ldb(B+1,E);a.ldb(C,E);a.ldi(A,TXB+2)
    a.L('X1');a.ldbp(D,A);a.addb(B,D);a.xorb(B+1,D);a.djnz(C,'X1')
    a.stbp(B,A);a.stbp(B+1,A);a.addbi(E,4)
    a.di();a.ldbi(0x11,0x11);a.andb(0x12,0xfc);a.ldb(TXN,E);a.ldi(TXP,TXB+1);a.clrb(RXN);a.res(RDY,JOB);a.set(TXA);a.ldbi(0x07,0xc3);a.ei()
    a.ljmp(f['tail'])
    a.L('ID');a.ldi(A,'VER');a.ldbi(E,11);a.ldbi(C,10);a.ldi(B,TXB+3);a.rel([0x20],'R3')
    # TELE: 12 слов, каждое берётся одной командой
    a.L('TELE');a.ldi(A,'TLIST');a.ldi(B,TXB+3);a.ldbi(C,12)
    a.L('T1');a.ldp(F,A);a.b(0xa2,F,D);a.stbp(D,B);a.stbp(D+1,B);a.djnz(C,'T1')
    a.ldbi(E,25);a.ljmp('SEND')
    if f['area2']:a.L('END1');a.org(f['area2'][0])
    # WRITE адрес, байты: только окно карт
    a.L('NAK2');a.ljmp('NAK')
    a.L('WRITE');a.jbc(FL,VALID,'NAK2');a.cmpbi(E,4);a.jnc('NAK2');a.subi(E,3);a.cmpi(F,win[0]);a.jnc('NAK2');a.ld(A,F);a.add(A,E);a.cmpi(A,win[1]);a.jh('NAK2')
    a.ldi(A,RXB+5)
    a.L('W1');a.ldbp(D,A);a.stbp(D,F);a.djnz(E,'W1');a.ljmp('ACK')
    # COPY куда, откуда, сколько: из калибровок ПЗУ в окно, не больше 512 байт за раз
    a.L('NAK3');a.ljmp('NAK')
    a.L('COPY');a.jbc(FL,VALID,'NAK3');a.cmpbi(E,7);a.jne('NAK3');a.ldbm(A,RXB+5);a.ldbm(A+1,RXB+6);a.ldbm(C,RXB+7);a.ldbm(C+1,RXB+8)
    a.cmpi(C,0);a.je('NAK3');a.cmpi(C,512);a.jh('NAK3');a.cmpi(F,win[0]);a.jnc('NAK3');a.cmpi(F,win[1]);a.jc('NAK3')
    a.ld(B,F);a.add(B,C);a.cmpi(B,win[1]);a.jh('NAK3')
    a.cmpi(A,f['cal'][0]);a.jnc('NAK3');a.add(C,A);a.jc('NAK3');a.cmpi(C,f['cal'][1]);a.jh('NAK3')
    a.L('C1');a.ldbp(D,A);a.stbp(D,F);a.cmp(F,B);a.jnc('C1');a.ljmp('ACK')
    # PTR номер, адрес: у каждой таблицы два законных места, своё в ПЗУ и своё в ОЗУ
    a.L('NAK5');a.ljmp('NAK')
    a.L('PTR');a.jbc(FL,VALID,'NAK5');a.cmpbi(E,5);a.jne('NAK5');a.ldbm(E,RXB+5);a.ldbm(E+1,RXB+6)
    a.cmpi(F,0x200);a.je('P84');a.cmpi(F,0x202);a.je('P86')
    a.jbs(F,0,'NAK5');a.cmpi(F,2);a.jnc('NAK5');a.cmpi(F,cells[1]-cells[0]);a.jh('NAK5');a.addi(F,cells[0]-2)
    a.b(0xa2,F,B);a.cmp(B,E);a.je('PA');a.call('TORAM');a.cmp(B,E);a.je('PS')
    a.b(0xa2,F,B);a.call('TOROM');a.cmp(B,E);a.jne('NAK5')
    a.L('PS');a.b(0xc2,F,B)
    a.L('PA');a.ljmp('ACK')
    for lab,r,x,y in(('P84',0x84,rom84,n84),('P86',0x86,rom86,n86)):
        a.L(lab);a.cmpi(E,x);a.je(lab+'s');a.cmpi(E,y);a.jne('NAK5');a.L(lab+'s');a.ld(r,E);a.ljmp('ACK')
    a.L('TORAM')
    for i,(s,e,r) in enumerate(CH):a.cmpi(B,s);a.jnc('a%d'%i);a.cmpi(B,e);a.jc('a%d'%i);a.addi(B,r-s);a.ret();a.L('a%d'%i)
    a.ret()
    a.L('TOROM')
    for i,(s,e,r) in enumerate(CH):a.cmpi(B,r);a.jnc('b%d'%i);a.cmpi(B,r+e-s);a.jc('b%d'%i);a.addi(B,s-r);a.ret();a.L('b%d'%i)
    a.ret()
    # MODE 0 карты ПЗУ, 1 рабочая копия, 2 создать копию заново (правки стираются)
    a.L('MODE');a.jbc(FL,VALID,'NAK4');a.cmpbi(E,2);a.jne('NAK4');a.cmpbi(F,2);a.jh('NAK4');a.je('M2');a.cmpbi(F,0);a.je('M0')
    a.L('M1');a.ldi(A,cells[0])
    a.L('M11');a.b(0xa2,A,B);a.call('TORAM');a.stp(B,A);a.cmpi(A,cells[1]);a.jnc('M11')
    a.ldi(0x86,n86);a.ldi(0x84,n84);a.ldbi(A,1);a.stbm(A,MODEW);a.ljmp('ACK')
    a.L('M0');a.call('ROMS');a.ljmp('ACK')
    a.L('NAK4');a.ljmp('NAK')
    a.L('ROMS');a.ldi(A,cells[0])
    a.L('M01');a.b(0xa2,A,B);a.call('TOROM');a.stp(B,A);a.cmpi(A,cells[1]);a.jnc('M01')
    a.ldi(0x86,rom86);a.ldi(0x84,rom84);a.stbm(z,MODEW);a.ret()
    a.L('M2');a.call('ROMS');a.ldi(A,CH[0][0]);a.set(JOB);a.rel([0x20],'J9')
    # копия кусками по 256 байт раз в 10 мс, чтобы не задерживать главный цикл
    a.L('JOBN');a.ldm(A,JS)
    for i,(s,e,r) in enumerate(CH):
        a.cmpi(A,s);a.jnc('j%d'%i);a.cmpi(A,e);a.jc('j%d'%i)
        a.ld(C,A);a.addi(C,256);a.cmpi(C,e);a.jnh('k%d'%i);a.ldi(C,e);a.L('k%d'%i)
        a.ld(B,A);a.addi(B,r-s);a.call('JCP');a.cmpi(A,e);a.jne('J9')
        if i+1<len(CH):a.ldi(A,CH[i+1][0]);a.rel([0x20],'J9')
        else:a.rel([0x20],'JF')
        a.L('j%d'%i)
    a.L('J9');a.stm(A,JS);a.ldi(D,1);a.call(f['timer']);a.clrb(0x49);a.ret()
    a.L('JCP');a.ldp(D,A);a.stp(D,B);a.cmp(A,C);a.jnc('JCP');a.ret()
    a.L('JF');a.ldi(E,rep['fix_at'])
    a.L('J1');a.ldp(B,E);a.cmpi(B,0);a.je('J2');a.ldp(D,E);a.b(0xc2,B,D);a.rel([0x20],'J1')
    a.L('J2');a.ld(ACT,0x8a);a.ljmp('M1')
    a.L('VER');a.b(*f['ident'])
    a.i.append(('even',));a.L('TLIST')
    for t in f['tele']+(MODEW,):a.word(t)
    a.L('END')
    return a

def patch(src,baud):
    img,rep=build_online(src);name=rep['variant'];v,f=VARIANTS[name],FAST[name];d=bytearray(img)
    if abs(750000/(div(baud)+1)/baud-1)>.01:raise SystemExit('скорость %d с кварцем 12 МГц не получается'%baud)
    hook_next=(v['hook']+3+W(d,v['hook']+1))&0xffff;start=rep['code_end']
    out,lab=program(name,rep,baud,start,hook_next).build()
    ar=[(start,v['free'][1])]+([f['area2']] if f['area2'] else [])
    for a,x in out.items():
        if not any(p<=a<q for p,q in ar) or src[a]!=0xff:raise SystemExit('место под код занято: %04x'%a)
        d[a]=x
    chk=lambda a,o:W(d,a)==o or sys.exit('адрес %04x другой'%a)
    chk(0x2030,f['vec_ti']);chk(0x2032,f['vec_ri']);chk(f['states'],f['idle'])
    PW(d,0x2030,lab['TI']);PW(d,0x2032,lab['RI']);PW(d,f['states'],lab['IDLE']);PW(d,v['hook']+1,lab['INIT']-(v['hook']+3))
    sums(d,name,v,rep['v'])
    rep.update(baud=baud,baud_real=round(750000/(div(baud)+1)),ident=f['ident'].decode(),lab=lab,fast_bytes=len(out),
      window=[v['ram'][0],int(rep['ram'].split('-')[1],16)],ncells=(rep['cend']-v['cells'])//2)
    return bytes(d),rep

def resum(src):
    for name,v in VARIANTS.items():
        a=v['free'][0]
        if src[0x2000:0x2008]==v['vec'] and src[a:a+8]==b'MS40-ON1' and b'MS40-FA1' in src[a:v['free'][1]]:
            d=bytearray(src);r=sums(d,name,v,[W(d,v['dir']+2*i) for i in range(16)]);return bytes(d),r
    raise SystemExit('это не быстрый файл MS40')

def main():
    if len(sys.argv)==4 and sys.argv[1]=='--sums':
        o,r=resum(Path(sys.argv[2]).read_bytes());Path(sys.argv[3]).write_bytes(o);print('исправлены суммы калибровок:',r or 'не потребовалось');return
    if len(sys.argv)<3:raise SystemExit(__doc__)
    s=Path(sys.argv[1]).read_bytes();out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
    for baud in [int(x) for x in sys.argv[3:]] or [10400,31250]:
        d,r=patch(s,baud);p=out/('%s_FAST_%d.bin'%(r['variant'],baud));p.write_bytes(d)
        print(p.name,hashlib.sha256(d).hexdigest(),'ID',r['ident'],'точно',r['baud_real'],'бод, код обмена',r['fast_bytes'],'байт')
if __name__=='__main__':main()
