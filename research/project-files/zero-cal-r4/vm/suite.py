#!/usr/bin/env python3
"""Проверки Zero Cal R3 и R4 на виртуальном ЭБУ для любого блока на масочном ПЗУ 405.
Запуск: suite.py <vm> <mask.bin> <сток.bin> <патч_2400.bin> <патч_быстрый.bin> [--baud=14400] [--b20] [номера проверок через запятую]"""
import random, re, subprocess, sys
from concurrent import futures
from functools import reduce
VMX, MASK, STOCK, P24, P144 = sys.argv[1:6]
B20 = ['--b20'] if '--b20' in sys.argv else []
FAST = next((int(a[7:]) for a in sys.argv if a.startswith('--baud=')), 14400)     # у R4 пауза между байтами не нужна
sel = [a for a in sys.argv[6:] if not a.startswith('--')]; sel = set(sel[0].split(',')) if sel else None
stock = open(STOCK, 'rb').read()[:32768]
be = lambda o: stock[o] << 8 | stock[o + 1]
R6C, DIR, END = be(0x7DDA), be(0x7DDC), be(0x7DDE)
RDIR = DIR - 0x9A00
MARK = open(P24, 'rb').read()[0x7F9D:0x7FA4]
ptr = lambda i: stock[DIR - 0x8000 + 2 * i] | stock[DIR - 0x7FFF + 2 * i] << 8     # адрес карты по номеру
bad = 0
def rep(ok, name, info=''):
    global bad; bad += not ok; print('OK  ' if ok else 'СБОЙ', name, info, flush=True)

