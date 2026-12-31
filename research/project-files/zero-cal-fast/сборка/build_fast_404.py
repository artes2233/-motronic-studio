#!/usr/bin/env python3
"""Сборка быстрых версий (18750 и 31250) Zero Cal 404 (0 261 200 404, M3.3, BMW M60) из 64-КБ образа.
Запуск: python3 build_fast_404.py <образ 64 КБ> <папка результата> [приставка имени]
Адрес CPU = смещение в файле. Калибровки не меняются. Протокол тот же, что у Zero Cal 413."""
import hashlib, sys
from pathlib import Path

# Все адреса найдены в собственном коде каждой программы, с 413 и друг с друга не перенесены.
# Перехваты: адрес, код команды, куда она вела у завода, куда ведёт теперь.
P2401 = dict(
    name='011/158 2401', ver=b'ZCAL404-R1', ds2=False,
    code=(0x2000, 0xC000), sha='6555652473222480b5d70c199e9507ed8ad219c424835495107436e79f41a536', order='little', sums=((0x2080, 0x4000, 0xFFFA), (0x4000, 0xC000, 0xFFFC)),
    header=(0xFE14, 'c000c11ac2a6d03ed14a'), cal=(0xC000, 0xD14A), dir=(0xD03E, 0x10C, 0x102), curves=0x32A,
    bases=(0xC000, 0xC11A, 0xC2A6), free=(0xB9D6, 0xBFFE), entry=0x478F,
    ram=(0x1900, 0x1918, 0x1948, 0x1978, 0x1A84),        # сток занимает 1000..18F2 и ячейку 1FFE (защёлка программатора)
    hdr=0x20B5, isr=0x20AF, baud5=0x20A0, poll=0x20A9, port=0x20AC, reset5=0x20A3, idle=0x409C,
    hooks=((0x4120, 0xE7, 0x478F, 'BOOT'), (0x5127, 0xEF, 0x412C, 'HDR'), (0x4191, 0xE7, 0x20AF, 'ISR'),
           (0x4F67, 0xEF, 0x20A0, 'BAUD5'), (0x7F08, 0xEF, 0x20A0, 'BAUD5'), (0x98F0, 0xEF, 0x20A0, 'BAUD5'), (0x415A, 0xE7, 0x20A0, 'BAUD5'),
           (0x4F6A, 0xEF, 0x20A9, 'POLL'), (0x7F0B, 0xEF, 0x20A9, 'POLL'), (0x98F3, 0xEF, 0x20A9, 'POLL'), (0x415D, 0xE7, 0x20A9, 'POLL')),
    tele=(0x14CC, 0x14CD, 0xD5, 0x8A, 0x8B, 0xCC, 0xD7, 0xD3, 0xD8, 0xAE, 0x129A, 0x12BE, 0x18B0, 0x157A, 0x157B, 0x1573,
          0x1575, 0x128B, 0x12AF, 0x189E, 0x7C, 0x7D))
P2903 = dict(
    name='011/158 2903', ver=b'ZCAL404E-1', ds2=True,    # серая наклейка, EWS; порт в покое занят заводским DS2 (8E1)
    code=(0x2000, 0xDC00), sha='387fb605d520818f50aa10a23c1e5972e593b432eef344604a16e898bb3ecca6', order='big', sums=((0x2080, 0x4000, 0xFFFA), (0x4000, 0xDC00, 0xFFFC)),
    header=(0xFDAE, 'dc00dd1cdeacec5c'), cal=(0xDC00, 0xED62), dir=(0xEC5C, 0x104, 0x102), curves=0x32A,
    bases=(0xDC00, 0xDD1C, 0xDEAC), free=(0xED70, 0xFDA0), entry=0x493E,
    ram=(0x1A04, 0x1A20, 0x1A50, 0x1A80, 0x1B84),        # сток занимает 1000..1937, при запуске заполняет 1938..1A03, пишет в 1FFE
    hdr=0xA4DD, isr=0x3B04, baud5=0x40B4, poll=0x9892, port=0x99A5, reset5=0x22DF, idle=0x4166, ds2poll=0x3C1A,
    hooks=((0x4002, 0xE7, 0x493E, 'BOOT'), (0x544C, 0xEF, 0x400E, 'HDR'), (0x304B, 0xEF, 0x400E, 'HDR'), (0x4097, 0xE7, 0x3B04, 'ISR'),
           (0x527B, 0xEF, 0x40B4, 'BAUD5'), (0x8230, 0xEF, 0x40B4, 'BAUD5'), (0xABE7, 0xEF, 0x40B4, 'BAUD5'), (0x403C, 0xE7, 0x40B4, 'BAUD5'),
           (0x527E, 0xEF, 0x9892, 'POLL'), (0x8233, 0xEF, 0x9892, 'POLL'), (0xABEA, 0xEF, 0x9892, 'POLL'), (0x4063, 0xE7, 0x9892, 'POLL'),
           (0xABED, 0xEF, 0x3C1A, 'DS2'), (0x404B, 0xE7, 0x3C1A, 'DS2')),
    tele=(0x161A, 0x161B, 0xD5, 0x8A, 0x8B, 0xCC, 0xD7, 0xD3, 0xD8, 0xAE, 0x129A, 0x12BE, 0x18F5, 0x1704, 0x1705, 0x16FD,
          0x16FF, 0x128B, 0x12AF, 0x18E3, 0x7C, 0x7D))
