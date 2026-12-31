#!/usr/bin/env python3
"""Сборка BOOTWIN_ZERO_CAL_R3 из 7951_B25_DUAL_KLINE_BOOTWIN_ZERO_CAL.bin.
Запуск: python3 build_zero_cal_r3.py <исходный Zero Cal .bin> <папка результата>
Адреса CPU = смещение в файле + 0x8000. Калибровки EA00..F99B не меняются."""
import hashlib, sys
from pathlib import Path
SRC = 'f0ddb26d396827a4e8e8911abcc824057a2149f74b69284499ce6bb1d63f88fb'
lo = lambda w: w & 255
hi = lambda w: w >> 8 & 255
class Asm:
    """Двухпроходный ассемблер на нужные здесь команды 80C196."""
    def __init__(s, ext): s.ext, s.items = dict(ext), []
    def org(s, a, end): s.items.append(('org', a, end)); return s
    def L(s, n): s.items.append(('lab', n)); return s
    def b(s, *x): s.items.append(('raw', bytes(x))); return s
    def j8(s, op, t): s.items.append(('j8', op, t)); return s
    def j16(s, op, t): s.items.append(('j16', op, t)); return s
    # команды
    def ldb_i(s, r, v): return s.b(0xB1, v, r)
    def ldb_r(s, d, r): return s.b(0xB0, r, d)
    def ldb_m(s, r, a): return s.b(0xB3, 1, lo(a), hi(a), r)
    def stb(s, r, a): return s.b(0xC7, 1, lo(a), hi(a), r)
    def st(s, r, a): return s.b(0xC3, 1, lo(a), hi(a), r)
    def ld_i(s, r, v): return s.b(0xA1, lo(v), hi(v), r)
    def cmpb_i(s, r, v): return s.b(0x99, v, r)
    def cmpb_r(s, r, q): return s.b(0x98, q, r)
    def cmpb_m(s, r, a): return s.b(0x9B, 1, lo(a), hi(a), r)
    def incb(s, r): return s.b(0x17, r)
    def decb(s, r): return s.b(0x15, r)
    def clrb(s, r): return s.b(0x11, r)
    def xorb(s, d, r): return s.b(0x94, r, d)
    def je(s, t): return s.j8(0xDF, t)
    def jne(s, t): return s.j8(0xD7, t)
    def jh(s, t): return s.j8(0xD9, t)
    def sjmp(s, t): s.items.append(('sj', t)); return s
    def ljmp(s, t): return s.j16(0xE7, t)
    def lcall(s, t): return s.j16(0xEF, t)
    def build(s):
        lab, out, use = dict(s.ext), {}, []
        for p in (0, 1):
            pc = end = start = None
            def close():
                if start is not None:
                    assert pc <= end, f'блок {start:04X} длиннее на {pc-end}'
                    if p: use.append((start, pc - start, end - start))
            for it in s.items:
                k = it[0]
                if k == 'org': close(); start = pc = it[1]; end = it[2]; continue
                if k == 'lab': lab[it[1]] = pc; continue
                n = {'raw': len(it[1]) if k == 'raw' else 0, 'j8': 2, 'j16': 3, 'sj': 2}[k]
                if p:
                    if k == 'raw': d = it[1]
                    else:
                        t = it[-1]; t = lab[t] if isinstance(t, str) else t
                        o = t - (pc + n)
                        if k == 'sj': assert -1024 <= o <= 1023; d = bytes([0x20 | o >> 8 & 7, o & 255])
                        elif k == 'j8': assert -128 <= o <= 127, (hex(pc), it, o); d = bytes([it[1], o & 255])
                        else: d = bytes([it[1], o & 255, o >> 8 & 255])
                    for i, v in enumerate(d): out[pc + i] = v
                pc += n
            close()
        s.lab = lab
        return out, use