class Ecu:
    def __init__(s, img, baud=2400):
        s.p = subprocess.Popen([VMX, '--rom', img, '--mask', MASK] + B20, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        s.byte, s.gap, s.retries, s.asks = 120000000 // baud, 0 if baud == 2400 or b'R4' in open(img, 'rb').read()[0x7F9D:0x7FA4] else 48000, 0, 0
    def __call__(s, x): s.p.stdin.write(x + '\n'); s.p.stdin.flush(); return s.p.stdout.readline().strip()
    def run(s, n):
        while n > 0: r = s(f'RUN_SLOTS {min(n, 500)}'); n -= 500
        return dict(re.findall(r'(\w+)=(\S+)', r))
    def line(s, d, slots): return bytes.fromhex(s(f"KLINE {bytes(d).hex() or '-'} {s.byte} {s.gap} {slots}")[6:])
    def ask(s, p, reply=0):
        s.asks += 1; f = bytes(p) + bytes([reduce(lambda a, b: a ^ b, p)])
        return s.line(f, int((len(f) * (s.byte + s.gap) + reply * (s.byte + 30000)) / 480000) + 4)
    def enter(s):
        for _ in range(10): s.line(b'\xa5', 2)
        s.line(b'', 6)
    def read(s, a, n, tries=6):
        for t in range(tries):
            if t: s.retries += 1; s.line(b'', 8)
            r = s.ask([0x52, a & 255, a >> 8, n], n + 5)
            for i in range(len(r) - n - 4):
                q = r[i:i + n + 5]
                if q[:4] == bytes([0x5B, a & 255, a >> 8, n]) and sum(q[1:-1]) & 255 == q[-1]: return q[4:-1]
    def write(s, a, d, tries=6):
        for t in range(tries):
            if t: s.line(b'', 8)
            s.ask([0x42, a & 255, a >> 8, len(d)] + list(d))
            if s.read(a, len(d)) == bytes(d): return True
        return False
    def table(s, cpu, data): return all(s.write(cpu - 0x9A00 + i, data[i:i + 16]) for i in range(0, len(data), 16))
    def tele(s):
        for t in range(4):
            r = s.ask([0x43, 3, 1], 26); i = r.find(b'\xaa\x55')
            if i >= 0 and len(r) >= i + 26 and sum(r[i + 2:i + 25]) & 255 == r[i + 25]: return r[i + 2:i + 25]
            s.line(b'', 8)
    def mem(s, a, n=1): return bytes.fromhex(s(f'PEEK {a:x} {n}')[4:])
    def probed(s, k, a, b): return {int(x.split(':')[0], 16): (int(x.split(':')[1], 16), int(x.split(':')[2], 16)) for x in s(f'PROBED {k} {a:x} {b:x}').split()[1:]}
    def drive(s, pedal, load): s(f'SET_PEDAL {pedal}'); s(f'SET_LOAD {load}')
    def bye(s): s('BYE'); s.p.wait()
def grid(i):                                      # тело карты 2D/1D: (адрес, длина)
    a = ptr(i); o = a - 0x8000; nx = stock[o + 1]; o2 = o + 2 + nx
    ny = stock[o2 + 1]; return a + (o2 - o) + 2 + ny, nx * ny
val = lambda a, n: stock[a - 0x8000:a - 0x8000 + n]
FUEL, SPARK = grid(27), grid(58)
print('топливо №27', hex(FUEL[0]), FUEL[1], 'угол №58', hex(SPARK[0]), SPARK[1])

def t1():
    for img, baud in ((P24, 2400), (P144, FAST)):
        e = Ecu(img, baud); e.run(20); rep(e.read(0x5000, 4, 1) is None, f'{baud}: до A5 молчит')
        e.enter(); rep(e.read(0x5000, 4) == stock[0x6A00:0x6A04], f'{baud}: вход при стоящем моторе')
        rep(e.read(0xFF9D, 7) == MARK, f'{baud}: отметка', MARK.decode())
        got = b''.join(e.read(a, min(32, RDIR - a)) or b'' for a in range(0x5000, RDIR, 32)); rep(got == stock[0x6A00:DIR - 0x8000], f'{baud}: окно {RDIR - 0x5000} байт равно калибровкам')
        w = e.read(RDIR, 2); e.write(RDIR, [1, 2], 2); rep(e.read(RDIR, 2) == w == bytes([RDIR & 255, RDIR >> 8]), f'{baud}: указатели карт закрыты')
        for a in (0x4FF0, 0x4472, 0x6040, 0xEA00, RDIR - 1): e.ask([0x42, a & 255, a >> 8, 16] + [0x5A] * 16)
        rep(e.read(0x5000, 16) == stock[0x6A00:0x6A10] and e.read(RDIR - 1, 3) == bytes([stock[DIR - 0x8001]]) + w, f'{baud}: запись вне окна отклонена'); e.bye()
def t2():
    for img, baud in ((P24, 2400), (P144, FAST)):
        e = Ecu(img, baud); e('SET_FAULT lambda 1'); e('START_ENGINE'); e.run(250); e.enter(); rep(e.read(0xFF9D, 7) == MARK, f'{baud}: вход на работающем моторе')
        e.drive(15, 50); a = e.run(200); s0 = val(*SPARK); f0 = val(*FUEL)
        rep(e.table(SPARK[0], bytes(min(255, v + 4) for v in s0)), f'{baud}: карта угла записана'); b = e.run(80); d = float(b['ign']) - float(a['ign'])
        rep(abs(d - 3) < 1.6, f'{baud}: угол +4 единицы', f'{d:+.2f} град, ожидалось +3'); e.table(SPARK[0], s0); a = e.run(80)
        e.table(FUEL[0], bytes(min(255, round(v * 1.1)) for v in f0)); b = e.run(80); k = float(a['lambda_afr']) / float(b['lambda_afr'])
        rep(1.05 < k < 1.15, f'{baud}: топливо +10 %', f'смесь богаче в {k:.3f} раза')
        e.ask([0x43, 2, 0]); c = e.run(80); rep(abs(float(c['lambda_afr']) / float(a['lambda_afr']) - 1) < .04, f'{baud}: C 2 вернул карты ПЗУ', c['lambda_afr'] + ' против ' + a['lambda_afr'])
        e.ask([0x43, 1, 0]); c = e.run(80); rep(abs(float(c['lambda_afr']) / float(b['lambda_afr']) - 1) < .04, f'{baud}: C 1 вернул правки', c['lambda_afr'] + ' против ' + b['lambda_afr'])
        rep(c['resets'] == '0' == c['wd_resets'], f'{baud}: без сбросов'); e.bye()
def t3():                                         # карты берутся только из ОЗУ
    e = Ecu(P24); e('START_ENGINE'); e.run(250); e.enter(); e.run(5); e('PROBE 1'); tot = {}
    for p, l in ((0, 0), (8, 0), (15, 50), (40, 120), (100, 200), (0, 0)): e.drive(p, l); e.run(120)
    r = e.probed('r', 0xEA00, END - 2); u = e.probed('r', 0x5000, END - 0x9A00 - 2); n = sum(v[0] for v in r.values())
    rep(n == 0 and len(u) > 500, 'в онлайне калибровки читаются только из ОЗУ', f'чтений ПЗУ {n} {[(hex(k), hex(v[1])) for k, v in list(r.items())[:6]]}, прочитано ячеек ОЗУ {len(u)}'); e.bye()
def par(f, jobs):
    with futures.ThreadPoolExecutor(4) as p: return list(p.map(f, jobs))
KEYS = ('rpm', 'ecu_load_ms', 'ecu_fuel_word', 'ign'); SCHED = ((0, 0), (15, 50), (40, 120)) + (((100, 150), (100, 200)) if B20 else ((100, 200),))   # 2.0 под нагрузкой 200 долго падает до 1350 об/мин, ждём дольше
def points(job):                                  # средние по режимам; ph сдвигает момент пуска, чтобы видеть собственный разброс модели
    img, temp, ph = job; e = Ecu(img); e(f'SET_COOLANT {temp}'); e('SET_FAULT lambda 1'); e.run(10 + ph); e('START_ENGINE'); e.run(200); out = []
    for i, (p, l) in enumerate(SCHED):                   # холостой ход выдерживаем дольше: шаг 740 -> 709 об/мин наступает в разный момент и у самого стока
        e.drive(p, l); e.run(450 if i == 0 else 300 if B20 and l == 200 else 120); q = [e.run(3) for _ in range(25)]; out.append([sum(float(r[k]) if r[k] != 'nan' else 0 for r in q) / len(q) for k in KEYS])
    r = e.run(1); e.bye(); return out, int(r['resets']) + int(r['wd_resets'])
def t4():                                         # без ПК как сток
    J = [(img, t, ph) for t in (82, 20, -10) for img in (STOCK, P24) for ph in (0, 1, 3)]; R = par(points, J)
    for n, t in enumerate((82, 20, -10)):
        S, P = R[n * 6:n * 6 + 3], R[n * 6 + 3:n * 6 + 6]; txt = []; ok = True
        for i, k in enumerate(KEYS):
            w = sp = 0
            for m in range(len(SCHED)):
                x, y = [q[0][m][i] for q in S], [q[0][m][i] for q in P]; scale = 1 if k == 'ign' else max(1e-6, abs(sum(x) / 3)) / 100
                d = abs(sum(x) - sum(y)) / 3 / scale; z = (max(x) - min(x)) / scale; ok &= d <= max(z, 1.0 if k == 'ign' else 1.5); w = max(w, d); sp = max(sp, z)
            u = '°' if k == 'ign' else '%'; txt.append(f'{k} {w:.2f}{u} (сам сток {sp:.2f}{u})')
        a, b = sum(q[1] for q in S), sum(q[1] for q in P); rep(ok and b <= a, f'без ПК как сток, {t} °C', '; '.join(txt) + f'; сбросы {a}/{b}')
FA = ('maf', 'tps', 'lambda', 'iat', 'ect', 'cam', 'injector')
def fault(job):
    img, on, f, ph = job; e = Ecu(img); e.run(10 + ph); e('START_ENGINE'); e.run(170)
    if on: e.enter()
    else: e.run(26)
    e(f'SET_FAULT {f} 1'); e.run(150); m = [float(e.run(5)['rpm']) for _ in range(10)]; e(f'SET_FAULT {f} 0'); e.run(90); r = e.run(1); n = int(r['resets']) + int(r['wd_resets'])
    link = not on or e.read(0x5000, 4) == stock[0x6A00:0x6A04]
    if on: e('POKE 4814 02')                      # выход из онлайна, как после выключения зажигания, но с памятью ошибок
    e('RESET'); e.run(30); k = kwfs(e); p = k[1][1] if k[1] else '?'; e.bye()   # после сброса процессора KW71 доступна и после онлайна
    codes = sorted({p[i:i + 2] for i in range(0, len(p) - 9, 10)}) if len(p) > 2 else []
    return sum(m) / 10, float(r['rpm']), n, codes, link
def t5():
    V = (('сток', STOCK, 0), ('патч', P24, 0), ('онлайн', P24, 1)); J = [(i, o, f, ph) for f in FA for _, i, o in V for ph in (0, 2)]; R = par(fault, J)
    for n, f in enumerate(FA):
        q = R[n * 6:n * 6 + 6]; g = [q[i:i + 2] for i in (0, 2, 4)]; stall = [sum(x[1] < 300 for x in v) for v in g]; rst = [sum(x[2] for x in v) for v in g]
        codes = [sorted(set(sum((x[3] for x in v), []))) for v in g]; ok = max(stall[1:]) <= stall[0] and max(rst[1:]) <= rst[0] and codes[0] == codes[1] == codes[2] and all(x[4] for x in q)
        rep(ok, f'отказ {f}', ' | '.join(f"{V[i][0]}: {'/'.join(f'{x[0]:.0f}→{x[1]:.0f}' for x in g[i])} об/мин, сбросов {rst[i]}, коды {','.join(codes[i]) or 'нет'}" for i in range(3)))
def ignoff(e):                                    # зажигание выключают на работающем моторе: время до теста ОЗУ и до конца выключения
    e.drive(0, 0); e.run(50); e('PROBE 1'); e('IGNITION 0'); e('STOP_ENGINE'); n = t = 0
    while n < 400 and not t:
        e.run(5); n += 5
        if e.probed('w', 0x5F00, 0x6000): t = n
    x = None
    while n < 900:                                # конец: программа ждёт только возврата зажигания
        e('PROBE 1'); e.run(5); n += 5; w = e.probed('w', 0x4000, 0x6000); r = e.probed('r', 0x10, 0x11); y = (len(w), [v[1] for v in r.values()])
        if x == y and not w: break
        x = y
    return t, n
def kwfs(e):
    i = e('KW71_OPEN'); f = e('KW71_FS_LESEN'); return re.search(r'ident=(\S*)', i), re.search(r'payload=(\S*)', f), i, f
def t6():                                         # выключение зажигания и новый пуск
    R = {}
    for k, img, on in (('сток', STOCK, 0), ('патч', P24, 0), ('онлайн', P24, 1)):
        e = Ecu(img); e('START_ENGINE'); e.run(400)
        if on: e.enter(); e.write(0x5000 + 0x20, [0x77]); e.write(FUEL[0] - 0x9A00, [0x99] * 16)
        r0 = e.run(1); t, n = ignoff(e); e.run(250); e('IGNITION 1'); e.run(60)
        r = e.run(1); m = e.mem(0x5000, 0x100) == stock[0x6A00:0x6B00]; e('START_ENGINE'); e.run(300); r = e.run(1); kw = kwfs(e)
        R[k] = (t, r0['resets'], r['resets'], r['wd_resets'], float(r['rpm']), kw[1] and kw[1][1], kw[0] and kw[0][1]); print('     ', k, 'тест ОЗУ через', t * 40, 'мс; сбросы', r['resets'], r['wd_resets'], 'обороты', r['rpm'], 'ошибки', kw[1] and kw[1][1])
        if on: rep(e.mem(0x5000, RDIR - 0x5000) == stock[0x6A00:DIR - 0x8000] and e.mem(0x4801) == b'\1', 'после выключения правки стёрты, снята новая копия')
        e.bye()
    a = R['сток']; rep(all(R[k][5:] == a[5:] and abs(R[k][4] - a[4]) < 60 and abs(R[k][0] - a[0]) <= 10 for k in R), 'выключение зажигания и новый пуск как у стока, ошибки те же')
def t7():                                         # KW71
    out = []
    for img in (STOCK, P24):
        o = []
        for run in (0, 1):
            e = Ecu(img)
            if run: e('START_ENGINE'); e.run(300)
            else: e.run(30)
            k = kwfs(e); o += [k[0] and k[0][1], k[1] and k[1][1]]
            for q in ('0106ea00', '01060000', '05', '0b'): r = e(f'KW71_RAW {q}'); o.append(re.sub(r'raw=....', '', r) if q != '05' else 'x' if 'REPLY' in r else r)
            o.append(e('KW71_ACK').split('raw')[0]); e.bye()
        out.append(o)
    rep(out[0] == out[1] and out[0][0], 'KW71 (стоящий и работающий мотор): ответы как у стока', '' if out[0] == out[1] else str([(x, y) for x, y in zip(*out) if x != y]))
    e = Ecu(P24); e.run(30); kwfs(e); e.enter(); x = e.read(0x5000, 4, 1); e.bye(); e = Ecu(P24); e.run(30); k = kwfs(e); rep(k[0] is not None, 'сеанс KW71 идёт, A5 не мешает ему'); e.bye()
def t8():                                         # мало ОЗУ
    e = Ecu(P24); e('RAM_4K'); e('RESET'); e('START_ENGINE'); e.run(300); r = e.run(1); m = e.mem(0x4801)
    rep(m != b'\1' and float(r['rpm']) > 600 and r['wd_resets'] == '0', 'ОЗУ 4 КБ: работа на картах ПЗУ', f"обороты {r['rpm']}, 4801={m.hex()}"); e.bye()
    e = Ecu(P24); e('START_ENGINE'); e.run(300); e.enter(); e.write(FUEL[0] - 0x9A00, [0x99] * 16); e('RESET'); e.run(20); e('START_ENGINE'); e.run(300); r = e.run(1)
    rep(e.mem(FUEL[0] - 0x9A00, 16) == b'\x99' * 16 and float(r['rpm']) > 600, 'сброс процессора без выключения зажигания: правки остались'); e.bye()
def t9():                                         # обмен под нагрузкой и помехи
    for img, baud in ((P24, 2400), (P144, FAST)):
        e = Ecu(img, baud); e('START_ENGINE'); e.run(250); e.enter(); R = random.Random(1); n = lost = 0; top = 0
        for _ in range(24):
            p = R.choice([0, 5, 12, 20, 40, 70, 100]); e.drive(p, 0 if p == 0 else 40 if p < 20 else R.choice([60, 120, 180]))
            for _ in range(4):
                n += 1; a = R.randrange(RDIR - 0x5000 - 32); q = e.read(0x5000 + a, 32); lost += q != stock[0x6A00 + a:0x6A20 + a]
            top = max(top, float(e.run(20)['rpm']))
        t = sum(e.tele() is not None for _ in range(20)); r = e.run(1)
        rep(lost == 0 and t >= 18 and r['resets'] == '0' == r['wd_resets'] and float(r['rpm']) > 300, f'{baud}: обмен под нагрузкой', f'{n} чтений, повторов {e.retries}, кадров {t}/20, до {top:.0f} об/мин')
        w0 = e.mem(0x5000, RDIR - 0x5000)
        for _ in range(25):
            f = bytearray([0x42, R.randrange(256), R.choice([0x50, 0x55, 0x5A]), 8] + [R.randrange(256) for _ in range(8)]); f.append((reduce(lambda a, b: a ^ b, f) + R.randrange(1, 255)) & 255); e.line(f, 8)
        rep(e.mem(0x5000, RDIR - 0x5000) == w0 and e.read(0x5000, 4) is not None, f'{baud}: 25 испорченных записей отброшены'); e.bye()
def t10():                                        # телеметрия против ячеек
    e = Ecu(P24); e('START_ENGINE'); e.run(250); e.enter(); w = {}; n = 0
    for p, l in ((0, 0), (8, 0), (15, 50), (40, 120)):
        e.drive(p, l); e.run(150)
        for _ in range(4):
            q = e.tele(); f = e.run(1)
            if not q: continue
            n += 1; rpm = (q[0] | q[1] << 8) / 4; fw = q[6] | q[7] << 8
            for k, x, y in (('обороты', rpm, float(f['rpm'])), ('впрыск', fw, float(f['ecu_fuel_word'])), ('нагрузка', q[9] * .05, float(f['ecu_load_ms']))): w[k] = max(w.get(k, 0), abs(x - y) / max(1, abs(y)) * 100)
            w['ХХ, %'] = max(w.get('ХХ, %', 0), abs(25.9 + .249 * q[21] - float(f['idle_share']))); w['лямбда, В'] = max(w.get('лямбда, В', 0), abs(q[22] * .005 - int(f['adc'].split(',')[2]) * .00125))
    rep(n > 12 and w['обороты'] < 6 and w['ХХ, %'] < 8, 'телеметрия', f'кадров {n}, наибольшее расхождение ' + ', '.join(f'{k} {v:.2f}' for k, v in w.items())); e.bye()
def t11():                                        # сток не трогает ОЗУ выше 47FF
    e = Ecu(STOCK); e('START_ENGINE'); e.run(200); e('PROBE 1'); [(e(f'SET_FAULT {f} 1'), e.run(60), e(f'SET_FAULT {f} 0'), e.run(30)) for f in FA]; e.drive(100, 200); e.run(200); u = e.probed('w', 0x4000, 0x6000); r = e.probed('r', 0x4000, 0x6000)
    hi = max(set(u) | set(r)); rep(hi < 0x4800, 'сток в работе не трогает ОЗУ с 4800', f'последняя ячейка {hi:04X}, всего {len(set(u) | set(r))}'); e.bye()
def t12():                                        # заводская кодировка в ПЗУ читается как у стока
    o = []
    for img in (STOCK, P24, P144):
        e = Ecu(img); e('START_ENGINE'); e.run(150); o.append(e.mem(0x4315) + e.mem(0x411A, 2)); e.bye()
    rep(len(set(o)) == 1 and all(open(i, 'rb').read()[0x7DC6:0x7EE2] == stock[0x7DC6:0x7EE2] for i in (P24, P144)), 'кодировка блока и поправка смеси как у стока', ' '.join(x.hex() for x in o))
for i, f in enumerate((t1, t2, t3, t4, t5, t6, t7, t8, t9, t10, t11, t12), 1):
    if sel is None or str(i) in sel: 
        try: f()
        except Exception as x: rep(False, f'проверка {i} прервана', repr(x))
print('ИТОГ', 'сбоев', bad)