SIGV, SLOT_END = 0x5A44, 0x1FFC
def layout(p):
    """Наше место во внешнем ОЗУ и состав телеметрии для выбранной программы."""
    global SIG, CRC, B68, B6C, MODE, SESS, RXN, TXN, TXP, ECHO, LAST, RXT, ACT, BOOTS, OKN, PEND, REQ, RXB, TXB, DIR, SLOT, TELE, VERSION
    b, RXB, TXB, DIR, SLOT = p['ram']
    SIG, CRC, B68, B6C, MODE, SESS, RXN, TXN, TXP, ECHO, LAST, RXT, ACT, BOOTS, OKN, PEND, REQ = (b + x for x in (0, 2, 4, 6, 8, 9, 10, 11, 12, 14, 15, 16, 18, 20, 21, 22, 23))
    TELE = [*p['tele'], MODE, BOOTS]; VERSION = p['ver']
lo, hi = lambda w: w & 255, lambda w: w >> 8 & 255
A, B, C, D, E_, F_ = 0x1C, 0x1E, 0x20, 0x22, 0x24, 0x26            # рабочие слова фоновой части (их же портит штатный 20A9)
S, T = 0x99, 0xA7                                                  # регистры, которых сток не касается (проверено метками на модели; 34 и 35 заняты)

