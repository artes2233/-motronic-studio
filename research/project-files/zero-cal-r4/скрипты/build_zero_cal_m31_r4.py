#!/usr/bin/env python3
"""Сборка Zero Cal R4 для Bosch M3.1/M1.3 на масочном ПЗУ 405: блоки 0 261 200 400, 403 (и 405).
Запуск: python3 build_zero_cal_m31_r4.py <образ .bin 32 или 64 КБ> <папка результата> [приставка имени]
Код патча лежит рядом в zero_cal_m31_r4.asm и одинаков для всех версий. Для каждой версии заводского кода
здесь заданы точки встраивания, адреса карт и места под блоки патча. Перед правкой каждая точка сверяется
с ожидаемыми байтами. Калибровки не меняются. Адрес CPU = смещение в файле + 8000."""
import hashlib, re, sys
from pathlib import Path

MASK = {'M_SERIAL': 0x2EC2, 'M_KW1': 0x2F9A, 'M_KW2': 0x219A, 'M_HDR': 0x2EF3, 'M_RAMTEST': 0x3B42}  # масочное ПЗУ 2000..3FFF
MASK_SUM = 0x5089                     # сумма масочного ПЗУ 405; её же хранит каждый поддерживаемый образ по FFFA
ROM68, ROM6A = 0xEA00, 0xEAFE
SHIFT = 0x9A00                        # адрес карты в ПЗУ минус SHIFT = её адрес в ОЗУ
BAUDS = (('2400', 0x4D), ('14400', 0x0C), ('31250', 5))   # 12 МГц / 64 / (n + 1)
# Весь код лежит в F9A0..FDC5. Соседнее место FDC6..FEB9 только кажется пустым: заводской код читает там таблицы
# кодировки до первого FF (FE5B..FE87 и FE88..FEB9), поэтому занимать его нельзя. R3 занимала.
PLACE = {'CORE': (0xF9A0, 0xFDC6)}
# code   sha256 заводского кода 8000..E9FF
# boot   сброс сторожевого таймера при запуске; stop, page: вызовы 2EF3 (стоящий мотор и главный цикл)
# diag   три места вызова KW71; off  тест ОЗУ при выключении; loop  начало подпрограммы главного цикла; maf  удвоение кода ДМРВ
# dir    таблица указателей карт, nptr слов в ней; rom6c база кривых; end конец калибровок (там же их сумма, за 2 байта)
VERSIONS = {
    'SW950': dict(title='код 1267357950/951 (403 и 405)', mark=b'ZCAL-R4', code='a382495e', boot=0x86EB, stop=0x8A05, page=0x8E05, diag=(0x8CE8, 0x8D2A, 0xC07F),
                  off=0xB46F, loop=0xBD2B, maf=0xDAC1, dir=0xF8CE, nptr=100, rom6c=0xEBFA, end=0xF99E),
    'SW547': dict(title='код 1267356547/548 (403 и 405)', mark=b'Z403-R4', code='b9961be9', boot=0x86E7, stop=0x8A01, page=0x8DFE, diag=(0x8CE4, 0x8D26, 0xBFC8),
                  off=0xB3B8, loop=0xBC74, maf=0xDA0A, dir=0xF8B6, nptr=98, rom6c=0xEBFA, end=0xF982),
    'SW282': dict(title='код 1267356282 (403)', mark=b'Z403-R4', code='44677b75', boot=0x86E7, stop=0x8A01, page=0x8DFE, diag=(0x8CE4, 0x8D26, 0xBFC8),
                  off=0xB3B8, loop=0xBC74, maf=0xDA0A, dir=0xF8B6, nptr=98, rom6c=0xEBFA, end=0xF982),
    'SW300': dict(title='код 1267356300 (400)', mark=b'Z400-R4', code='a842738c', boot=0x8703, stop=0x8A10, page=0x8E0D, diag=(0x8CF3, 0x8D35, 0xBF0B),
                  off=0xB2FB, loop=0xBBB7, maf=0xD942, dir=0xF8B2, nptr=98, rom6c=0xEBF6, end=0xF97E),
}
# кадр AA 55: адреса ячеек, байты 1..23 после заголовка
TELE_AT, TELE_END = 0xFEE2, 0xFF10
TELE = [0x4472, 0x4473, 0x457C, 0x457D, 0x44CC, 0x44CD, 0x44D8, 0x44D9, 0x4802, 0xD2, 0xCB, 0xD4, 0xD0, 0xD5, 0xC8, 0xD9,
        0x44EA, 0x44EB, 0x4006, 0xC2, 0x4801, 0x465B, 0x4640]
