#!/usr/bin/env python3
"""Сборка Zero Cal для блоков 0 261 200 413 и 0 261 203 506 (M3.3.1) из 64-КБ образа, четыре скорости порта.
Три кода: 1/163 0701 (M50TU), 1/163 0800 (поздние M50TU и S50B30 США), 4/607 0200 (M3, 506). Код определяется сам.
Запуск: python3 build_zero_cal_413.py <образ 64 КБ> <папка результата> [приставка имени]
Адрес CPU = смещение в файле. Калибровки не меняются."""
import hashlib, sys
from pathlib import Path

# Код 2000..CFFF у всех прошивок одной версии одинаковый: по нему и опознаём.
# Программа во всех версиях почти одна и та же, сдвинуты адреса кода, калибровок и нескольких ячеек ОЗУ.
# Второй хеш у 0701: в пустом месте CC00 записан текст. Второй хеш у 0200: другое начальное значение ячейки 186F (4AE3) и поправка суммы в CA00.
PROFILES = {
    'M50': dict(ident=b'1/163 0701', CODE_SHA=('dd8fa466e4a519cd8c9b47550b8c0aaa6c8613b7eeee38a8861ae2c1f86ae8fb',
                          '79978ff6d152baa5ce049d2ca01eced70d8b9baa185cd3d8cdb64ea4bd21a1b1'), VERSION=b'ZCAL413-R1',
                CAL_END=0xE7B2, R6A=0xD106, R6C=0xD28E, DIR_ROM=0xE67E, DIR_LEN=0x134, MAP_LAST=0x12A,
                DIR=0x1940, SLOT=0x1A74, START=0xB940, RESET=0x476B, HDR_AT=0x5072,
                BAUD_AT=(0x4EA7, 0x817A, 0x96D5), POLL_AT=(0x4EAA, 0x817D, 0x96D8)),
    # здесь сток пишет в 1940, поэтому таблица указателей начинается с 1942
    'M3': dict(ident=b'4/607 0200', CODE_SHA=('e445ee23d6a8cfa492307b78928a82677932bdea002cb1be2bcf91d8f8b52127',
                         'ab50b8f985b32007f910381ea2471effd0a164a9dc217ee6d78bb3c039095346'), VERSION=b'ZCAL413-M1',
               CAL_END=0xE7C0, R6A=0xD104, R6C=0xD28C, DIR_ROM=0xE68A, DIR_LEN=0x136, MAP_LAST=0x12C,
               DIR=0x1942, SLOT=0x1A78, START=0xB950, RESET=0x4769, HDR_AT=0x5070,
               BAUD_AT=(0x4EA5, 0x8191, 0x96E9), POLL_AT=(0x4EA8, 0x8194, 0x96EC)),
    # сток занимает ОЗУ до 1903 и ячейку 197C (противоугонный код), поэтому служебные ячейки с 1904, указатели с 197E
    'M50L': dict(ident=b'1/163 0800', CODE_SHA=('15cdf9e86bebc37c7ac4f2dc791e53f02bd2fc036c83aad8594ca7e33b31b639',), VERSION=b'ZCAL413-S1',
                 CAL_END=0xE7C4, R6A=0xD108, R6C=0xD290, DIR_ROM=0xE68E, DIR_LEN=0x136, MAP_LAST=0x12C,
                 DIR=0x197E, SLOT=0x1AB4, START=0xC0A0, RESET=0x4788, HDR_AT=0x51F5, WORK=0x1904, LAYOUT_AT=0xFE04,
                 BAUD_AT=(0x501C, 0x8319, 0x9CDB), POLL_AT=(0x501F, 0x831C, 0x9CDE)),
}
CAL = R68 = 0xD002
SLOT_END = 0x1FFC
SIGV = 0x5A43
def use(name):
    """Включить адреса одной версии кода."""
    p = dict(WORK=0x18C8, LAYOUT_AT=0xFE14); p.update(PROFILES[name]); g = globals(); g.update(p)
    # служебные ячейки, приёмник и передатчик идут подряд от WORK
    names = 'SIG CRC B68 B6C MODE SESS RXN TXN TXP ECHO LAST RXT ACT BOOTS OKN RXB TXB'.split()
    for n, o in zip(names, (0, 2, 4, 6, 8, 9, 10, 11, 12, 14, 15, 16, 18, 20, 21, 0x18, 0x48)): g[n] = p['WORK'] + o
    # телеметрия: байты ОЗУ в порядке передачи (имена и множители в программе для ПК)
    g['TELE'] = [0x14CC, 0x14CD, 0xD5, 0x8A, 0x8B, 0xCC, 0xD7, 0xD3, 0xD8, 0xAE, 0x129A, 0x188C, 0x1289, 0x128B, 0x1568, 0x1569,
                 0x1886, 0x1573, 0x12BE, 0x187A, 0x7C, 0x7D, MODE, BOOTS]