class Asm:
    """Двухпроходный ассемблер на нужные здесь команды 80C196KB."""
    def __init__(s): s.items = []
    def L(s, n): s.items.append(('lab', n))
    def even(s): s.items.append(('even',))
    def b(s, *x): s.items.append(('raw', bytes(x)))
    def j(s, op, t): s.items.append(('j8', op, t))
    def bit(s, op, r, t): s.items.append(('bit', op, r, t))
    def far(s, op, t): s.items.append(('j16', op, t))
    def imm(s, op, r, v): s.items.append(('imm', op, r, v))
    def mem(s, op, r, a): s.b(op, 1, lo(a), hi(a), r)
    # слова: ld/st/cmp/add/sub, байты: с буквой b
    def ld(s, r, v): s.imm(0xA1, r, v)
    def ldm(s, r, a): s.mem(0xA3, r, a)
    def st(s, r, a): s.mem(0xC3, r, a)
    def ldr(s, d, r): s.b(0xA0, r, d)
    def ldb(s, r, v): s.b(0xB1, v, r)
    def ldbr(s, d, r): s.b(0xB0, r, d)
    def ldbm(s, r, a): s.mem(0xB3, r, a)
    def stb(s, r, a): s.mem(0xC7, r, a)
    def ldz(s, r, a): s.b(0xAF, 1, lo(a), hi(a), r)
    def cmpi(s, r, v): s.imm(0x89, r, v)
    def cmpr(s, d, r): s.b(0x88, r, d)
    def cmpbi(s, r, v): s.b(0x99, v, r)
    def cmpbm(s, r, a): s.mem(0x9B, r, a)
    def addi(s, r, v): s.imm(0x65, r, v)
    def addr(s, d, r): s.b(0x64, r, d)
    def subi(s, r, v): s.imm(0x69, r, v)
    def subr(s, d, r): s.b(0x68, r, d)
    def incb(s, r): s.b(0x17, r)
    def decb(s, r): s.b(0x15, r)
    def clr(s, r): s.b(0x01, r)
    def clrb(s, r): s.b(0x11, r)
    def orb(s, r, v): s.b(0x91, v, r)
    def andb(s, r, v): s.b(0x71, v, r)
    def push(s, r): s.b(0xC8, r)
    def pop(s, r): s.b(0xCC, r)
    def ret(s): s.b(0xF0)
    def di(s): s.b(0xFA)
    def ei(s): s.b(0xFB)
    def wdt(s): s.ldb(0x0A, 0x1E); s.ldb(0x0A, 0xE1)
    def je(s, t): s.j(0xDF, t)
    def jne(s, t): s.j(0xD7, t)
    def jc(s, t): s.j(0xDB, t)     # не меньше
    def jnc(s, t): s.j(0xD3, t)    # меньше
    def jh(s, t): s.j(0xD9, t)     # больше
    def jnh(s, t): s.j(0xD1, t)    # не больше
    def jbs(s, r, n, t): s.bit(0x38 + n, r, t)
    def jbc(s, r, n, t): s.bit(0x30 + n, r, t)
    def ljmp(s, t): s.far(0xE7, t)
    def lcall(s, t): s.far(0xEF, t)
    def build(s, start):
        lab = {}
        for p in (0, 1):
            pc, out = start, bytearray()
            val = lambda t: t if isinstance(t, int) else lab.get(t, start)
            for it in s.items:
                k = it[0]
                if k == 'lab': lab[it[1]] = pc; continue
                if k == 'even': d = b'\xff' * (pc & 1)
                elif k == 'raw': d = it[1]
                elif k == 'imm': v = val(it[3]); d = bytes([it[1], lo(v), hi(v), it[2]])
                elif k == 'j16': o = val(it[2]) - pc - 3; d = bytes([it[1], lo(o), hi(o)])
                else:
                    n = 2 if k == 'j8' else 3; o = val(it[-1]) - pc - n
                    assert not p or -128 <= o <= 127, (hex(pc), it, o)
                    d = bytes([it[1], *([it[2]] if k == 'bit' else []), lo(o)])
                out += d; pc += len(d)
        return out, lab