MARK_AT = 0xFF9D
lo, hi = lambda w: w & 255, lambda w: w >> 8 & 255

# ---------------------------------------------------------------- ассемблер 80C196: только нужные команды
ALU = {'AND': 0x60, 'ADD': 0x64, 'SUB': 0x68, 'XOR': 0x84, 'CMP': 0x88, 'LD': 0xA0, 'OR': 0x80}
JCC = dict(zip('JNST JNH JGT JNC JNVT JNV JGE JNE JST JH JLE JC JVT JV JLT JE'.split(), range(0xD0, 0xE0)))
ZERO = {'NOP': 0xFD, 'RET': 0xF0, 'POPF': 0xF3, 'DI': 0xFA, 'EI': 0xFB}
ONE = {'CLRB': 0x11, 'CLR': 0x01, 'DEC': 0x05, 'INC': 0x07, 'DECB': 0x15, 'INCB': 0x17}
def assemble(text, sym, place):
    """place: блок -> (начало, конец). Возвращает {адрес: байт}, метки, {блок: занято}."""
    lab, out, used = dict(sym), {}, {}
    def num(s): return lab[s] if s in lab else int(s, 16)
    def reg(s): assert re.fullmatch(r'R[0-9A-F]{2}', s), s; return int(s[1:], 16)
    def enc(op, a, pc, final):
        rel = lambda t, n: (num(t) if final or t in lab else pc) - pc - n
        def short(t, n):
            o = rel(t, n); assert not final or -128 <= o <= 127, (hex(pc), op, t); return o & 255
        if op in ZERO: return [ZERO[op]]
        if op in ONE: return [ONE[op], reg(a[0])]
        if op in JCC: return [JCC[op], short(a[0], 2)]
        if op == 'DJNZ': return [0xE0, reg(a[0]), short(a[1], 3)]
        if op in ('JBS', 'JBC'):
            r, bit = a[0].split('.'); return [(0x38 if op == 'JBS' else 0x30) + int(bit), reg(r), short(a[1], 3)]
        if op in ('LJMP', 'LCALL'): o = rel(a[0], 3); return [0xE7 if op == 'LJMP' else 0xEF, lo(o), hi(o)]
        if op == 'SJMP': o = rel(a[0], 2); assert -1024 <= o <= 1023; return [0x20 | hi(o) & 7, lo(o)]
        if op == 'PUSH': return [0xC8, reg(a[0])]
        if op == 'POP': return [0xCC, reg(a[0])]
        byte = op.endswith('B') and op != 'SUB' or op == 'SUBB'
        if op in ('ST', 'STB'): base, imm = (0xC4 if op == 'STB' else 0xC0), False
        elif op == 'LDBZE': base, byte, imm = 0xAC, True, True
        else: base, imm = ALU[op[:-1] if byte else op] | (0x10 if byte else 0), True
        if len(a) == 3: assert op == 'ADD'; return [0x44, reg(a[2]), reg(a[1]), reg(a[0])]
        d, s = reg(a[0]), a[1]
        if s[0] == '#':
            v = num(s[1:]); return [base | 1, v, d] if byte else [base | 1, lo(v), hi(v), d]
        m = re.fullmatch(r'\[(R..)\](\+?)', s)
        if m: return [base | 2, reg(m[1]) | (1 if m[2] else 0), d]
        if re.fullmatch(r'R[0-9A-F]{2}', s): return [base, reg(s), d]
        m = re.fullmatch(r'(\w+)(?:\[(R..)\])?', s); v = num(m[1])
        return [base | 3, (reg(m[2]) if m[2] else 0) | 1, lo(v), hi(v), d]
    for final in (False, True):
        pc = end = name = None
        def close():
            if name:
                assert pc <= end, f'блок {name} длиннее места на {pc - end}'
                used[name] = (pc - place[name][0], end - place[name][0])
        for line in text.splitlines():
            line = line.split(';')[0].strip()
            if not line: continue
            if line.startswith('.block'): close(); name = line.split()[1]; pc, end = place[name]; continue
            if line == '.skip': pc += 4; continue
            if line.endswith(':'): lab[line[:-1]] = pc; continue
            op, *rest = line.split(None, 1); b = enc(op, rest[0].split(',') if rest else [], pc, final)
            for i, v in enumerate(b): out[pc + i] = v
            pc += len(b)
        close()
    return out, lab, used