use('M50')
lo, hi = lambda w: w & 255, lambda w: w >> 8 & 255
A, B, C, D, E_, F_ = 0x1C, 0x1E, 0x20, 0x22, 0x24, 0x26            # рабочие слова фоновой части (их же портит штатный 20A9)
S, T = 0x98, 0x99                                                  # регистры, которых нет в стоковом коде

class Asm:
    """Двухпроходный ассемблер на нужные здесь команды 80C196KB."""
    def __init__(s): s.items = []
    def L(s, n): s.items.append(('lab', n))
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
                if k == 'raw': d = it[1]
                elif k == 'imm': v = val(it[3]); d = bytes([it[1], lo(v), hi(v), it[2]])
                elif k == 'j16': o = val(it[2]) - pc - 3; d = bytes([it[1], lo(o), hi(o)])
                else:
                    n = 2 if k == 'j8' else 3; o = val(it[-1]) - pc - n
                    assert not p or -128 <= o <= 127, (hex(pc), it, o)
                    d = bytes([it[1], *([it[2]] if k == 'bit' else []), lo(o)])
                out += d; pc += len(d)
        return out, lab

def program(div):
    a = Asm(); z = 0
    # ---- после сброса: правки остаются, если зажигание не выключали и сумма сходится
    a.L('BOOT'); a.stb(z, SESS); a.stb(z, MODE); a.stb(z, OKN)
    a.ldm(A, SIG); a.cmpi(A, SIGV); a.jne('BNO')
    a.ldbm(A, BOOTS); a.cmpbi(A, 3); a.jc('BEND'); a.incb(A); a.stb(A, BOOTS)   # 4 перезапуска подряд: карты из ПЗУ
    a.lcall('SUM'); a.b(0x8B, 1, lo(CRC), hi(CRC), B); a.jne('BNO')
    a.ldb(A, 2); a.stb(A, MODE); a.ljmp('BEND')      # 2 = включить с первого прохода главного цикла
    a.L('BNO'); a.st(z, SIG); a.stb(z, BOOTS)
    a.L('BEND'); a.wdt(); a.ljmp(RESET)
    # сумма защищённой области: базы + указатели + карты -> B
    a.L('SUM'); a.ldm(B, B68); a.b(0x67, 1, lo(B6C), hi(B6C), B); a.ld(A, DIR)
    a.L('S1'); a.b(0x66, A | 1, B); a.cmpi(A, SLOT_END); a.jnc('S1'); a.ret()
    # ---- замена 412C в главном цикле: базы карт одним словом, без промежуточных значений
    a.L('HDR'); a.ldbm(A, MODE); a.cmpbi(A, 0); a.je('HROM')
    a.ldm(B, SIG); a.cmpi(B, SIGV); a.je('HON'); a.stb(z, MODE)
    a.L('HROM'); a.ld(0x68, R68); a.ld(0x6A, R6A); a.ld(0x6C, R6C); a.ld(0x6E, DIR_ROM); a.ljmp(0x20B5)
    a.L('HON'); a.cmpbi(A, 1); a.je('HOK'); a.ldb(A, 1); a.stb(A, MODE)
    a.L('HOK'); a.ldm(A, B68); a.ldr(0x68, A); a.ld(0x6A, R6A); a.ldm(A, B6C); a.ldr(0x6C, A); a.ld(0x6E, DIR)
    a.ldbm(A, BOOTS); a.cmpbi(A, 0); a.je('HRET')
    a.ldbm(A, OKN); a.incb(A); a.stb(A, OKN); a.jne('HRET'); a.stb(z, BOOTS)    # 256 проходов без сброса
    a.L('HRET'); a.ret()
    # ---- прерывание порта (PUSHF уже сделан): в сеансе свой приём и передача, иначе штатный код
    a.L('ISR'); a.cmpbm(z, SESS); a.jne('I0'); a.ljmp(0x20AF)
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
    # ---- опрос линии 5 бод (20A0): в сеансе не нужен
    a.L('BAUD5'); a.cmpbm(z, SESS); a.jne('B5R'); a.ljmp(0x20A0)
    a.L('B5R'); a.ret()
    # ---- фон вместо 20A9: вход по A5, если KW71 не идёт, и разбор команд
    a.L('POLL'); a.cmpbm(z, SESS); a.jne('WORK')
    a.jbs(0xCA, 0, 'STK'); a.jbs(0xC9, 0, 'STK'); a.jbc(0x09, 6, 'STK')
    a.ldbr(A, 0x07); a.cmpbi(A, 0xA5); a.jne('STK')
    a.ldbr(A, 0x11); a.b(0x90, A, 0xA0); a.jbs(A, 4, 'STK')
    a.andb(0xA0, 0xBF); a.andb(0x09, 0xBF)
    for m in (RXN, TXN, ECHO): a.stb(z, m)
    a.st(0x7C, ACT); a.ldb(A, 1); a.stb(A, SESS); a.orb(0x08, 0x40); a.ret()
    a.L('STK'); a.ljmp(0x20A9)
    a.L('LEAVE'); a.stb(z, SESS); a.lcall(0x20AC); a.ljmp(0x20A3)               # порт и опрос 5 бод как после пуска
    a.L('WORK'); a.cmpbm(z, TXN); a.jne('WRET')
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
    a.L('CMD'); a.st(0x7C, ACT); a.stb(z, RXN); a.ldbm(A, RXB + 2)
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
    # PTR номер, адрес: номер 0002..MAP_LAST = карта, 0200 = база констант, 0202 = база кривых
    a.L('PTR'); a.cmpbi(D, 5); a.jne('NAK3'); a.lcall('ISON'); a.jne('NAK3')
    a.ldbm(A, RXB + 5); a.ldbm(A + 1, RXB + 6); a.jbs(F_, 0, 'NAK3')
    a.cmpi(F_, 0x200); a.je('P68'); a.cmpi(F_, 0x202); a.je('P6C')
    a.cmpi(F_, 0); a.je('NAK3'); a.cmpi(F_, MAP_LAST); a.jh('NAK3')
    a.b(0x8B, F_ | 1, lo(DIR_ROM), hi(DIR_ROM), A); a.je('PSET'); a.lcall('INW'); a.jne('NAK3')
    a.L('PSET'); a.b(0xC3, F_ | 1, lo(DIR), hi(DIR), A); a.ljmp('RESUM')
    a.L('NAK3'); a.ljmp('NAK')
    a.L('P68'); a.cmpi(A, R68); a.je('P68S'); a.jbs(A, 0, 'NAK3'); a.lcall('INW'); a.jne('NAK3'); a.cmpi(A, SLOT_END - (R6A - R68)); a.jh('NAK3')
    a.L('P68S'); a.st(A, B68); a.ljmp('RESUM')
    a.L('P6C'); a.cmpi(A, R6C); a.je('P6CS'); a.jbs(A, 0, 'NAK3'); a.lcall('INW'); a.jne('NAK3'); a.cmpi(A, SLOT_END - 778); a.jh('NAK3')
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
    a.L('TLIST')
    for t in TELE: a.b(lo(t), hi(t))
    return a