def program(p, div):
    layout(p); a = Asm(); z = 0; ds2 = p['ds2']
    (CAL, CAL_END), (DIR_ROM, DIR_LEN, DIR_MAX), (R68, R6A, R6C), CURVES = p['cal'], p['dir'], p['bases'], p['curves']
    # ---- после сброса: правки остаются, если зажигание не выключали и сумма сходится
    a.L('BOOT'); a.stb(z, SESS); a.stb(z, MODE); a.stb(z, OKN)
    if ds2: a.stb(z, PEND); a.stb(z, REQ)
    a.ldm(A, SIG); a.cmpi(A, SIGV); a.jne('BNO')
    a.ldbm(A, BOOTS); a.cmpbi(A, 3); a.jc('BEND'); a.incb(A); a.stb(A, BOOTS)   # 4 перезапуска подряд: карты из ПЗУ
    a.lcall('SUM'); a.b(0x8B, 1, lo(CRC), hi(CRC), B); a.jne('BNO')
    a.ldb(A, 2); a.stb(A, MODE); a.ljmp('BEND')      # 2 = включить с первого прохода главного цикла
    a.L('BNO'); a.st(z, SIG); a.stb(z, BOOTS)
    a.L('BEND'); a.wdt(); a.ljmp(p['entry'])
    # сумма защищённой области: базы + указатели + карты -> B
    a.L('SUM'); a.ldm(B, B68); a.b(0x67, 1, lo(B6C), hi(B6C), B); a.ld(A, DIR)
    a.L('S1'); a.b(0x66, A | 1, B); a.cmpi(A, SLOT_END); a.jnc('S1'); a.ret()
    # ---- замена 412C в главном цикле: базы карт одним словом, без промежуточных значений
    a.L('HDR'); a.ldbm(A, MODE); a.cmpbi(A, 0); a.je('HROM')
    a.ldm(B, SIG); a.cmpi(B, SIGV); a.je('HON'); a.stb(z, MODE)
    a.L('HROM'); a.ld(0x68, R68); a.ld(0x6A, R6A); a.ld(0x6C, R6C); a.ld(0x6E, DIR_ROM); a.ljmp(p['hdr'])
    a.L('HON'); a.cmpbi(A, 1); a.je('HOK'); a.ldb(A, 1); a.stb(A, MODE)
    a.L('HOK'); a.ldm(A, B68); a.ldr(0x68, A); a.ld(0x6A, R6A); a.ldm(A, B6C); a.ldr(0x6C, A); a.ld(0x6E, DIR)
    a.ldbm(A, BOOTS); a.cmpbi(A, 0); a.je('HRET')
    a.ldbm(A, OKN); a.incb(A); a.stb(A, OKN); a.jne('HRET'); a.stb(z, BOOTS)    # 256 проходов без сброса
    a.L('HRET'); a.ret()
    # ---- прерывание порта (PUSHF уже сделан): в сеансе свой приём и передача, иначе штатный код
    a.L('ISR'); a.cmpbm(z, SESS); a.jne('I0'); a.ljmp(p['isr'])
    a.L('I0'); a.ldbr(T, 0x11); a.push(A)
    a.jbc(T, 6, 'ITX'); a.ldbr(S, 0x07)
    a.cmpbm(z, TXN); a.jne('ITX')                                               # сами передаём: это эхо
    a.cmpbm(z, ECHO); a.je('IRX'); a.stb(z, ECHO); a.cmpbm(S, LAST); a.je('ITX')  # эхо последнего байта
    a.L('IRX'); a.jbs(T, 4, 'ITX')                                              # ошибка стоп-бита
    a.ldz(A, RXN); a.cmpbi(A, 40); a.jc('ITX')
    a.b(0xC7, A | 1, lo(RXB), hi(RXB), S); a.incb(A); a.stb(A, RXN); a.ldr(A, 0x0A); a.st(A, RXT)
    a.L('ITX'); a.jbc(T, 5, 'IEND'); a.ldbm(S, TXN); a.cmpbi(S, 0); a.je('IEND')
    a.decb(S); a.stb(S, TXN); a.je('ILAST')
    a.ldm(A, TXP); a.b(0xB2, A | 1, 0x07); a.st(A, TXP); a.ljmp('IEND')
    a.L('ILAST')
    if div < 0x11: a.jbs(T, 6, 'IEND')      # выше 10400 бод эхо последнего байта успевает прийти в этом же прерывании: ждать его уже не надо
    a.ldb(S, 1); a.stb(S, ECHO)
    a.L('IEND'); a.pop(A); a.b(0xF3); a.ret()
    # ---- опрос линии 5 бод: в сеансе не нужен
    a.L('BAUD5'); a.cmpbm(z, SESS)
    if ds2: a.je('B5S'); a.cmpbm(z, PEND); a.je('B5R'); a.L('B5S'); a.ljmp(p['baud5'])   # пока вход не подтверждён, KW71 ещё возможен
    else: a.jne('B5R'); a.ljmp(p['baud5'])
    a.L('B5R'); a.ret()
    if ds2:
        # ---- DS2 читает SP_STAT здесь (вместо 3B42..3B47). Наш A5 на другой скорости приходит как кадр с ошибкой чётности
        # или стопа: у исправного DS2 такого нет. Пустой байт (линия прижата, начало опроса 5 бод) не считается
        a.L('DSRX'); a.andb(0xA0, 0x0F); a.b(0x90, 0x11, 0xA0); a.jbc(0xA0, 6, 'DR'); a.jbs(0xC9, 5, 'DR')
        a.jbs(0xA0, 7, 'DE'); a.jbc(0xA0, 4, 'DR')
        a.L('DE'); a.cmpbi(0x07, 0); a.je('DR'); a.ldb(0xDC, 1); a.stb(0xDC, REQ)
        a.L('DR'); a.ret()
        # ---- разбор кадров DS2: в нашем сеансе не нужен
        a.L('DS2'); a.cmpbm(z, SESS); a.jne('DSX'); a.ljmp(p['ds2poll'])
        a.L('DSX'); a.ret()
        # открыть линию на нашей скорости на 300 мс: придёт верный кадр, сеанс останется, иначе порт вернётся к DS2
        a.L('OPEN'); a.stb(z, REQ); a.jbs(0xCA, 0, 'STK2'); a.di()
        for v in (div, 0x80): a.ldb(0x0E, v)
        a.ldb(0x11, 0x09)
        for m in (RXN, TXN, ECHO): a.stb(z, m)
        a.ldb(A, 1); a.stb(A, PEND); a.stb(A, SESS); a.ldbr(A, 0x11); a.ldbr(A, 0x07); a.orb(0x08, 0x40); a.ei()
        a.ldr(A, 0x7C); a.subi(A, 970); a.st(A, ACT); a.ret()
        a.L('STK2'); a.ljmp(p['poll'])
    # ---- фон вместо 20A9: вход по A5, если KW71 не идёт, и разбор команд
    a.L('POLL'); a.cmpbm(z, SESS); a.jne('WORK')
    if ds2: a.jbc(0xCA, 2, 'PK'); a.cmpbm(z, REQ); a.jne('OPEN'); a.ljmp('STK'); a.L('PK')
    a.jbs(0xCA, 0, 'STK'); a.jbs(0xC9, 0, 'STK'); a.jbc(0x09, 6, 'STK')
    a.ldbr(A, 0x07); a.cmpbi(A, 0xA5); a.jne('STK')
    a.ldbr(A, 0x11); a.b(0x90, A, 0xA0); a.jbs(A, 4, 'STK')
    a.andb(0xA0, 0xBF); a.andb(0x09, 0xBF)
    for m in (RXN, TXN, ECHO): a.stb(z, m)
    a.st(0x7C, ACT); a.ldb(A, 1); a.stb(A, SESS); a.orb(0x08, 0x40); a.ret()
    a.L('STK'); a.ljmp(p['poll'])
    a.L('LEAVE'); a.stb(z, SESS); a.lcall(p['port']); a.ljmp(p['reset5'])               # порт и опрос 5 бод как после пуска
    a.L('WORK')
    if ds2: a.cmpbm(z, PEND); a.je('W0'); a.jbc(0xCA, 0, 'W0'); a.stb(z, PEND); a.stb(z, SESS); a.ljmp('STK'); a.L('W0')   # начался KW71
    a.cmpbm(z, TXN); a.jne('WRET')
    a.ldm(A, ACT); a.ldr(B, 0x7C); a.subr(B, A); a.cmpi(B, 1000); a.jh('LEAVE')  # 10 с тишины: выйти, чтобы работал X431
    a.ldz(C, RXN); a.cmpbi(C, 0); a.je('WRET')
    a.ldbm(A, RXB); a.cmpbi(A, 0x3C); a.jne('FLUSH')
    a.cmpbi(C, 2); a.jnc('GAP')
    a.ldz(D, RXB + 1); a.cmpbi(D, 0); a.je('FLUSH'); a.cmpbi(D, 34); a.jh('FLUSH')
    a.ldr(E_, D); a.addi(E_, 4); a.cmpr(C, E_); a.jnc('GAP')
    # две контрольные: сумма и XOR по длине и данным
    a.ldbr(E_, D); a.ldbr(E_ + 1, D); a.ld(A, RXB + 2); a.ldbr(C, D)
    a.L('CK'); a.b(0xB2, A | 1, B); a.b(0x74, B, E_); a.b(0x94, B, E_ + 1); a.b(0xE0, C, 0xF4)
    a.b(0xB2, A | 1, B); a.b(0x98, B, E_); a.jne('FLUSH'); a.b(0xB2, A | 1, B); a.b(0x98, B, E_ + 1); a.je('CMD')
    a.L('FLUSH'); a.stb(z, RXN)
    a.L('WRET'); a.ret()
    a.L('GAP'); a.di(); a.ldr(A, 0x0A); a.ldm(B, RXT); a.ei(); a.subr(A, B); a.cmpi(A, 10000); a.jh('FLUSH'); a.ret()
    # D = длина данных; C, E_ свободны; F_ = адрес из кадра
    a.L('CMD'); a.st(0x7C, ACT); a.stb(z, RXN)
    if ds2: a.stb(z, PEND)
    a.ldbm(A, RXB + 2)
    a.ldbm(F_, RXB + 3); a.ldbm(F_ + 1, RXB + 4)
    for n, (code, name) in enumerate(((1, 'ID'), (2, 'READ'), (3, 'WRITE'), (4, 'COPY'), (5, 'PTR'), (6, 'TELE'), (7, 'SETM'))):
        a.cmpbi(A, code); a.jne(f'n{n}'); a.ljmp(name); a.L(f'n{n}')
    a.cmpbi(A, 8); a.jne('NAK'); a.ldr(A, 0x7C); a.subi(A, 1100); a.st(A, ACT)      # LEAVE: выйти, как только уйдёт ответ
    a.L('ACK'); a.clrb(B); a.ljmp('ST1')
    a.L('NAK'); a.ldb(B, 1)
    a.L('ST1'); a.stb(B, TXB + 3); a.ldb(D, 2); a.ljmp('SEND')
    # ID: отметка версии
    a.L('ID'); a.ld(A, 'VER'); a.ld(B, TXB + 3); a.ldb(D, len(VERSION) + 1); a.ljmp('CPS')
    # READ адрес, n: регистры 1A..FF и всё от 1000. Порты 0400..08FF и служебные регистры не читаются
    a.L('READ'); a.cmpbi(D, 4); a.jne('NAK'); a.ldz(C, RXB + 5); a.cmpbi(C, 0); a.je('NAK'); a.cmpbi(C, 32); a.jh('NAK')
    a.ldr(E_, F_); a.addr(E_, C); a.jc('RDX'); a.cmpi(F_, 0x1000); a.jc('RDOK')
    a.cmpi(F_, 0x1A); a.jnc('NAK2'); a.cmpi(E_, 0x100); a.jh('NAK2')
    a.L('RDOK'); a.ldr(A, F_); a.ld(B, TXB + 3); a.ldbr(D, C); a.incb(D)
    a.L('CPS'); a.ldbr(C, D); a.decb(C)
    a.L('CP1'); a.b(0xB2, A | 1, E_); a.b(0xC6, B | 1, E_); a.b(0xE0, C, 0xF7); a.ljmp('SEND')
    a.L('RDX'); a.cmpi(E_, 0); a.je('RDOK')
    a.L('NAK2'); a.ljmp('NAK')
    # WRITE адрес, байты: только в окно карт. Сумма правится сразу
    a.L('WRITE'); a.cmpbi(D, 4); a.jnc('NAK2'); a.lcall('ISON'); a.jne('NAK2')
    a.cmpi(F_, SLOT); a.jnc('NAK2'); a.subi(D, 3); a.ldr(E_, F_); a.addr(E_, D); a.cmpi(E_, SLOT_END); a.jh('NAK2')
    a.ld(A, RXB + 5); a.ldbr(C, D)
    a.L('W1'); a.b(0xB2, A | 1, B); a.b(0xC6, F_ | 1, B); a.b(0xE0, C, 0xF7); a.ljmp('RESUM')
    # COPY куда, откуда, сколько: из калибровок ПЗУ в окно
    a.L('COPY'); a.cmpbi(D, 7); a.jne('NAK2'); a.lcall('ISON'); a.jne('NAK2')
    a.ldbm(A, RXB + 5); a.ldbm(A + 1, RXB + 6); a.ldbm(C, RXB + 7); a.ldbm(C + 1, RXB + 8)
    a.cmpi(C, 0); a.je('NAK2'); a.cmpi(C, SLOT_END - SLOT); a.jh('NAK2')
    a.cmpi(F_, SLOT); a.jnc('NAK2'); a.ldr(E_, F_); a.addr(E_, C); a.cmpi(E_, SLOT_END); a.jh('NAK3')
    a.cmpi(A, CAL); a.jnc('NAK3'); a.ldr(B, A); a.addr(B, C); a.jc('NAK3'); a.cmpi(B, CAL_END); a.jh('NAK3')
    a.L('C1'); a.b(0xB2, A | 1, B); a.b(0xC6, F_ | 1, B); a.cmpr(F_, E_); a.jnc('C1'); a.ljmp('RESUM')
    # PTR номер, адрес: номер 0002..0102 = карта, 0200 = база констант, 0202 = база кривых
    a.L('PTR'); a.cmpbi(D, 5); a.jne('NAK3'); a.lcall('ISON'); a.jne('NAK3')
    a.ldbm(A, RXB + 5); a.ldbm(A + 1, RXB + 6); a.jbs(F_, 0, 'NAK3')
    a.cmpi(F_, 0x200); a.je('P68'); a.cmpi(F_, 0x202); a.je('P6C')
    a.cmpi(F_, 0); a.je('NAK3'); a.cmpi(F_, DIR_MAX); a.jh('NAK3')
    a.b(0x8B, F_ | 1, lo(DIR_ROM), hi(DIR_ROM), A); a.je('PSET'); a.lcall('INW'); a.jne('NAK3')
    a.L('PSET'); a.b(0xC3, F_ | 1, lo(DIR), hi(DIR), A); a.ljmp('RESUM')
    a.L('NAK3'); a.ljmp('NAK')
    a.L('P68'); a.cmpi(A, R68); a.je('P68S'); a.jbs(A, 0, 'NAK3'); a.lcall('INW'); a.jne('NAK3'); a.cmpi(A, SLOT_END - (R6A - R68)); a.jh('NAK3')
    a.L('P68S'); a.st(A, B68); a.ljmp('RESUM')
    a.L('P6C'); a.cmpi(A, R6C); a.je('P6CS'); a.jbs(A, 0, 'NAK3'); a.lcall('INW'); a.jne('NAK3'); a.cmpi(A, SLOT_END - CURVES); a.jh('NAK3')
    a.L('P6CS'); a.st(A, B6C)
    a.L('RESUM'); a.lcall('SUM'); a.st(B, CRC); a.ljmp('ACK')
    a.L('INW'); a.cmpi(A, SLOT); a.jnc('NOZ'); a.cmpi(A, SLOT_END); a.jc('NOZ'); a.cmpr(z, z); a.ret()   # Z = адрес в окне
    a.L('NOZ'); a.cmpbi(z, 1); a.ret()
    a.L('ISON'); a.ldm(E_, SIG); a.cmpi(E_, SIGV); a.ret()                                             # Z = рабочая копия создана
    # TELE
    a.L('TELE'); a.ld(A, 'TLIST'); a.ld(B, TXB + 3); a.ldb(C, len(TELE))
    a.L('T1'); a.b(0xA2, A | 1, E_); a.b(0xB2, E_, F_); a.b(0xC6, B | 1, F_); a.b(0xE0, C, 0xF4)
    a.ldb(D, len(TELE) + 1); a.ljmp('SEND')
    # SETM: 0 = карты ПЗУ, 1 = рабочая копия, 2 = создать копию заново (все правки стираются)
    a.L('SETM'); a.cmpbi(D, 2); a.jne('NAK5'); a.cmpbi(F_, 0); a.je('M0'); a.cmpbi(F_, 1); a.je('M1'); a.cmpbi(F_, 2); a.je('M2')
    a.L('NAK5'); a.ljmp('NAK'); a.L('M2')
    a.lcall('ROMB'); a.st(z, SIG); a.ld(A, DIR); a.ld(B, DIR_ROM)
    a.L('M21'); a.b(0xA2, B | 1, C); a.b(0xC2, A | 1, C); a.cmpi(A, DIR + DIR_LEN); a.jnc('M21')
    a.L('M22'); a.b(0xC2, A | 1, z); a.cmpi(A, SLOT_END); a.jnc('M22')
    a.ld(A, R68); a.st(A, B68); a.ld(A, R6C); a.st(A, B6C); a.lcall('SUM'); a.st(B, CRC); a.ld(A, SIGV); a.st(A, SIG)
    a.L('M1'); a.lcall('ISON'); a.jne('NAK4'); a.stb(z, BOOTS); a.ldb(A, 1); a.stb(A, MODE); a.ljmp('ACK')
    a.L('M0'); a.lcall('ROMB'); a.ljmp('ACK')
    a.L('NAK4'); a.ljmp('NAK')
    a.L('ROMB'); a.stb(z, MODE); a.ld(0x68, R68); a.ld(0x6C, R6C); a.ld(0x6E, DIR_ROM); a.ret()
    # отправка: в TXB+3.. лежат данные, D = длина вместе с кодом команды
    a.L('SEND'); a.ldb(A, 0xC3); a.stb(A, TXB); a.stb(D, TXB + 1); a.ldbm(A, RXB + 2); a.orb(A, 0x80); a.stb(A, TXB + 2)
    a.ldbr(E_, D); a.ldbr(E_ + 1, D); a.ld(A, TXB + 2); a.ldbr(C, D)
    a.L('X1'); a.b(0xB2, A | 1, B); a.b(0x74, B, E_); a.b(0x94, B, E_ + 1); a.b(0xE0, C, 0xF4)
    a.b(0xC6, A | 1, E_); a.b(0xC6, A | 1, E_ + 1)
    a.ldbm(B, TXB + 1); a.b(0x75, 4, B); a.di(); a.stb(B, TXN); a.stb(z, ECHO); a.ld(A, TXB + 1); a.st(A, TXP)
    a.b(0xB0, E_ + 1, S); a.stb(S, LAST); a.ldb(0x07, 0xC3); a.ei(); a.ret()
    a.L('VER'); a.b(*VERSION); a.L('VEND')
    a.even(); a.L('TLIST')                                                     # слова читаются только с чётного адреса
    for t in TELE: a.b(lo(t), hi(t))
    return a