# ---------------------------------------------------------------- опознание и проверка образа
def word(d, a): return d[a - 0x8000] | d[a - 0x7FFF] << 8
def identify(d):
    """Имя версии либо SystemExit с причиной."""
    if len(d) == 65536:
        if d[:32768] != d[32768:]: sys.exit('В образе 64 КБ половины разные: вырежьте нужную (32 КБ)')
        d = d[:32768]
    if len(d) != 32768: sys.exit('Нужен образ 32 КБ')
    d = bytes(d); h = hashlib.sha256(d[:0x6A00]).hexdigest()[:8]
    name = next((k for k, v in VERSIONS.items() if v['code'] == h), None)
    if not name: sys.exit(f'Заводской код не из списка (отпечаток {h}). Поддерживаются: ' + '; '.join(v['title'] for v in VERSIONS.values()))
    if word(d, 0xFFFA) != MASK_SUM: sys.exit('Образ рассчитан на другое масочное ПЗУ')
    if sum(d[:0x6A00]) & 0xFFFF != word(d, 0xFFFC): sys.exit('Не сходится сумма кода')
    v = VERSIONS[name]; hdr = [d[0x7DD6 + i] << 8 | d[0x7DD7 + i] for i in range(0, 10, 2)]
    if hdr != [ROM68, ROM6A, v['rom6c'], v['dir'], v['end']]: sys.exit('Другая раскладка калибровок')
    return name, d