LIMIT = 0xD000
def patch(base, baud):
    d = bytearray(base); code, lab = program(baud).build(START)
    assert START + len(code) <= LIMIT and set(d[START:START + len(code)]) == {255}, 'место занято'
    d[START:START + len(code)] = code
    w = lambda at: d[at] | d[at + 1] << 8
    def far(at, op, old, new):                         # меняем адрес перехода и проверяем, что там был ожидаемый
        assert d[at] == op and (at + 3 + w(at + 1)) & 0xFFFF == old, hex(at)
        o = lab[new] - at - 3; d[at + 1:at + 3] = bytes([lo(o), hi(o)])
    far(0x4120, 0xE7, RESET, 'BOOT')                   # после сброса
    far(HDR_AT, 0xEF, 0x412C, 'HDR')                   # базы карт в главном цикле
    far(0x4191, 0xE7, 0x20AF, 'ISR')                   # прерывание порта
    for at in BAUD_AT: far(at, 0xEF, 0x20A0, 'BAUD5')
    for at in POLL_AT: far(at, 0xEF, 0x20A9, 'POLL')
    far(0x415A, 0xE7, 0x20A0, 'BAUD5'); far(0x415D, 0xE7, 0x20A9, 'POLL')
    assert d[0x409C:0x409F] == bytes([0, 0x80, 0x1B]); d[0x409C:0x409F] = bytes([baud, 0x80, 0x09])   # порт в покое: наша скорость, 8N1
    s = sum(d[0x4000:0xD002]) & 0xFFFF; d[0xFFFC:0xFFFE] = bytes([lo(s), hi(s)])
    return d, len(code), lab