def patch(base, div, p):
    d = bytearray(base); start, limit = p['free']; code, lab = program(p, div).build(start)
    assert start + len(code) <= limit and set(d[start:start + len(code)]) == {255}, 'место занято'
    d[start:start + len(code)] = code
    w = lambda at: d[at] | d[at + 1] << 8
    for at, op, old, new in p['hooks']:                # меняем адрес перехода и проверяем, что там был ожидаемый
        assert d[at] == op and (at + 3 + w(at + 1)) & 0xFFFF == old, hex(at)
        o = lab[new] - at - 3; d[at + 1:at + 3] = bytes([lo(o), hi(o)])
    if p['ds2']:
        assert d[0x3B42:0x3B48] == bytes.fromhex('711fa09011a0'); o = lab['DSRX'] - 0x3B45; d[0x3B42:0x3B48] = bytes([0xEF, lo(o), hi(o), 0xFD, 0xFD, 0xFD])
    i = p['idle']; assert d[i:i + 3] == bytes([0, 0x80, 0x1B]); d[i:i + 3] = bytes([div, 0x80, 0x09])   # порт в покое: наша скорость, 8N1
    for a, b, at in p['sums']: d[at:at + 2] = (sum(d[a:b]) & 0xFFFF).to_bytes(2, p['order'])
    return d, len(code), lab