def patch(base, name, div):
    v = VERSIONS[name]; d = bytearray(base); at = lambda a, n: bytes(d[a - 0x8000:a - 0x8000 + n])
    tick = (div + 1) * 64 * 10 / 16                                      # длина байта в тактах таймера 1 (1,33 мкс)
    end = v['end'] - 2                                                   # адрес суммы калибровок
    sym = dict(MASK, ROM68=ROM68, ROM6A=ROM6A, ROM6C=v['rom6c'], RAM68=ROM68 - SHIFT, RAM6A=ROM6A - SHIFT, RAM6C=v['rom6c'] - SHIFT, SHIFT=SHIFT,
               DIR=v['dir'], RDIR=v['dir'] - SHIFT, WEND=v['dir'] - SHIFT - 1, NPTR=v['nptr'], NCOPY=(end - ROM68) // 2, TELE=TELE_AT, ECHO=max(2.2 * tick, 800).__int__(), LOST=max(2.2 * tick, 800).__int__() + int(tick) + 1000,
               boot_ret=v['boot'] + 6, loop_ret=v['loop'] + 6, maf_ret=v['maf'] + 3)
    place = PLACE
    out, lab, used = assemble((Path(__file__).resolve().parent / 'zero_cal_m31_r4.asm').read_text(encoding='utf-8'), sym, place)
    for n, (a, e) in place.items():                                      # место должно быть пустым
        assert set(at(a, e - a)) == {0xFF}, f'{n}: место {a:04X} занято'
        for x in range(a, e): d[x - 0x8000] = out.get(x, 0xFF)
    def put(a, old, new):
        assert at(a, len(old)) == bytes(old), f'{a:04X}: ожидалось {bytes(old).hex()}, в образе {at(a, len(old)).hex()}'
        new = bytes(new); assert len(new) <= len(old); d[a - 0x8000:a - 0x8000 + len(old)] = new + b'\xfd' * (len(old) - len(new))
    def far(op, a, t): o = t - a - 3; return bytes([op, lo(o), hi(o)])
    kick = bytes.fromhex('b11e0ab1e10a')
    put(v['boot'], kick, far(0xE7, v['boot'], lab['BOOT']))
    put(v['loop'], kick, far(0xE7, v['loop'], lab['LOOP_HOOK']))
    put(v['stop'], far(0xEF, v['stop'], MASK['M_HDR']), far(0xEF, v['stop'], lab['STOPPED']))
    put(v['page'], far(0xEF, v['page'], MASK['M_HDR']), b'')             # иначе базы карт раз в проход на миг возвращались в ПЗУ
    for a in v['diag']: put(a, far(0xEF, a, MASK['M_KW1']) + far(0xEF, a + 3, MASK['M_KW2']), far(0xEF, a, lab['DIAG']))
    put(v['off'], far(0xEF, v['off'], MASK['M_RAMTEST']), far(0xEF, v['off'], lab['IGN_OFF']))
    put(0x8018, b'\xf2' + far(0xE7, 0x8019, MASK['M_SERIAL']), b'\xf2' + far(0xE7, 0x8019, lab['SER']))
    put(v['maf'], bytes.fromhex('644646'), far(0xE7, v['maf'], lab['MAF_TAP']))
    assert at(0x8094, 2) == b'\x00\x80'; d[0x94], d[0x96] = div, 0x09     # порт в покое: наша скорость, 8N1
    t = b''.join(bytes([lo(x), hi(x)]) for x in TELE)
    assert set(at(TELE_AT, TELE_END - TELE_AT)) == {255}; d[TELE_AT - 0x8000:TELE_END - 0x8000] = t
    assert set(at(MARK_AT, 7)) == {255}; d[MARK_AT - 0x8000:MARK_AT - 0x7FF9] = v['mark']
    s = sum(d[ROM68 - 0x8000:end - 0x8000]) & 0xFFFF; stored = at(end, 2)
    d[end - 0x8000:end - 0x7FFE] = bytes([hi(s), lo(s)])                  # сумма калибровок: у стока уже верна
    s = sum(d[:0x6A00]) & 0xFFFF; d[0x7FFC:0x7FFE] = bytes([lo(s), hi(s)])
    assert d[0x6A00:end - 0x8000] == base[0x6A00:end - 0x8000] and set(d[0x7DC6:0x7DD6]) == {255}   # FDC6..FDD5 читает масочное ПЗУ
    return d, used, stored != bytes(d[end - 0x8000:end - 0x7FFE])

def main():
    if len(sys.argv) < 3: sys.exit(__doc__)
    name, base = identify(Path(sys.argv[1]).read_bytes()); out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
    stem = sys.argv[3] if len(sys.argv) > 3 else Path(sys.argv[1]).stem
    print('Версия:', VERSIONS[name]['title'])
    for baud, div in BAUDS:
        d, used, fixed = patch(base, name, div); f = out / f'{stem}_ZERO_CAL_R4_{baud}.bin'; f.write_bytes(d)
        print(f.name, hashlib.sha256(d).hexdigest(), 'изменено байт', sum(x != y for x, y in zip(d, base)))
    if fixed: print('Внимание: в исходном образе не сходилась сумма калибровок, в собранном она исправлена')
    print('Занято:', ', '.join(f'{k} {a}/{b}' for k, (a, b) in used.items()))
if __name__ == '__main__': main()