def check(base):
    """Опознаёт код и включает его адреса. Чужой или повреждённый образ не собирается."""
    if len(base) != 65536: sys.exit('Нужен образ 64 КБ')
    w = lambda at: base[at] | base[at + 1] << 8
    name = next((n for n, p in PROFILES.items() if p['ident'] in base[0xFFBE:0xFFCE]), None)
    if not name: sys.exit('Нужен код 1/163 0701, 1/163 0800 или 4/607 0200')
    use(name)
    if hashlib.sha256(base[0x2000:0xD000]).hexdigest() not in CODE_SHA: sys.exit('Код отличается от проверенного, сборка остановлена')
    if sum(base[0x4000:0xD002]) & 0xFFFF != w(0xFFFC) or sum(base[0x2080:0x4000]) & 0xFFFF != w(0xFFFA): sys.exit('Не сходится сумма кода')
    if [w(LAYOUT_AT + 2 * i) for i in range(5)] != [b << 8 & 0xFF00 | b >> 8 for b in (R68, R6A, R6C, DIR_ROM, CAL_END)]: sys.exit('Другая раскладка калибровок или калибровок в файле нет')
    if sum(base[CAL:CAL_END - 2]) & 0xFFFF != base[CAL_END - 2] << 8 | base[CAL_END - 1]: print('Внимание: не сходится сумма калибровок')
    return name

def main():
    base = Path(sys.argv[1]).read_bytes(); out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
    name = sys.argv[3] if len(sys.argv) > 3 else '413'
    check(base)
    for baud, div in ((2400, 0x4D), (10400, 0x11), (18750, 0x09), (31250, 0x05)):
        d, n, lab = patch(base, div); assert d[CAL:CAL_END] == base[CAL:CAL_END]
        f = out / f'{name}_ZERO_CAL_{VERSION[-2:].decode()}_{baud}.bin'; f.write_bytes(d)
        print(f.name, hashlib.sha256(d).hexdigest(), 'код', n, 'байт, изменено', sum(x != y for x, y in zip(d, base)))
if __name__ == '__main__': main()