def check(base):
    if len(base) != 65536: sys.exit('Нужен образ 64 КБ')
    for p in (P2401, P2903):
        a, b = p['code']
        if hashlib.sha256(base[a:b]).hexdigest() == p['sha']: break
    else: sys.exit('Код отличается от проверенных 011/158 2401 и 2903, сборка остановлена')
    for a, b, at in p['sums']:
        if sum(base[a:b]) & 0xFFFF != int.from_bytes(base[at:at + 2], p['order']): sys.exit('Не сходится сумма кода')
    h, v = p['header'][0], bytes.fromhex(p['header'][1])
    if base[h:h + len(v)] != v: sys.exit('Другая раскладка калибровок')
    return p

def main():
    base = Path(sys.argv[1]).read_bytes(); out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
    name = sys.argv[3] if len(sys.argv) > 3 else '404'
    p = check(base); print('программа', p['name'])
    for baud, div in ((18750, 0x09), (31250, 0x05)):
        d, n, lab = patch(base, div, p); a, b = p['cal']; assert d[a:b] == base[a:b]
        f = out / f'{name}_ZERO_CAL_{'R1'}_{baud}.bin'; f.write_bytes(d)
        print(f.name, hashlib.sha256(d).hexdigest(), 'код', n, 'байт, изменено', sum(x != y for x, y in zip(d, base)))
if __name__ == '__main__': main()