R1A, R1C, R1D, R1E, R1F, R20 = 0x1A, 0x1C, 0x1D, 0x1E, 0x1F, 0x20
Z = 0
STATE, SUM, PSTATE, CMD, REPLY, NFR, LAST, IDLE, PXOR = 0x4804, 0x4805, 0x4806, 0x4807, 0x480D, 0x4813, 0x4816, 0x4817, 0x4812
def patch(base, baud):
    a = Asm({'NEXT': 0xFD28, 'EXIT': 0xFDA9, 'POPS': 0xFDAD, 'SENDAA': 0xFD73, 'SEND': 0xFD9E})
    # 1. настройки порта, которые читает масочная 22AB, и ранняя настройка -> обнуление ячеек
    a.org(0x8094, 0x8097).b(baud, 0x80, 0x09)
    a.org(0xE9CF, 0xE9E8).ldb_i(R1C, 2).stb(R1C, 0x4814).b(0x71, 0xBF, 0x08).stb(Z, NFR)
    # вход по A5 в любой момент, пока не идёт KW71 (C7.0) и порт не занят прерываниями (INT_MASK.6)
    a.org(0xFFA7, 0xFFBA).L('POLL').b(0x38, 0xC7, 6).b(0x3E, 0x08, 3).ljmp(0x80C0).ljmp('POPS')
    a.org(0xFFE0, 0xFFE3).ljmp('POLL')
    a.org(0x80C6, 0x80C9).ljmp('POPS')
    a.org(0xFE4D, 0xFE55).jne('nA5').ljmp(0xFA49).L('nA5').ljmp('KEEP')
    a.org(0xFDB6, 0xFDC5).L('MARK').ldb_r(R1F, 0x21).st(R1E, LAST).sjmp('EXIT').L('KEEP').b(0x91, 0x40, 0xA2).sjmp('POPS')
    # мотор стоит: тот же обмен из цикла ожидания 89DB
    a.org(0x8A05, 0x8A08).lcall('STOP')
    a.org(0xE9F1, 0xE9FE).L('STOP').lcall(0x2EF3).lcall(0xFE89).b(0xF0)
    a.org(0xFDB3, 0xFDB6).ljmp('BACK')
    a.org(0x8052, 0x805C).L('BACK').b(0x89, 0xFE, 0x00, 0x18).jne('ret').ljmp(0xBD31).L('ret').b(0xF0)
    # раз в 10 мс задача 8E05 возвращала указатели карт на ПЗУ до следующего прохода; их и так ставит FE89
    a.org(0x8E05, 0x8E08).b(0xFD, 0xFD, 0xFD)
    # 2. вход в онлайн: счётчик кадров = 0
    a.org(0xFA51, 0xFA56).stb(Z, NFR)
    # 3. приём
    a.org(0xFA94, 0xFA97).ljmp('TICK')                 # байта нет -> счёт тишины
    a.org(0xFA9A, 0xFB04).b(0xA0, 0x0A, R20).stb(0x21, IDLE)
    a.cmpb_m(Z, STATE).jne('drop')                      # ЭБУ сам передаёт: это эхо
    a.ldb_m(R1C, PSTATE).cmpb_i(R1C, 1).je('b1').jh(0xFB04)
    a.cmpb_m(R1E, LAST).stb(Z, LAST).je('drop')         # эхо последнего байта
    for c in b'WCBR': a.cmpb_i(R1E, c).je('cmd') if c != ord('R') else a.cmpb_i(R1E, c).jne('drop')
    a.L('cmd').stb(R1E, CMD).stb(R1E, PXOR).incb(R1C).stb(R1C, PSTATE).L('drop').ljmp('NEXT')
    a.L('b1').stb(R1E, 0x4808).ldb_m(R20, PXOR).xorb(R20, R1E).stb(R20, PXOR).incb(R1C).stb(R1C, PSTATE).sjmp('drop')
    a.L('pad')
    # 4. ответ на R начинается сразу, не дожидаясь признака передачи
    a.org(0xFBE6, 0xFBE9).ljmp(0xFF14)
    # 5. место команд C3..C5: запрос телеметрии, начало кадра, тайм-аут, выключение
    a.org(0xFCCE, 0xFD28).cmpb_i(R20, 3).jne('out').stb(0x21, NFR)
    a.L('START').stb(Z, STATE).ldb_m(R1C, NFR).cmpb_r(R1C, Z).je('out').decb(R1C).stb(R1C, NFR).ljmp('SENDAA')
    a.L('out').ljmp('EXIT')
    a.L('TICK').b(0xA0, 0x0A, R20).b(0x7B, 1, lo(IDLE), hi(IDLE), 0x21).cmpb_i(0x21, 200).j8(0xD3, 't1')
    for m in (STATE, PSTATE, REPLY, LAST): a.stb(Z, m)
    a.L('t1').ljmp('NEXT')
    a.L('OFF').ld_i(0x68, 0xEA00).ld_i(0x6A, 0xEAFE).ljmp(0x3B42)
    # 6. передача: состояние 1A = последний байт ещё уходит
    a.org(0xFD3B, 0xFD45).ldb_m(R1C, STATE).ljmp('GATE').b(0xFD, 0xFD)
    a.org(0x8042, 0x8052).L('GATE').cmpb_i(R1C, 0x1A).je('go').cmpb_r(R1C, Z).je('go').ljmp(0xFD45).L('go').ljmp('START')
    a.org(0xFD92, 0xFD9E).ldb_m(R1E, SUM).incb(R1C).stb(R1C, STATE)
    a.org(0xFD9E, 0xFDA9).ldb_r(7, R1E).b(0xA0, 0x0A, R20).ljmp('MARK')
    a.org(0xFF92, 0xFF9D).stb(Z, REPLY).ldb_i(R1C, 0x19).ljmp(0xFD92)
    # 7. выключение зажигания: на время теста ОЗУ вернуть указатели на ПЗУ
    a.org(0xB46F, 0xB472).lcall('OFF')
    # 8. масочное ПЗУ берёт указатели карт из FDD6: вернуть там сток (карты в ПЗУ).
    #    На копию в ОЗУ их переводит главный цикл, и только если проверка ОЗУ прошла (4801 = 1).
    a.org(0xFDD6, 0xFDDE).b(0xEA, 0x00, 0xEA, 0xFE, 0xEB, 0xFA, 0xF8, 0xCE)
    a.org(0xFA3E, 0xFA43).stb(Z, 0x4800)               # проверка не прошла: повторить её при следующем пуске
    # 9. кадр AA 55: байт 23 = 465B (команда клапану ХХ), байт 24 = 4640 (АЦП лямбда-зонда, старшие 8 бит из 10).
    #    Раньше там были служебные 46C6 и 480C (счётчик записей); их ячейки не тронуты.
    a.org(0xFF10, 0xFF14).b(0x5B, 0x46, 0x40, 0x46)
    # 10. отметка версии, её читает программа для ПК командой R
    a.org(0xFF9D, 0xFFA4).b(*b'ZCAL-R3')
    out, use = a.build()
    d = bytearray(base)
    for s, n, cap in use:                              # остаток переписанных блоков = NOP
        for i in range(s + n, s + cap): d[i - 0x8000] = 0xFD
    for k, v in out.items(): d[k - 0x8000] = v
    return d, use, a.lab
def checksums(d):
    s = sum(d[0x6A00:0x799C]) & 0xFFFF; d[0x799C:0x799E] = bytes([s >> 8, s & 255])
    s = sum(d[:0x6A00]) & 0xFFFF; d[0x7FFC:0x7FFE] = bytes([s & 255, s >> 8])
def main():
    base = Path(sys.argv[1]).read_bytes(); out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
    if hashlib.sha256(base).hexdigest() != SRC: sys.exit('Это не та исходная Zero Cal 14400')
    for name, b in (('2400', 0x4D), ('14400', 0x0C)):
        d, use, lab = patch(base, b); checksums(d)
        assert d[0x6A00:0x799C] == base[0x6A00:0x799C] and set(d[0x7DC6:0x7DD6]) == {255} and len(d) == 32768
        f = out / f'7951_ZERO_CAL_R3_{name}.bin'; f.write_bytes(d)
        print(f.name, hashlib.sha256(d).hexdigest(), 'изменено байт', sum(x != y for x, y in zip(d, base)))
    for s, n, cap in use: print(f'  {s:04X} занято {n} из {cap}')
if __name__ == '__main__': main()
